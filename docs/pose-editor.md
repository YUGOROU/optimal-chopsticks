# Local MyoHand + OBJ pose editor

## Status

Implemented as a local-only browser editor with a Python standard-library
server and pinned Three.js `0.170.0`. It edits the existing MyoHand joint pose
and two explicit OBJ world transforms, then exports a self-contained HF CPU
render bundle. It does **not** upload anything or start a job by itself.

The server was started at <http://127.0.0.1:8765/> and opened in the user's
external browser. This session cannot read that external browser, so final
WebGL appearance and mouse-gizmo feel still require human visual review.
The new HF renderer completed an auto-framing four-view preview in 59 s
(Job `6b2fc2591ba84414f296bb3b`). The initial agent review flagged possible
finger overlap; after human review, the user explicitly accepted the placement
as a visual concept. Physical clearance and grasp validity remain unverified;
see the [preview record and human correction](pose-preview-20261226-133345.md).
A separately approved 360° MP4 then completed Job
`6b2fc4121ba84414f296bfad` and passed local video/frame checks; see the
[MP4 record](pose-accepted-mp4-20261226-134117.md).

## Start

From the project root:

```sh
npm ci --prefix editor
python3 scripts/pose_editor_server.py --port 8765 --open
```

Open <http://127.0.0.1:8765/> if the browser does not open automatically.
The server refuses non-local Host headers and non-loopback `--host` values.
Stop it with Ctrl+C. `node_modules/`, model caches, and exports are ignored by
Git; `editor/package-lock.json` pins the browser dependency.

## Controls

| Area | Operation |
|---|---|
| Camera | Drag to orbit, right-drag to pan, wheel to zoom; **Frame view** refits the scene |
| Pair | Move/rotate both OBJs around their common center while preserving relative placement |
| Chopstick A / B | Move/rotate one OBJ; numeric world position (mm) and XYZ orientation (degrees) are also editable |
| Keyboard | `G` move, `R` rotate, `Esc` select pair; double-click an OBJ to select it |
| Display | Toggle rigid contact primitives, body-center skeleton, and colored fingertip sites |
| Hand | Edit all 23 hinge joints with range-limited sliders/numeric degree inputs; Nominal, Authored 0.5, and Flexed presets |
| OBJ source | Switch among the wide/narrow search shapes and Baseline A without changing the current transforms |
| Render | Set frames, fps, width, height, and optional fixed camera distance; blank distance means auto |
| Save | Download/import scene JSON, reset the initial scene, or export a cloud CPU ZIP |

The initial scene recovers the exact rod transforms and authored qpos from
`wide-concept-final-metadata.json`, so the placement that looked wrong can be
inspected and corrected directly.

## Display and physical limitations

- The editor shows MyoHand's **24 rigid contact primitives**, body-center
  skeleton lines, and five fingertip sites. It deliberately does not show raw
  STL bone meshes: MuJoCo can recenter/orient mesh assets at compile time, and
  unverified raw-mesh alignment would be misleading.
- This is not continuous biological skin and not the proposed derived personal
  hand surface.
- Browser editing is kinematic. It performs no contact solve, penetration
  check, weld, time integration, muscle control, or grasp validation.
- Editor joint input is restricted to declared ranges. The cloud renderer
  preserves any external-scene range warnings and contact diagnostics rather
  than silently clamping or hiding them.
- OBJ bodies remain `contype=0` / `conaffinity=0` in the renderer. Reported
  contacts are not OBJ-hand contacts and must not be presented as a validated
  hold. Every render retains the concept-only disclaimer.

## Scene format and units

`chopstick-pose-scene/v1` stores:

- `obj_name` and the selected file's SHA-256;
- all 23 `qpos` values in radians;
- two rods with world `position` in **metres** and `quat_wxyz`;
- turntable `render` settings.

The browser displays millimetres and Three.js `xyzw` quaternions, but export
converts them to MuJoCo metres and `wxyz`. Pair transforms are baked into each
rod's independent world transform; no browser-specific parent node is needed
by the renderer.

## Cloud CPU export

**Export cloud CPU bundle (.zip)** validates the scene and OBJ hash locally,
then creates a directory and ZIP under:

```text
artifacts/stage1/pose-editor-exports/
```

The ZIP contains `scene.json`, the OBJ, `job.env`, `run.sh`, README, the new
renderer, and its pinned launcher/dependencies. After extracting, review
`job.env` and run only when ready:

```sh
bash run.sh
```

`run.sh` uses `env -u HF_TOKEN` and the saved Hugging Face CLI credential. It
uploads inputs to private `YUGOROU/chopstick-artifacts` and starts a billable
HF CPU Job only at that explicit point. Default `PREVIEW=0` renders an MP4;
set `PREVIEW=1` for a four-view contact sheet instead. Video dimensions and
frame count come from `scene.json`.

Example verified local export (not a cloud run):

- `artifacts/stage1/pose-editor-exports/20261226-130049-47fd2f7a6f24.zip`
- Scene SHA-256: `47fd2f7a6f2474df0909d333a607515e2d65ed94b6c6aaa06bc81d2aff3d9fd0`
- ZIP download returned HTTP 200; archive contents and shell syntax were checked.

## Verification

```sh
python3 -m unittest tests.test_pose_model tests.test_pose_editor -v
python3 scripts/pose_editor_server.py --port 8765
# In another shell:
EDITOR_URL=http://127.0.0.1:8765 npm test --prefix editor
```

Current checks:

- Forward kinematics matches saved MuJoCo nominal/flexed/suite-keyframe
  fingertip positions within the test tolerance of 2 µm.
- 15 focused Python tests passed: model/scene validation, HTTP API/export/
  download, local-host and path-traversal rejection, initial-placement
  recovery, copy-paste launch command, and ZIP contents.
- Four Node/Three.js tests passed: pair translation, common-center pair
  rotation, metre/quaternion roundtrip, and live model/geometry/OBJ/HTTP
  integration.
- Full local suite: 30 tests run, OK with 5 expected PyTorch skips (25 passed).
- `node --check`, `py_compile`, `bash -n`, and `git diff --check` passed for the
  new modules and launchers.

A real HF CPU preview and a separately approved 360° MP4 have completed, and
the user has accepted the placement as a visual concept. Review the MP4 itself
before any SNS use. This acceptance does not establish physical clearance,
grasp plausibility, or a validated hold.
