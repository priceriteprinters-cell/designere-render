#!/usr/bin/env bash
# Install raea + Mesa lavapipe (software Vulkan) on ubuntu-24.04 and render frames of designere3d.tsx.
# Usage: bash raea_test/run3d.sh OUTDIR FRAMES SCALE   (FRAMES: comma list for --at; SCALE: 1 or 2 = supersample)
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=${1:?outdir}; frames=${2:?frames}; scale=${3:-1}; mkdir -p "$out/frames"
SUDO=""; [ "$(id -u)" = 0 ] || SUDO="sudo"
export DEBIAN_FRONTEND=noninteractive
t0=$(date +%s); echo "[$(date -u +%T)] apt"
if [ -f /etc/apt/apt-mirrors.txt ]; then printf 'http://archive.ubuntu.com/ubuntu/\tpriority:1\nhttp://azure.archive.ubuntu.com/ubuntu/\tpriority:2\n' | $SUDO tee /etc/apt/apt-mirrors.txt >/dev/null; fi
timeout 600 $SUDO apt-get update -qq
timeout 900 $SUDO apt-get install -y -qq --no-install-recommends curl ca-certificates ffmpeg mesa-vulkan-drivers libvulkan1 vulkan-tools \
  libasound2t64 libfontconfig1 libxkbcommon0 libxkbcommon-x11-0 libudev1 libegl1 libgl1 libwayland-client0 libx11-6 \
  libxcursor1 libxrandr2 libxi6 xvfb xauth fonts-dejavu-core > /dev/null || { echo "apt failed"; exit 10; }
t1=$(date +%s); echo "[$(date -u +%T)] install raea"
ok=0; for i in 1 2 3 4 5 6; do curl -fsSL https://raea.io/install -o /tmp/raea-install.sh && RAEA_NO_SKILLS=1 sh /tmp/raea-install.sh && { ok=1; break; }; echo "install try $i failed; retrying"; sleep $((i*15)); done
[ $ok = 1 ] || { echo "raea install failed"; exit 11; }
export PATH="$HOME/.local/bin:$PATH"; raea --version || true
export WGPU_BACKEND=vulkan VK_ICD_FILENAMES=$(ls /usr/share/vulkan/icd.d/lvp_icd*.json | head -1)
timeout 60 vulkaninfo --summary 2>&1 | grep -E "deviceName|driverName|apiVersion" || true
nproc; grep -m1 "model name" /proc/cpuinfo
cd "$here"
t2=$(date +%s)
echo "[$(date -u +%T)] raea check (scene source)"; timeout 300 raea check designere3d.tsx > "$out/scenecheck.log" 2>&1; echo "rc=$?" >> "$out/scenecheck.log"; tail -30 "$out/scenecheck.log"
t3=$(date +%s)
echo "[$(date -u +%T)] render --at $frames --scale $scale"
RUST_BACKTRACE=1 RAEA_NO_TREE=1 RAEA_FRAME_PURE=0 timeout 3000 raea render designere3d.tsx --at "$frames" --scale "$scale" -o "$out/raw/" \
  --despite all "3D test render; parts float by design" > "$out/render.log" 2>&1 || mkdir -p "$out/raw"
rc=$?; [ -d "$out/raw" ] || mkdir -p "$out/raw"
t4=$(date +%s)
tail -40 "$out/render.log"
# rename sequential outputs to global frame numbers; downscale a supersampled render with lanczos
i=0; IFS=, read -ra FR <<< "$frames"
for n in "${FR[@]}"; do
  src=$(printf "$out/raw/frame-%05d.png" $i); dst=$(printf "$out/frames/f%04d.png" "$n")
  if [ -s "$src" ]; then
    if [ "$scale" != 1 ]; then ffmpeg -v error -y -i "$src" -vf "scale=1080:1920:flags=lanczos" "$dst"; else mv "$src" "$dst"; fi
  else echo "missing frame $n"; fi
  i=$((i+1))
done
rm -rf "$out/raw"
nf=${#FR[@]}; rs=$((t4-t3))
{ echo "apt_s=$((t1-t0))"; echo "install_s=$((t2-t1))"; echo "check_s=$((t3-t2))"; echo "render_s=$rs"; echo "frames=$nf"; echo "scale=$scale";
  echo "s_per_frame=$(python3 -c "print(round($rs/$nf,2))")"; echo "cpus=$(nproc)"; grep -m1 "model name" /proc/cpuinfo; } | tee "$out/timing.txt"
ls "$out/frames" | wc -l
