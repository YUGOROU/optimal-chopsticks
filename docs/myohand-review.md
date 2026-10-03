# MyoHand embodiment review

## Purpose and decision status

After inspecting ORCA's contact geometry, the user proposed a simulation-only human hand rather than a robot constrained by hardware/motor cost. Following MyoHand visualization, the user **approved its skeleton as the base and independent reconstruction of surface/contact geometry**. The diagnostic scripts still preserve the original model; the derived hand is not yet implemented. Actuation and personalized fitting details remain undecided.

The objective remains chopstick morphology search, not hand morphology optimization. Baseline A stays 180 mm / 6 mm / 4.5 mm / linear taper.

## Pinned sources

- MyoSuite: https://github.com/MyoHub/myosuite at `94300995076b20ed6a8cfc65794c54bc997a0697`.
- Corresponding `myosuite/simhive/myo_sim` gitlink: `33f3ded946f55adbdcf963c99999587aadaf975f`.
- Model rendered: `MyoHub/myo_sim`, `hand/myohand.xml` (model label MyoHand v0.1.7).
- Additional diagnostic pose: keyframe in MyoSuite `myosuite/envs/myo/assets/hand/myohand_pose.xml`.

The model repository and XML headers declare Apache-2.0. Upstream LICENSE and hand README are retained in the private cache/review. The README cites MoBL upper-extremity and 2nd-Hand OpenSim models as anatomical references. Preserve authorship/citations and verify third-party asset redistribution requirements before public model packaging. No upstream meshes are committed into our code repository.

Reuse search for human-hand/MyoHand MuJoCo assets found no published registry asset; use pinned official sources for this diagnostic.

## What the model actually represents

- Compiled model: 23 generalized positions, 39 muscle actuators.
- Includes forearm rotation and wrist joints as well as finger/thumb articulation.
- Close-up rendering selects the `lunate` wrist subtree; upstream body, forearm and scene are merely hidden, not removed from the model.
- Bones are visual meshes with contact disabled in the base hand class.
- The hand subtree has 24 contact-enabled skin geoms: 19 rigid capsules and 5 ellipsoids, manually authored by upstream.
- It is **not** a high-resolution continuous external skin mesh or deformable biological tissue.
- Skin contact uses compliant solver parameters, but this does not make it a volumetric soft-tissue model.

## Review contents

`scripts/render_myohand_review.py` produces three columns for each pose/view:

1. Upstream appearance: bones and contact skin, with tendon-wrapping shapes hidden.
2. Cyan contact surfaces (native primitive geometry).
3. Translucent contact surfaces with bone overlay.

Poses:

- **nominal**: official qpos0, open hand.
- **flexed**: explicitly authored flexion angles within joint ranges, intended only to inspect articulation.
- **suite_keyframe**: original sample keyframe, values preserved exactly.

Three camera directions are labelled view_a/view_b/view_side, not anatomical palm/dorsal labels. The animated GIF interpolates nominal and flexed poses **kinematically**; it is not learned control, muscle simulation, a pinch demonstration, or physical grasp validation.

Only presentation settings, group visibility and diagnostic joint positions are changed. Source XMLs, contact masks, inertias, muscle actuators and exclusions are preserved. `mj_forward` is used; no time integration.

## Known diagnostic issues

- Authored flexed pose produces 16 self-contacts, 14 with negative signed distance; deepest overlap is approximately 6.91 mm. Joint-range compliance alone does not imply physical feasibility. This is an issue with the unvalidated diagnostic pose and must not be interpreted as proof of a model defect.
- The pinned suite keyframe has `pm2_flexion = -0.0458132 rad`, below its declared lower limit of zero (approximately -2.63 degrees).
- Do not silently clamp the official keyframe or infer that these diagnostics are valid holding poses.
- HTML warnings/metadata record out-of-range joints and negative contact distances. Contact margins and contact-pair exclusions are not drawn as surface geometry.

These are points to discuss before making an initial chopstick holding pose, not reasons to modify the model without review.

## Execution and review

```sh
# Lightweight local tests
python3 -m unittest discover -s tests -v

# CPU-only OSMesa rendering on HF; stored CLI credential, no heavy local install
env -u HF_TOKEN bash scripts/launch_myohand_review.sh

# After downloading review outputs
open artifacts/stage1/myohand-contact/index.html
```

The launcher confirms bucket privacy, hashes both renderer and launcher as an execution bundle, and saves those inputs, media and logs under the private artifact bucket. Official source assets are cached under `cache/myohand/`. The Docker image is a mutable `python:3.11-slim` tag; key Python package versions are pinned, and the compiled MuJoCo version/source hashes are saved in metadata.

First diagnostic Job `6ac086c9fbc85ba682377322` completed on CPU Basic in 61 seconds total (55 seconds running). Follow-up Job `6ac08769fbc85ba682377362` completed in 61 seconds total (56 seconds running), adding explicit contact-distance and joint-range warnings without changing the source model or diagnostic poses.

Canonical review bundle: `hf://buckets/YUGOROU/chopstick-artifacts/reviews/myohand-contact-33551689acb10351/`. All 42 review files were downloaded to the ignored local mirror. Heavy rendering was performed remotely only. Eight lightweight tests pass (geometry and mocked pinned asset downloads/cache behavior).

## Human revision 002 — anatomical base and custom surface

The user accepts the skeletal base but identifies missing continuous palm/dorsal coverage, crude nails, thickness proportions and odd bending. Reconstruct surface/contact detail independently. Their left/right hands are proposed as personal reference; capture, calibration and private data storage are pending agreement. See [Personal hand reconstruction](personal-hand-reconstruction.md).

Next decisions:

1. Agree the first small reference capture, side used for the task, and private dataset handling.
2. Review surface draft and rig separately; do not attribute all bending artifacts to anatomical joint errors.
3. Agree bounded joint control vs muscle actuation and the meaning of effort before physical holding tests.
