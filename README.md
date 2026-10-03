# Physical-optimal chopsticks

Human-like hand simulation for chopstick morphology search. Currently implementing stage 1; physical grasp and training are not implemented yet.

## Lightweight geometry review

```sh
python3 main.py
open artifacts/stage1/geometry.html
python3 -m unittest discover -s tests -v
```

No external dependencies are needed for this preview. The page includes original references and 20% / 25% tip-cut previews based on human feedback. Generated OBJ files are visual meshes, not validated collision assets.

## ORCA contact geometry review

The remote diagnostic compares appearance, contact-capable convex hulls and an overlay at the official nominal pose. It does not validate grasping.

```sh
# Requires bucket/Jobs permissions, and the private artifact bucket to exist.
bash scripts/launch_orca_review.sh
```

Local processing stays lightweight; CPU rendering runs on HF Jobs. Code belongs in local Git/private GitHub, weights and datasets in HF model/dataset repos, and media/caches in a private HF bucket. Remote repository names are pending discussion.

- [Research design](docs/physical-optimal-chopsticks-design.md)
- [Stage 1 implementation and pending review](docs/stage1-implementation.md)
- [Current handoff](CURRENT.md)
