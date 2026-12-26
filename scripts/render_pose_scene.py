"""Render an exported editor scene with explicit MyoHand qpos and OBJ transforms.

This is a visual concept renderer, not a physical holding simulation. OBJ
 bodies remain non-contacting world bodies; no weld, integration, muscle
control, contact solve, or grasp validation is performed.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chopstick.pose_scene import DISCLAIMER, load_scene, scene_digest  # noqa: E402
from render_myohand_review import MODEL_REVISION, SUITE_REVISION, download_assets  # noqa: E402
from render_wide_concept import (font, joint_records, make_scene,  # noqa: E402
                                 pose_diagnostics, quat_rotate, read_obj_vertices)


def overlay(image, angle, frame_index=None):
    image = image.convert("RGB")
    draw = ImageDraw.Draw(image)
    width, height = image.size
    draw.rectangle((0, 0, width, 82), fill=(18, 24, 34))
    draw.text((22, 12), "EDITOR SCENE / CONCEPT", font=font(25, True), fill=(255, 190, 90))
    draw.text((22, 48), "Explicit qpos + OBJ transforms - not a validated grasp",
              font=font(17), fill=(235, 235, 235))
    draw.rectangle((0, height - 58, width, height), fill=(18, 24, 34))
    label = f"360 turntable  |  {angle:06.1f} deg"
    if frame_index is not None:
        label += f"  |  frame {frame_index:03d}"
    draw.text((22, height - 39), label, font=font(16), fill=(235, 235, 235))
    return image


def render(output, cache, obj_path, scene_path, preview=False):
    os.environ.setdefault("MUJOCO_GL", "osmesa")
    import mujoco

    output.mkdir(parents=True, exist_ok=True)
    obj_path = Path(obj_path)
    obj_sha256 = hashlib.sha256(obj_path.read_bytes()).hexdigest()
    scene = load_scene(Path(scene_path), expected_obj_sha256=obj_sha256)
    settings = scene["render"]
    width, height = settings["width"], settings["height"]
    root, _, hashes = download_assets(cache)
    shutil.copyfile(root / "LICENSE", output / "MYOSIM-LICENSE.txt")
    shutil.copyfile(root / "hand" / "README.md", output / "MYOHAND-UPSTREAM-README.md")
    shutil.copyfile(scene_path, output / "scene.json")
    vertices = read_obj_vertices(obj_path)
    scene_xml = make_scene(root, obj_path, output)
    model = mujoco.MjModel.from_xml_path(str(scene_xml))
    data = mujoco.MjData(model)
    joints = joint_records(model, mujoco)
    if len(scene["qpos"]) != model.nq:
        raise ValueError(f"Scene has {len(scene['qpos'])} qpos values; model requires {model.nq}")
    data.qpos[:] = np.asarray(scene["qpos"], dtype=np.float64)
    mujoco.mj_forward(model, data)
    for rod in scene["rods"]:
        body_id = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, rod["name"])
        if body_id < 0:
            raise ValueError(f"Missing concept body: {rod['name']}")
        model.body_pos[body_id] = rod["position"]
        model.body_quat[body_id] = rod["quat_wxyz"]
    mujoco.mj_forward(model, data)
    diagnostics = pose_diagnostics(model, data, joints, data.qpos)

    wrist = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, "lunate")
    descendants = {wrist}
    for index in range(wrist + 1, model.nbody):
        if int(model.body_parentid[index]) in descendants:
            descendants.add(index)
    hand = np.array([int(body) in descendants for body in model.geom_bodyid])
    bone = hand & (model.geom_type == mujoco.mjtGeom.mjGEOM_MESH)
    contact = ((model.geom_contype != 0) | (model.geom_conaffinity != 0)) & hand
    concept = np.array([(mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_GEOM, index) or "").startswith(
        "concept_chopstick") for index in range(model.ngeom)])
    visible = bone | contact | concept
    model.geom_group[:] = 5
    model.geom_group[visible] = 1
    model.geom_matid[visible] = -1
    model.geom_rgba[bone] = [.72, .60, .43, 1.0]
    model.geom_rgba[contact] = [.82, .68, .50, 1.0]
    model.geom_rgba[concept] = [.95, .28, .06, 1.0]
    model.vis.quality.shadowsize = 1024
    model.vis.global_.offwidth = width
    model.vis.global_.offheight = height
    option = mujoco.MjvOption()
    option.geomgroup[:] = 0
    option.geomgroup[1] = 1
    option.sitegroup[:] = 0
    option.tendongroup[:] = 0
    option.flags[mujoco.mjtVisFlag.mjVIS_CONVEXHULL] = 0
    renderer = mujoco.Renderer(model, height=height, width=width)

    site_ids = [mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_SITE, name)
                for name in ("THtip", "IFtip", "MFtip", "RFtip", "LFtip")]
    rod_points = []
    for rod in scene["rods"]:
        quat = np.asarray(rod["quat_wxyz"], dtype=np.float64)
        position = np.asarray(rod["position"], dtype=np.float64)
        rod_points.append(np.asarray([position + quat_rotate(quat, vertex) for vertex in vertices]))
    points = np.vstack((data.geom_xpos[visible], data.site_xpos[site_ids], *rod_points))
    center = (points.min(axis=0) + points.max(axis=0)) / 2.0
    radius = float(np.max(np.linalg.norm(points - center, axis=1)))
    distance = settings["camera_distance"] or max(.24, radius * 3.0)

    def view(azimuth, frame_index=None):
        camera = mujoco.MjvCamera()
        camera.lookat[:] = center
        camera.distance = distance
        camera.azimuth = azimuth
        camera.elevation = -20.0
        renderer.update_scene(data, camera=camera, scene_option=option)
        return overlay(Image.fromarray(renderer.render()), azimuth % 360.0, frame_index)

    records = {
        "disclaimer": DISCLAIMER,
        "mode": "preview" if preview else "video",
        "myosuite_revision": SUITE_REVISION,
        "myo_sim_revision": MODEL_REVISION,
        "mujoco": mujoco.__version__,
        "obj_name": scene["obj_name"],
        "obj_sha256": obj_sha256,
        "scene_sha256": scene_digest(scene),
        "asset_sha256": hashes,
        "qpos": scene["qpos"],
        "joints": [{**joint, "value": float(data.qpos[joint["address"]])} for joint in joints],
        "rods": scene["rods"],
        "diagnostics": diagnostics,
        "camera": {"lookat": center.tolist(), "distance": distance,
                   "elevation": -20.0, "azimuth_start": 0.0, "azimuth_end": 360.0},
        "notes": [
            "The scene stores explicit MyoHand qpos and world-body OBJ transforms from the editor.",
            "OBJ geoms are visual-only world bodies with contype=0 and conaffinity=0.",
            "No weld, time integration, muscle control, contact solve, or grasp validation is used.",
            "Reported contacts are MuJoCo diagnostics; the OBJ bodies cannot generate contacts.",
            "Joint-range warnings and penetrating contacts are preserved, never clamped or hidden.",
            "Camera azimuth alone rotates through 360 degrees; the hand and OBJ are static within the shot.",
        ],
    }
    try:
        if preview:
            sheet = Image.new("RGB", (width * 2, (height + 34) * 2), "white")
            draw = ImageDraw.Draw(sheet)
            for index, azimuth in enumerate((0.0, 90.0, 180.0, 270.0)):
                image = view(azimuth)
                x, y = (index % 2) * width, (index // 2) * (height + 34)
                sheet.paste(image, (x, y + 34))
                draw.text((x + 12, y + 8), f"azimuth={azimuth:.0f}; hand contacts={diagnostics['contacts']}; "
                          f"penetrations={diagnostics['penetrating_contacts']}", fill="black")
            sheet.save(output / "contact_sheet.png")
            records["contact_sheet"] = "contact_sheet.png"
        else:
            frames, fps = settings["frames"], settings["fps"]
            records.update({"frames": frames, "fps": fps, "width": width, "height": height,
                            "video": "concept_turntable.mp4"})
            view(0.0, 0).save(output / "poster.png")
            command = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo",
                       "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
                       "-s", f"{width}x{height}", "-r", str(fps), "-i", "-",
                       "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                       "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                       str(output / "concept_turntable.mp4")]
            records["ffmpeg_command"] = command
            process = subprocess.Popen(command, stdin=subprocess.PIPE)
            try:
                for frame_index in range(frames):
                    azimuth = 360.0 * frame_index / frames
                    image = view(azimuth, frame_index)
                    process.stdin.write(np.asarray(image, dtype=np.uint8).tobytes())
                    if frame_index % 15 == 0:
                        print(f"frame={frame_index}/{frames}", flush=True)
                process.stdin.close()
                return_code = process.wait()
                if return_code != 0:
                    raise RuntimeError(f"ffmpeg exited {return_code}")
            finally:
                if process.poll() is None:
                    process.kill()
        (output / "metadata.json").write_text(json.dumps(records, indent=2))
        (output / "README.md").write_text(
            "# Editor scene concept turntable\n\n"
            "**Concept only; not a validated grasp or physical simulation.** "
            "This render applies the editor's explicit MyoHand qpos and OBJ world transforms. "
            "OBJ geoms are non-contacting visual bodies; no weld or physics hold is used.\n\n"
            "See `metadata.json` for source hashes, joint/contact warnings, transforms, and render settings. "
            "Upstream MyoHand license and README are included. Do not use this video as evidence of a successful physical grasp.\n")
        print(json.dumps({"output": str(output), "mode": records["mode"],
                          "scene_sha256": records["scene_sha256"],
                          "diagnostics": diagnostics}), flush=True)
    finally:
        renderer.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--obj", type=Path, required=True)
    parser.add_argument("--scene", type=Path, required=True)
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    render(args.output, args.cache, args.obj, args.scene, args.preview)
