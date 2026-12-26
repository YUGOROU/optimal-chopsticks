# Current handoff

## State
- Stage 1 in progress. User approved MyoHand skeletal/joint base and custom surface/contact reconstruction.
- User feedback: missing continuous palm/dorsal coverage, crude nails, odd thickness ratios and bending.
- User proposed their left/right hands as personal GT. Capture, calibration, task side and private dataset handling are pending agreement; no personal references received/uploaded.
- Derived hand not implemented. Original MyoHand/ORCA diagnostics remain unchanged as references.
- MyoHand review: artifacts/stage1/myohand-contact/index.html; latest Job 6ac08769fbc85ba682377362 completed in 61s.
- Latest local tests: 25 passed and 5 PyTorch tests skipped locally (30 total); narrow remote smoke: 9 passed; wide remote smoke/full tests: 7 passed. Editor Node/Three.js tests: 4 passed with live-server integration enabled.
- Baseline A: 180 mm / 6 mm / 4.5 mm / alpha .5; original 240 mm ergonomic reference preserved.
- Private code repo: YUGOROU/optimal-chopsticks. Private artifact/cache bucket: YUGOROU/chopstick-artifacts.
- No physical grasp validation, wrist/food scene, PPO or BO yet.
- Interim GPU proxy search implemented: two-rod pinch-lift surrogate + CEM, not MyoHand or physical validation. T4 Job 6b2f6602b24e6835cb6ad37c ran 883 iterations / 1080.7 s; its result JSON was saved before a review-writer boundary error, and review artifacts were recovered.
- Provisional proxy winner: existing SIGGRAPH reference 260 mm / 8 mm / 8 mm / alpha .5; no new CEM candidate beat it on validation. This is not a new optimized shape or an ergonomic claim.
- Separate wide eight-gene revision implemented: L 80–320 mm, Dh 4–24 mm, independent Dt 2–24 mm, bulge, signed curvature, and elliptical aspect 0.25–4. Full T4 Job 6b2f9d9bb24e6835cb6c01a7 COMPLETED with 621 iterations / 1623.6 s and 775 archived candidates.
- Wide provisional winner: 80 mm / Dh 4 mm / Dt 9.336 mm / alpha .0251 / bulge 1 at u .9158 / curvature .9576 / aspect .25; test proxy score .927837 and hard success 100%. It hits several bounds and is not a validated physical or ergonomic optimum.
- Concept video completed: Job 6b2faebd1ba84414f29689fa; `artifacts/stage1/wide-concept-final.mp4` is H.264 800×800 / 30 fps / 120 frames / 4 s with a 360° camera orbit. It uses the existing MyoHand in an authored visual pose and non-contacting OBJ bodies; it is not a validated grasp or physical holding simulation.
- Local pose editor implemented at `http://127.0.0.1:8765/`: pair/individual OBJ gizmos and numeric transforms, 23 MyoHand joint sliders, contact/skeleton/tip display, scene JSON import/export, and self-contained HF CPU ZIP export. It recovers the previous video's exact initial rod transforms. No upload or job starts without explicitly running the exported `run.sh`.
- Editor verification: FK matches saved MuJoCo fingertip references within 2 µm tolerance; 15 focused Python tests and 4 Node/Three.js tests passed. Auto-framing preview Job 6b2fc2591ba84414f296bb3b COMPLETED in 59 s. The user accepted the placement as a visual concept (「配置はこのままでokです」), then approved MP4 creation. MP4 Job 6b2fc4121ba84414f296bfad COMPLETED in 72 s; `artifacts/stage1/pose-editor-accepted-final.mp4` passed ffprobe (H.264 800×800 / 30 fps / 120 frames / 4 s), full decode, and four-frame inspection. Physical clearance and grasp validity remain unverified.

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
- Proxy test metrics: winner score .894514 / success 100%; Baseline A .873451 / 99.22%; original 240 mm .396040 / 44.92%. Hard success saturates for several shapes, so the scalar proxy score is not a measured task success rate.
- Full run record and limitations: docs/proxy-search.md. The job's final HTML writer failed on a float32 8 mm boundary; search/validation/test had completed and the review was regenerated without changing metrics.
- Wide run record: docs/wide-search.md. The unusual curved/bulged/flattened candidate beat the preserved references under the wide proxy, but boundary hitting and phenomenological wrap/alignment terms mean it needs visual, contact, self-intersection, and manufacturing review before any adoption.
- Video record: docs/wide-concept-video.md. ffprobe verified 120 frames / 4 s and frames 0/30/60/90 were inspected. Some angles read as near-finger placement rather than a firm grip; SNS use must retain the concept-only disclaimer.
- Pose editor record: docs/pose-editor.md. Browser display uses 24 rigid contact primitives + body-center skeleton, not raw STL meshes or continuous skin. Browser editing has no contact/penetration solve. Scene export stores qpos in radians and rod world positions in metres with wxyz quaternions. Example ZIP: `artifacts/stage1/pose-editor-exports/20261226-130049-47fd2f7a6f24.zip`; it was inspected locally, not launched.

