"""Wide-geometry pinch-lift proxy.

This is a separate experimental revision from :mod:`chopstick.proxy`.  It adds
short/fat rods, independent tip diameter, a localized bulge, signed curvature,
and elliptical cross sections.  The physics remains a deliberately small
surrogate: curved-beam compliance, contact alignment/wrapping, Coulomb
friction, contact pressure, and actuator work.  It is not a free-form contact
solver or a validated grasp model.

The normalized genome has eight coordinates::

    L, Dh, Dt, alpha, bulge, bulge_u, curvature, aspect

``curvature`` is signed in [-1, 1] and maps to a quadratic centerline with
 tip offset ``0.45 * curvature * L``.  ``aspect`` is the ellipse axis ratio
 in [0.25, 4].  The two rods are still assumed to be a mirrored identical pair.
"""
from dataclasses import dataclass
import math
from pathlib import Path

try:
    import torch
except ImportError:  # pragma: no cover - lightweight local import
    torch = None

from chopstick.proxy import CLASS_NAMES, ProxyConfig, make_conditions


WIDE_GENES = (
    "length", "handle_diameter", "tip_diameter", "alpha",
    "bulge", "bulge_u", "curvature", "aspect",
)


def _require_torch():
    if torch is None:
        raise RuntimeError("The wide proxy requires PyTorch; run it in the remote job")


def decode_normalized(x):
    """Map eight unit-box genes to physical wide-genome values."""
    _require_torch()
    x = x.clamp(0.0, 1.0)
    length = 0.080 + 0.240 * x[:, 0]       # 80--320 mm
    handle = 0.004 + 0.020 * x[:, 1]       # 4--24 mm
    tip = 0.002 + 0.022 * x[:, 2]          # 2--24 mm; may exceed handle
    alpha = x[:, 3]
    bulge = x[:, 4]                        # 0--1; up to 2.5x local radius
    bulge_u = 0.45 + 0.53 * x[:, 5]        # 0.45--0.98
    curvature = 2.0 * x[:, 6] - 1.0        # signed normalized curvature
    aspect = torch.exp((2.0 * x[:, 7] - 1.0) * math.log(4.0))
    return torch.stack((length, handle, tip, alpha, bulge, bulge_u,
                        curvature, aspect), dim=1)


def encode_normalized(parameters):
    """Inverse of :func:`decode_normalized` for valid wide parameters."""
    _require_torch()
    length, handle, tip, alpha, bulge, bulge_u, curvature, aspect = parameters.unbind(dim=1)
    x = torch.stack((
        (length - 0.080) / 0.240,
        (handle - 0.004) / 0.020,
        (tip - 0.002) / 0.022,
        alpha,
        bulge,
        (bulge_u - 0.45) / 0.53,
        (curvature + 1.0) / 2.0,
        (torch.log(aspect) / math.log(4.0) + 1.0) / 2.0,
    ), dim=1)
    return x.clamp(0.0, 1.0)


