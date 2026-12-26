#!/usr/bin/env bash
# Launch an exported editor scene on HF CPU. No job starts unless this script is run.
# From an export bundle: SCENE_JSON=scene.json OBJ=shape.obj bash scripts/launch_pose_scene.sh
set -euo pipefail
BUCKET="YUGOROU/chopstick-artifacts"
SCENE_JSON="${SCENE_JSON:?Set SCENE_JSON to the exported scene.json}"
OBJ="${OBJ:?Set OBJ to the exported OBJ file}"
FLAVOR="${FLAVOR:-cpu-basic}"
PREVIEW="${PREVIEW:-0}"
TIMEOUT="${TIMEOUT:-20m}"

for file in "$SCENE_JSON" "$OBJ" scripts/render_pose_scene.py scripts/render_wide_concept.py \
  scripts/render_myohand_review.py scripts/launch_pose_scene.sh \
  chopstick/__init__.py chopstick/pose_scene.py; do
  if [ ! -f "$file" ]; then
    printf 'Missing launch input: %s\n' "$file" >&2
    exit 2
  fi
done

hf buckets info "$BUCKET" --json | python3 -c '
import json,sys
if json.load(sys.stdin).get("private") is not True:
    raise SystemExit("Bucket privacy not confirmed; aborting")
'
HASH=$(SCENE_JSON="$SCENE_JSON" OBJ="$OBJ" python3 -c '
import hashlib,os,pathlib
paths=["scripts/render_pose_scene.py","scripts/render_wide_concept.py",
       "scripts/render_myohand_review.py","scripts/launch_pose_scene.sh",
       "chopstick/__init__.py","chopstick/pose_scene.py",
       os.environ["SCENE_JSON"],os.environ["OBJ"]]
h=hashlib.sha256()
for path in paths:
    h.update(pathlib.Path(path).read_bytes())
print(h.hexdigest()[:16])
')
RUN="${RUN:-pose-editor-${HASH}-$(date -u +%Y%m%d-%H%M%S)}"
printf 'RUN=%s\n' "$RUN"
for file in scripts/render_pose_scene.py scripts/render_wide_concept.py \
  scripts/render_myohand_review.py scripts/launch_pose_scene.sh \
  chopstick/__init__.py chopstick/pose_scene.py; do
  hf cp "$file" "hf://buckets/$BUCKET/inputs/$RUN/$file"
done
hf cp "$SCENE_JSON" "hf://buckets/$BUCKET/inputs/$RUN/scene.json"
hf cp "$OBJ" "hf://buckets/$BUCKET/inputs/$RUN/shape.obj"

hf jobs run --detach --name "$RUN" --flavor "$FLAVOR" --timeout "$TIMEOUT" \
  --volume "hf://buckets/$BUCKET:/storage:rw" \
  --env "RUN=$RUN" --env "PREVIEW=$PREVIEW" \
  --env MUJOCO_GL=osmesa --env DEBIAN_FRONTEND=noninteractive \
  -- python:3.11-slim bash -lc '
set -euo pipefail
apt-get update -qq
apt-get install -y --no-install-recommends libosmesa6 libgl1 ffmpeg fonts-dejavu-core >/dev/null
pip install --no-cache-dir mujoco==3.3.7 numpy==2.2.6 Pillow==11.3.0
mkdir -p "/storage/reviews/$RUN"
cp "/storage/inputs/$RUN/scene.json" "/storage/reviews/$RUN/source_scene.json"
cp "/storage/inputs/$RUN/shape.obj" "/storage/reviews/$RUN/shape.obj"
export PYTHONPATH="/storage/inputs/$RUN"
EXTRA=""
if [ "$PREVIEW" = "1" ]; then EXTRA="$EXTRA --preview"; fi
python -u "/storage/inputs/$RUN/scripts/render_pose_scene.py" \
  --cache /storage/cache/myohand \
  --obj "/storage/inputs/$RUN/shape.obj" \
  --scene "/storage/inputs/$RUN/scene.json" \
  --output "/storage/reviews/$RUN" \
  $EXTRA 2>&1 | tee "/storage/reviews/$RUN/render.log"
'
