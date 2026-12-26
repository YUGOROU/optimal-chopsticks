#!/usr/bin/env bash
# From project root: env -u HF_TOKEN bash scripts/launch_wide_concept.sh
set -euo pipefail
BUCKET="YUGOROU/chopstick-artifacts"
SOURCE_RUN="wide-proxy-gpu-d7362ce38a9f75aa-20261226-105714"
FLAVOR="${FLAVOR:-cpu-basic}"
PREVIEW="${PREVIEW:-1}"
FRAMES="${FRAMES:-120}"
FPS="${FPS:-30}"
WIDTH="${WIDTH:-640}"
HEIGHT="${HEIGHT:-640}"
POSE_BLEND="${POSE_BLEND:-0.55}"
ROLL="${ROLL:-0}"
TIP_EXTENSION="${TIP_EXTENSION:-0.015}"
SEPARATION="${SEPARATION:-0.006}"
DIRECTION="${DIRECTION:-}"
TIP_OFFSET="${TIP_OFFSET:-}"
CAMERA_DISTANCE="${CAMERA_DISTANCE:-}"
TIMEOUT="${TIMEOUT:-20m}"

hf buckets info "$BUCKET" --json | python3 -c '
import json,sys
if json.load(sys.stdin).get("private") is not True:
    raise SystemExit("Bucket privacy not confirmed; aborting")
'
HASH=$(python3 -c 'import hashlib,pathlib; h=hashlib.sha256(); [h.update(pathlib.Path(p).read_bytes()) for p in ("scripts/render_wide_concept.py", "scripts/render_myohand_review.py", "scripts/launch_wide_concept.sh", "artifacts/stage1/wide-proxy-gpu-d7362ce38a9f75aa-20261226-105714/shape_0.obj")]; print(h.hexdigest()[:16])')
RUN="${RUN:-wide-concept-${HASH}-$(date -u +%Y%m%d-%H%M%S)}"
printf 'RUN=%s\n' "$RUN"
for file in scripts/render_wide_concept.py scripts/render_myohand_review.py scripts/launch_wide_concept.sh; do
  hf cp "$file" "hf://buckets/$BUCKET/inputs/$RUN/$file"
done
hf cp "artifacts/stage1/$SOURCE_RUN/shape_0.obj" "hf://buckets/$BUCKET/inputs/$RUN/shape_0.obj"
hf cp "artifacts/stage1/$SOURCE_RUN/result.json" "hf://buckets/$BUCKET/inputs/$RUN/source_result.json"

hf jobs run --detach --name "$RUN" --flavor "$FLAVOR" --timeout "$TIMEOUT" \
  --volume "hf://buckets/$BUCKET:/storage:rw" \
  --env "RUN=$RUN" --env "PREVIEW=$PREVIEW" --env "FRAMES=$FRAMES" --env "FPS=$FPS" \
  --env "WIDTH=$WIDTH" --env "HEIGHT=$HEIGHT" --env "POSE_BLEND=$POSE_BLEND" \
  --env "ROLL=$ROLL" --env "TIP_EXTENSION=$TIP_EXTENSION" --env "SEPARATION=$SEPARATION" \
  --env "DIRECTION=$DIRECTION" --env "TIP_OFFSET=$TIP_OFFSET" \
  --env "CAMERA_DISTANCE=$CAMERA_DISTANCE" --env MUJOCO_GL=osmesa --env DEBIAN_FRONTEND=noninteractive \
  -- python:3.11-slim bash -lc '
set -euo pipefail
apt-get update -qq
apt-get install -y --no-install-recommends libosmesa6 libgl1 ffmpeg fonts-dejavu-core >/dev/null
pip install --no-cache-dir mujoco==3.3.7 numpy==2.2.6 Pillow==11.3.0
mkdir -p "/storage/reviews/$RUN"
cp "/storage/inputs/$RUN/source_result.json" "/storage/reviews/$RUN/source_result.json"
export PYTHONPATH="/storage/inputs/$RUN/scripts"
EXTRA=""
if [ "$PREVIEW" = "1" ]; then EXTRA="$EXTRA --preview"; fi
if [ -n "$DIRECTION" ]; then EXTRA="$EXTRA --direction $DIRECTION"; fi
if [ -n "$TIP_OFFSET" ]; then EXTRA="$EXTRA --tip-offset $TIP_OFFSET"; fi
if [ -n "$CAMERA_DISTANCE" ]; then EXTRA="$EXTRA --camera-distance $CAMERA_DISTANCE"; fi
python -u "/storage/inputs/$RUN/scripts/render_wide_concept.py" \
  --cache /storage/cache/myohand \
  --obj "/storage/inputs/$RUN/shape_0.obj" \
  --output "/storage/reviews/$RUN" \
  --frames "$FRAMES" --fps "$FPS" --width "$WIDTH" --height "$HEIGHT" \
  --pose-blend "$POSE_BLEND" --roll "$ROLL" \
  --tip-extension "$TIP_EXTENSION" --separation "$SEPARATION" \
  $EXTRA 2>&1 | tee "/storage/reviews/$RUN/render.log"
'
