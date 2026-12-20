#!/usr/bin/env bash
# Download KITTI raw drives and keep only what this project reads:
# the left colour camera (image_02), the Velodyne scans, the calibration files,
# and the GPS/IMU records (oxts), which scripts/motion_breakdown.py uses for speed.
#
#   scripts/get_kitti.sh DEST 2011_09_26_drive_0005 2011_09_29_drive_0026 ...
#
# KITTI raw data is (c) Karlsruhe Institute of Technology and Toyota Technological
# Institute at Chicago, licensed CC BY-NC-SA 3.0. https://www.cvlibs.net/datasets/kitti/
set -euo pipefail

DEST=${1:?usage: get_kitti.sh DEST DRIVE [DRIVE ...]}
shift
BASE=https://s3.eu-central-1.amazonaws.com/avg-kitti/raw_data
mkdir -p "$DEST/.zips"

for drive in "$@"; do
  date=${drive%%_drive_*}
  if [ ! -f "$DEST/$date/calib_velo_to_cam.txt" ]; then
    curl -fsSL --retry 5 -o "$DEST/.zips/${date}_calib.zip" "$BASE/${date}_calib.zip"
    unzip -q -o "$DEST/.zips/${date}_calib.zip" -d "$DEST"
  fi
  out="$DEST/$date/${drive}_sync"
  if [ -f "$out/.complete" ]; then
    echo "$drive: already present"
    continue
  fi
  zip="$DEST/.zips/${drive}_sync.zip"
  echo "$drive: downloading"
  curl -fsSL --retry 8 --retry-delay 5 -C - -o "$zip" "$BASE/$drive/${drive}_sync.zip"
  unzip -q -o "$zip" "*/image_02/data/*" "*/velodyne_points/data/*" "*/oxts/data/*" -d "$DEST"
  touch "$out/.complete"
  rm -f "$zip"
  echo "$drive: $(ls "$out/velodyne_points/data" | wc -l) frames"
done
