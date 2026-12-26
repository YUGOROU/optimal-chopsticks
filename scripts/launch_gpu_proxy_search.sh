#!/usr/bin/env bash
# From project root: env -u HF_TOKEN bash scripts/launch_gpu_proxy_search.sh
set -euo pipefail
BUCKET="YUGOROU/chopstick-artifacts"
FLAVOR="${FLAVOR:-t4-small}"
MINUTES="${MINUTES:-20}"
POPULATION="${POPULATION:-1024}"
TRAIN_PER_CLASS="${TRAIN_PER_CLASS:-16}"
VALIDATION_PER_CLASS="${VALIDATION_PER_CLASS:-32}"
TEST_PER_CLASS="${TEST_PER_CLASS:-64}"
TIMEOUT="${TIMEOUT:-40m}"
ALLOW_CPU="${ALLOW_CPU:-0}"

hf buckets info "$BUCKET" --json | python3 -c '
import json,sys
if json.load(sys.stdin).get("private") is not True:
    raise SystemExit("Bucket privacy not confirmed; aborting")
'
HASH=$(python3 -c 'import hashlib,pathlib; h=hashlib.sha256(); [h.update(pathlib.Path(p).read_bytes()) for p in ("chopstick/geometry.py", "chopstick/proxy.py", "scripts/gpu_proxy_search.py", "scripts/launch_gpu_proxy_search.sh", "tests/test_proxy.py")]; print(h.hexdigest()[:16])')
RUN="${RUN:-proxy-gpu-${HASH}-$(date -u +%Y%m%d-%H%M%S)}"
printf 'RUN=%s\n' "$RUN"
for file in chopstick/__init__.py chopstick/geometry.py chopstick/proxy.py scripts/gpu_proxy_search.py tests/test_geometry.py tests/test_proxy.py; do
  hf cp "$file" "hf://buckets/$BUCKET/inputs/$RUN/$file"
done
hf cp scripts/launch_gpu_proxy_search.sh "hf://buckets/$BUCKET/inputs/$RUN/scripts/launch_gpu_proxy_search.sh"

hf jobs run --detach --name "$RUN" --flavor "$FLAVOR" --timeout "$TIMEOUT" \
  --volume "hf://buckets/$BUCKET:/storage:rw" \
  --env "RUN=$RUN" --env "MINUTES=$MINUTES" --env "POPULATION=$POPULATION" \
  --env "TRAIN_PER_CLASS=$TRAIN_PER_CLASS" \
  --env "VALIDATION_PER_CLASS=$VALIDATION_PER_CLASS" \
  --env "TEST_PER_CLASS=$TEST_PER_CLASS" --env "ALLOW_CPU=$ALLOW_CPU" \
  --env DEBIAN_FRONTEND=noninteractive \
  -- python:3.11-slim bash -lc '
set -euo pipefail
pip install --no-cache-dir torch==2.7.1 --index-url https://download.pytorch.org/whl/cu126
mkdir -p "/storage/reviews/$RUN"
export PYTHONPATH="/storage/inputs/$RUN"
python -m unittest discover -s "/storage/inputs/$RUN/tests" -p "test_geometry.py" -v
python -m unittest discover -s "/storage/inputs/$RUN/tests" -p "test_proxy.py" -v
EXTRA=""
if [ "$ALLOW_CPU" = "1" ]; then EXTRA="--allow-cpu"; fi
python -u "/storage/inputs/$RUN/scripts/gpu_proxy_search.py" \
  --output "/storage/reviews/$RUN" \
  --minutes "$MINUTES" --population "$POPULATION" \
  --train-per-class "$TRAIN_PER_CLASS" \
  --validation-per-class "$VALIDATION_PER_CLASS" \
  --test-per-class "$TEST_PER_CLASS" \
  $EXTRA 2>&1 | tee "/storage/reviews/$RUN/search.log"
'
