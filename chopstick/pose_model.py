"""Lightweight MyoHand MJCF inspection and hinge forward kinematics.

The pose editor deliberately renders the model's rigid contact primitives and
body-center skeleton, not raw STL meshes. MuJoCo may recenter/orient mesh assets
at compile time; avoiding raw STL display keeps the editor from implying a
mesh alignment that has not been verified. The exported qpos is consumed by
MuJoCo itself for final rendering.
"""
from __future__ import annotations

import math
from pathlib import Path
import xml.etree.ElementTree as ET


Vector = tuple[float, float, float]
Quaternion = tuple[float, float, float, float]  # MuJoCo order: w, x, y, z
IDENTITY_QUAT: Quaternion = (1.0, 0.0, 0.0, 0.0)
TIP_SITES = ("THtip", "IFtip", "MFtip", "RFtip", "LFtip")


def _floats(value: str | None, count: int, default: tuple[float, ...]) -> tuple[float, ...]:
    if value is None:
        return default
    result = tuple(float(item) for item in value.split())
    if len(result) != count:
        raise ValueError(f"Expected {count} numbers, got {value!r}")
    return result


def _v3(value: str | None, default: Vector = (0.0, 0.0, 0.0)) -> Vector:
    return _floats(value, 3, default)  # type: ignore[return-value]


def add(a: Vector, b: Vector) -> Vector:
    return tuple(x + y for x, y in zip(a, b))  # type: ignore[return-value]


def subtract(a: Vector, b: Vector) -> Vector:
    return tuple(x - y for x, y in zip(a, b))  # type: ignore[return-value]


def scale(vector: Vector, factor: float) -> Vector:
    return tuple(x * factor for x in vector)  # type: ignore[return-value]


def dot(a: Vector, b: Vector) -> float:
    return sum(x * y for x, y in zip(a, b))


def cross(a: Vector, b: Vector) -> Vector:
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def norm(vector: Vector) -> float:
    return math.sqrt(dot(vector, vector))


def normalize(vector: Vector) -> Vector:
    length = norm(vector)
    if length < 1e-15:
        raise ValueError("Cannot normalize a zero vector")
    return scale(vector, 1.0 / length)


def quat_normalize(quat: Quaternion) -> Quaternion:
    length = math.sqrt(sum(value * value for value in quat))
    if length < 1e-15:
        raise ValueError("Cannot normalize a zero quaternion")
    return tuple(value / length for value in quat)  # type: ignore[return-value]


def quat_multiply(a: Quaternion, b: Quaternion) -> Quaternion:
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return quat_normalize((
        aw * bw - ax * bx - ay * by - az * bz,
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
    ))


def quat_rotate(quat: Quaternion, vector: Vector) -> Vector:
    w, x, y, z = quat_normalize(quat)
    qv = (x, y, z)
    temporary = cross(qv, vector)
    temporary = add(scale(temporary, w), cross(qv, temporary))
    return add(vector, scale(temporary, 2.0))


def axis_angle_quat(axis: Vector, angle: float) -> Quaternion:
    axis = normalize(axis)
    sine = math.sin(angle / 2.0)
    return (math.cos(angle / 2.0), *(sine * value for value in axis))


def rotation_between(source: Vector, target: Vector) -> Quaternion:
    source, target = normalize(source), normalize(target)
    cosine = max(-1.0, min(1.0, dot(source, target)))
    if cosine < -1.0 + 1e-12:
        axis = cross(source, (1.0, 0.0, 0.0))
        if norm(axis) < 1e-10:
            axis = cross(source, (0.0, 1.0, 0.0))
        return axis_angle_quat(axis, math.pi)
    return quat_normalize((1.0 + cosine, *cross(source, target)))


def euler_quat(value: str | None, sequence: str = "xyz") -> Quaternion:
    """Convert MuJoCo-style local-axis Euler rotations to wxyz.

    The pinned model uses radians and MuJoCo's default lower-case ``xyz``
    sequence. Validation against MuJoCo-generated fingertip positions is in
    ``tests/test_pose_model.py``.
    """
    if value is None:
        return IDENTITY_QUAT
    angles = _floats(value, len(sequence), (0.0,) * len(sequence))
    axes = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}
    result = IDENTITY_QUAT
    for axis_name, angle in zip(sequence, angles):
        if axis_name not in axes:
            raise ValueError(f"Unsupported Euler sequence: {sequence}")
        result = quat_multiply(result, axis_angle_quat(axes[axis_name], angle))
    return result


def orientation(element: ET.Element) -> Quaternion:
    if element.get("quat") is not None:
        return quat_normalize(_floats(element.get("quat"), 4, IDENTITY_QUAT))  # type: ignore[arg-type]
    return euler_quat(element.get("euler"))


def compose(parent_position: Vector, parent_quat: Quaternion,
            local_position: Vector, local_quat: Quaternion) -> tuple[Vector, Quaternion]:
    return (add(parent_position, quat_rotate(parent_quat, local_position)),
            quat_multiply(parent_quat, local_quat))


