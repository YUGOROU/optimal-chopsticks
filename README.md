# Optimal Chopsticks

Human-like hand simulation for chopstick morphology search. Currently implementing stage 1; physical grasp and training are not implemented yet.

## Lightweight geometry review

```sh
python3 main.py
open artifacts/stage1/geometry.html
python3 -m unittest discover -s tests -v
```

No external dependencies are needed for this preview. The adopted human-reviewed baseline is **180 mm / 6 mm handle / 4.5 mm tip / linear taper**: a 25% tip cut of the original reference. The page preserves original references and other cut previews. Generated OBJ files are visual meshes, not validated collision assets.

## ORCA contact geometry review

The remote diagnostic compares appearance, contact-capable convex hulls and an overlay at the official nominal pose. It does not validate grasping.

```sh
# Requires bucket/Jobs permissions, and the private artifact bucket to exist.
env -u HF_TOKEN bash scripts/launch_orca_review.sh
```

Local processing stays lightweight; CPU rendering runs on HF Jobs. Code belongs in local Git/private GitHub, weights and datasets in HF model/dataset repos, and media/caches in a private HF bucket. The private code repository is `YUGOROU/optimal-chopsticks`; HF model/dataset names will be discussed when needed. The `env -u HF_TOKEN` prefix avoids the harness inference-only credential overriding the stored Hugging Face CLI write credential; it does not change saved authentication.

## MyoHand candidate review

MyoHand's skeleton has been selected as the anatomical base, with independent surface/contact reconstruction planned; the derived hand is not implemented yet. The review compares bone/skin appearance, rigid contact primitives and an overlay across three diagnostic poses, with a kinematic flexion GIF.

```sh
env -u HF_TOKEN bash scripts/launch_myohand_review.sh
# After downloading the outputs:
open artifacts/stage1/myohand-contact/index.html
```

The contact skin is simplified capsule/ellipsoid geometry, not deformable tissue. Diagnostic poses are not grasp validations.

## Provisional GPU proxy search

A short closed-loop geometry search is now implemented with a deliberately
simplified two-rod pinch-lift proxy and CEM. It uses the existing four shape
parameters and separate train/validation/test conditions. This is not MyoHand,
physical grasp validation, PPO, or an ergonomic claim.

```sh
env -u HF_TOKEN MINUTES=20 bash scripts/launch_gpu_proxy_search.sh
```

The first T4 run selected the existing **260 mm / 8 mm / 8 mm SIGGRAPH
reference** as the provisional proxy winner; no new CEM candidate beat it on
validation. See [the run record and limitations](docs/proxy-search.md) and the
[local review](artifacts/stage1/proxy-gpu-bb4d0337933ec2a3-20261226-070004/index.html).

## Wide curved/bulged/elliptical search

A separate eight-gene revision expands the search to 80–320 mm lengths,
4–24 mm handle diameters, independent 2–24 mm tip diameters, localized bulges,
signed curvature, and elliptical aspect ratios. The completed 30-minute T4 run
selected an **80 mm curved, maximum-bulge, aspect-0.25 candidate** under the
wide proxy. This is a boundary-hitting provisional result, not a validated
physical or ergonomic optimum.

```sh
env -u HF_TOKEN MINUTES=30 TIMEOUT=45m bash scripts/launch_gpu_wide_search.sh
```

See [the wide run record](docs/wide-search.md) and the
[wide shape review](artifacts/stage1/wide-proxy-gpu-d7362ce38a9f75aa-20261226-105714/index.html).
The narrow and wide experiments are intentionally kept separate.

## MyoHand concept turntable

A verified 800×800, 30 fps, 120-frame (4 s) H.264 video shows the selected wide
OBJ with the existing MyoHand asset and a 360° camera orbit:
[MP4](artifacts/stage1/wide-concept-final.mp4) /
[four-angle check](artifacts/stage1/wide-concept-final-rotation-check.png).
This is an authored visual concept, **not a validated grasp or physical
simulation**; the wide search itself had no hand. See the
[video record and SNS caption draft](docs/wide-concept-video.md).

## Local MyoHand/OBJ pose editor

A local browser editor now supports pair/individual OBJ move and rotate,
numeric world transforms, all 23 MyoHand joint sliders, scene JSON import/export,
and a self-contained HF CPU render-bundle export:

```sh
npm ci --prefix editor
python3 scripts/pose_editor_server.py --port 8765 --open
```

Open <http://127.0.0.1:8765/>. The editor displays rigid contact primitives and
a body-center skeleton, not continuous skin or unverified raw STL alignment.
It is kinematic and performs no contact/grasp validation. Exporting creates a
ZIP locally; nothing uploads or starts a billable job until you extract it,
review `job.env`, and explicitly run `bash run.sh`. See the
[editor guide, limitations, and verification status](docs/pose-editor.md).

- [Research design](docs/physical-optimal-chopsticks-design.md)
- [MyoHand findings and review](docs/myohand-review.md)
- [Personal hand reconstruction and capture proposal](docs/personal-hand-reconstruction.md)
- [Stage 1 implementation and pending review](docs/stage1-implementation.md)
- [Current handoff](CURRENT.md)
