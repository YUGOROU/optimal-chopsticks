# Current handoff

## State
- Stage 1 in progress. User approved MyoHand skeletal/joint base and custom surface/contact reconstruction.
- User feedback: missing continuous palm/dorsal coverage, crude nails, odd thickness ratios and bending.
- User proposed their left/right hands as personal GT. Capture, calibration, task side and private dataset handling are pending agreement; no personal references received/uploaded.
- Derived hand not implemented. Original MyoHand/ORCA diagnostics remain unchanged as references.
- MyoHand review: artifacts/stage1/myohand-contact/index.html; latest Job 6ac08769fbc85ba682377362 completed in 61s.
- Latest executable tests: 8 passed; current unit of work updates decisions/docs only.
- Baseline A: 180 mm / 6 mm / 4.5 mm / alpha .5; original 240 mm ergonomic reference preserved.
- Private code repo: YUGOROU/optimal-chopsticks. Private artifact/cache bucket: YUGOROU/chopstick-artifacts.
- No physical grasp validation, wrist/food scene, PPO or BO yet.

## Decisions
- Human review/corrections at each stage; specific surface/rig/contact choices still need visual confirmation.
- Adopt MyoHand topology, not a commitment to its crude skin, default muscle actuation or unchanged personal proportions.
- Personal photos can constrain external geometry and visible motion, not directly establish internal joint axes, tissue stiffness or friction GT.
- Measured, inferred and manually chosen parameters must be separated.
- Task hand side and bounded joint vs muscle actuation undecided. Do not expand automatically to multi-hand optimization.
- Freeze hand model before comparing chopstick geometries; no silent welds or collision disabling.
- Avoid heavy local work; HF CPU/GPU Jobs autonomous unless ETA exceeds several hours.
- Code in Git/private GitHub; weights/datasets in HF repos; media/cache in private bucket.
- Raw personal references and personally fitted assets remain private by default; remote upload/publication requires separate agreement.

## Findings
- HF override Pi-Harness is inference-only; saved CLI Hugging Face CLI is write. Use env -u HF_TOKEN; never log credentials or change saved auth.
- MyoSuite 94300995076b20ed6a8cfc65794c54bc997a0697 pins myo_sim 33f3ded946f55adbdcf963c99999587aadaf975f.
- MyoHand MuJoCo 3.3.7: 23 qpos, 39 muscle actuators; 19 capsules + 5 ellipsoids in hand contact skin.
- Diagnostic flexion has 16 self-contacts/14 penetrations (deepest 6.91 mm); unvalidated pose, not proof of skeletal model defect.
- Official sample pm2_flexion=-0.0458132 rad is below declared lower bound; preserved with warning.
- Model declares Apache-2.0; license/origins retained. Audit OpenSim-derived mesh terms before public packaging.
- ORCA MIT revision b9b349a21ee0238c62b6cf92ae7597027867adf8 retained.

## Next
1. Agree capture protocol: small initial palm/back photos of each hand, measured scale, later thickness/motion views.
2. Ask dominant/task hand and confirm private reference dataset name/upload permission; no dataset created yet.
3. Fit exterior proportions and show personal-reference overlays, then separately review rig motion.
4. Draft palm/dorsum/finger pads/thumb web/nails and derived contact patches with penetration diagnostics.
5. Agree actuation and validate contact-based holding remotely.

## Artifacts
- MyoHand: hf://buckets/YUGOROU/chopstick-artifacts/reviews/myohand-contact-33551689acb10351/
- ORCA: hf://buckets/YUGOROU/chopstick-artifacts/reviews/orca-contact-422910bad9df8b90/
- Geometry: hf://buckets/YUGOROU/chopstick-artifacts/reviews/geometry-human-v1/
- Cache: bucket cache/myohand/ and cache/orca-description/.

See docs/personal-hand-reconstruction.md, docs/myohand-review.md and the revised research design.
