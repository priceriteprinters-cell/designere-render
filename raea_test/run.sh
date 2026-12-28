#!/usr/bin/env bash
# Install raea + Mesa software Vulkan (lavapipe) on Ubuntu 24.04 x86_64 and render designere.tsx.
# Usage: bash raea_test/run.sh OUTDIR   (works on GitHub Actions and Harness Cloud; needs sudo or root)
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=${1:-$here/out}; mkdir -p "$out"
SUDO=""; [ "$(id -u)" = 0 ] || SUDO="sudo"
t0=$(date +%s)
export DEBIAN_FRONTEND=noninteractive
echo "[$(date -u +%T)] apt"
# the runner's Azure mirror sometimes trickles; read Ubuntu's archive first (as raea's own CI does)
if [ -f /etc/apt/apt-mirrors.txt ]; then printf 'http://archive.ubuntu.com/ubuntu/\tpriority:1\nhttp://azure.archive.ubuntu.com/ubuntu/\tpriority:2\n' | $SUDO tee /etc/apt/apt-mirrors.txt >/dev/null; fi
timeout 600 $SUDO apt-get update -qq
timeout 900 $SUDO apt-get install -y -qq --no-install-recommends curl ca-certificates ffmpeg mesa-vulkan-drivers libvulkan1 vulkan-tools \
  libasound2t64 libfontconfig1 libxkbcommon0 libxkbcommon-x11-0 libudev1 libegl1 libgl1 libwayland-client0 libx11-6 \
  libxcursor1 libxrandr2 libxi6 xvfb xauth fonts-dejavu-core > /dev/null || { echo "apt failed"; exit 10; }
t1=$(date +%s)
echo "[$(date -u +%T)] install raea"; curl -fsSL https://raea.io/install | RAEA_NO_SKILLS=1 sh || { echo "raea install failed"; exit 11; }
export PATH="$HOME/.local/bin:$PATH"
t2=$(date +%s)
raea --version || true
ldd "$HOME/.raea/bin/raea" | grep "not found" || echo "ldd: all libs found"
nproc; grep -m1 "model name" /proc/cpuinfo
export WGPU_BACKEND=vulkan VK_ICD_FILENAMES=$(ls /usr/share/vulkan/icd.d/lvp_icd*.json | head -1)
echo "ICD: $VK_ICD_FILENAMES"
timeout 60 vulkaninfo --summary 2>&1 | grep -E "deviceName|driverName|apiVersion" || true
cd "$here"
render() {  # $@ = raea args; headless first (a nonzero exit can be just the post-render check), xvfb only if nothing was written
  echo "[$(date -u +%T)] raea $*"; RUST_BACKTRACE=1 RAEA_NO_TREE=1 timeout 600 raea "$@"; local r=$?
  [ "$r" = 0 ] || [ -s "$out/designere_raea.mp4" ] && return 0
  echo "== headless render wrote nothing (rc=$r); retrying under xvfb-run"
  RUST_BACKTRACE=1 RAEA_NO_TREE=1 timeout 600 xvfb-run -a -s "-screen 0 1280x1024x24" raea "$@"
}
t3=$(date +%s)
render render designere.tsx -o "$out/designere_raea.mp4" 2>&1 | tee "$out/render.log"
rc=${PIPESTATUS[0]}
t4=$(date +%s)
[ -s "$out/designere_raea.mp4" ] || { echo "render failed rc=$rc"; tail -60 "$out/render.log"; exit 12; }
render render designere.tsx --at 0,20,45,70,100,149 -o "$out/stills/" > "$out/stills.log" 2>&1 || echo "stills failed (non-fatal)"
timeout 300 raea check "$out/designere_raea.mp4" > "$out/check.log" 2>&1; echo "raea check rc=$?" >> "$out/check.log"; cat "$out/check.log" | tail -40
ffprobe -v error -show_entries stream=codec_name,width,height,r_frame_rate,nb_frames,pix_fmt -of compact "$out/designere_raea.mp4"
{ echo "apt_s=$((t1-t0))"; echo "install_s=$((t2-t1))"; echo "render_s=$((t4-t3))"; echo "cpus=$(nproc)"; grep -m1 "model name" /proc/cpuinfo; raea --version 2>/dev/null; } | tee "$out/timing.txt"
