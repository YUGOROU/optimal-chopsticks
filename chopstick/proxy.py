"""Small batched pinch-lift proxy for provisional chopstick geometry search.

This is deliberately not a hand simulator.  Two identical tapered rods are
modelled as cantilevers held at ``hold_u``.  A rigid food surrogate is pinched
with a prescribed closure and then lifted with a prescribed acceleration.
The model includes beam compliance, Coulomb friction, a phenomenological
contact patch, and actuator work.  It is intended to produce a cheap interim
candidate, not a physically validated grasp or an ergonomic claim.

PyTorch is optional at import time so the dependency-free geometry tools and
their local tests remain usable on the MacBook.  Remote jobs install PyTorch.
"""
from dataclasses import dataclass
import math

try:
    import torch
except ImportError:  # pragma: no cover - exercised on the lightweight Mac
    torch = None


CLASS_NAMES = ("sphere", "cube", "capsule", "slab")


@dataclass(frozen=True)
class ProxyConfig:
    youngs_modulus: float = 12e9       # Pa; fixed wood-like rod material
    density: float = 700.0             # kg/m^3
    hold_u: float = 0.30               # fixed hand position, handle -> tip
    quadrature: int = 32               # axial beam-compliance samples
    dt: float = 0.0025                 # s
    lift_duration: float = 0.35        # s; closure happens before this
    gravity: float = 9.81              # m/s^2
    contact_patch_factor: float = 0.45 # patch radius / min(rod, food radius)
    effort_scale: float = 0.02         # J; only a score normalization


def _require_torch():
    if torch is None:
        raise RuntimeError("The proxy requires PyTorch; run it in the remote job")


def decode_normalized(x):
    """Map four unit-box coordinates to SI geometry, enforcing Dt <= Dh.

    The third coordinate is the fraction of the available tip-diameter range,
    rather than an absolute diameter.  This avoids wasting samples on invalid
    geometries while retaining the original four-parameter family.
    """
    _require_torch()
    x = x.clamp(0.0, 1.0)
    length = 0.180 + 0.100 * x[:, 0]
    handle = 0.004 + 0.006 * x[:, 1]
    max_tip = torch.minimum(handle, torch.full_like(handle, 0.008))
    tip = 0.002 + x[:, 2] * (max_tip - 0.002)
    return torch.stack((length, handle, tip, x[:, 3]), dim=1)


def encode_normalized(parameters):
    """Inverse of :func:`decode_normalized` for valid SI parameters."""
    _require_torch()
    length, handle, tip, alpha = parameters.unbind(dim=1)
    max_tip = torch.minimum(handle, torch.full_like(handle, 0.008))
    x = torch.stack(
        ((length - 0.180) / 0.100,
         (handle - 0.004) / 0.006,
         (tip - 0.002) / (max_tip - 0.002),
         alpha), dim=1)
    return x.clamp(0.0, 1.0)


def make_conditions(per_class=32, seed=0, device="cpu"):
    """Create fixed, reproducible food/contact conditions on ``device``.

    The four classes are deliberately low-dimensional surrogates.  In
    particular, ``radius`` is an effective contact radius, not a food mesh.
    """
    _require_torch()
    generator = torch.Generator(device="cpu").manual_seed(seed)
    parts = []
    for class_id in range(len(CLASS_NAMES)):
        u = torch.rand((per_class, 7), generator=generator)
        if class_id == 0:  # grape / cherry-tomato-like
            radius = 0.008 + 0.006 * u[:, 0]
            mass = 0.005 + 0.010 * u[:, 1]
            friction = 0.25 + 0.20 * u[:, 2]
            fragility = (0.25 + 0.35 * u[:, 3]) * 1e6
        elif class_id == 1:  # tofu / diced-food-like
            radius = 0.007 + 0.005 * u[:, 0]
            mass = 0.008 + 0.012 * u[:, 1]
            friction = 0.35 + 0.25 * u[:, 2]
            fragility = (0.35 + 0.45 * u[:, 3]) * 1e6
        elif class_id == 2:  # sausage-like
            radius = 0.006 + 0.004 * u[:, 0]
            mass = 0.010 + 0.015 * u[:, 1]
            friction = 0.30 + 0.20 * u[:, 2]
            fragility = (0.30 + 0.40 * u[:, 3]) * 1e6
        else:  # thin, slippery slice-like
            radius = 0.010 + 0.006 * u[:, 0]
            mass = 0.004 + 0.008 * u[:, 1]
            friction = 0.20 + 0.20 * u[:, 2]
            fragility = (0.15 + 0.30 * u[:, 3]) * 1e6
        parts.append({
            "class_id": torch.full((per_class,), class_id, dtype=torch.long),
            "radius": radius,
            "mass": mass,
            "friction": friction,
            "fragility": fragility,
            "closure": 0.0012 * (0.75 + 0.50 * u[:, 4]),
            "lift_accel": 0.5 + 2.5 * u[:, 5],
            "offset": (u[:, 6] - 0.5) * 0.0004,
        })
    result = {}
    for key in parts[0]:
        value = torch.cat([part[key] for part in parts])
        result[key] = value.to(device)
    return result


