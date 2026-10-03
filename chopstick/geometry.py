"""SI-unit tapered rods; dependency-free previews before physics integration."""
from dataclasses import dataclass
import math
from pathlib import Path


@dataclass(frozen=True)
class Geometry:
    length: float = 0.240
    handle_diameter: float = 0.006
    tip_diameter: float = 0.004
    alpha: float = 0.5

    def __post_init__(self):
        bounds = ((self.length, .180, .280), (self.handle_diameter, .004, .010),
                  (self.tip_diameter, .002, .008), (self.alpha, 0., 1.))
        if any(not math.isfinite(v) or not lo <= v <= hi for v, lo, hi in bounds):
            raise ValueError("Geometry outside approved search bounds (SI units)")
        if self.tip_diameter > self.handle_diameter:
            raise ValueError("Tip must not exceed handle diameter")

    @property
    def exponent(self):
        return 2 ** (2 * self.alpha - 1)

    def radius(self, u: float) -> float:
        if not math.isfinite(u) or not 0 <= u <= 1:
            raise ValueError("u must be in [0, 1], handle to tip")
        return (self.tip_diameter + (self.handle_diameter - self.tip_diameter)
                * (1 - u) ** self.exponent) / 2

    def volume(self) -> float:
        """Analytic volume in m³, independent of mesh tessellation."""
        a = self.tip_diameter / 2
        b = (self.handle_diameter - self.tip_diameter) / 2
        p = self.exponent
        return math.pi * self.length * (a*a + 2*a*b/(p+1) + b*b/(2*p+1))

    def mesh(self, axial: int = 64, radial: int = 32):
        """Closed visual triangle mesh along +z, handle at z=0 (not collision mesh)."""
        if axial < 1 or radial < 3:
            raise ValueError("Need axial >= 1 and radial >= 3")
        vertices = []
        for i in range(axial + 1):
            u = i / axial
            r = self.radius(u)
            vertices.extend((r*math.cos(2*math.pi*j/radial),
                             r*math.sin(2*math.pi*j/radial), self.length*u)
                            for j in range(radial))
        faces = []
        for i in range(axial):
            for j in range(radial):
                a = i*radial+j
                b = i*radial+(j+1)%radial
                faces.extend(((a, b, b+radial), (a, b+radial, a+radial)))
        bottom, top = len(vertices), len(vertices)+1
        vertices.extend(((0., 0., 0.), (0., 0., self.length)))
        for j in range(radial):
            k = (j+1)%radial
            faces.extend(((bottom, k, j), (top, axial*radial+j, axial*radial+k)))
        return vertices, faces

    def write_obj(self, path: Path):
        vertices, faces = self.mesh()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# SI units; visual mesh only; handle at origin\n" +
                        "".join(f"v {x:.10g} {y:.10g} {z:.10g}\n" for x,y,z in vertices) +
                        "".join(f"f {a+1} {b+1} {c+1}\n" for a,b,c in faces))


ERGONOMIC_REFERENCE_A = Geometry()
# Human revision 001: literal 25% tip cut of the linear reference taper.
# A linear cut fits the original four-parameter family exactly.
BASELINE_A = Geometry(.180, .006, .0045, .5)
# Geometry reference only: not a reproduction of the published controller.
BASELINE_B = Geometry(.260, .008, .008, .5)


