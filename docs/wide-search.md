# Wide GPU proxy search

**Status: completed GPU job; provisional proxy candidate, not a physically
validated optimum.** This is a separate experimental revision from the
four-parameter search in [proxy-search.md](proxy-search.md).

## Expanded genome

The search uses eight normalized genes and allows shapes that are not
chopstick-like in the original narrow family.

| Gene | Range | Meaning |
|---|---|---|
| `L` | 80–320 mm | axial length |
| `Dh` | 4–24 mm | handle diameter |
| `Dt` | 2–24 mm | tip diameter; may exceed `Dh` |
| `alpha` | 0–1 | taper exponent |
| `bulge` | 0–1 | localized radius increase, up to 2.5× |
| `bulge_u` | 0.45–0.98 | axial position of the bulge |
| `curvature` | -1–1 | signed quadratic centerline curvature |
| `aspect` | 0.25–4 | elliptical cross-section axis ratio |

The two rods are still a mirrored identical pair. The evaluator includes
curved-beam compliance, contact alignment and wrapping, Coulomb friction,
contact pressure, and actuator work. It is not a free-form contact solver.

## Run

- Smoke job `6b2f9c6c1ba84414f29650a0`: **COMPLETED**; old and wide proxy
  tests and curved OBJ generation passed.
- Full job `6b2f9d9bb24e6835cb6c01a7`: **COMPLETED** on Tesla T4.
- 621 CEM iterations after 12 initial uniform-exploration iterations.
- Population 2048; 775 archived candidates including comparison points.
- Recorded search/validation/test elapsed time: 1623.6 s (about 27.1 min;
  job wall time also includes environment setup).
- Separate train/validation/test conditions: 16/32/64 per food class.
- Seed: `20261226`.

## Selected provisional candidate

| Parameter | Value |
|---|---:|
| Length | **80.000 mm** (lower bound) |
| Handle diameter | **4.000 mm** (lower bound) |
| Tip diameter | **9.336 mm** |
| alpha | 0.0251 |
| Bulge | **1.000** (upper bound) |
| Bulge position | 0.9158 |
| Curvature | **0.9576** |
| Tip lateral offset | **34.47 mm** |
| Aspect | **0.250** (lower bound) |
| Arc length | 89.95 mm |
| Maximum radius | 9.873 mm |

| Metric | Selected candidate | Baseline A | SIGGRAPH reference | Original 240 mm |
|---|---:|---:|---:|---:|
| Test proxy score | **0.927837** | 0.860331 | 0.849890 | 0.379578 |
| Validation proxy score | **0.924050** | — | — | — |
| Test hard success | **100%** | 99.61% | 100% | 44.92% |
| Test drop rate | **0%** | 0% | 0% | 53.52% |
| Peak pressure | 0.0328 MPa | 0.1514 MPa | 0.0835 MPa | 0.0634 MPa |
| Effort | 0.00312 J | 0.00744 J | 0.02432 J | 0.00881 J |

Thus, unlike the narrow search, the expanded proxy did select a genuinely
non-standard curved/bulged/flattened candidate over the preserved references.

## Important limitations

- The winner hits several search bounds. This is a **boundary optimum**, not
  evidence that 80 mm, 4 mm, aspect 0.25, or maximum bulge is physically
  feasible or ergonomic. Further expanding the bounds may produce still more
  extreme proxy winners.
- Curvature wrapping and contact alignment are phenomenological terms. They
  can reward unusual geometry without proving a real contact state.
- Hard success is saturated at 100% for several candidates and all four
  surrogate classes for the winner. It is not a measured physical success rate.
- No MyoHand, contact-based hand holding, food mesh, free-form contact solver,
  PPO, manufacturing check, self-intersection check, or real-world validation
  is included.
- OBJ files are visual meshes, not validated collision assets. Human visual
  review is required before adopting or manufacturing any candidate.

## Reproduce and inspect

```sh
env -u HF_TOKEN MINUTES=30 TIMEOUT=45m bash scripts/launch_gpu_wide_search.sh
python3 -m unittest discover -s tests -v
```

- Remote review: `hf://buckets/YUGOROU/chopstick-artifacts/reviews/wide-proxy-gpu-d7362ce38a9f75aa-20261226-105714/`
- Local review: `artifacts/stage1/wide-proxy-gpu-d7362ce38a9f75aa-20261226-105714/index.html`
- Machine-readable result and archive: `result.json` and `archive.json` in the
  same directories.
