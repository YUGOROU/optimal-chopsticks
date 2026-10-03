#!/usr/bin/env bash
# Execute from project root. Requires a token with bucket and Jobs permissions.
# Upload a hashed execution input to the private bucket; render/cache there.
set -euo pipefail
BUCKET="YUGOROU/chopstick-artifacts"
# Abort before upload if the bucket is not confirmed private.
hf buckets info "$BUCKET" --json | python3 -c '
import json,sys
info=json.load(sys.stdin)
if info.get("private") is not True:
    raise SystemExit("Bucket privacy not confirmed; aborting")
'
HASH=$(python3 -c 'import hashlib,pathlib; print(hashlib.sha256(pathlib.Path("scripts/render_orca_review.py").read_bytes()).hexdigest()[:16])')
RUN="orca-contact-${HASH}"
hf cp scripts/render_orca_review.py "hf://buckets/$BUCKET/inputs/$RUN/render_orca_review.py"
hf jobs run --detach --name "$RUN" --flavor cpu-basic --timeout 20m \
  --volume "hf://buckets/$BUCKET:/storage:rw" \
  --env "RUN=$RUN" --env MUJOCO_GL=osmesa \
  -- python:3.11-slim bash -lc '
set -euo pipefail
apt-get update -qq
apt-get install -y --no-install-recommends libosmesa6 libgl1 >/dev/null
pip install --no-cache-dir mujoco==3.3.7 numpy==2.2.6 Pillow==11.3.0
mkdir -p "/storage/reviews/$RUN"
python -u "/storage/inputs/$RUN/render_orca_review.py" \
  --cache /storage/cache/orca-description \
  --output "/storage/reviews/$RUN" \
  2>&1 | tee "/storage/reviews/$RUN/render.log"
'