@dataclass(frozen=True)
class TrimmedPreview:
    """Literal tip-side cut, not a change to the approved four-parameter family.

    A cut nonlinear profile generally cannot be represented exactly by Geometry.
    This preview preserves the original radius at every retained axial location.
    """
    original: Geometry
    fraction_removed: float

    def __post_init__(self):
        if not math.isfinite(self.fraction_removed) or not 0 <= self.fraction_removed < 1:
            raise ValueError("Removed fraction must be in [0, 1)")

    @property
    def length(self):
        return self.original.length * (1 - self.fraction_removed)

    @property
    def handle_diameter(self):
        return self.original.handle_diameter

    @property
    def tip_diameter(self):
        return 2 * self.original.radius(1 - self.fraction_removed)

    def radius(self, u):
        if not math.isfinite(u) or not 0 <= u <= 1:
            raise ValueError("u must be in [0, 1]")
        return self.original.radius(u * (1 - self.fraction_removed))

    def volume(self):
        a = self.original.tip_diameter / 2
        b = (self.original.handle_diameter - self.original.tip_diameter) / 2
        p = self.original.exponent
        c = self.fraction_removed
        return math.pi * self.original.length * (
            a*a*(1-c) + 2*a*b*(1-c**(p+1))/(p+1) + b*b*(1-c**(2*p+1))/(2*p+1))

    mesh = Geometry.mesh
    write_obj = Geometry.write_obj


def _polygon(g):
    # Same horizontal/vertical scale (2 px/mm); no diameter exaggeration.
    points = [(40+g.length*u*2000, 40-g.radius(u)*2000) for u in (j/128 for j in range(129))]
    points += [(40+g.length*u*2000, 40+g.radius(u)*2000) for u in (j/128 for j in reversed(range(129)))]
    return " ".join(f"{x:.3f},{y:.3f}" for x,y in points)


def write_review(directory: Path):
    directory.mkdir(parents=True, exist_ok=True)
    originals = [("Original ergonomic reference A (240 mm; retained for comparison)", ERGONOMIC_REFERENCE_A),
                 ("Baseline B (reference unchanged)", BASELINE_B)]
    originals += [(f"A / alpha={a}", Geometry(alpha=a)) for a in (0., .25, .75, 1.)]
    BASELINE_A.write_obj(directory / "baseline_a_human_v1.obj")
    rows = [f'<h2>Adopted Baseline A — human revision 001</h2><p>25% tip cut of original linear reference: L=180 mm / Dh=6 mm / Dt=4.5 mm / alpha=0.5</p><svg viewBox="0 0 620 80" width="620" height="80"><polygon points="{_polygon(ERGONOMIC_REFERENCE_A)}" fill="#ddd"/><polygon points="{_polygon(BASELINE_A)}" fill="#a66c36"/><text x="40" y="72">Selected by human visual review; grey = removed tip</text></svg>']
    for i, (label, original) in enumerate(originals):
        variants = [("Original", original)]
        if original != BASELINE_B:
            variants += [(f"Tip cut {c:.0%}", TrimmedPreview(original, c)) for c in (.20, .25)]
        rows.append(f'<h2>{label}</h2><p>Original alpha={original.alpha:g}</p>')
        for j, (variant, g) in enumerate(variants):
            g.write_obj(directory / f"rod_{i}_{j}.obj")
            ghost = f'<polygon points="{_polygon(original)}" fill="#ddd"/>' if j else ''
            rows.append(f'<h3>{variant}</h3><p>L={g.length*1000:g} mm / Dh={g.handle_diameter*1000:g} mm / Dt={g.tip_diameter*1000:.3f} mm; volume={g.volume()*1e6:.3f} cm³</p><svg viewBox="0 0 620 80" width="620" height="80"><line x1="40" y1="40" x2="600" y2="40" stroke="#ddd"/>{ghost}<polygon points="{_polygon(g)}" fill="#a66c36"/><text x="40" y="72">handle → tip; same scale in both axes; grey = removed tip</text></svg>')
    (directory / "geometry.html").write_text('<!doctype html><html lang="en"><meta charset="utf-8"><title>Chopstick geometry review</title><style>body{font:16px sans-serif;max-width:850px;margin:32px auto}svg{max-width:100%;height:auto}h2{margin-top:48px}h3{margin-bottom:4px}</style><h1>Stage 1 — human revision 001 adopted</h1><p>The 25% tip cut of reference A is now the project baseline. The original 240 mm ergonomic reference and Baseline B remain comparison references. Other nonlinear cut profiles remain preview-only. No contact/grasp validation yet.</p>' + ''.join(rows) + '</html>')
