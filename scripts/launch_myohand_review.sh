#!/usr/bin/env bash
# From project root: env -u HF_TOKEN bash scripts/launch_myohand_review.sh
set -euo pipefail
BUCKET="YUGOROU/chopstick-artifacts"
hf buckets info "$BUCKET" --json | python3 -c '
import json,sys
if json.load(sys.stdin).get("private") is not True:
    raise SystemExit("Bucket privacy not confirmed; aborting")
'
HASH=$(python3 -c 'import hashlib,pathlib; h=hashlib.sha256(); [h.update(pathlib.Path(p).read_bytes()) for p in ("scripts/render_myohand_review.py", "scripts/launch_myohand_review.sh")]; print(h.hexdigest()[:16])')
RUN="myohand-contact-${HASH}"
hf cp scripts/render_myohand_review.py "hf://buckets/$BUCKET/inputs/$RUN/render_myohand_review.py"
hf cp scripts/launch_myohand_review.sh "hf://buckets/$BUCKET/inputs/$RUN/launch_myohand_review.sh"
hf jobs run --detach --name "$RUN" --flavor cpu-basic --timeout 20m \
  --volume "hf://buckets/$BUCKET:/storage:rw" \
  --env "RUN=$RUN" --env MUJOCO_GL=osmesa --env DEBIAN_FRONTEND=noninteractive \
  -- python:3.11-slim bash -lc '
set -euo pipefail
apt-get update -qq
apt-get install -y --no-install-recommends libosmesa6 libgl1 >/dev/null
pip install --no-cache-dir mujoco==3.3.7 numpy==2.2.6 Pillow==11.3.0
mkdir -p "/storage/reviews/$RUN"
python -u "/storage/inputs/$RUN/render_myohand_review.py" \
  --cache /storage/cache/myohand \
  --output "/storage/reviews/$RUN" \
  2>&1 | tee "/storage/reviews/$RUN/render.log"
'
