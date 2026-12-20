#!/usr/bin/env bash
# What each change to the paper's method buys, on the development drives.
#
#   scripts/ablation.sh KITTI_ROOT OUT_DIR
#
# Every variant runs the same experiment: per 7.5 s window, the estimate with
# nothing added, and with 1 degree added about two random axes.
set -euo pipefail

ROOT=${1:?usage: ablation.sh KITTI_ROOT OUT_DIR}
OUT=${2:?usage: ablation.sh KITTI_ROOT OUT_DIR}
CDM=${CDM:-build/cdm}
DRIVES="2011_09_26_drive_0005 2011_09_26_drive_0015 2011_09_26_drive_0079"

run() {
  local name=$1; shift
  mkdir -p "$OUT/$name"
  for drive in $DRIVES; do
    "$CDM" inject --drive "$ROOT/${drive%%_drive_*}/${drive}_sync" --levels 0,1 --trials 2 "$@" \
        --out "$OUT/$name/inject_$drive.csv" > /dev/null
  done
  echo "$name done"
}

run 1_paper              --edges ring --smooth 0 --gamma 0.98 --image-edges plain
run 2_smoothness_test    --edges ring            --gamma 0.98 --image-edges plain
run 3_across_ring_edges                          --gamma 0.98 --image-edges plain
run 4_sharp_map                                               --image-edges plain
run 5_direction_matching
run 6_two_step_search    --wide-gamma 0.98