def _evaluate_chunk(parameters, conditions, config):
    device = parameters.device
    dtype = parameters.dtype
    length = parameters[:, 0:1]
    handle = parameters[:, 1:2]
    tip = parameters[:, 2:3]
    alpha = parameters[:, 3:4]
    bulge = parameters[:, 4:5]
    bulge_u = parameters[:, 5:6]
    curvature = parameters[:, 6:7]
    aspect = parameters[:, 7:8]
    exponent = torch.pow(2.0, 2.0 * alpha - 1.0)
    bend = 0.45 * curvature
    arc_length = length * (1.0 + 0.67 * bend.pow(2))

    food_radius = conditions["radius"].unsqueeze(0)
    mass = conditions["mass"].unsqueeze(0)
    friction = conditions["friction"].unsqueeze(0)
    fragility = conditions["fragility"].unsqueeze(0)
    closure = conditions["closure"].unsqueeze(0)
    lift_accel = conditions["lift_accel"].unsqueeze(0)
    offset = conditions["offset"].unsqueeze(0)
    contact_u = (1.0 - 0.025 - food_radius / (2.0 * arc_length)).clamp(
        min=config.hold_u + 0.12, max=0.97)

    # Radius is the in-plane ellipse axis.  The out-of-plane axis is
    # radius*aspect; area and bending inertia therefore both depend on aspect.
    q = config.quadrature
    s = (torch.arange(q, device=device, dtype=dtype) + 0.5) / q
    s = s.view(1, 1, q)
    base_s = (tip.unsqueeze(-1) + (handle - tip).unsqueeze(-1)
              * torch.pow(1.0 - s, exponent.unsqueeze(-1))) / 2.0
    bulge_s = 1.0 + 1.5 * bulge.unsqueeze(-1) * torch.exp(
        -((s - bulge_u.unsqueeze(-1)) / 0.12).pow(2))
    radius_s = base_s * bulge_s
    inertia = math.pi * radius_s.pow(4) * aspect.unsqueeze(-1) / 4.0
    integrand = (arc_length.unsqueeze(-1).pow(3)
                 * (contact_u.unsqueeze(-1) - s).pow(2)
                 / (config.youngs_modulus * inertia))
    mask = (s >= config.hold_u) & (s <= contact_u.unsqueeze(-1))
    compliance = (torch.where(mask, integrand, torch.zeros_like(integrand))
                  / q).sum(dim=-1).clamp_min(1e-9)
    compliance = compliance * (1.0 + 1.8 * bend.pow(2))

    base_contact = (tip + (handle - tip)
                    * torch.pow(1.0 - contact_u, exponent)) / 2.0
    bulge_contact = 1.0 + 1.5 * bulge * torch.exp(
        -((contact_u - bulge_u) / 0.12).pow(2))
    contact_radius = base_contact * bulge_contact * torch.sqrt(aspect)
    max_radius = radius_s.amax(dim=-1)
    volume = (math.pi * (radius_s.pow(2) * aspect.unsqueeze(-1)).mean(dim=-1)
              * arc_length)
    rod_mass = config.density * volume

    # A mirrored curved pair can cradle a large object, but its tip tangent
    # also reduces closure alignment and increases compliance.
    alignment = torch.cos(torch.atan(2.0 * bend)).clamp_min(0.25)
    wrap = (1.0 + 0.35 * bend.abs()
            * torch.clamp(food_radius / (contact_radius + 1e-6), max=1.5)).clamp(max=1.5)
    effective_closure = (closure - offset.abs()).clamp_min(0.0) * alignment
    normal = effective_closure / (2.0 * compliance)
    patch_radius = (config.contact_patch_factor
                    * torch.minimum(contact_radius, food_radius) * wrap)
    contact_area = math.pi * patch_radius.pow(2)
    pressure = normal / contact_area.clamp_min(1e-12)
    max_pressure = pressure.clone()

    target_height = 0.5 * lift_accel * config.lift_duration ** 2
    effort = (0.5 * normal * effective_closure
              + 2.0 * rod_mass * (config.gravity + lift_accel) * target_height)

    # Same relative-coordinate lift dynamics as the narrow proxy, with the
    # curved contact's alignment and wrap factors included in friction capacity.
    y = torch.zeros_like(normal)
    velocity = torch.zeros_like(normal)
    dropped = normal <= 1e-8
    steps = int(math.ceil(config.lift_duration / config.dt))
    dt = config.lift_duration / steps
    required = mass * (config.gravity + lift_accel)
    for _ in range(steps):
        contact = ((~dropped) & (normal > 1e-8)
                   & (y.abs() < 1.5 * food_radius))
        normal_now = torch.where(contact, normal, torch.zeros_like(normal))
        friction_cap = (2.0 * friction * normal_now * alignment
                        * wrap.clamp(max=1.35))
        static_friction = torch.maximum(
            torch.minimum(required, friction_cap), -friction_cap)
        kinetic_friction = -torch.sign(velocity) * friction_cap
        friction_force = torch.where(
            velocity.abs() < 0.025, static_friction, kinetic_friction)
        friction_force = torch.where(
            contact, friction_force, torch.zeros_like(friction_force))
        relative_accel = (-config.gravity - lift_accel
                          + friction_force / mass)
        next_velocity = velocity + dt * relative_accel
        next_y = y + dt * next_velocity
        stick = (contact & (required <= friction_cap)
                 & (next_velocity.abs() < 0.03)
                 & (next_y.abs() < 0.0015))
        next_velocity = torch.where(stick, torch.zeros_like(next_velocity), next_velocity)
        next_y = torch.where(stick, torch.zeros_like(next_y), next_y)
        dropped = (dropped | (next_y < -1.5 * food_radius)
                   | (next_y > 1.5 * food_radius))
        max_pressure = torch.maximum(
            max_pressure, torch.where(contact, pressure, torch.zeros_like(pressure)))
        y, velocity = next_y, next_velocity

    relative_limit = torch.maximum(0.25 * food_radius, 0.05 * target_height)
    hard_success = ((~dropped) & (y > -relative_limit)
                    & (max_pressure <= fragility))
    pressure_ratio = max_pressure / fragility
    alignment_score = torch.sigmoid((y + relative_limit) / (0.15 * food_radius + 1e-6))
    pressure_ok = torch.sigmoid((1.0 - pressure_ratio) / 0.15)
    soft_success = alignment_score * pressure_ok * (~dropped).to(dtype)
    effort_ratio = effort / config.effort_scale
    # Very short/fat shapes are allowed, but extreme radius/length ratios get
    # a soft feasibility penalty rather than being silently excluded.
    slenderness = max_radius / arc_length
    shape_penalty = (slenderness / 0.30 - 1.0).clamp_min(0.0)
    score = (soft_success - 0.08 * pressure_ratio.clamp(max=3.0)
             - 0.06 * effort_ratio.clamp(max=8.0)
             - 0.08 * shape_penalty.clamp(max=3.0))

    result = {
        "score": score.mean(dim=1),
        "soft_success": soft_success.mean(dim=1),
        "success": hard_success.to(dtype).mean(dim=1),
        "drop_rate": dropped.to(dtype).mean(dim=1),
        "peak_pressure_mpa": (max_pressure / 1e6).mean(dim=1),
        "effort_j": effort.mean(dim=1),
        "mean_normal_n": normal.mean(dim=1),
        "final_relative_m": y.mean(dim=1),
        "shape_penalty": shape_penalty.expand_as(score).mean(dim=1),
        "slenderness": slenderness.expand_as(score).mean(dim=1),
        "max_radius_mm": (max_radius * 1000.0).expand_as(score).mean(dim=1),
        "arc_length_m": arc_length.expand_as(score).mean(dim=1),
        "contact_radius_mm": (contact_radius * 1000.0).mean(dim=1),
        "wrap": wrap.mean(dim=1),
    }
    class_ids = conditions["class_id"]
    for class_id, name in enumerate(CLASS_NAMES):
        selected = class_ids == class_id
        result["success_" + name] = hard_success[:, selected].to(dtype).mean(dim=1)
    return result


