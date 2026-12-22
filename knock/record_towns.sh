#!/usr/bin/env bash
# Record the main experiment: one street in each of five towns, photographed every 4 m and swept at five speeds.
# The starts were chosen by rule, not by eye: the lowest-numbered start whose street runs longest without repeating.
set -uo pipefail
cd "$(dirname "$0")/.."
data=${1:-$HOME/datasets/carla_knock}
streets=${2:-Town01:0 Town02:12 Town03:0 Town04:1 Town05:1}
for street in $streets; do
    town=${street%:*} start=${street#*:}
    for step in photos sweeps; do
        echo "== $town $step"
        .venv/bin/python knock/record.py "$step" --out "$data/$town" --town "$town" --start "$start" --frames 240 --speeds 0,30,60,90,120 || echo "FAILED: $town $step"
    done
done