def _joint_transform(position: Vector, quat: Quaternion,
                     anchor: Vector, axis: Vector, angle: float) -> tuple[Vector, Quaternion]:
    rotation = axis_angle_quat(axis, angle)
    # Trans(anchor) * Rot(axis, angle) * Trans(-anchor)
    joint_position = subtract(anchor, quat_rotate(rotation, anchor))
    return compose(position, quat, joint_position, rotation)


def _geom_fromto(element: ET.Element) -> tuple[Vector, Quaternion, tuple[float, ...]] | None:
    value = element.get("fromto")
    if value is None:
        return None
    start_end = _floats(value, 6, (0.0,) * 6)
    start, end = start_end[:3], start_end[3:]
    delta = subtract(end, start)  # type: ignore[arg-type]
    length = norm(delta)  # type: ignore[arg-type]
    if length < 1e-12:
        raise ValueError(f"Zero-length fromto geom: {element.get('name')}")
    sizes = _floats(element.get("size"), 1, (0.001,))
    position = scale(add(start, end), 0.5)  # type: ignore[arg-type]
    quat = rotation_between((0.0, 0.0, 1.0), delta)  # type: ignore[arg-type]
    return position, quat, (sizes[0], length / 2.0, 0.0)


class PoseModel:
    """Parsed subset of the pinned MyoHand model used by the local editor."""

    def __init__(self, body_xml: Path, assets_xml: Path,
                 suite_revision: str, model_revision: str):
        self.suite_revision = suite_revision
        self.model_revision = model_revision
        self.bodies: list[dict] = []
        self.joints: list[dict] = []
        self.geoms: list[dict] = []
        self.sites: list[dict] = []
        self.mesh_files: dict[str, str] = {}
        assets = ET.parse(assets_xml).getroot()
        for mesh in assets.findall(".//asset/mesh"):
            name, filename = mesh.get("name"), mesh.get("file")
            if name and filename:
                self.mesh_files[name] = Path(filename).name
        root = ET.parse(body_xml).getroot()
        roots = [root] if root.tag == "body" else root.findall("body")
        if not roots:
            raise ValueError("MyoHand body XML has no root body")
        for root_body in roots:
            self._parse_body(root_body, parent=-1)
        hand_names = self._descendants("lunate")
        for body in self.bodies:
            body["hand"] = body["name"] in hand_names
        self.geoms = [geom for geom in self.geoms if geom["body"] in hand_names]
        self.sites = [site for site in self.sites if site["body"] in hand_names]
        if len(self.joints) != 23:
            raise ValueError(f"Expected 23 MyoHand hinge joints, got {len(self.joints)}")
        if not self.geoms or not self.sites:
            raise ValueError("MyoHand contact geometry or sites are missing")
        missing_tips = set(TIP_SITES) - {site["name"] for site in self.sites}
        if missing_tips:
            raise ValueError(f"Missing fingertip sites: {sorted(missing_tips)}")

    def _descendants(self, root_name: str) -> set[str]:
        result = {root_name}
        changed = True
        while changed:
            changed = False
            for body in self.bodies:
                parent = self.bodies[body["parent"]]["name"] if body["parent"] >= 0 else None
                if parent in result and body["name"] not in result:
                    result.add(body["name"])
                    changed = True
        return result

    def _parse_body(self, element: ET.Element, parent: int) -> None:
        name = element.get("name")
        if not name:
            raise ValueError("Every MyoHand body must have a name")
        body_index = len(self.bodies)
        body = {
            "name": name,
            "parent": parent,
            "position": _v3(element.get("pos")),
            "quat_wxyz": orientation(element),
            "joint_indices": [],
            "hand": False,
        }
        self.bodies.append(body)
        for joint in element.findall("joint"):
            joint_name = joint.get("name")
            if not joint_name:
                raise ValueError(f"Unnamed joint in body {name}")
            if joint.get("type", "hinge") != "hinge":
                raise ValueError("The editor currently supports hinge joints only")
            address = len(self.joints)
            record = {
                "name": joint_name,
                "body": name,
                "address": address,
                "axis": normalize(_v3(joint.get("axis"), (0.0, 0.0, 1.0))),
                "anchor": _v3(joint.get("pos")),
                "range": _floats(joint.get("range"), 2, (-math.inf, math.inf)),
                "ref": float(joint.get("ref", "0")),
            }
            self.joints.append(record)
            body["joint_indices"].append(address)
        for geom in element.findall("geom"):
            geom_class = geom.get("class", "")
            # Raw bone STL display is intentionally omitted; contact primitives
            # are the surfaces relevant to visual placement.
            if geom_class != "skin":
                continue
            fromto = _geom_fromto(geom)
            if fromto is None:
                position = _v3(geom.get("pos"))
                quat = orientation(geom)
                sizes = _floats(geom.get("size"), len(geom.get("size", "").split()),
                                (0.001,)) if geom.get("size") else (0.001,)
            else:
                position, quat, sizes = fromto
            geom_type = geom.get("type", "capsule")
            if geom_type not in ("capsule", "ellipsoid", "sphere", "cylinder", "box"):
                raise ValueError(f"Unsupported contact geom type: {geom_type}")
            padded_sizes = tuple(sizes) + (0.0,) * (3 - len(sizes))
            self.geoms.append({
                "name": geom.get("name") or f"{name}_skin_{len(self.geoms)}",
                "body": name,
                "type": geom_type,
                "position": position,
                "quat_wxyz": quat,
                "size": padded_sizes[:3],
                "rgba": _floats(geom.get("rgba"), 4, (0.82, 0.68, 0.50, 1.0)),
            })
        for site in element.findall("site"):
            site_name = site.get("name")
            if site_name not in TIP_SITES:
                continue
            self.sites.append({
                "name": site_name,
                "body": name,
                "position": _v3(site.get("pos")),
                "size": float(site.get("size", "0.003")),
            })
        for child in element.findall("body"):
            self._parse_body(child, body_index)

    @property
    def nominal_qpos(self) -> list[float]:
        return [float(joint["ref"]) for joint in self.joints]

    def authored_qpos(self, blend: float = 0.5) -> list[float]:
        if not 0.0 <= blend <= 1.0:
            raise ValueError("Pose blend must be in [0, 1]")
        flexed = self.nominal_qpos.copy()
        for joint in self.joints:
            name = joint["name"]
            target = None
            if name.startswith("mcp") and name.endswith("_flexion"):
                target = 0.65
            elif name.startswith("pm") and name.endswith("_flexion"):
                target = 0.90
            elif name.startswith("md") and name.endswith("_flexion"):
                target = 0.55
            else:
                target = {"cmc_abduction": 0.25, "cmc_flexion": -0.25,
                          "mp_flexion": -0.30, "ip_flexion": -0.55}.get(name)
            if target is not None:
                lower, upper = joint["range"]
                if not lower <= target <= upper:
                    raise ValueError(f"Authored target outside range: {name}")
                flexed[joint["address"]] = target
        nominal = self.nominal_qpos
        return [a * (1.0 - blend) + b * blend for a, b in zip(nominal, flexed)]

    def validate_qpos(self, qpos: list[float], enforce_ranges: bool = True) -> list[float]:
        if len(qpos) != len(self.joints):
            raise ValueError(f"Expected {len(self.joints)} qpos values, got {len(qpos)}")
        result = [float(value) for value in qpos]
        if not all(math.isfinite(value) for value in result):
            raise ValueError("qpos values must be finite")
        if enforce_ranges:
            outside = [joint["name"] for joint, value in zip(self.joints, result)
                       if not joint["range"][0] - 1e-9 <= value <= joint["range"][1] + 1e-9]
            if outside:
                raise ValueError(f"qpos outside joint ranges: {outside}")
        return result

    def forward(self, qpos: list[float]) -> dict:
        qpos = self.validate_qpos(qpos, enforce_ranges=False)
        body_transforms: list[tuple[Vector, Quaternion]] = []
        for body in self.bodies:
            position = body["position"]
            quat = body["quat_wxyz"]
            for joint_index in body["joint_indices"]:
                joint = self.joints[joint_index]
                position, quat = _joint_transform(
                    position, quat, joint["anchor"], joint["axis"],
                    qpos[joint_index] - joint["ref"])
            if body["parent"] < 0:
                world = (position, quat)
            else:
                parent_position, parent_quat = body_transforms[body["parent"]]
                world = compose(parent_position, parent_quat, position, quat)
            body_transforms.append(world)

        def transform_record(position: Vector, quat: Quaternion) -> dict:
            return {"position": list(position), "quat_wxyz": list(quat)}

        body_indexes = {body["name"]: index for index, body in enumerate(self.bodies)}
        bodies = {body["name"]: transform_record(*body_transforms[index])
                  for index, body in enumerate(self.bodies)}
        geoms = {}
        for geom in self.geoms:
            body_position, body_quat = body_transforms[body_indexes[geom["body"]]]
            world = compose(body_position, body_quat, geom["position"], geom["quat_wxyz"])
            geoms[geom["name"]] = transform_record(*world)
        sites = {}
        for site in self.sites:
            world = compose(*body_transforms[body_indexes[site["body"]]],
                            site["position"], IDENTITY_QUAT)
            sites[site["name"]] = transform_record(*world)
        return {"bodies": bodies, "geoms": geoms, "sites": sites}

    def to_dict(self) -> dict:
        return {
            "format": "chopstick-pose-model/v1",
            "myosuite_revision": self.suite_revision,
            "myo_sim_revision": self.model_revision,
            "joints": self.joints,
            "bodies": [{key: value for key, value in body.items()
                        if key not in ("position", "quat_wxyz", "joint_indices")}
                       for body in self.bodies],
            "geoms": self.geoms,
            "sites": self.sites,
            "nominal_qpos": self.nominal_qpos,
            "authored_qpos": self.authored_qpos(0.5),
            "display": "MyoHand rigid contact primitives + body-center skeleton; no raw STL meshes",
        }
