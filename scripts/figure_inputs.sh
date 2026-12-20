#!/usr/bin/env bash
# Produce the inputs for the two README figures that do not come from evaluate.sh:
# the overlay pictures and the score-against-rotation curves on drive 0015.
#
#   scripts/figure_inputs.sh KITTI_ROOT OUT_DIR
set -euo pipefail

ROOT=${1:?usage: figure_inputs.sh KITTI_ROOT OUT_DIR}
OUT=${2:?usage: figure_inputs.sh KITTI_ROOT OUT_DIR}
CDM=${CDM:-build/cdm}
DAY="$ROOT/2011_09_26"
mkdir -p "$OUT/overlay" "$OUT/reach"

"$CDM" overlay --drive "$DAY/2011_09_26_drive_0005_sync" --frame 40 --out "$OUT/overlay/correct.png"
"$CDM" overlay --drive "$DAY/2011_09_26_drive_0005_sync" --frame 40 --offset 0,1.5,0 --out "$OUT/overlay/knocked.png"

# One 7.5 s window of drive 0015 (frames 105 to 177), swept 4 degrees either way.
ROT="-4,-3.5,-3,-2.5,-2,-1.75,-1.5,-1.25,-1,-0.75,-0.5,-0.35,-0.25,-0.15,-0.1,-0.05,0,0.05,0.1,0.15,0.25,0.35,0.5,0.75,1,1.25,1.5,1.75,2,2.5,3,3.5,4"
WINDOW="--drive $DAY/2011_09_26_drive_0015_sync --first 105 --max-frames 25 --window 25 --hop 25 --rot $ROT"
"$CDM" sweep $WINDOW --gamma 0.98 --image-edges plain --out "$OUT/reach/sweep_wide.csv"
"$CDM" sweep $WINDOW --out "$OUT/reach/sweep_sharp.csv"
