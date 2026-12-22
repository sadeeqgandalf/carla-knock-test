#!/usr/bin/env bash
# Photos for the other experiments. The lidar does not care about light, weather or a knocked camera, so every
# set of photos here is taken from the same spots as the main experiment and shares its laser sweeps.
#   films    a photo every metre, played at 24 a second, is a car doing 86 km/h
#   knocks   the camera itself is turned half-way down the street; the calibration files stay as they were
#   weather  the same streets at night and in heavy rain
set -uo pipefail
cd "$(dirname "$0")/.."
data=${1:-$HOME/datasets/carla_knock}
rec() { echo "== $*"; .venv/bin/python knock/record.py "$@" || echo "FAILED: $*"; }

film="--out $data/film --town Town02 --start 10 --frames 480 --spacing 1"
rec photos $film
rec sweeps $film --speeds 86
rec photos $film --knock 0.35,-0.90,0.25 --knock-from 240 --name Knocked

# Knock directions: random, from a fixed seed, so that none was chosen for effect.
mapfile -t axes < <(.venv/bin/python - <<'PY'
import numpy as np
rng = np.random.default_rng(2026)
for size in (0.5, 1.0):
    for town in range(5):
        v = rng.normal(size=3)
        print(",".join(f"{x:.4f}" for x in size * v / np.linalg.norm(v)))
PY
)
i=0
for size in 0.5 1.0; do
    for street in Town01:0 Town02:12 Town03:0 Town04:1 Town05:1; do
        rec photos --out "$data/${street%:*}" --town "${street%:*}" --start "${street#*:}" --frames 240 --knock="${axes[$i]}" --knock-from 120 --name "Knock$size"
        i=$((i + 1))
    done
done
for weather in ClearNight HardRainNoon; do
    for street in Town01:0 Town02:12 Town03:0 Town04:1 Town05:1; do
        rec photos --out "$data/${street%:*}" --town "${street%:*}" --start "${street#*:}" --frames 240 --weather "$weather"
    done
done
