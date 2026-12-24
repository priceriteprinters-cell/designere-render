#!/bin/bash
# farm/render_shard.sh PROJECT FIRST COUNT OUT.mp4
# Calls the project's render_range.sh (cwd = project) and checks that the chunk holds exactly COUNT frames.
set -euo pipefail
P="$1"; FIRST="$2"; COUNT="$3"; OUT="$4"
T0=$(date +%s)
( cd "$P" && bash render_range.sh "$FIRST" "$COUNT" "$OUT" )
N=$(ffprobe -v error -count_packets -select_streams v:0 -show_entries stream=nb_read_packets -of csv=p=0 "$OUT")
echo "chunk $OUT: $N frames (expected $COUNT), $(stat -c %s "$OUT") bytes, $(( $(date +%s) - T0 )) s"
echo "shard $FIRST+$COUNT rendered in $(( $(date +%s) - T0 )) s" >> "$GITHUB_STEP_SUMMARY"
[ "$N" = "$COUNT" ] || { echo "::error::frame count mismatch $N != $COUNT"; exit 1; }
