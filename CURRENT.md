# Current handoff

## State
- Stage 1 in progress; human reviewed ORCA contacts and proposed a sim-only human hand.
- MyoHand comparison visualization approved and completed. Embodiment switch is NOT decided.
- MyoHand local review: artifacts/stage1/myohand-contact/index.html (3 poses × 3 views × 3 panels + kinematic GIF).
- Latest CPU Job: 6ac08769fbc85ba682377362, completed in 61s total / 56s running.
- `python3 -m unittest discover -s tests -v`: 8 tests passed.
- Baseline A: 180 mm / 6 mm / 4.5 mm / alpha .5, user-approved 25% tip cut.
- Original 240 mm ergonomic reference preserved separately; Baseline B unchanged.
- Private code repo: YUGOROU/optimal-chopsticks, origin configured.
- Private artifact/cache bucket: YUGOROU/chopstick-artifacts.
- No physical grasp validation, wrist/food scene, PPO or BO yet.

## Decisions
- Human visual review/corrections at each stage; consult on unresolved model choices.
- ORCA implementation paused for anatomical model comparison; do not silently switch models, actuation or skin.
- MyoHand original source assets/contact masks/muscle actuators unchanged.
- Diagnostic pose/GIF is kinematic, not learned control, muscle movement or a validated grasp.
- Avoid heavy local processing; HF CPU/GPU Jobs autonomous unless ETA exceeds several hours.
- Code in Git/private GitHub; weights/datasets in future HF repos; cache/media/other artifacts in private bucket.
- HF model/dataset names and READMEs deferred until assets exist.

## Findings
- HF auth precedence: harness HF_TOKEN = Pi-Harness (inference-only); stored CLI = Hugging Face CLI (write).
- Use env -u HF_TOKEN for approved HF storage/Jobs; never log token values or change saved auth.
- MyoSuite revision 94300995076b20ed6a8cfc65794c54bc997a0697 pins myo_sim 33f3ded946f55adbdcf963c99999587aadaf975f.
- MyoHand compiled MuJoCo 3.3.7: 23 qpos, 39 muscle actuators; contact skin is 19 rigid capsules + 5 ellipsoids in wrist/hand subtree.
- Anatomical base is promising; no continuous high-resolution or deformable external skin.
- Authored flexed diagnostic pose has 16 self-contacts, 14 penetrating, deepest 6.91 mm; not physically feasible merely because joints are within range.
- Official suite sample keyframe has pm2_flexion=-0.0458132 rad below lower bound zero; original values preserved and HTML warns.
- Upstream model declares Apache-2.0; license and origins README retained. Audit OpenSim-derived mesh terms before public model packaging.
- ORCA snapshot MIT revision b9b349a21ee0238c62b6cf92ae7597027867adf8 remains unchanged.

## Next
1. User visually reviews MyoHand and decides whether to adopt its skeletal/joint base.
2. Discuss whether primitive skin is adequate or finger pads/palm/web-space need custom geometry.
3. If adopted, agree bounded joint actuation vs muscle model and update design/effort interpretation.
4. Author a physically validated holding pose with contact diagnostics, then short remote videos; no silent welds or collision disabling.

## Artifacts
- MyoHand: hf://buckets/YUGOROU/chopstick-artifacts/reviews/myohand-contact-33551689acb10351/
- ORCA: hf://buckets/YUGOROU/chopstick-artifacts/reviews/orca-contact-422910bad9df8b90/
- Geometry: hf://buckets/YUGOROU/chopstick-artifacts/reviews/geometry-human-v1/
- Cache: bucket cache/myohand/ and cache/orca-description/; licenses retained.

See docs/myohand-review.md and docs/stage1-implementation.md.
