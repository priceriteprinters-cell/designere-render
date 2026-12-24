#!/bin/bash
# farm contract: build.sh (cwd = project). Fetches a portable Blender 4.3.2 (Linux x64) and the CC0 textures/HDRI
# (Poly Haven + ambientCG) into the farm cache (~/.farm-cache, restored by actions/cache when cache.key exists),
# renders the unbranded charger-screen texture and (re)generates the overlay anchors.
set -euo pipefail
CACHE="${FARM_CACHE:-$HOME/.farm-cache}"; mkdir -p "$CACHE"
BV=4.3.2; BDIR="$CACHE/blender-$BV-linux-x64"
if [ "$(uname -m)" = "x86_64" ]; then
  if [ ! -x "$BDIR/blender" ]; then
    for U in "https://download.blender.org/release/Blender4.3/blender-$BV-linux-x64.tar.xz" \
             "https://mirrors.ocf.berkeley.edu/blender/release/Blender4.3/blender-$BV-linux-x64.tar.xz" \
             "https://ftp.halifax.rwth-aachen.de/blender/release/Blender4.3/blender-$BV-linux-x64.tar.xz"; do
      echo "fetch $U"; if curl -fsSL --retry 4 --retry-delay 5 "$U" -o "$CACHE/b.tar.xz"; then tar -xJf "$CACHE/b.tar.xz" -C "$CACHE" && rm -f "$CACHE/b.tar.xz" && break; fi
    done
  fi
  echo "$BDIR/blender" > .blender_path
else
  command -v blender > .blender_path   # local (non-x64) tests use the system Blender
fi
python3 src/assets.py "$CACHE/assets"
python3 src/screen_tex.py "$CACHE/assets"
[ -s anchors.jsonl ] || python3 src/gen_anchors.py
"$(cat .blender_path)" -b --version 2>/dev/null | head -1 || true
echo "cores: $(nproc)"
