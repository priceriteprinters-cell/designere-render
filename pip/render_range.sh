#!/bin/bash
# farm contract: render_range.sh FIRST COUNT OUT.mp4 (cwd = project). Writes exactly COUNT frames from FIRST.
# PIP & the Golden Seed: generate_pip_short.py --mode final, Cycles CPU + OpenImageDenoise, PNG frames
# (frame numbers are the script's own 1..1440) -> x264 CRF 14 intermediate. Seed fixed so every shard builds the same scene.
set -euo pipefail
FIRST="$1"; COUNT="$2"; OUT="$3"
R="${FPS:-24}"
SAMPLES="${PIP_SAMPLES:-32}"; SCALE="${PIP_SCALE:-100}"; SEED="${PIP_SEED:-42}"
[ -s .blender_path ] || bash build.sh
BL="${BLENDER:-$(cat .blender_path)}"
LAST=$(( FIRST + COUNT - 1 ))
WD="${RUNNER_TEMP:-/tmp}/pip_${FIRST}"; FR="$WD/frames"; mkdir -p "$FR"; LOG="$WD/blender.log"
T0=$(date +%s)
set +e
"$BL" -b -noaudio --python generate_pip_short.py -- --mode final --engine cycles --samples "$SAMPLES" --scale "$SCALE" \
  --seed "$SEED" --start "$FIRST" --end "$LAST" --output_dir "$WD" --frames_dir "$FR" > "$LOG" 2>&1
RC=$?
set -e
grep -E "^\[|Saved:|Time:|Error|error|Traceback|denois" "$LOG" | grep -v "^Fra:" | tail -n 600 || true
[ $RC -eq 0 ] || { tail -n 60 "$LOG"; echo "::error::blender exited $RC"; exit 1; }
N=$(ls "$FR"/f_*.png 2>/dev/null | wc -l)
[ "$N" -ge "$COUNT" ] || { tail -n 60 "$LOG"; echo "::error::only $N/$COUNT frames"; exit 1; }
DT=$(( $(date +%s) - T0 ))
echo "3D: $COUNT frames in $DT s ($(( DT / COUNT )) s/frame incl. scene build)"
echo "pip $FIRST+$COUNT: $DT s, $(( DT / COUNT )) s/frame, samples $SAMPLES, scale $SCALE" >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
ffmpeg -v error -y -framerate "$R" -start_number "$FIRST" -i "$FR/f_%04d.png" -frames:v "$COUNT" \
  -c:v libx264 -preset fast -crf 14 -pix_fmt yuv420p -x264-params keyint=48 "$OUT"
if [ -n "${KEEP_PNG_DIR:-}" ]; then mkdir -p "$KEEP_PNG_DIR"; cp "$FR"/f_*.png "$KEEP_PNG_DIR"/; fi
rm -rf "$FR"
echo "total $(( $(date +%s) - T0 )) s"
