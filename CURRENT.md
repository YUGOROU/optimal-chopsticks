# Current handoff

## State
- Stage 1 in progress; contact-based holding, taper definition, Dt <= Dh approved.
- User requires visual human review/corrections at every stage.
- Geometry preview includes literal 20% / 25% tip cuts following household-chopstick comparison; Baseline B unchanged. Original reference baselines preserved.
- `python3 -m unittest discover -s tests -v`: 5 tests passed.
- `python3 main.py`: regenerates `artifacts/stage1/geometry.html` and visual OBJs.
- Pinned ORCA diagnostic renderer and CPU Job launcher prepared; syntax checked only.
- No MuJoCo execution, physical grasp validation, PPO or BO yet.
- Private HF bucket creation returned 403; no bucket, uploads or Jobs created.
- Current HF token is fine-grained with inference permissions only. User needs to configure bucket/storage and Jobs permissions.
- GitHub authenticated, but no remote configured; repository name pending user discussion.

## Decisions
- SI units; alpha=.5 means linear taper; Baseline B cylinder is alpha-invariant.
- Cut preview preserves retained profile, changes tip diameter. Nonlinear cuts do not generally fit the original 4-parameter family; preview-only pending human decision.
- Avoid heavy local processing. CPU/GPU Jobs autonomous unless ETA exceeds several hours.
- Code: local Git + private GitHub. Weights/data: HF model/dataset. Other artifacts/cache/media: private HF bucket.
- Consult on GitHub/HF model/dataset repo names and READMEs before future-publication setup.

## Findings
- Official ORCA description MIT revision: b9b349a21ee0238c62b6cf92ae7597027867adf8.
- v2 right model includes forearm/tower and physical right_wrist joint (17 actuators in XML).
- Finger skin contact disabled; structural meshes inherit contype/conaffinity 1.
- Diagnostic compares original appearance, MuJoCo convex hull display and shell overlay; no contact geometry changes.
- Rendering groups/colors/materials only overridden; mj_forward at qpos0, not dynamics.
- No ORCA reuse asset found. Evaluation reuse candidate deferred.

## Next
1. User reviews literal tip cuts: adopt this interpretation or use shortened four-parameter profiles?
2. User updates HF credential scopes. Retry private YUGOROU/chopstick-artifacts bucket creation.
3. Run scripts/launch_orca_review.sh; verify OSMesa, asset loading and render framing, retrieve images for human review.
4. Agree private GitHub name (proposal: physical-optimal-chopsticks), then create/push; defer HF model/dataset names until needed.
5. After contact visualization review, compose wrist/scene and propose initial holding pose. No silent skin changes or welds.

See docs/stage1-implementation.md for details and human revision 001.
