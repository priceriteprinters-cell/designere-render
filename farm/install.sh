#!/bin/bash
# farm/install.sh PROJECT : base toolchain for every shard + the project's optional apt.txt / requirements.txt
set -euo pipefail
P="$1"
PKGS="g++ ffmpeg python3-pip python3-numpy fonts-dejavu-core libgomp1"
[ -f "$P/apt.txt" ] && PKGS="$PKGS $(grep -v '^#' "$P/apt.txt" | tr '\n' ' ')"
sudo apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends $PKGS >/dev/null
if [ -f "$P/requirements.txt" ]; then pip3 install -q --break-system-packages -r "$P/requirements.txt"; fi
echo "cores: $(nproc)"; g++ --version | head -1; ffmpeg -version | head -1
