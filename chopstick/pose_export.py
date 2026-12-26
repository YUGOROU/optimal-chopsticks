"""Create a self-contained, explicitly launched HF CPU render bundle."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shlex
import shutil
import zipfile

from chopstick.pose_scene import normalize_scene, scene_digest


SCRIPT_FILES = (
    "scripts/render_pose_scene.py",
    "scripts/render_wide_concept.py",
    "scripts/render_myohand_review.py",
    "scripts/launch_pose_scene.sh",
    "chopstick/__init__.py",
    "chopstick/pose_scene.py",
)


def build_export(scene: dict, obj_path: Path, output_dir: Path, project_root: Path,
                 joint_ranges=None) -> dict:
    obj_path = Path(obj_path)
    obj_sha256 = hashlib.sha256(obj_path.read_bytes()).hexdigest()
    scene = normalize_scene(scene, joint_ranges=joint_ranges,
                            expected_obj_sha256=obj_sha256)
    project_root = Path(project_root)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=False)

    scene_path = output_dir / "scene.json"
    scene_path.write_text(json.dumps(scene, indent=2) + "\n")
    exported_obj = output_dir / scene["obj_name"]
    shutil.copyfile(obj_path, exported_obj)
    for relative in SCRIPT_FILES:
        source = project_root / relative
        if not source.is_file():
            raise FileNotFoundError(f"Export renderer input is missing: {relative}")
        target = output_dir / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)

    job_env = (
        "# Optional overrides; the scene JSON contains pose and video dimensions.\n"
        "PREVIEW=0\n"
        "FLAVOR=cpu-basic\n"
        "TIMEOUT=20m\n"
        "# RUN=my-concept-run\n"
    )
    (output_dir / "job.env").write_text(job_env)
    run_sh = f"""#!/usr/bin/env bash
set -euo pipefail
cd \"$(dirname \"$0\")\"
set -a
source job.env
set +a
export SCENE_JSON=scene.json
export OBJ={shlex.quote(scene['obj_name'])}
# This uploads inputs and starts a billable HF Job only when you run it.
env -u HF_TOKEN bash scripts/launch_pose_scene.sh
"""
    (output_dir / "run.sh").write_text(run_sh)
    readme = f"""# MyoHand + OBJ editor export

**Concept only; not a validated grasp or physical simulation.** The OBJ bodies
are visual-only and non-contacting. No weld, time integration, muscle control,
or grasp validation is performed.

## Render on HF CPU

From this extracted directory, review `job.env`, then run:

```sh
bash run.sh
```

This uses the saved Hugging Face CLI credential with the harness `HF_TOKEN`
unset. It uploads the scene, OBJ, and renderer to the private
`YUGOROU/chopstick-artifacts` bucket and starts a billable CPU Job. The local
editor itself never starts a job or uploads this export automatically.

- Scene: `scene.json`
- OBJ: `{scene['obj_name']}`
- OBJ SHA-256: `{obj_sha256}`
- Scene SHA-256: `{scene_digest(scene)}`
- Video: {scene['render']['width']}x{scene['render']['height']},
  {scene['render']['fps']} fps, {scene['render']['frames']} frames

Set `PREVIEW=1` in `job.env` for a four-view contact sheet instead of an MP4.
The renderer downloads the pinned upstream MyoHand assets and retains their
license and README in the output bundle.
"""
    (output_dir / "README.md").write_text(readme)

    bundle_path = output_dir.with_suffix(".zip")
    with zipfile.ZipFile(bundle_path, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for path in sorted(output_dir.rglob("*")):
            if path.is_file():
                bundle.write(path, path.relative_to(output_dir))
    return {"directory": output_dir, "scene": scene_path, "bundle": bundle_path,
            "scene_sha256": scene_digest(scene), "obj_sha256": obj_sha256}
