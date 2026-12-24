#!/bin/bash
# finish.sh FRAMES_DIR OUT.mp4 [FIRST_VIDEO_FRAME=0]
# Takes the rendered 3D PNGs (SheepIt blend frames 1..N, any names; sorted by the last number in the file name),
# applies the 2D overlay (src/overlay_run.py + anchors.jsonl, video frames FIRST..FIRST+N-1), muxes audio/master.wav
# trimmed to the same span, encodes HEVC (libx265 CRF 20, hvc1, yuv420p) + AAC 192k, +faststart.
# Runs on the sandbox (Python 3 + Pillow, Montserrat from fonts/, DejaVu from /usr/share/fonts). Muxes in /tmp, then copies.
set -euo pipefail
SRC="$(cd "$1" && pwd)"; OUT="$2"; FIRST="${3:-0}"
HERE="$(cd "$(dirname "$0")/.." && pwd)"; FPS="${FPS:-30}"; W="${WIDTH:-1080}"; H="${HEIGHT:-1920}"; CRF="${CRF:-20}"
WORK="$(mktemp -d /tmp/evfinish.XXXX)"; mkdir -p "$WORK/f"
python3 - "$SRC" "$WORK/f" "$FIRST" <<'PY'
import os, re, sys
src, dst, first = sys.argv[1], sys.argv[2], int(sys.argv[3])
fs = [f for f in os.listdir(src) if f.lower().endswith(".png")]
num = lambda f: int(re.findall(r"\d+", f)[-1])
fs.sort(key=num)
ns = [num(f) for f in fs]
if ns != list(range(ns[0], ns[0] + len(ns))): print("WARNING: frame numbers not contiguous:", ns[:3], "...", ns[-3:], file=sys.stderr)
for i, f in enumerate(fs): os.symlink(os.path.join(src, f), os.path.join(dst, f"f_{first + i:05d}.png"))
print(len(fs))
PY
N=$(ls "$WORK/f" | wc -l); [ "$N" -gt 0 ] || { echo "no PNGs in $SRC"; exit 1; }
DUR=$(python3 -c "print($N/$FPS)"); OFF=$(python3 -c "print($FIRST/$FPS)")
echo "frames: $N (video $FIRST..$((FIRST + N - 1))), audio $OFF s + $DUR s"
TMP="$WORK/out.mp4"
( cd "$HERE" && python3 src/overlay_run.py "$FIRST" "$N" "$WORK/f" ) | \
  ffmpeg -v error -stats -y -f rawvideo -pix_fmt rgb24 -s "${W}x${H}" -r "$FPS" -i - \
    -ss "$OFF" -t "$DUR" -i "$HERE/audio/master.wav" \
    -map 0:v:0 -map 1:a:0 -c:v libx265 -preset medium -crf "$CRF" -pix_fmt yuv420p -tag:v hvc1 -x265-params log-level=error \
    -c:a aac -b:a 192k -ar 48000 -ac 2 -t "$DUR" -movflags +faststart "$TMP"
ffprobe -v error -show_entries format=duration,size:stream=codec_name,codec_tag_string,width,height,pix_fmt,nb_frames -of compact "$TMP"
mkdir -p "$(dirname "$OUT")"; cp "$TMP" "$OUT"; rm -rf "$WORK"
echo "wrote $OUT ($(stat -c %s "$OUT") bytes)"
