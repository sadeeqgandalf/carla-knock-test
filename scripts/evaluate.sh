#!/usr/bin/env bash
# Run the evaluation that the README reports.
#
#   scripts/evaluate.sh KITTI_ROOT OUT_DIR [dev|test]
#
# For every drive in the chosen split, with the default settings:
#   1. inject:  known rotation errors added to KITTI's calibration, per 7.5 s window
#   2. monitor: the drive replayed with nothing changed (any alarm is a false alarm)
#   3. monitor: the drive replayed with the camera knocked half-way through
#
# The development drives were used to choose the settings. The test drives were
# not run until the settings were frozen.
set -euo pipefail

ROOT=${1:?usage: evaluate.sh KITTI_ROOT OUT_DIR [dev|test]}
OUT=${2:?usage: evaluate.sh KITTI_ROOT OUT_DIR [dev|test]}
SPLIT=${3:-test}
CDM=${CDM:-build/cdm}

DEV="2011_09_26_drive_0005 2011_09_26_drive_0015 2011_09_26_drive_0079"
TEST="2011_09_26_drive_0009 2011_09_26_drive_0011 2011_09_26_drive_0013 2011_09_26_drive_0018
      2011_09_26_drive_0027 2011_09_26_drive_0056 2011_09_28_drive_0002 2011_09_29_drive_0026
      2011_09_30_drive_0016"
case "$SPLIT" in
  dev) DRIVES=$DEV ;;
  test) DRIVES=$TEST ;;
  *) echo "split must be dev or test" >&2; exit 2 ;;
esac

mkdir -p "$OUT/$SPLIT"
SUMMARY="$OUT/$SPLIT/monitor_runs.csv"
echo "drive,frames,knock_deg,knock_frame,first_alarm_frame,checks_before_knock,bad_checks_before_knock,last_estimate_deg" > "$SUMMARY"

for drive in $DRIVES; do
  dir="$ROOT/${drive%%_drive_*}/${drive}_sync"
  echo "== $drive"
  "$CDM" inject --drive "$dir" --levels 0,0.25,0.5,0.75,1,1.5,2 --trials 2 --out "$OUT/$SPLIT/inject_$drive.csv"
  "$CDM" monitor --drive "$dir" --out "$OUT/$SPLIT/monitor_${drive}_clean.csv" | grep '^RESULT,' | cut -d, -f2- >> "$SUMMARY"
  for knock in 0.5 1.0; do
    for seed in 1 2; do
      "$CDM" monitor --drive "$dir" --knock-deg $knock --seed $seed \
          --out "$OUT/$SPLIT/monitor_${drive}_knock${knock}_seed${seed}.csv" | grep '^RESULT,' | cut -d, -f2- >> "$SUMMARY"
    done
  done
done
echo "done: $OUT/$SPLIT"
