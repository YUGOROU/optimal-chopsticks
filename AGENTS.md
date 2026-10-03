# Chopstick project conventions

## Commands

- Lightweight tests: `python3 -m unittest discover -s tests -v`
- Static geometry review: `python3 main.py`, then open `artifacts/stage1/geometry.html`
- Remote ORCA diagnostic (after HF permissions are configured): `bash scripts/launch_orca_review.sh`

## Research workflow

- Use the design in `docs/physical-optimal-chopsticks-design.md` and read `CURRENT.md` at start.
- Visual human review and corrections are required at each stage. Consult on unresolved physical/model choices rather than silently changing the research assumptions.
- Preserve reference baselines. Record human corrections in relevant docs/configurations; do not mix experiment results across revisions.
- Contact-based chopstick holding, not welds. Do not enable visual skin collisions or substitute hand contact geometry without review.
- Avoid heavy processing on the local MacBook. Use HF CPU/GPU Jobs autonomously for short jobs; consult if ETA exceeds several hours.

## Storage

- Code is canonical in local Git and private GitHub.
- Weights go to HF model repos; datasets go to HF dataset repos.
- Cache, render media and other artifacts go to a private HF bucket. Local `artifacts/` is an ignored review/download mirror.
- Agree names and READMEs with the user before creating GitHub/HF repos intended for future publication.
- Never commit credentials, downloaded model caches or generated media. Retain upstream licenses with adopted assets.
