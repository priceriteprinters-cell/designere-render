#!/bin/bash
# farm/assemble.sh CHUNKDIR OUT.mp4   (env: PROJECT START FRAMES FPS AUDIO CRF)
# Concats chunk_*.mp4 in name order, muxes PROJECT/AUDIO (offset START/FPS, trimmed to FRAMES/FPS),
# encodes HEVC (libx265 medium, hvc1, yuv420p) + AAC 192k with +faststart.
set -euo pipefail
D="$1"; OUT="$2"; mkdir -p "$(dirname "$OUT")"
ls "$D"/chunk_*.mp4 | sort | sed "s|^|file '$PWD/|; s|$|'|" > concat.txt
echo "chunks: $(wc -l < concat.txt)"; cat concat.txt
DUR=$(python3 -c "print(${FRAMES}/${FPS})"); OFF=$(python3 -c "print(${START}/${FPS})")
AIN=(); AMAP=(-an)
if [ -n "${AUDIO:-}" ] && [ -f "$PROJECT/$AUDIO" ]; then AIN=(-ss "$OFF" -i "$PROJECT/$AUDIO"); AMAP=(-map 1:a:0 -c:a aac -b:a 192k -ar 48000 -ac 2); fi
T0=$(date +%s)
ffmpeg -v error -stats -y -f concat -safe 0 -i concat.txt "${AIN[@]}" -map 0:v:0 "${AMAP[@]}" \
  -c:v libx265 -preset medium -crf "${CRF:-22}" -pix_fmt yuv420p -tag:v hvc1 -x265-params log-level=error \
  -r "$FPS" -t "$DUR" -movflags +faststart "$OUT"
ffprobe -v error -show_entries format=duration,size:stream=codec_name,width,height,nb_frames -of compact "$OUT"
echo "encode $(( $(date +%s) - T0 )) s, $(stat -c %s "$OUT") bytes" | tee -a "${GITHUB_STEP_SUMMARY:-/dev/null}"
