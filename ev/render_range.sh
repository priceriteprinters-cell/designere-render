#!/bin/bash
# farm contract: render_range.sh FIRST COUNT OUT.mp4 (cwd = project). Writes exactly COUNT frames from FIRST.
# 3D (C++, OpenMP, SS x SS supersampling) | 2D overlay (Python/PIL) | x264 CRF 14 intermediate.
set -euo pipefail
FIRST="$1"; COUNT="$2"; OUT="$3"
W="${WIDTH:-1080}"; H="${HEIGHT:-1920}"; R="${FPS:-30}"
[ -x bin/ev ] || bash build.sh
SS="${SS:-3}" ./bin/ev "$W" "$H" "$FIRST" "$COUNT" | python3 src/overlay.py "$FIRST" "$COUNT" | \
  ffmpeg -v error -y -f rawvideo -pix_fmt rgb24 -s "${W}x${H}" -r "$R" -i - \
    -c:v libx264 -preset fast -crf 14 -pix_fmt yuv420p -x264-params keyint=60 "$OUT"
