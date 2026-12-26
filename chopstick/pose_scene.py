"""Portable scene format shared by the local pose editor and HF CPU renderer."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path


SCENE_FORMAT = "chopstick-pose-scene/v1"
ROD_NAMES = ("concept_chopstick_a", "concept_chopstick_b")
DISCLAIMER = "CONCEPT ONLY - authored visual placement; not a validated grasp or physical simulation"


def _finite_vector(value, length: int, label: str) -> list[float]:
    if not isinstance(value, list) or len(value) != length:
        raise ValueError(f"{label} must be a list of {length} numbers")
    try:
        result = [float(item) for item in value]
    except (TypeError, ValueError) as error:
        raise ValueError(f"{label} must contain only numbers") from error
    if not all(math.isfinite(item) for item in result):
        raise ValueError(f"{label} must contain only finite numbers")
    return result


def normalize_scene(scene: dict, joint_ranges=None, expected_obj_sha256: str | None = None) -> dict:
    """Validate and normalize a scene without clamping physical joint values."""
    if not isinstance(scene, dict) or scene.get("format") != SCENE_FORMAT:
        raise ValueError(f"scene.format must be {SCENE_FORMAT}")
    qpos = _finite_vector(scene.get("qpos"), len(joint_ranges) if joint_ranges is not None else 23, "qpos")
    if joint_ranges is not None:
        outside = [index for index, (value, limits) in enumerate(zip(qpos, joint_ranges))
                   if not float(limits[0]) - 1e-9 <= value <= float(limits[1]) + 1e-9]
        if outside:
            raise ValueError(f"qpos indexes outside joint ranges: {outside}")
    obj_name = scene.get("obj_name")
    if not isinstance(obj_name, str) or not obj_name or Path(obj_name).name != obj_name:
        raise ValueError("obj_name must be a plain OBJ filename")
    if not obj_name.lower().endswith(".obj"):
        raise ValueError("obj_name must name an OBJ file")
    obj_sha256 = scene.get("obj_sha256")
    if not isinstance(obj_sha256, str) or len(obj_sha256) != 64:
        raise ValueError("obj_sha256 must be a SHA-256 hex digest")
    try:
        int(obj_sha256, 16)
    except ValueError as error:
        raise ValueError("obj_sha256 must be a SHA-256 hex digest") from error
    obj_sha256 = obj_sha256.lower()
    if expected_obj_sha256 is not None and obj_sha256 != expected_obj_sha256.lower():
        raise ValueError("OBJ hash does not match the selected local file")

    rods = scene.get("rods")
    if not isinstance(rods, list) or len(rods) != 2:
        raise ValueError("rods must contain exactly two entries")
    normalized_rods = []
    names = set()
    for rod in rods:
        if not isinstance(rod, dict) or rod.get("name") not in ROD_NAMES:
            raise ValueError(f"rod names must be {ROD_NAMES}")
        name = rod["name"]
        if name in names:
            raise ValueError(f"Duplicate rod: {name}")
        names.add(name)
        position = _finite_vector(rod.get("position"), 3, f"{name}.position")
        quat = _finite_vector(rod.get("quat_wxyz"), 4, f"{name}.quat_wxyz")
        length = math.sqrt(sum(value * value for value in quat))
        if length < 1e-12:
            raise ValueError(f"{name}.quat_wxyz cannot be zero")
        normalized_rods.append({"name": name, "position": position,
                                "quat_wxyz": [value / length for value in quat]})
    normalized_rods.sort(key=lambda rod: ROD_NAMES.index(rod["name"]))

    render = scene.get("render", {})
    if not isinstance(render, dict):
        raise ValueError("render must be an object")
    normalized_render = {}
    for key, default, minimum, maximum in (
        ("frames", 120, 1, 3600), ("fps", 30, 1, 120),
        ("width", 800, 16, 4096), ("height", 800, 16, 4096),
    ):
        value = render.get(key, default)
        if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
            raise ValueError(f"render.{key} must be an integer in [{minimum}, {maximum}]")
        normalized_render[key] = value
    for key in ("width", "height"):
        if normalized_render[key] % 2:
            raise ValueError(f"render.{key} must be even for H.264 yuv420p")
    camera_distance = render.get("camera_distance")
    if camera_distance is not None:
        camera_distance = float(camera_distance)
        if not math.isfinite(camera_distance) or not 0.01 <= camera_distance <= 10.0:
            raise ValueError("render.camera_distance must be in [0.01, 10] metres")
    normalized_render["camera_distance"] = camera_distance

    return {
        "format": SCENE_FORMAT,
        "disclaimer": DISCLAIMER,
        "obj_name": obj_name,
        "obj_sha256": obj_sha256,
        "qpos": qpos,
        "rods": normalized_rods,
        "render": normalized_render,
    }


def load_scene(path: Path, expected_obj_sha256: str | None = None) -> dict:
    try:
        scene = json.loads(Path(path).read_text())
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid scene JSON: {error}") from error
    return normalize_scene(scene, expected_obj_sha256=expected_obj_sha256)


def scene_digest(scene: dict) -> str:
    canonical = json.dumps(scene, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(canonical).hexdigest()