def _evaluate_chunk(parameters, conditions, config):
    """Evaluate a small candidate chunk; all returned values are per candidate."""
    device = parameters.device
    dtype = parameters.dtype
    length = parameters[:, 0:1]
    handle = parameters[:, 1:2]
    tip = parameters[:, 2:3]
    alpha = parameters[:, 3:4]
    exponent = torch.pow(2.0, 2.0 * alpha - 1.0)
    food_radius = conditions["radius"].unsqueeze(0)
    mass = conditions["mass"].unsqueeze(0)
    friction = conditions["friction"].unsqueeze(0)
    fragility = conditions["fragility"].unsqueeze(0)
    closure = conditions["closure"].unsqueeze(0)
    lift_accel = conditions["lift_accel"].unsqueeze(0)
    offset = conditions["offset"].unsqueeze(0)

    # Contact is close to the tip, with a small food-size-dependent setback.
    contact_u = (1.0 - 0.025 - food_radius / (2.0 * length)).clamp(
        min=config.hold_u + 0.12, max=0.97)

    # Tip compliance of a tapered cantilever, integrated in normalized axial
    # coordinates.  L^3 comes from changing the physical axial integral to u.
    q = config.quadrature
    s = (torch.arange(q, device=device, dtype=dtype) + 0.5) / q
    s = s.view(1, 1, q)
    radius_s = (tip.unsqueeze(-1) + (handle - tip).unsqueeze(-1)
                * torch.pow(1.0 - s, exponent.unsqueeze(-1))) / 2.0
    inertia = math.pi * radius_s.pow(4) / 4.0
    integrand = (length.unsqueeze(-1).pow(3)
                 * (contact_u.unsqueeze(-1) - s).pow(2)
                 / (config.youngs_modulus * inertia))
    mask = (s >= config.hold_u) & (s <= contact_u.unsqueeze(-1))
    compliance = (torch.where(mask, integrand, torch.zeros_like(integrand))
                  / q).sum(dim=-1).clamp_min(1e-9)
    contact_radius = (tip + (handle - tip)
                      * torch.pow(1.0 - contact_u, exponent)) / 2.0

    # Analytic volume of one rod, used only for the cost of moving the rods.
    a = tip / 2.0
    b = (handle - tip) / 2.0
    volume = math.pi * length * (
        a * a + 2.0 * a * b / (exponent + 1.0)
        + b * b / (2.0 * exponent + 1.0))
    rod_mass = config.density * volume

    # The closure is displacement-controlled.  Thus a stiffer rod produces a
    # larger normal force, with a corresponding pressure and effort tradeoff.
    effective_closure = (closure - offset.abs()).clamp_min(0.0)
    normal = effective_closure / (2.0 * compliance)
    patch_radius = config.contact_patch_factor * torch.minimum(
        contact_radius, food_radius)
    contact_area = math.pi * patch_radius.pow(2)
    pressure = normal / contact_area.clamp_min(1e-12)
    max_pressure = pressure.clone()

    # Work during the closure ramp plus the work of lifting both rods.
    target_height = 0.5 * lift_accel * config.lift_duration ** 2
    effort = (0.5 * normal * effective_closure
              + 2.0 * rod_mass * (config.gravity + lift_accel) * target_height)

    # Food position/velocity are relative to the moving contact point.  Before
    # lift the plate supports the food; at lift-off static/kinetic friction
    # determines whether it follows the chopsticks or slips down.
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
        friction_cap = 2.0 * friction * normal_now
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
    alignment = torch.sigmoid((y + relative_limit) / (0.15 * food_radius + 1e-6))
    pressure_ok = torch.sigmoid((1.0 - pressure_ratio) / 0.15)
    soft_success = alignment * pressure_ok * (~dropped).to(dtype)
    effort_ratio = effort / config.effort_scale
    score = (soft_success - 0.06 * pressure_ratio.clamp(max=2.0)
             - 0.025 * effort_ratio.clamp(max=3.0))

    result = {
        "score": score.mean(dim=1),
        "soft_success": soft_success.mean(dim=1),
        "success": hard_success.to(dtype).mean(dim=1),
        "drop_rate": dropped.to(dtype).mean(dim=1),
        "peak_pressure_mpa": (max_pressure / 1e6).mean(dim=1),
        "effort_j": effort.mean(dim=1),
        "mean_normal_n": normal.mean(dim=1),
        "final_relative_m": y.mean(dim=1),
    }
    class_ids = conditions["class_id"]
    for class_id, name in enumerate(CLASS_NAMES):
        selected = class_ids == class_id
        result["success_" + name] = hard_success[:, selected].to(dtype).mean(dim=1)
    return result


def evaluate(parameters, conditions, config=ProxyConfig(), chunk_size=64):
    """Evaluate SI parameters ``[batch, 4]`` against fixed conditions."""
    _require_torch()
    if parameters.ndim != 2 or parameters.shape[1] != 4:
        raise ValueError("parameters must have shape [batch, 4]")
    outputs = []
    with torch.no_grad():
        for start in range(0, parameters.shape[0], chunk_size):
            outputs.append(_evaluate_chunk(
                parameters[start:start + chunk_size], conditions, config))
    if not outputs:
        raise ValueError("at least one parameter set is required")
    return {key: torch.cat([output[key] for output in outputs], dim=0)
            for key in outputs[0]}
