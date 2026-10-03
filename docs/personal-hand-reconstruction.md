# Personal hand reconstruction — agreed direction and capture proposal

## Approved direction

Human review of MyoHand identified missing continuous palm/dorsal surfaces, crude nail geometry, questionable thickness ratios and unnatural-looking diagnostic bending.

- Adopt pinned MyoHand as the **skeletal/joint topology base** instead of ORCA.
- Reconstruct external surfaces and detailed contact geometry independently.
- Preserve the upstream source model as a comparison; derived models/configurations must have separate versions.
- Do not interpret the previously authored, self-penetrating flexion preview as a validated motion or proof that MyoHand joint axes are wrong.
- Actuation choice, exact joint scaling/axes, contact discretization, skin material properties and holding pose are not finalized.

The user's left/right hands were proposed as personal GT. Capture details and remote data storage/publication consent are still pending. No personal hand reference data have been received, collected or uploaded.

## What can be a reference or GT

| Target | Evidence | Limit |
|---|---|---|
| External outline, segment proportions, nail placement | Calibrated photos and measured dimensions | A single view is not a full 3D surface |
| Palm/dorsal thickness and finger cross sections | Side views and measurements; multi-view capture if necessary | Perspective and soft tissue deformation introduce uncertainty |
| Visible flexion/opposition and holding style | Slow multi-view motion and static poses | Not a direct measurement of internal joint axes |
| Internal bone dimensions/axes | Anatomical model + fitting | Inferred, not personally measured GT |
| Skin stiffness/friction/contact pressure | Dedicated measurements if later justified | Cannot be identified from ordinary images alone |

Use "personal surface/kinematic reference" until calibration and measurement quality are established. Keep measured values, inferred values and manually chosen parameters separate. A personal fit does not justify population-level human ergonomic claims.

## Proposed interactive workflow (not yet started)

1. **Small first capture:** palm and back of each open hand, labelled left/right; known scale reference and basic measured hand length/width. Review quality before asking for more data.
2. **Dimensions:** side views and additional measurements to constrain thickness and finger taper. Treat left/right independently, not as exact mirrors.
3. **Surface draft:** continuous palm/dorsum, thumb base/web-space, variable-width fingers, finger pads and separate nail plates. Show renders next to reference images before contact modeling.
4. **Rig review:** open, relaxed flexion, thumb opposition and actual chopstick-holding pose. Separate geometry fitting from kinematic fitting; review bending before fixing axes/couplings.
5. **Contact draft:** derive multiple local contact patches/convex pieces from the agreed surface, rather than one whole-hand convex hull. Separate nail, finger-pad and palm regions where relevant. Avoid overlapping duplicate contact layers.
6. **Physics checks:** visualize penetration/contact locations in reviewed poses, then use bounded actuation for holding tests after the control scheme is agreed. Do not silently disable self-collision or add welds to make poses pass.

High-resolution visual skin and the collision approximation must be checked together. First model one task hand (which side is pending); the other hand is a reference rather than automatically adding two-hand training/evaluation. Freeze the hand model before comparing chopstick geometries.

Full deformable skin, scan reconstruction, personalized muscle fitting and accurate tissue parameters are not approved by this direction alone; propose them only if simpler contact modeling proves insufficient.

## Capture guidance to confirm with the user

- Phone photos are sufficient to start; no specialized scanner needed for the first review.
- Neutral background, diffuse light, camera as perpendicular as possible; keep hand and scale reference at comparable depth and avoid wide-angle close-ups.
- Use comfortable, unforced poses. Do not press the hand flat so hard that it distorts the outline.
- Include hands/scale only; avoid face, documents and identifying background items. Strip location/device metadata before any remote upload.
- Four initial photos do not establish accurate 3D thickness, nail curvature or joint axes; gather more views only after reviewing this first batch.

## Personal data storage (proposal, requires confirmation)

- Raw photos/videos and derived measurement records are datasets, not code or disposable render media.
- Propose a **separate private HF dataset**, name pending user agreement. Personal references remain private by default; do not assume they become public when the project code/models do.
- Get explicit agreement before uploading user hand data to remote storage. Do not include raw data, personal measurements, or personally fitted meshes in public repositories without separate permission.
- Synthetic render media stay in the existing private bucket. User-photo overlays remain private and should be treated with the same care as the source dataset.
- Code and generic reconstruction tools remain in private GitHub as agreed.
