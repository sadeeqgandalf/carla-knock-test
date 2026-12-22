#!/usr/bin/env python3
"""Run the monitor (cdm) over the recordings and write one CSV per run.

    knock/measure.py studied --data ~/datasets/kitti_raw   --out results/studied   the clue: does the false reading grow with speed?
    knock/measure.py causes  --data ~/datasets/carla_knock --out results/carla     what makes a healthy camera read as knocked?
    knock/measure.py dev     --data ~/datasets/kitti_raw   --out results/dev       the two open settings on twelve known real drives
    knock/choose_settings.py results/carla results/dev                             writes knock/new_settings.txt
    knock/measure.py fixed   --data ~/datasets/carla_knock --out results/carla     new settings on a parked car, real knocks, night and rain
    knock/measure.py kitti   --data ~/datasets/kitti_fresh --out results/blind --drives $(cat knock/blind_drives.txt)

"New settings" are the contents of knock/new_settings.txt. Runs that already have a CSV are skipped, so this can be
stopped and started again.
"""
import argparse
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CDM = ROOT / "monitor/build/cdm"
TOWNS = ["Town01", "Town02", "Town03", "Town04", "Town05"]
SPEEDS = [0, 30, 60, 90, 120]
DEV = ["2011_09_26_drive_0005", "2011_09_26_drive_0015", "2011_09_26_drive_0079"]  # the drives calib-drift-monitor was developed on
STUDIED = [f"2011_09_26_drive_{n}" for n in ("0009", "0011", "0013", "0018", "0027", "0056")] + \
          ["2011_09_28_drive_0002", "2011_09_29_drive_0026", "2011_09_30_drive_0016"]  # the drives it was tested on; looked at since, so they can teach but no longer test


def run(*args, out):
    if out.exists():
        return
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_suffix(".part")
    subprocess.run([CDM, *map(str, args), "--out", part], check=True, stdout=subprocess.DEVNULL)
    part.rename(out)
    print(out, flush=True)


def new_settings():
    return (ROOT / "knock/new_settings.txt").read_text().split()


def kitti_drive(data, name):
    return ["--drive", data / name.split("_drive_")[0] / f"{name}_sync"]


def photos_of(data, town, name):
    folder = data / town / "photos" / name
    return folder.exists() and len(list(folder.glob("*.png"))) == 240


def causes(data, out, towns):
    for town in towns:
        if not (photos_of(data, town, "ClearNoon") and len(list((data / town / "sweeps/120kmh").glob("*.bin"))) == 240):
            print(f"{town}: not recorded yet")
            continue
        drive = lambda kmh: ["--drive", data / town / f"ClearNoon--{kmh:03d}kmh_sync", "--stride", 1]  # the photos are 4 m apart already
        healthy = ["--levels", 0, "--trials", 1]
        # 1. The turning sweep: the same photos at five speeds, as recorded and corrected.
        for kmh in SPEEDS:
            for sweep in ("off", "cw"):
                run("inject", *drive(kmh), *healthy, "--sweep", sweep, out=out / f"speed/{town}_{kmh:03d}_{sweep}.csv")
        # 2. The gap between lidar rings: outline on the last beam that hit, or half-way to the one that missed.
        #    Known errors as well, to see that a real knock is still found.
        for place in ("hit", "boundary"):
            run("inject", *drive(60), "--levels", "0,0.5,0.75,1", "--trials", 1, "--sweep", "cw", "--place", place, out=out / f"place/{town}_{place}.csv")


def studied(data, out):
    for drive in STUDIED:
        for sweep in ("off", "cw", "ccw"):
            run("inject", *kitti_drive(data, drive), "--levels", 0, "--trials", 1, "--sweep", sweep, out=out / sweep / f"{drive}.csv")


def dev(data, out):
    for drive in DEV + STUDIED:
        for place in ("hit", "boundary"):
            run("inject", *kitti_drive(data, drive), "--sweep", "cw", "--min-travel", 1, "--place", place,
                "--levels", "0,0.5,0.75,1", "--trials", 2, out=out / f"{place}_{drive}.csv")


def fixed(data, out, towns):
    for town in towns:
        # 3. Too few different places in the window, with the first two causes dealt with. One place is a parked car.
        for places in (1, 3, 5, 10, 25):
            run("inject", "--drive", data / town / "ClearNoon--000kmh_sync", *new_settings(), "--stride", 1, "--min-travel", 0, "--levels", 0, "--trials", 1,
                "--window", places, "--hop", 5, out=out / f"parked/{town}_{places:02d}.csv")
        # The camera itself turned, and other light and weather.
        for photos in ("ClearNoon", "Knock0.5", "Knock1.0", "ClearNight", "HardRainNoon"):
            if photos_of(data, town, photos):
                for name, settings in (("old", []), ("new", new_settings())):
                    run("monitor", "--drive", data / town / f"{photos}--060kmh_sync", *settings, "--stride", 1, "--min-travel", 0, out=out / f"photos/{name}_{town}_{photos}.csv")
            else:
                print(f"{town} {photos}: not recorded yet")


def kitti(data, out, drives):
    """The published settings and the new ones on the same drives, run exactly as a user would run them."""
    out.mkdir(parents=True, exist_ok=True)
    (out / "new_settings.txt").write_text((ROOT / "knock/new_settings.txt").read_text())
    known = out / "frames.json"
    frames = json.loads(known.read_text()) if known.exists() else {}
    for drive in drives:
        folder = kitti_drive(data, drive)
        frames[drive] = len(list((folder[1] / "velodyne_points/data").glob("*.bin")))
        known.write_text(json.dumps(frames, indent=1, sort_keys=True) + "\n")
        for name, settings in (("old", []), ("new", new_settings())):
            run("monitor", *folder, *settings, out=out / f"{name}_{drive}.csv")
            run("inject", *folder, *settings, "--levels", "0,0.5,0.75,1", "--trials", 1, out=out / f"{name}_errors_{drive}.csv")
            for deg in (0.5, 1):  # knocked half-way, in a random direction seeded by the drive's own number
                run("monitor", *folder, *settings, "--knock-deg", deg, "--seed", int(drive[-4:]), out=out / f"{name}_knock{deg}_{drive}.csv")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["studied", "causes", "dev", "fixed", "kitti"])
    ap.add_argument("--data", type=lambda s: Path(s).expanduser(), required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--towns", nargs="*", default=TOWNS)
    ap.add_argument("--drives", nargs="*", default=[])
    a = ap.parse_args()
    if a.what in ("studied", "dev"):
        {"studied": studied, "dev": dev}[a.what](a.data, a.out)
    elif a.what == "kitti":
        kitti(a.data, a.out, a.drives)
    else:
        {"causes": causes, "fixed": fixed}[a.what](a.data, a.out, a.towns)
