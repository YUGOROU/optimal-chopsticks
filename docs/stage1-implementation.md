# Stage 1 implementation and review

## Approved decisions

- Begin with stage 1, not PPO/BO.
- Fix the initial holding pose, then retain chopsticks through physical contact, not welds.
- Geometry uses SI units, circular cross sections, identical rods, `Dt <= Dh`.
- `r(u) = [Dt + (Dh-Dt)(1-u)^p]/2`, `p = 2^(2 alpha - 1)`, `alpha in [0,1]`.
- Each stage includes visual human review and revision.
- Avoid heavy work on the local MacBook; use HF CPU/GPU Jobs where appropriate.
- CPU/GPU selection and short jobs are autonomous; consult when ETA exceeds several hours.
- Code: local Git + private GitHub. Weights: HF model repos. Datasets: HF dataset repos. Caches, media and other artifacts: private HF bucket. Consult on names/READMEs for repos intended for future publication.

## Implemented

`chopstick/geometry.py` validates bounds, computes analytic volume, generates closed visual OBJ meshes, and exports a dependency-free HTML shape review. Both preview axes use the same scale. Baseline A uses alpha 0.5; Baseline B is cylindrical and alpha is irrelevant.

The OBJ is a **visual mesh only**. MuJoCo's convex mesh collision representation can change nonlinear taper profiles; do not use the entire OBJ as a collision shape without validating the approximation. Collision representation, segment convergence, fixed density/friction and inertia are not implemented yet.

## ORCA asset inspection

Official source: https://github.com/orcahand/orcahand_description

Inspected revision: `b9b349a21ee0238c62b6cf92ae7597027867adf8` (MIT, copyright 2025 ORCA). Preserve LICENSE when importing assets. No meshes or model files have been vendored yet.

- `v2/scene_right.xml` includes `models/mjcf/orcahand_right.mjcf` and a separate body XML.
- The body tree contains the tower/forearm and an existing `right_wrist` joint.
- Finger skin meshes explicitly specify `contype="0" conaffinity="0"`; structural meshes do not. The nominal outer skin must not be assumed to be the actual contact surface.
- Inspect the MJCF defaults/assets/collision geometry before selecting or changing contact surfaces. Enabling visual skin collision blindly may introduce convex-hull artifacts or double contacts.
- User review is required before changing the effective hand contact geometry.

Official simulation source: https://github.com/orcahand/orca_sim (Gymnasium/MuJoCo). It supports explicit version selection. No dependency added yet.

Reuse search found no ORCA asset. `eval/rollout` registry metadata was inspected, but it is not needed for the current geometry preview; defer API/source/license validation to the evaluation stage.

## Visual review

```sh
python3 main.py
open artifacts/stage1/geometry.html
python3 -m unittest discover -s tests -v
```

The current review covers shapes only, not hand placement or physical grasp validation.

### Human revision 001 — tip-side shortening

User observation: comparison with household chopsticks suggests removing 20–25% of the thin tip side for shapes other than Baseline B.

The review now compares originals against literal 20% / 25% tip cuts. Baseline A cuts produce lengths 192 / 180 mm and tip diameters 4.4 / 4.5 mm. Reference baselines are not replaced. The grey area shows the removed portion.

`TrimmedPreview` preserves the radius at every retained axial coordinate. A cut nonlinear profile is generally **not exactly representable** in the original four-parameter family; these variants are preview-only. Decide after visual review whether to adopt literal cut profiles or shorter four-parameter candidates. Do not silently introduce a fifth optimization variable or change the search bounds.

### ORCA diagnostic renderer

`scripts/render_orca_review.py` downloads only the pinned right-hand scene dependencies and retains the MIT license. It produces full-hand and close-up comparisons from multiple angles:

1. Original appearance.
2. Contact-capable mesh convex hulls using MuJoCo `mjVIS_CONVEXHULL`.
3. Cyan hulls overlaid with translucent orange non-contact shells.

The diagnostic uses the nominal pose and `mj_forward`, not time integration. Only render settings/groups/material presentation are altered. Contact masks and model dynamics are unchanged. Metadata includes compiled masks, margins, joints, initial contacts and source asset hashes. Convex hull surfaces do not depict contact margins or contact-pair exclusions.

The renderer has passed syntax checking only; MuJoCo load/render validation is pending remote execution.

## Remote execution (blocked on authentication scope)

The attempted `hf buckets create YUGOROU/chopstick-artifacts --private` returned 403. The bucket was not created and no jobs/uploads were performed. The current fine-grained HF token has inference permissions only; bucket/storage and Jobs permissions need to be granted by the user. No token value is recorded.

After credentials are updated:

```sh
hf buckets create YUGOROU/chopstick-artifacts --private
bash scripts/launch_orca_review.sh
```

The launcher confirms bucket privacy before uploading the hashed execution input. It uses CPU Basic with a 20-minute cap and OSMesa software rendering. Render outputs/logs go under `reviews/orca-contact-<script-hash>/`; official downloaded assets are cached under `cache/orca-description/`. The execution script in `inputs/` is a job input, not the canonical source repository.

No local MuJoCo installation or heavy rendering is required. Version pins are in the launcher; image uses `python:3.11-slim` (tag, not an immutable image digest). Launch/mount/backend compatibility is not yet tested.

GitHub has no configured remote. Repository name/README must be agreed before creating/pushing a private repo. HF model/dataset repos are deferred until weights/datasets exist.

## Human revisions and experiment integrity

Record each accepted correction with the inspected visualization, changed configuration and reason. Freeze configurations per comparison; do not pool results from different versions. Reserve held-out evaluation conditions from tuning.