## Next
1. The user accepted the current editor placement as a visual concept after reviewing `artifacts/stage1/pose-editor-auto-preview.png`. Retain the concept-only disclaimer; do not describe it as a validated hold or proven collision-free placement.
2. Review `artifacts/stage1/pose-editor-accepted-final.mp4` itself before any SNS use and retain the concept-only notice. Job 6b2fc4121ba84414f296bfad and four-frame inspection are complete. The local mirror is partial because additional metadata/scene downloads were blocked by the approval policy; the full remote bundle and approved local scene are preserved.
3. Review `artifacts/stage1/wide-concept-final.mp4` before any SNS post; do not describe it as a validated hold.
4. Visually review the wide curved/bulged/flattened candidate and its OBJ; check contact plausibility, self-intersection, and manufacturability before adoption.
5. Decide whether to expand the wide bounds further or first replace the saturated phenomenological proxy with contact-based holding; do not treat boundary hitting as physical evidence.
6. Visually review the recovered narrow-proxy shapes; do not adopt the 260 mm cylinder as a human baseline without that review.
7. Agree capture protocol: small initial palm/back photos of each hand, measured scale, later thickness/motion views.
8. Ask dominant/task hand and confirm private reference dataset name/upload permission; no dataset created yet.
9. Fit exterior proportions and show personal-reference overlays, then separately review rig motion.
10. Draft palm/dorsum/finger pads/thumb web/nails and derived contact patches with penetration diagnostics; agree actuation and validate contact-based holding remotely.

## Artifacts
- MyoHand: hf://buckets/YUGOROU/chopstick-artifacts/reviews/myohand-contact-33551689acb10351/
- ORCA: hf://buckets/YUGOROU/chopstick-artifacts/reviews/orca-contact-422910bad9df8b90/
- Geometry: hf://buckets/YUGOROU/chopstick-artifacts/reviews/geometry-human-v1/
- Provisional GPU proxy: hf://buckets/YUGOROU/chopstick-artifacts/reviews/proxy-gpu-bb4d0337933ec2a3-20261226-070004/
- Wide GPU proxy: hf://buckets/YUGOROU/chopstick-artifacts/reviews/wide-proxy-gpu-d7362ce38a9f75aa-20261226-105714/
- MyoHand concept video: hf://buckets/YUGOROU/chopstick-artifacts/reviews/wide-concept-bc4cb6f2d9d4925a-20261226-121025/
- Local editor export example: `artifacts/stage1/pose-editor-exports/20261226-130049-47fd2f7a6f24.zip` (not uploaded).
- Editor auto-framing preview: `artifacts/stage1/pose-editor-auto-preview.png`; full bundle `artifacts/stage1/pose-editor-8076fc188aa508f1-20261226-133345/`; remote `hf://buckets/YUGOROU/chopstick-artifacts/reviews/pose-editor-8076fc188aa508f1-20261226-133345/`.
- Accepted-placement MP4: `artifacts/stage1/pose-editor-accepted-final.mp4`; verification `artifacts/stage1/pose-editor-accepted-final-verification.json`; remote `hf://buckets/YUGOROU/chopstick-artifacts/reviews/pose-editor-8076fc188aa508f1-20261226-134117/`.
- Cache: bucket cache/myohand/ and cache/orca-description/.

See docs/pose-editor.md, docs/pose-preview-20261226-133345.md, docs/pose-accepted-mp4-20261226-134117.md, docs/wide-concept-video.md, docs/wide-search.md, docs/proxy-search.md, docs/personal-hand-reconstruction.md, docs/myohand-review.md and the revised research design.
