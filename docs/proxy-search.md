# Provisional GPU proxy search

**Status: interim proxy result, not a physically validated optimum.**

## What was run

The first closed-loop shape search uses the existing four parameters only:
`L`, `Dh`, `Dt`, and `alpha`. It deliberately does not include MyoHand, a
contact-based hand hold, food meshes, PPO, or Bayesian optimization.

- Two identical tapered rods are modeled as cantilevers fixed at `u=0.30`.
- The proxy integrates axial beam compliance, prescribed closure and lift,
  Coulomb friction, a phenomenological contact patch, and rod/closure work.
- Four effective rigid-food classes randomize radius, mass, friction,
  fragility, closure, lift acceleration, and initial offset.
- CEM searches the normalized four-dimensional box. Population: 1024.
- Train/validation/test conditions are separate: 16/32/64 per class.
- Seed: `20261003`. Device: Tesla T4. Job:
  `6b2f6602b24e6835cb6ad37c`.
- 883 CEM iterations; recorded search/validation/test elapsed time: 1080.7 s.

The job exited 1 **after** writing `result.json`, `history.json`, and
`validation_candidates.csv`: the HTML writer rejected a float32 tip diameter
one ulp above 8 mm. The review representation is now clamped to the existing
Geometry bounds. Recovery did not change the search values or metrics. See
`artifacts/stage1/proxy-gpu-bb4d0337933ec2a3-20261226-070004/RECOVERY.md`.

## Interim result

The validation winner is the existing SIGGRAPH reference geometry (within
float32 representation), not a new shape. No archived CEM candidate beat it on
the separate validation conditions.

| Candidate | L (mm) | Dh (mm) | Dt (mm) | alpha | Test score | Hard success | Drop rate | Peak pressure (MPa) | Effort (J) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Provisional winner = SIGGRAPH reference** | 260 | 8 | 8 | 0.5 | **0.894514** | **100%** | **0%** | 0.0862 | 0.02324 |
| Baseline A | 180 | 6 | 4.5 | 0.5 | 0.873451 | 99.22% | 0% | 0.1563 | 0.00713 |
| Original 240 mm reference | 240 | 6 | 4 | 0.5 | 0.396040 | 44.92% | 53.52% | 0.0654 | 0.00841 |
| Fixed random reference | 248.068 | 7.314 | 4.909 | 0.0434 | 0.889004 | 98.83% | 0.78% | 0.1012 | 0.01461 |

The best training score reached 0.91266, while the selected candidate's
validation score was 0.89210. These values use different condition sets and
must not be compared as if they were the same evaluation. The gap is a reason
to increase condition counts and check the proxy before making a research
claim.

## Interpretation and limits

- Several geometries saturate hard success, so the scalar score also reflects
  soft alignment, contact pressure, and effort. It is not a measured task
  success rate.
- A cylinder makes `alpha` unidentifiable; the winning alpha is therefore not
  an independently optimized taper finding.
- The result says only that **this simplified proxy and these random
  conditions** favor the 260 mm / 8 mm cylindrical reference. It does not say
  that this is the best human chopstick or that a physical grasp was validated.
- Human visual review of the generated shapes is still required before
  adopting any geometry as a project baseline.

## Reproduce and inspect

```sh
env -u HF_TOKEN MINUTES=20 bash scripts/launch_gpu_proxy_search.sh
python3 -m unittest discover -s tests -v
```

The launcher defaults to `t4-small`; `MINUTES`, `POPULATION`,
`TRAIN_PER_CLASS`, `VALIDATION_PER_CLASS`, `TEST_PER_CLASS`, `FLAVOR`, and
`TIMEOUT` can be overridden for a short smoke run.

- Remote review: `hf://buckets/YUGOROU/chopstick-artifacts/reviews/proxy-gpu-bb4d0337933ec2a3-20261226-070004/`
- Local mirror: `artifacts/stage1/proxy-gpu-bb4d0337933ec2a3-20261226-070004/index.html`
- Machine-readable result: `result.json` in the same directories.
