# Wide OBJ + MyoHand concept video

## Deliverable

- Local MP4: `artifacts/stage1/wide-concept-final.mp4`
- Poster: `artifacts/stage1/wide-concept-final-poster.png`
- Four-angle check: `artifacts/stage1/wide-concept-final-rotation-check.png`
- Full local bundle: `artifacts/stage1/wide-concept-bc4cb6f2d9d4925a-20261226-121025/`
- Remote bundle: `hf://buckets/YUGOROU/chopstick-artifacts/reviews/wide-concept-bc4cb6f2d9d4925a-20261226-121025/`
- Job `6b2faebd1ba84414f29689fa`: **COMPLETED**.
- Renderer bundle hash: `bc4cb6f2d9d4925a` (matches the local renderer after cleanup).
- MP4 SHA-256: `3fd3e2f7b5ee517368414dffc2c5fb6335be33bcaf37a9ee2a21115bcdb72988`.

Verified with ffprobe: H.264, 800×800, 30 fps, 120 frames, 4.000 seconds.
Frames 0/30/60/90 were extracted into the four-angle check and visually inspected.

## What the video actually is

This is a **concept turntable, not a validated holding simulation**.

- The selected OBJ comes from `wide-proxy-gpu-d7362ce38a9f75aa-20261226-105714`.
- That wide search did **not** include a hand or a holding controller.
- The hand is the existing pinned MyoHand MuJoCo asset, shown in an authored
  visual pose (blend 0.50). Its simplified contact skin is not a continuous
  biological external skin.
- The two OBJ instances are visual-only world bodies with `contype=0` and
  `conaffinity=0`. There is no weld, contact solve, time integration, muscle
  control, or physical grasp validation.
- The selected pose has zero recorded hand contacts and zero penetrating
  contacts in `metadata.json`; this does not validate the OBJ placement.
- Only camera azimuth rotates through 360 degrees. The hand and OBJ are static.
- Some angles read as the OBJ resting against or passing near the fingers,
  rather than a firm grip. Do not caption it as a physically successful hold.

The video itself and the bundle README carry a “not a validated grasp” notice.
Upstream MyoHand license and README are included in the full bundle.

## Reproduce

```sh
env -u HF_TOKEN PREVIEW=0 WIDTH=800 HEIGHT=800 FRAMES=120 FPS=30 \
  POSE_BLEND=0.50 DIRECTION='1 0 0.1' TIP_OFFSET='0 0 0.005' \
  TIP_EXTENSION=0.025 SEPARATION=0.012 TIMEOUT=20m \
  bash scripts/launch_wide_concept.sh
```

## Optional SNS caption draft (not posted)

> Exploring tool morphology beyond conventional chopsticks: an 80 mm curved,
> bulged, flattened concept from a wide GPU search. Visual concept only — not
> a validated grasp or a physical optimum. #computationalDesign #generativeDesign #robotics
