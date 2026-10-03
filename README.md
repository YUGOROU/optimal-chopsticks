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

- [Research design](docs/physical-optimal-chopsticks-design.md)
- [MyoHand findings and review](docs/myohand-review.md)
- [Personal hand reconstruction and capture proposal](docs/personal-hand-reconstruction.md)
- [Stage 1 implementation and pending review](docs/stage1-implementation.md)
- [Current handoff](CURRENT.md)
