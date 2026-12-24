#!/bin/bash
# farm contract: build.sh (cwd = project). Compiles the renderer and precomputes the 2D-overlay anchors.
set -euo pipefail
mkdir -p bin
g++ -std=c++20 -O3 -march=native -ffast-math -fopenmp src/ev.cpp -o bin/ev
NF=$(wc -l < drive.txt)
./bin/ev "${WIDTH:-1080}" "${HEIGHT:-1920}" 0 "$NF" anchors > anchors.jsonl
echo "built; anchors: $(wc -l < anchors.jsonl) frames"
