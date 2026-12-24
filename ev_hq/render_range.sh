#!/bin/bash
# farm contract: render_range.sh FIRST COUNT OUT.mp4 (cwd = project). Writes exactly COUNT frames from FIRST.
# Blender/Cycles (CPU, OIDN) -> PNG frames | 2D overlay (PIL, anchors.jsonl) | x264 CRF 14 intermediate.
set -euo pipefail
FIRST="$1"; COUNT="$2"; OUT="$3"
W="${WIDTH:-1080}"; H="${HEIGHT:-1920}"; R="${FPS:-30}"
CACHE="${FARM_CACHE:-$HOME/.farm-cache}"
[ -s .blender_path ] || bash build.sh
BL="${BLENDER:-$(cat .blender_path)}"
export ASSET_DIR="${ASSET_DIR:-$CACHE/assets}" WIDTH="$W" HEIGHT="$H"
FR="${RUNNER_TEMP:-/tmp}/evhq_frames_${FIRST}"; mkdir -p "$FR"; LOG="$FR/blender.log"
T0=$(date +%s)
set +e
"$BL" -b -noaudio -P src/scene.py -- "$FIRST" "$COUNT" "$FR" > "$LOG" 2>&1
RC=$?
set -e
grep -E "scene built|rendered|PORT|Error|error|Traceback|^frame " "$LOG" | grep -v "^Fra:" | tail -n 400 || true
[ $RC -eq 0 ] || { tail -n 60 "$LOG"; echo "::error::blender exited $RC"; exit 1; }
N=$(ls "$FR"/f_*.png 2>/dev/null | wc -l)
[ "$N" -ge "$COUNT" ] || { tail -n 60 "$LOG"; echo "::error::only $N/$COUNT frames"; exit 1; }
echo "3D: $COUNT frames in $(( $(date +%s) - T0 )) s"
python3 src/overlay_run.py "$FIRST" "$COUNT" "$FR" | \
  ffmpeg -v error -y -f rawvideo -pix_fmt rgb24 -s "${W}x${H}" -r "$R" -i - \
    -c:v libx264 -preset fast -crf 14 -pix_fmt yuv420p -x264-params keyint=60 "$OUT"
if [ -n "${KEEP_PNG_DIR:-}" ]; then mkdir -p "$KEEP_PNG_DIR"; cp "$FR"/f_*.png "$KEEP_PNG_DIR"/; fi
echo "total $(( $(date +%s) - T0 )) s"
