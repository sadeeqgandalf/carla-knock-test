#!/usr/bin/env bash
# The page's two films, the README's moving picture, and the monitor's readings along the knocked drive.
#   tools/make_films.sh [DATA]
set -euo pipefail
cd "$(dirname "$0")/.."
film=${1:-$HOME/datasets/carla_knock}/film
py=.venv/bin/python
$py tools/film.py --drive "$film/ClearNoon--086kmh_sync" --show stacked --first 58 --last 178 --fps 12 --dot 3 --above -1.3 --crf 28 --out docs/film/speed.mp4
$py tools/film.py --drive "$film/ClearNoon--086kmh_sync" --show beside --crop 700,40,500,300 --scale 0.9 --first 78 --last 122 --fps 12 --above -1.3 --out docs/film/speed.gif
$py tools/film.py --drive "$film/Knocked--086kmh_sync" --show corrected --scale 1 --above -1.3 --crf 28 --out docs/film/knock.mp4
$py tools/export_story.py knock --drive "$film/Knocked--086kmh_sync"
