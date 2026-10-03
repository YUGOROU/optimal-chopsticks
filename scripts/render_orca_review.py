"""Pinned ORCA inspection, intended for a headless HF CPU Job, not local simulation.

Only rendering groups/colors are overridden; no contact masks, joint poses,
inertias or model bodies are changed. mj_forward at qpos0; no time integration.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import urllib.request
import xml.etree.ElementTree as ET

REVISION = "b9b349a21ee0238c62b6cf92ae7597027867adf8"
SOURCE = "https://raw.githubusercontent.com/orcahand/orcahand_description/"


def download_assets(cache):
    root = cache / REVISION
    manifest = {}

    def fetch(relative):
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            with urllib.request.urlopen(f"{SOURCE}{REVISION}/{relative}", timeout=120) as response:
                content = response.read()
            target.write_bytes(content)
        manifest[relative] = hashlib.sha256(target.read_bytes()).hexdigest()
        return target

    fetch("LICENSE")
    paths = ["v2/scene_right.xml", "v2/models/assets/scene.xml",
             "v2/models/assets/options.xml", "v2/models/mjcf/orcahand_right.mjcf",
             "v2/models/mjcf/orcahand_right_body.xml"]
    for relative in paths:
        document = ET.parse(fetch(relative))
        for mesh in document.findall(".//asset/mesh"):
            if "file" in mesh.attrib:
                fetch("v2/" + mesh.attrib["file"])
    return root, manifest


def render(output, cache):
    # OSMesa supports CPU-only rendering without an NVIDIA driver or display.
    os.environ.setdefault("MUJOCO_GL", "osmesa")
    import mujoco
    import numpy as np
    from PIL import Image, ImageDraw

    output.mkdir(parents=True, exist_ok=True)
    root, manifest = download_assets(cache)
    (output / "ORCA-LICENSE.txt").write_bytes((root / "LICENSE").read_bytes())
    model = mujoco.MjModel.from_xml_path(str(root / "v2/scene_right.xml"))
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)
    # Lighter rendering settings only (physics untouched).
    model.vis.quality.shadowsize = 1024
    model.vis.global_.offwidth = 800
    model.vis.global_.offheight = 800
    original_rgba = model.geom_rgba.copy()
    original_group = model.geom_group.copy()
    original_matid = model.geom_matid.copy()
    contact_capable = (model.geom_contype != 0) | (model.geom_conaffinity != 0)
    hand = np.array([mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_BODY, int(b)).startswith("right_")
                     if b else False for b in model.geom_bodyid])
    # Palm and fingers only for close-up camera framing (no model modification).
    finger_geom = []
    records = []
    for i in range(model.ngeom):
        body = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_BODY, int(model.geom_bodyid[i]))
        mesh_id = int(model.geom_dataid[i])
        mesh = (mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_MESH, mesh_id)
                if model.geom_type[i] == mujoco.mjtGeom.mjGEOM_MESH else None)
        if hand[i] and mesh and not any(s in mesh for s in ("ForeArm", "TopTower")):
            finger_geom.append(i)
        records.append(dict(id=i, body=body, mesh=mesh,
                            contype=int(model.geom_contype[i]),
                            conaffinity=int(model.geom_conaffinity[i]),
                            margin=float(model.geom_margin[i]),
                            group=int(original_group[i]),
                            rgba=original_rgba[i].tolist()))
    center = np.mean(data.geom_xpos[finger_geom], axis=0)
    all_center = np.mean(data.geom_xpos[hand], axis=0)
    model.geom_group[~hand] = 3  # Hide floor in comparison, consistent across panels.
    model.geom_group[hand & contact_capable] = 1
    model.geom_group[hand & ~contact_capable] = 2
    modes = ("Appearance", "Contact-capable convex hulls", "Hull + non-contact shell")
    renderer = mujoco.Renderer(model, height=800, width=800)
    views = [("full", all_center, .65, 220, -25),
             ("hand_front", center, .32, 220, -20),
             ("hand_back", center, .32, 40, -20),
             ("hand_side", center, .32, 130, -20)]
    try:
        for name, target, distance, azimuth, elevation in views:
            panels = []
            for mode in range(3):
                model.geom_rgba[:] = original_rgba
                model.geom_matid[:] = original_matid
                option = mujoco.MjvOption()
                option.geomgroup[:] = 0
                option.geomgroup[1] = 1
                option.geomgroup[2] = int(mode != 1)
                option.flags[mujoco.mjtVisFlag.mjVIS_CONVEXHULL] = int(mode != 0)
                if mode != 0:
                    # Materials otherwise override the diagnostic geom colors.
                    model.geom_matid[hand] = -1
                    model.geom_rgba[hand & contact_capable] = [.05, .8, .95, 1.]
                    model.geom_rgba[hand & ~contact_capable] = [1., .6, .15, .25]
                camera = mujoco.MjvCamera()
                camera.lookat[:] = target
                camera.distance = distance
                camera.azimuth = azimuth
                camera.elevation = elevation
                renderer.update_scene(data, camera=camera, scene_option=option)
                image = Image.fromarray(renderer.render())
                image.save(output / f"{name}_{mode}.png")
                panels.append(image)
            sheet = Image.new("RGB", (2400, 850), "#fafafa")
            draw = ImageDraw.Draw(sheet)
            for i, image in enumerate(panels):
                sheet.paste(image, (800*i, 50))
                draw.text((800*i+15, 15), modes[i], fill="black")
            sheet.save(output / f"{name}_comparison.png")
    finally:
        renderer.close()
        model.geom_group[:] = original_group
        model.geom_rgba[:] = original_rgba
        model.geom_matid[:] = original_matid
    metadata = dict(source=SOURCE, revision=REVISION, mujoco=mujoco.__version__,
                    asset_sha256=manifest, geometry=records,
                    contact_capable_hand_geoms=int(np.sum(hand & contact_capable)),
                    non_contact_hand_geoms=int(np.sum(hand & ~contact_capable)),
                    nq=model.nq, nu=model.nu, initial_contacts=data.ncon,
                    qpos=data.qpos.tolist(),
                    notes=["Static qpos0, mj_forward only; no grasp or force validation.",
                           "Hull panel uses MuJoCo mjVIS_CONVEXHULL for contact-capable geoms.",
                           "Masks indicate potential contact, not a current contact pair.",
                           "Exclusions, parent filtering and margins are not depicted by hull surfaces.",
                           "Cyan: contact-capable hull; translucent orange: non-contact visual shell."])
    (output / "metadata.json").write_text(json.dumps(metadata, indent=2))
    sections = "".join(f'<h2>{name}</h2><img src="{name}_comparison.png" style="width:100%">' for name, *_ in views)
    (output / "index.html").write_text('<!doctype html><html lang="en"><meta charset="utf-8"><title>ORCA v2 contact review</title><style>body{font:16px sans-serif;margin:24px}img{max-width:1800px}</style><h1>ORCA v2 Right — appearance vs contact geometry</h1><p>Unmodified official contact masks, nominal joint pose. Left: appearance. Middle: contact-capable convex hulls. Right: hulls + translucent non-contact shell. This is not a grasp validation. Contact margins and pair exclusions are not visualized.</p>' + sections + '<p><a href="metadata.json">Metadata and asset hashes</a> / <a href="ORCA-LICENSE.txt">ORCA MIT license</a></p></html>')
    print(json.dumps({"output": str(output), "nq": model.nq, "nu": model.nu,
                      "contact_capable_hand_geoms": metadata["contact_capable_hand_geoms"]}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    args = parser.parse_args()
    render(args.output, args.cache)
