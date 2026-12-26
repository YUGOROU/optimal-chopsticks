"""Render a clearly-labelled MyoHand + wide-OBJ concept turntable.

The wide search did not include a hand or a physical holding controller.  This
script therefore makes a visual concept only: the OBJ geoms are non-contacting
world bodies, the hand pose is authored, and no time integration or grasp
validation is performed.  It must not be presented as a simulated successful
hold.  Upstream MyoHand assets remain pinned and their license is copied to the
output bundle.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from render_myohand_review import (
    MODEL_REVISION, SUITE_REVISION, download_assets,
)


DISCLAIMER = "CONCEPT ONLY - authored visual placement; not a validated grasp or physical simulation"


def normalize(vector):
    vector = np.asarray(vector, dtype=np.float64)
    length = np.linalg.norm(vector)
    if length < 1e-12:
        raise ValueError("Cannot normalize a zero vector")
    return vector / length


def quat_normalize(q):
    q = np.asarray(q, dtype=np.float64)
    return q / np.linalg.norm(q)


def quat_multiply(a, b):
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return quat_normalize(np.array([
        aw*bw - ax*bx - ay*by - az*bz,
        aw*bx + ax*bw + ay*bz - az*by,
        aw*by - ax*bz + ay*bw + az*bx,
        aw*bz + ax*by - ay*bx + az*bw,
    ]))


def quat_rotate(q, vector):
    q = quat_normalize(q)
    vector = np.asarray(vector, dtype=np.float64)
    qv = q[1:]
    return vector + 2.0 * np.cross(qv, np.cross(qv, vector) + q[0] * vector)


def axis_angle_quat(axis, angle):
    axis = normalize(axis)
    return np.concatenate(([math.cos(angle / 2.0)], math.sin(angle / 2.0) * axis))


def rotation_between(source, target):
    """Quaternion (w,x,y,z) rotating source onto target."""
    source, target = normalize(source), normalize(target)
    cross = np.cross(source, target)
    dot = float(np.dot(source, target))
    if dot < -1.0 + 1e-10:
        axis = np.cross(source, np.array([1.0, 0.0, 0.0]))
        if np.linalg.norm(axis) < 1e-8:
            axis = np.cross(source, np.array([0.0, 1.0, 0.0]))
        return axis_angle_quat(axis, math.pi)
    return quat_normalize(np.concatenate(([1.0 + dot], cross)))


def read_obj_vertices(path):
    vertices = []
    for line in Path(path).read_text().splitlines():
        if line.startswith("v "):
            vertices.append([float(value) for value in line.split()[1:4]])
    if len(vertices) < 4:
        raise ValueError("OBJ has too few vertices")
    return np.asarray(vertices, dtype=np.float64)


def joint_records(model, mujoco):
    records = []
    for i in range(model.njnt):
        if model.jnt_type[i] != mujoco.mjtJoint.mjJNT_HINGE:
            raise ValueError("Concept pose authoring expects scalar hinge joints")
        records.append({
            "name": mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_JOINT, i),
            "address": int(model.jnt_qposadr[i]),
            "range": model.jnt_range[i].tolist(),
        })
    return records


def authored_flexion(model, joints):
    qpos = model.qpos0.copy()
    for joint in joints:
        name = joint["name"]
        target = None
        if name.startswith("mcp") and name.endswith("_flexion"):
            target = .65
        elif name.startswith("pm") and name.endswith("_flexion"):
            target = .90
        elif name.startswith("md") and name.endswith("_flexion"):
            target = .55
        else:
            target = {"cmc_abduction": .25, "cmc_flexion": -.25,
                      "mp_flexion": -.30, "ip_flexion": -.55}.get(name)
        if target is not None:
            if not joint["range"][0] <= target <= joint["range"][1]:
                raise ValueError(f"Authored target outside range: {name}")
            qpos[joint["address"]] = target
    return qpos


def make_scene(root, obj_path, output):
    """Add two visual-only OBJ bodies without changing upstream source XML."""
    source = root / "hand" / "myohand.xml"
    tree = ET.parse(source)
    document = tree.getroot()
    world = document.find("worldbody")
    if world is None:
        raise ValueError("MyoHand worldbody is missing")
    asset = ET.Element("asset")
    ET.SubElement(asset, "mesh", name="wide_concept_obj", file=str(obj_path), scale="1 1 1")
    document.insert(list(document).index(world), asset)
    for name in ("concept_chopstick_a", "concept_chopstick_b"):
        body = ET.SubElement(world, "body", name=name, pos="0 0 0", quat="1 0 0 0")
        ET.SubElement(body, "geom", name=name + "_visual", type="mesh",
                      mesh="wide_concept_obj", contype="0", conaffinity="0",
                      group="1", rgba="0.95 0.28 0.06 1")
    scene_path = root / "hand" / "concept_scene.xml"
    tree.write(scene_path, encoding="utf-8", xml_declaration=True)
    shutil.copyfile(scene_path, output / "concept_scene.xml")
    return scene_path


def site_position(model, data, mujoco, name):
    site_id = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_SITE, name)
    if site_id < 0:
        raise ValueError(f"Missing site: {name}")
    return data.site_xpos[site_id].copy()


def place_concept_rods(model, data, mujoco, vertices, tip_extension, separation, roll,
                       direction_override=None, tip_offset=None):
    """Place visual rods near fingertips; no attachment or contact is created."""
    wrist_id = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, "lunate")
    wrist = data.xpos[wrist_id].copy()
    thumb = site_position(model, data, mujoco, "THtip")
    index = site_position(model, data, mujoco, "IFtip")
    middle = site_position(model, data, mujoco, "MFtip")
    tip_center = (index + middle) / 2.0
    direction = (normalize(tip_center - wrist) if direction_override is None
                 else normalize(direction_override))
    side = np.cross(direction, np.array([0.0, 0.0, 1.0]))
    if np.linalg.norm(side) < 1e-8:
        side = np.cross(direction, np.array([0.0, 1.0, 0.0]))
    side = normalize(side)
    tip_center = tip_center + direction * tip_extension
    if tip_offset is not None:
        tip_center = tip_center + np.asarray(tip_offset, dtype=np.float64)
    local_tip = vertices[-1]  # the wide OBJ's terminal cap center
    base_q = rotation_between(local_tip, direction)
    q = quat_multiply(axis_angle_quat(direction, roll), base_q)
    placements = {}
    for name, sign in (("concept_chopstick_a", 1.0), ("concept_chopstick_b", -1.0)):
        body_id = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, name)
        target = tip_center + side * sign * separation / 2.0
        position = target - quat_rotate(q, local_tip)
        model.body_pos[body_id] = position
        model.body_quat[body_id] = q
        placements[name] = {"position": position.tolist(), "quat_wxyz": q.tolist(),
                            "tip_target": target.tolist()}
    mujoco.mj_forward(model, data)
    return {
        "wrist": wrist.tolist(), "thumb_tip": thumb.tolist(),
        "index_tip": index.tolist(), "middle_tip": middle.tolist(),
        "direction": direction.tolist(), "side": side.tolist(),
        "tip_extension_m": tip_extension, "separation_m": separation,
        "direction_override": None if direction_override is None else list(direction_override),
        "tip_offset_m": None if tip_offset is None else list(tip_offset),
        "roll_radians": roll, "bodies": placements,
    }


def pose_diagnostics(model, data, joints, qpos):
    outside = [j["name"] for j in joints
               if not j["range"][0] - 1e-6 <= qpos[j["address"]] <= j["range"][1] + 1e-6]
    contacts = [{"geom1": int(data.contact[i].geom1), "geom2": int(data.contact[i].geom2),
                 "distance_m": float(data.contact[i].dist)} for i in range(data.ncon)]
    penetrating = [contact for contact in contacts if contact["distance_m"] < 0]
    return {
        "outside_joint_ranges": outside,
        "contacts": len(contacts), "penetrating_contacts": len(penetrating),
        "minimum_signed_distance_m": min((c["distance_m"] for c in contacts), default=None),
        "contact_pairs": contacts,
    }


def font(size, bold=False):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    ]
    for candidate in candidates:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


def overlay(image, angle, pose_blend, frame_index=None):
    image = image.convert("RGB")
    draw = ImageDraw.Draw(image)
    width, height = image.size
    draw.rectangle((0, 0, width, 82), fill=(18, 24, 34))
    draw.text((22, 12), "WIDE GEOMETRY / CONCEPT", font=font(25, True), fill=(255, 190, 90))
    draw.text((22, 48), "MyoHand visual placement - not a validated grasp", font=font(17), fill=(235, 235, 235))
    draw.rectangle((0, height - 58, width, height), fill=(18, 24, 34))
    label = f"360 turntable  |  {angle:06.1f} deg  |  authored pose blend {pose_blend:.2f}"
    if frame_index is not None:
        label += f"  |  frame {frame_index:03d}"
    draw.text((22, height - 39), label, font=font(16), fill=(235, 235, 235))
    return image


def render(output, cache, obj_path, args):
    os.environ.setdefault("MUJOCO_GL", "osmesa")
    import mujoco

    output.mkdir(parents=True, exist_ok=True)
    root, pose_path, hashes = download_assets(cache)
    shutil.copyfile(root / "LICENSE", output / "MYOSIM-LICENSE.txt")
    shutil.copyfile(root / "hand" / "README.md", output / "MYOHAND-UPSTREAM-README.md")
    vertices = read_obj_vertices(obj_path)
    scene_path = make_scene(root, obj_path, output)
    model = mujoco.MjModel.from_xml_path(str(scene_path))
    data = mujoco.MjData(model)
    joints = joint_records(model, mujoco)
    nominal = model.qpos0.copy()
    flexed = authored_flexion(model, joints)

    # Show only the hand subtree and the two concept geoms.  In particular,
    # do not hide diagnostic contact information in the metadata.
    wrist = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, "lunate")
    descendants = {wrist}
    for i in range(wrist + 1, model.nbody):
        if int(model.body_parentid[i]) in descendants:
            descendants.add(i)
    hand = np.array([int(body) in descendants for body in model.geom_bodyid])
    bone = hand & (model.geom_type == mujoco.mjtGeom.mjGEOM_MESH)
    contact = ((model.geom_contype != 0) | (model.geom_conaffinity != 0)) & hand
    concept = np.array([(mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_GEOM, i) or "").startswith("concept_chopstick")
                        for i in range(model.ngeom)])
    visible = bone | contact | concept
    model.geom_group[:] = 5
    model.geom_group[visible] = 1
    model.geom_matid[visible] = -1
    model.geom_rgba[bone] = [.72, .60, .43, 1.0]
    model.geom_rgba[contact] = [.82, .68, .50, 1.0]
    model.geom_rgba[concept] = [.95, .28, .06, 1.0]
    model.vis.quality.shadowsize = 1024
    model.vis.global_.offwidth = args.width
    model.vis.global_.offheight = args.height
    option = mujoco.MjvOption()
    option.geomgroup[:] = 0
    option.geomgroup[1] = 1
    option.sitegroup[:] = 0
    option.tendongroup[:] = 0
    option.flags[mujoco.mjtVisFlag.mjVIS_CONVEXHULL] = 0
    renderer = mujoco.Renderer(model, height=args.height, width=args.width)

    def set_pose(blend):
        qpos = nominal * (1.0 - blend) + flexed * blend
        data.qpos[:] = qpos
        mujoco.mj_forward(model, data)
        diagnostics = pose_diagnostics(model, data, joints, qpos)
        placement = place_concept_rods(model, data, mujoco, vertices,
                                       args.tip_extension, args.separation, args.roll,
                                       args.direction, args.tip_offset)
        points = np.vstack((data.geom_xpos[visible], data.site_xpos[
            [mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_SITE, name)
             for name in ("THtip", "IFtip", "MFtip", "RFtip", "LFtip")]],
            np.asarray([body["tip_target"] for body in placement["bodies"].values()])))
        center = (points.min(axis=0) + points.max(axis=0)) / 2.0
        radius = float(np.max(np.linalg.norm(points - center, axis=1)))
        distance = args.camera_distance or max(.24, radius * 3.0)
        return diagnostics, placement, center, distance

    def view(center, distance, azimuth, blend, frame_index=None):
        camera = mujoco.MjvCamera()
        camera.lookat[:] = center
        camera.distance = distance
        camera.azimuth = azimuth
        camera.elevation = -20.0
        renderer.update_scene(data, camera=camera, scene_option=option)
        image = Image.fromarray(renderer.render())
        return overlay(image, azimuth % 360.0, blend, frame_index)

    records = {"disclaimer": DISCLAIMER, "mode": "preview" if args.preview else "video",
               "myosuite_revision": SUITE_REVISION, "myo_sim_revision": MODEL_REVISION,
               "obj_sha256": hashlib.sha256(Path(obj_path).read_bytes()).hexdigest(),
               "asset_sha256": hashes, "pose_blend": args.pose_blend,
               "roll_radians": args.roll, "tip_extension_m": args.tip_extension,
               "separation_m": args.separation, "direction_override": args.direction,
               "tip_offset_m": args.tip_offset, "poses": []}
    try:
        if args.preview:
            blends = [.25, .50, .75, 1.0]
            sheet = Image.new("RGB", (args.width * 2, (args.height + 34) * len(blends)), "white")
            draw = ImageDraw.Draw(sheet)
            for row, blend in enumerate(blends):
                diagnostics, placement, center, distance = set_pose(blend)
                records["poses"].append({"blend": blend, "diagnostics": diagnostics,
                                         "placement": placement, "camera_distance": distance})
                for column, azimuth in enumerate((0.0, 90.0)):
                    image = view(center, distance, azimuth, blend)
                    x, y = column * args.width, row * (args.height + 34)
                    sheet.paste(image, (x, y + 34))
                    draw.text((x + 12, y + 8), f"blend={blend:.2f}; azimuth={azimuth:.0f}; contacts={diagnostics['contacts']}; penetrations={diagnostics['penetrating_contacts']}", fill="black")
            sheet.save(output / "contact_sheet.png")
            records["contact_sheet"] = "contact_sheet.png"
        else:
            diagnostics, placement, center, distance = set_pose(args.pose_blend)
            records["poses"].append({"blend": args.pose_blend, "diagnostics": diagnostics,
                                     "placement": placement, "camera_distance": distance})
            records.update({"frames": args.frames, "fps": args.fps,
                            "width": args.width, "height": args.height,
                            "camera_distance": distance,
                            "video": "concept_turntable.mp4"})
            poster = view(center, distance, 0.0, args.pose_blend, 0)
            poster.save(output / "poster.png")
            command = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo",
                       "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
                       "-s", f"{args.width}x{args.height}", "-r", str(args.fps), "-i", "-",
                       "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                       "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                       str(output / "concept_turntable.mp4")]
            records["ffmpeg_command"] = command
            process = subprocess.Popen(command, stdin=subprocess.PIPE)
            try:
                for frame_index in range(args.frames):
                    azimuth = 360.0 * frame_index / args.frames
                    image = view(center, distance, azimuth, args.pose_blend, frame_index)
                    process.stdin.write(np.asarray(image, dtype=np.uint8).tobytes())
                    if frame_index % 15 == 0:
                        print(f"frame={frame_index}/{args.frames}", flush=True)
                process.stdin.close()
                return_code = process.wait()
                if return_code != 0:
                    raise RuntimeError(f"ffmpeg exited {return_code}")
            finally:
                if process.poll() is None:
                    process.kill()
        records["notes"] = [
            "The wide geometry search had no hand and no holding controller.",
            "OBJ geoms are visual-only world bodies with contype=0 and conaffinity=0.",
            "No weld, time integration, muscle control, contact solve, or grasp validation is used.",
            "Authored pose diagnostics, including penetrations and joint-range warnings, are preserved in this metadata.",
            "Camera azimuth alone rotates through 360 degrees; the hand and OBJ are static within the shot.",
        ]
        (output / "metadata.json").write_text(json.dumps(records, indent=2))
        (output / "README.md").write_text(
            "# Wide geometry concept turntable\n\n"
            "**Concept only; not a validated grasp or physical simulation.** "
            "The selected wide-search OBJ is shown with the pinned MyoHand model in an authored visual pose. "
            "The search itself did not include a hand. OBJ geoms are non-contacting visual bodies; no weld or physics hold is used.\n\n"
            "See `metadata.json` for source hashes, joint/contact warnings, placement, and render settings. "
            "Upstream MyoHand license and README are included. Do not use this video as evidence of a successful physical grasp.\n")
        print(json.dumps({"output": str(output), "mode": records["mode"],
                          "poses": records["poses"]}), flush=True)
    finally:
        renderer.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--obj", type=Path, required=True)
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--frames", type=int, default=120)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--width", type=int, default=800)
    parser.add_argument("--height", type=int, default=800)
    parser.add_argument("--pose-blend", type=float, default=.55)
    parser.add_argument("--roll", type=float, default=0.0)
    parser.add_argument("--tip-extension", type=float, default=.015)
    parser.add_argument("--separation", type=float, default=.006)
    parser.add_argument("--direction", type=float, nargs=3, default=None,
                        help="Optional world-space rod direction; default follows wrist to fingertips")
    parser.add_argument("--tip-offset", type=float, nargs=3, default=None,
                        help="Optional world-space tip offset in metres")
    parser.add_argument("--camera-distance", type=float, default=None)
    args = parser.parse_args()
    render(args.output, args.cache, args.obj, args)