def evaluate(parameters, conditions, config=ProxyConfig(), chunk_size=64):
    """Evaluate wide physical parameters ``[batch, 8]``."""
    _require_torch()
    if parameters.ndim != 2 or parameters.shape[1] != len(WIDE_GENES):
        raise ValueError("parameters must have shape [batch, 8]")
    outputs = []
    with torch.no_grad():
        for start in range(0, parameters.shape[0], chunk_size):
            outputs.append(_evaluate_chunk(
                parameters[start:start + chunk_size], conditions, config))
    if not outputs:
        raise ValueError("at least one parameter set is required")
    return {key: torch.cat([output[key] for output in outputs], dim=0)
            for key in outputs[0]}


# Dependency-free geometry helpers for review OBJ/SVG generation.
def radius_at(row, u):
    """In-plane radius at normalized axial position ``u`` (SI units)."""
    length, handle, tip, alpha, bulge, bulge_u, curvature, aspect = row
    del length, curvature, aspect
    exponent = 2.0 ** (2.0 * alpha - 1.0)
    base = (tip + (handle - tip) * (1.0 - u) ** exponent) / 2.0
    return base * (1.0 + 1.5 * bulge * math.exp(-((u - bulge_u) / 0.12) ** 2))


def centerline_at(row, u):
    length, handle, tip, alpha, bulge, bulge_u, curvature, aspect = row
    del handle, tip, alpha, bulge, bulge_u, aspect
    bend = 0.45 * curvature
    return length * u, length * bend * u * u


def mesh(row, axial=64, radial=24):
    """Closed elliptical tube mesh around a quadratic curved centerline."""
    if axial < 1 or radial < 3:
        raise ValueError("Need axial >= 1 and radial >= 3")
    length, handle, tip, alpha, bulge, bulge_u, curvature, aspect = row
    bend = 0.45 * curvature
    vertices = []
    for i in range(axial + 1):
        u = i / axial
        cx, cy = centerline_at(row, u)
        dx, dy = 1.0, 2.0 * bend * u
        norm = math.hypot(dx, dy)
        nx, ny = -dy / norm, dx / norm
        radius = radius_at(row, u)
        for j in range(radial):
            theta = 2.0 * math.pi * j / radial
            c, s = math.cos(theta), math.sin(theta)
            vertices.append((cx + nx * radius * c,
                             cy + ny * radius * c,
                             radius * aspect * s))
    faces = []
    for i in range(axial):
        for j in range(radial):
            a = i * radial + j
            b = i * radial + (j + 1) % radial
            faces.extend(((a, b, b + radial), (a, b + radial, a + radial)))
    bottom, top = len(vertices), len(vertices) + 1
    vertices.extend(((0.0, 0.0, 0.0), centerline_at(row, 1.0) + (0.0,)))
    for j in range(radial):
        k = (j + 1) % radial
        faces.extend(((bottom, k, j), (top, axial * radial + j, axial * radial + k)))
    return vertices, faces


def write_obj(row, path):
    vertices, faces = mesh(row)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# Wide curved elliptical visual mesh; SI units\n"
                    + "".join(f"v {x:.10g} {y:.10g} {z:.10g}\n" for x, y, z in vertices)
                    + "".join(f"f {a+1} {b+1} {c+1}\n" for a, b, c in faces))
