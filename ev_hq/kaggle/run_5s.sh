#!/bin/bash
# 5-second EV HQ test on Kaggle 2x T4 (Blender 4.3.2, Cycles OptiX). Prints timings and an upload link.
set -e
cd /kaggle/working
nvidia-smi -L
T0=$(date +%s)
[ -d blender-4.3.2-linux-x64 ] || (wget -q https://download.blender.org/release/Blender4.3/blender-4.3.2-linux-x64.tar.xz && tar xf blender-4.3.2-linux-x64.tar.xz && rm blender-4.3.2-linux-x64.tar.xz)
wget -q -O ev.blend https://raw.githubusercontent.com/priceriteprinters-cell/designere-render/main/ev_hq/sheepit/ev_5s_test.blend
wget -q -O gpu.py https://raw.githubusercontent.com/priceriteprinters-cell/designere-render/main/ev_hq/kaggle/gpu.py
mkdir -p frames
B=./blender-4.3.2-linux-x64/blender
T1=$(date +%s); echo "SETUP_SECONDS=$((T1-T0))"
NG=$(nvidia-smi -L | wc -l); [ "$NG" -lt 1 ] && NG=1
PER=$(( (150 + NG - 1) / NG ))
for g in $(seq 0 $((NG-1))); do
  S=$((1 + g*PER)); E=$((S+PER-1)); [ $E -gt 150 ] && E=150
  CUDA_VISIBLE_DEVICES=$g $B -b ev.blend -Y --python gpu.py -s $S -e $E -a > log_gpu$g.txt 2>&1 &
done
wait
T2=$(date +%s)
N=$(ls frames/*.png | wc -l)
echo "FRAMES=$N RENDER_SECONDS=$((T2-T1)) PER_FRAME_SECONDS=$(python3 -c "print(round(($T2-$T1)*$NG/max($N,1),2))")"
grep -h "devices" log_gpu*.txt | head -2
ffmpeg -y -loglevel error -framerate 30 -start_number 1 -i frames/f_%04d.png -c:v libx264 -crf 8 -preset slow -pix_fmt yuv444p frames_5s.mp4
ls -l frames_5s.mp4
URL=$(curl -s -F reqtype=fileupload -F time=72h -F fileToUpload=@frames_5s.mp4 https://litterbox.catbox.moe/resources/internals/api.php)
echo "UPLOAD_URL=$URL"
