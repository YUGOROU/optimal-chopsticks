"""MyoHand source/contact inspection on HF CPU; no simulation or grasp policy.

Pinned to MyoSuite's myo_sim submodule. Asset XMLs are used unchanged.
Diagnostic poses are authored joint angles, not validated human grasp motions.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import urllib.request
import xml.etree.ElementTree as ET

SUITE_REVISION = "94300995076b20ed6a8cfc65794c54bc997a0697"
MODEL_REVISION = "33f3ded946f55adbdcf963c99999587aadaf975f"
MODEL_URL = f"https://raw.githubusercontent.com/MyoHub/myo_sim/{MODEL_REVISION}/"
SUITE_URL = f"https://raw.githubusercontent.com/MyoHub/myosuite/{SUITE_REVISION}/"


def download_assets(cache):
    # Folder name matters: upstream mesh paths contain ../myo_sim/.
    root = cache / MODEL_REVISION / "myo_sim"
    hashes = {}

    def fetch(relative):
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            with urllib.request.urlopen(MODEL_URL + relative, timeout=120) as response:
                target.write_bytes(response.read())
        hashes[relative] = hashlib.sha256(target.read_bytes()).hexdigest()
        return target

    for relative in ("LICENSE", "README.md", "hand/README.md", "hand/myohand.xml",
                     "hand/assets/myohand_assets.xml", "hand/assets/myohand_body.xml",
                     "scene/myosuite_scene.xml"):
        path = fetch(relative)
        if path.suffix == ".xml":
            document = ET.parse(path)
            for element in document.findall(".//asset/*"):
                filename = element.get("file")
                if filename:
                    if not filename.startswith("../myo_sim/"):
                        raise ValueError(f"Unexpected upstream asset path: {filename}")
                    fetch(filename.removeprefix("../myo_sim/"))
    pose_path = root.parent / "suite_myohand_pose.xml"
    if not pose_path.exists():
        with urllib.request.urlopen(SUITE_URL + "myosuite/envs/myo/assets/hand/myohand_pose.xml", timeout=120) as response:
            pose_path.write_bytes(response.read())
    hashes["myosuite:myohand_pose.xml"] = hashlib.sha256(pose_path.read_bytes()).hexdigest()
    return root, pose_path, hashes


def render(output, cache):
    os.environ.setdefault("MUJOCO_GL", "osmesa")
    import mujoco
    import numpy as np
    from PIL import Image, ImageDraw

    output.mkdir(parents=True, exist_ok=True)
    root, pose_path, hashes = download_assets(cache)
    (output / "MYOSIM-LICENSE.txt").write_bytes((root / "LICENSE").read_bytes())
    (output / "MYOHAND-UPSTREAM-README.md").write_bytes((root / "hand/README.md").read_bytes())
    model = mujoco.MjModel.from_xml_path(str(root / "hand/myohand.xml"))
    data = mujoco.MjData(model)
    model.vis.quality.shadowsize = 1024
    model.vis.global_.offwidth = 640
    model.vis.global_.offheight = 640
    mujoco.mj_forward(model, data)
    # Keep wrist/hand subtree only in close-up panels, not body/forearm/scene.
    wrist = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, "lunate")
    if wrist < 0:
        raise ValueError("Expected lunate wrist body is missing")
    descendants = {wrist}
    for i in range(wrist+1, model.nbody):
        if int(model.body_parentid[i]) in descendants:
            descendants.add(i)
    hand = np.array([int(b) in descendants for b in model.geom_bodyid])
    contact = ((model.geom_contype != 0) | (model.geom_conaffinity != 0)) & hand
    # Exclude tendon wrapping shapes from the anatomical view.
    bone = hand & (model.geom_type == mujoco.mjtGeom.mjGEOM_MESH)
    if not np.any(contact) or not np.any(bone):
        raise ValueError("Hand mask did not select contact and bone geoms")
    rgba, group, matid = model.geom_rgba.copy(), model.geom_group.copy(), model.geom_matid.copy()
    model.geom_group[:] = 5
    model.geom_group[contact] = 1
    model.geom_group[bone] = 2
    records = []
    for i in np.flatnonzero(hand):
        mesh_id = int(model.geom_dataid[i])
        mesh = (mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_MESH, mesh_id) if bone[i] else None)
        records.append(dict(id=int(i), name=mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_GEOM, int(i)),
                            body=mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_BODY, int(model.geom_bodyid[i])),
                            type=mujoco.mjtGeom(int(model.geom_type[i])).name, mesh=mesh,
                            size=model.geom_size[i].tolist(), contype=int(model.geom_contype[i]),
                            conaffinity=int(model.geom_conaffinity[i]), margin=float(model.geom_margin[i]),
                            solref=model.geom_solref[i].tolist(), solimp=model.geom_solimp[i].tolist(),
                            original_group=int(group[i])))
    joints = []
    for i in range(model.njnt):
        if model.jnt_type[i] != mujoco.mjtJoint.mjJNT_HINGE:
            raise ValueError("Diagnostic pose authoring assumes scalar hinge joints")
        joints.append(dict(name=mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_JOINT, i),
                           qpos_address=int(model.jnt_qposadr[i]), range=model.jnt_range[i].tolist(),
                           axis=model.jnt_axis[i].tolist()))
    nominal = model.qpos0.copy()
    flexed = nominal.copy()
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
                raise ValueError(f"Diagnostic target outside range: {name}")
            flexed[joint["qpos_address"]] = target
    key = ET.parse(pose_path).find(".//keyframe/key")
    suite_pose = np.fromstring(key.attrib["qpos"], sep=" ")
    if len(suite_pose) != model.nq:
        raise ValueError("Suite keyframe and pinned myo_sim model disagree")
    poses = [("nominal", nominal, "Official model qpos0"),
             ("flexed", flexed, "Authored diagnostic flexion; not a validated grasp"),
             ("suite_keyframe", suite_pose, "Keyframe from pinned MyoSuite myohand_pose.xml")]
    # Center fixed across poses, so articulation can be compared without re-framing.
    center = np.mean(data.geom_xpos[contact], axis=0)
    views = [("view_a", 0, -25), ("view_b", 180, -25), ("view_side", 90, -15)]
    modes = ("Appearance: bone + contact skin", "Contact surfaces (rigid primitives)",
             "Contact skin + bone overlay")
    renderer = mujoco.Renderer(model, height=640, width=640)

    def panel(mode, azimuth, elevation):
        model.geom_rgba[:] = rgba
        model.geom_matid[:] = matid
        option = mujoco.MjvOption()
        option.geomgroup[:] = 0
        option.geomgroup[1] = 1
        option.geomgroup[2] = int(mode != 1)
        option.sitegroup[:] = 0
        option.tendongroup[:] = 0
        option.flags[mujoco.mjtVisFlag.mjVIS_CONVEXHULL] = int(mode != 0)
        if mode != 0:
            model.geom_matid[contact | bone] = -1
            model.geom_rgba[contact] = [.05, .8, .95, .45 if mode == 2 else 1.]
            model.geom_rgba[bone] = [1., .85, .6, 1.]
        camera = mujoco.MjvCamera()
        camera.lookat[:] = center
        camera.distance = .38
        camera.azimuth = azimuth
        camera.elevation = elevation
        renderer.update_scene(data, camera=camera, scene_option=option)
        return Image.fromarray(renderer.render())

    pose_records, sections = [], []
    try:
        for name, qpos, description in poses:
            data.qpos[:] = qpos
            mujoco.mj_forward(model, data)
            outside = [j["name"] for j in joints if not j["range"][0]-1e-6 <= qpos[j["qpos_address"]] <= j["range"][1]+1e-6]
            contact_pairs = [dict(geom1=int(data.contact[i].geom1), geom2=int(data.contact[i].geom2),
                                  distance_m=float(data.contact[i].dist)) for i in range(data.ncon)]
            penetrating = sum(c["distance_m"] < 0 for c in contact_pairs)
            min_distance = min((c["distance_m"] for c in contact_pairs), default=None)
            pose_records.append(dict(name=name, description=description, qpos=qpos.tolist(),
                                     contacts=int(data.ncon), penetrating_contacts=penetrating,
                                     min_contact_distance_m=min_distance, contact_pairs=contact_pairs,
                                     outside_joint_ranges=outside,
                                     fingertip_positions={n: data.site_xpos[mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_SITE, n)].tolist()
                                                          for n in ("THtip", "IFtip", "MFtip", "RFtip", "LFtip")}))
            warning = ''
            if penetrating or outside:
                depth = f'{min_distance*1000:.3f} mm' if min_distance is not None else 'none'
                warning = f'<p style="color:#a00"><strong>Diagnostic warning:</strong> negative-distance contacts={penetrating}; minimum signed distance={depth}; outside joint ranges={outside}. Pose is not physically validated. Values preserved, not clamped.</p>'
            sections.append(f'<h2>{name}</h2><p>{description}. Static contacts: {data.ncon}; see metadata for pose diagnostics.</p>{warning}')
            for view_name, azimuth, elevation in views:
                sheet = Image.new("RGB", (1920, 680), "#fafafa")
                draw = ImageDraw.Draw(sheet)
                for mode in range(3):
                    image = panel(mode, azimuth, elevation)
                    image.save(output / f"{name}_{view_name}_{mode}.png")
                    sheet.paste(image, (640*mode, 40))
                    draw.text((640*mode+10, 12), modes[mode], fill="black")
                filename = f"{name}_{view_name}_comparison.png"
                sheet.save(output / filename)
                sections.append(f'<h3>{view_name}</h3><img src="{filename}" style="width:100%">')
        # Kinematic interpolation only; no stepping, policy or muscle control.
        frames = []
        values = list(np.linspace(0, 1, 16)) + list(np.linspace(1, 0, 16))[1:]
        for t in values:
            data.qpos[:] = nominal*(1-t) + flexed*t
            mujoco.mj_forward(model, data)
            frame = Image.new("RGB", (1280, 640))
            frame.paste(panel(0, 0, -25), (0, 0))
            frame.paste(panel(1, 0, -25), (640, 0))
            ImageDraw.Draw(frame).text((10, 10), f'KINEMATIC DIAGNOSTIC ONLY; contacts={data.ncon}; not a grasp', fill='yellow')
            frames.append(frame)
        frames[0].save(output / "diagnostic_flexion.gif", save_all=True, append_images=frames[1:],
                       duration=100, loop=0, optimize=False)
    finally:
        renderer.close()
        model.geom_rgba[:] = rgba
        model.geom_group[:] = group
        model.geom_matid[:] = matid
    metadata = dict(myosuite_revision=SUITE_REVISION, myo_sim_revision=MODEL_REVISION,
                    mujoco=mujoco.__version__, asset_sha256=hashes, nq=model.nq, nu=model.nu,
                    hand_contact_geoms=int(contact.sum()), hand_bone_geoms=int(bone.sum()),
                    geometry=records, joints=joints, poses=pose_records,
                    notes=["Upstream assets and contact masks unmodified; no time integration.",
                           "Skin is manually authored rigid capsule/ellipsoid contact geometry, not deformable tissue.",
                           "Appearance panel shows bone + contact skin, not a photoreal external skin mesh.",
                           "Hull flag applies only to meshes; capsule/ellipsoid contact uses native primitives.",
                           "Joint angles are diagnostic, not muscle-driven, grasp-validated or human-calibrated.",
                           "Contact margins and pair exclusions are not depicted by surfaces."])
    (output / "metadata.json").write_text(json.dumps(metadata, indent=2))
    (output / "index.html").write_text('<!doctype html><html lang="en"><meta charset="utf-8"><title>MyoHand review</title><style>body{font:16px sans-serif;margin:24px}img{max-width:1920px}</style><h1>MyoHand — anatomy and contact review</h1><p>Official contact geometry: manually authored rigid capsules/ellipsoids. Not deformable human skin. Three diagnostic poses, no simulation stepping or grasp validation. Left: bone + skin. Middle: contact geometry. Right: translucent contact geometry + bones. Axes/view names are camera directions, not anatomical labels.</p><h2>Kinematic flexion preview</h2><p>Authored interpolation, NOT a muscle-driven movement or a validated pinch.</p><img src="diagnostic_flexion.gif">' + ''.join(sections) + '<p><a href="metadata.json">Metadata</a> / <a href="MYOSIM-LICENSE.txt">Apache-2.0 license</a> / <a href="MYOHAND-UPSTREAM-README.md">Upstream model notes and origins</a></p></html>')
    print(json.dumps({"output": str(output), "nq": model.nq, "nu": model.nu,
                      "contact_geoms": int(contact.sum()), "poses": pose_records}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    args = parser.parse_args()
    render(args.output, args.cache)
