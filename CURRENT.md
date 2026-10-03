# Current handoff

## State
- Stage 1 in progress; contact-based holding, taper definition, Dt <= Dh approved.
- Human revision 001 adopted: Baseline A is 180 mm / 6 mm handle / 4.5 mm tip / alpha .5.
- Original 240 mm / 6 mm / 4 mm ergonomic reference preserved separately; Baseline B unchanged.
- `python3 -m unittest discover -s tests -v`: 6 tests passed, including exact cut/baseline equivalence.
- `python3 main.py`: regenerates `artifacts/stage1/geometry.html` and visual OBJs.
- ORCA diagnostic CPU Job completed: 6ac07ad4fbc85ba682376d54 (45s total, 40s running).
- Canonical media/cache bucket: private YUGOROU/chopstick-artifacts.
- Contact review local mirror: artifacts/stage1/orca-contact/index.html.
- Private GitHub created: YUGOROU/optimal-chopsticks; origin configured.
- No physical grasp validation, wrist/food scene, PPO or BO yet.

## Decisions
- Human visual review/corrections at each stage; consult on unresolved model choices.
- Linear 25% cut fits approved 4-parameter family exactly, so no new variable/bounds.
- Other nonlinear cuts remain preview-only.
- Avoid heavy local processing. CPU/GPU Jobs autonomous unless ETA exceeds several hours.
- Code: local Git + private GitHub. Weights/data: HF model/dataset. Other artifacts/cache/media: private HF bucket.
- HF model/dataset names and READMEs deferred until assets exist.

## Findings
- HF 403 cause was credential precedence: harness HF_TOKEN selects Pi-Harness (inference-only).
- Stored CLI credential name verified: Hugging Face CLI, role write; no token values logged.
- Use env -u HF_TOKEN for approved HF storage/Jobs commands. Saved authentication unchanged.
- Official ORCA MIT revision: b9b349a21ee0238c62b6cf92ae7597027867adf8.
- Compiled in MuJoCo 3.3.7: 17 qpos/actuators, 19 contact-capable and 11 non-contact hand geoms, no nominal contacts.
- Rounded skin shells differ from structural convex-hull contact surfaces in the rendered comparison.
- Contact masks/model unchanged; comparisons show native convex hull display, not margins or pair exclusions.
- HF CLI needs -- before Docker image to preserve shell -lc args; initial attempt failed, corrected retry succeeded.

## Next
1. User opens contact comparison and decides whether to first try holding with official contact surfaces or propose surface changes.
2. Compose wrist/scene and initial holding pose only after review; no silent skin changes or welds.
3. Validate genuine contact holding with short remote videos; discuss failures.
4. Continue stage 1 rigid foods/scene after hand/holding decisions.

## Artifacts
- Contact: hf://buckets/YUGOROU/chopstick-artifacts/reviews/orca-contact-422910bad9df8b90/
- Geometry: hf://buckets/YUGOROU/chopstick-artifacts/reviews/geometry-human-v1/
- Official asset cache: bucket cache/orca-description/ (MIT license retained).

See docs/stage1-implementation.md for details and human revision 001.
