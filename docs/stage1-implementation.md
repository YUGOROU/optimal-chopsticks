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

The review compares originals against literal 20% / 25% tip cuts. Original reference A cuts produce lengths 192 / 180 mm and tip diameters 4.4 / 4.5 mm. The grey area shows the removed portion.

**Adopted by the user:** reference A with a 25% tip cut becomes project `BASELINE_A`: 180 mm / 6 mm / 4.5 mm / alpha 0.5. `ERGONOMIC_REFERENCE_A` retains the original 240 mm / 6 mm / 4 mm geometry. The design document reflects this distinction. The selected linear cut is exactly representable by the existing four-parameter family; a regression test verifies radii and volume against the literal cut.

`TrimmedPreview` preserves the radius at every retained axial coordinate. Other nonlinear cuts generally do not fit the original four-parameter family exactly and remain preview-only. No fifth optimization variable or changed bounds were introduced.

### ORCA diagnostic renderer

`scripts/render_orca_review.py` downloads only the pinned right-hand scene dependencies and retains the MIT license. It produces full-hand and close-up comparisons from multiple angles:

1. Original appearance.
2. Contact-capable mesh convex hulls using MuJoCo `mjVIS_CONVEXHULL`.
3. Cyan hulls overlaid with translucent orange non-contact shells.

The diagnostic uses the nominal pose and `mj_forward`, not time integration. Only render settings/groups/material presentation are altered. Contact masks and model dynamics are unchanged. Metadata includes compiled masks, margins, joints, initial contacts and source asset hashes. Convex hull surfaces do not depict contact margins or contact-pair exclusions.

The CPU remote diagnostic completed successfully with MuJoCo 3.3.7 / OSMesa. Job `6ac07ad4fbc85ba682376d54` took 45 seconds total (40 seconds running). Compiled model: 17 qpos / 17 actuators, 19 contact-capable hand geoms, 11 non-contact hand geoms, zero initial contacts at nominal pose.

Canonical outputs: `hf://buckets/YUGOROU/chopstick-artifacts/reviews/orca-contact-422910bad9df8b90/`. Local review mirror: `artifacts/stage1/orca-contact/index.html`. Full, front, back and side comparisons were generated. The images show differences between rounded visual finger shells and structural convex-hull contact surfaces. No grasp is validated and no contact geometry is changed.

Geometry review media are stored in `hf://buckets/YUGOROU/chopstick-artifacts/reviews/geometry-human-v1/`.

## Remote execution and authentication

The 403 was caused by credential precedence, not a confirmed sandbox restriction. The harness sets `HF_TOKEN` to an inference-only fine-grained credential named **Pi-Harness**. Stored CLI authentication is named **Hugging Face CLI**, role **write**. Both names/roles were verified via `whoami` without printing any credential value. No credential files or harness settings were changed.

For approved storage/Jobs operations, remove only the process-local environment override:

```sh
env -u HF_TOKEN hf buckets info YUGOROU/chopstick-artifacts --json
env -u HF_TOKEN bash scripts/launch_orca_review.sh
```

`YUGOROU/chopstick-artifacts` was created successfully and confirmed private using the stored CLI credential.

The launcher confirms bucket privacy before uploading the hashed execution input. It uses CPU Basic with a 20-minute cap and OSMesa software rendering. Render outputs/logs go under `reviews/orca-contact-<script-hash>/`; official downloaded assets are cached under `cache/orca-description/`. The execution script in `inputs/` is a job input, not the canonical source repository.

No local MuJoCo installation or heavy rendering is required. Version pins are in the launcher; image uses `python:3.11-slim` (tag, not an immutable image digest). The CLI requires `--` before the Docker image to prevent shell `-lc` from being parsed as HF CLI options; the initial attempt exited before installation and was retried with the delimiter.

Private GitHub name approved: `YUGOROU/optimal-chopsticks`. The repo was created and privacy verified; `origin` is configured. HF model/dataset repos are deferred until weights/datasets exist.

## Human revisions and experiment integrity

Record each accepted correction with the inspected visualization, changed configuration and reason. Freeze configurations per comparison; do not pool results from different versions. Reserve held-out evaluation conditions from tuning.
