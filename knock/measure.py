#!/usr/bin/env python3
"""Run the monitor (cdm) over the recordings and write one CSV per run.

    knock/measure.py studied --data ~/datasets/kitti_raw   --out results/studied   the clue: does the false reading grow with speed?
    knock/measure.py causes  --data ~/datasets/carla_knock --out results/carla     what makes a healthy camera read as knocked?
    knock/measure.py dev     --data ~/datasets/kitti_raw   --out results/dev       the two open settings on twelve known real drives
    knock/choose_settings.py place                                                 writes knock/new_settings.txt
    knock/measure.py fixed   --data ~/datasets/carla_knock --out results/carla     new settings on a parked car, real knocks, night and rain
    knock/measure.py kitti   --data ~/datasets/kitti_fresh --out results/blind --drives $(cat knock/blind_drives.txt)

That was the first blind test. It showed two more causes, which the simulator had not, and so there is a second round:

    knock/measure.py surroundings --data ~/datasets --out results/surroundings     how far must an edge stand out? all towns, and the 27 drives seen by now
    knock/choose_settings.py surroundings                                          writes knock/final_settings.txt
    knock/measure.py lasers  --data ~/datasets --out results/lasers                the same without tracing each beam from its own laser
    knock/measure.py large   --data ~/datasets --out results/large                 knocks of 2 to 10 degrees: is anything too large to notice?
    knock/measure.py final   --data ~/datasets/carla_knock --out results/carla     final settings on real knocks, night and rain in the simulator
    knock/measure.py kitti   --data ~/datasets/kitti_fresh2 --out results/blind2 --drives $(cat knock/blind_drives_2.txt) --final
    knock/measure.py why     --data ~/datasets/kitti_fresh2 --out results/why --drives 2011_09_26_drive_0070 2011_09_26_drive_0093

The last one came after the second blind test, to see whether the half-way step causes the false alarms that are left.

"New settings" are the contents of knock/new_settings.txt. Runs that already have a CSV are skipped, so this can be
stopped and started again. --jobs runs several at once; set CDM_THREADS to share the processor between them.
"""
import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CDM = ROOT / "monitor/build/cdm"
TOWNS = ["Town01", "Town02", "Town03", "Town04", "Town05"]
SPEEDS = [0, 30, 60, 90, 120]
DEV = ["2011_09_26_drive_0005", "2011_09_26_drive_0015", "2011_09_26_drive_0079"]  # the drives calib-drift-monitor was developed on
STUDIED = [f"2011_09_26_drive_{n}" for n in ("0009", "0011", "0013", "0018", "0027", "0056")] + \
          ["2011_09_28_drive_0002", "2011_09_29_drive_0026", "2011_09_30_drive_0016"]  # the drives it was tested on; looked at since, so they can teach but no longer test


queue = []  # (command, file) of every run that has no CSV yet


def run(*args, out):
    if not out.exists():
        queue.append(([CDM, *map(str, args)], out))


def work(command, out):
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_suffix(".part")
    subprocess.run([*command, "--out", part], check=True, stdout=subprocess.DEVNULL)
    part.rename(out)
    print(out, flush=True)


def settings(name):
    return (ROOT / f"knock/{name}_settings.txt").read_text().split()


def new_settings():
    return settings("new")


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
                for name, options in (("old", []), ("new", new_settings())):
                    run("monitor", "--drive", data / town / f"{photos}--060kmh_sync", *options, "--stride", 1, "--min-travel", 0, out=out / f"photos/{name}_{town}_{photos}.csv")
            else:
                print(f"{town} {photos}: not recorded yet")


RADII = (15, 0, 30, 8)  # 0 is off
ERRORS = ["--sweep", "cw", "--levels", "0,0.5,0.75,1", "--trials", 1]


def seen_by_now(data):
    """What round two may learn from: the 27 real drives seen so far and the five simulated streets, as (name, options)."""
    fresh = (ROOT / "knock/blind_drives.txt").read_text().split()
    for drive in DEV + STUDIED + fresh:
        yield drive, [*kitti_drive(data / ("kitti_fresh" if drive in fresh else "kitti_raw"), drive), "--min-travel", 1]
    for town in TOWNS:
        yield town, ["--drive", data / "carla_knock" / town / "ClearNoon--060kmh_sync", "--stride", 1]


def surroundings(data, out):
    """An edge counts only for how far it stands out within so many pixels. The same windows and errors for each radius."""
    for radius in RADII:
        for name, options in seen_by_now(data):
            run("inject", *options, *ERRORS, "--place", "beam", "--surroundings", radius, out=out / f"{radius:02d}_{name}.csv")


def lasers(data, out):
    """What tracing each beam from its own laser adds: the final settings without it. And where the lasers sit, from one scan of each recording."""
    chosen = settings("final")
    for name, options in seen_by_now(data):
        run("lasers", *options[:2], out=out / f"heights/{name}.csv")
        run("inject", *options, *ERRORS, "--place", "boundary", "--surroundings", chosen[chosen.index("--surroundings") + 1], out=out / f"{name}.csv")


def large(data, out):
    """Knocks far larger than the ones the settings were chosen on. They must not slip through."""
    for name, options in seen_by_now(data):
        if name.startswith("2011"):
            for version, chosen in (("old", []), ("final", settings("final"))):
                run("inject", *options[:2], *chosen, "--levels", "2,3,5,10", "--trials", 1, out=out / f"{version}_{name}.csv")


def final(data, out, towns):
    """The camera itself turned, and other light and weather, with the final settings."""
    for town in towns:
        for photos in ("ClearNoon", "Knock0.5", "Knock1.0", "ClearNight", "HardRainNoon"):
            run("monitor", "--drive", data / town / f"{photos}--060kmh_sync", *settings("final"), "--stride", 1, "--min-travel", 0, out=out / f"photos/final_{town}_{photos}.csv")


def why(data, out, drives):
    """After the second blind test, to explain its false alarms and nothing else: the same without the half-way step."""
    options = settings("final")
    options[options.index("--place") + 1] = "hit"
    for drive in drives:
        run("monitor", *kitti_drive(data, drive), *options, out=out / f"hit_{drive}.csv")


def kitti(data, out, drives, final):
    """The first monitor's settings and the new ones on the same drives, run exactly as a user would run them."""
    out.mkdir(parents=True, exist_ok=True)
    versions = {"old": [], "new": settings("new"), **({"final": settings("final")} if final else {})}
    for name in list(versions)[1:]:
        (out / f"{name}_settings.txt").write_text((ROOT / f"knock/{name}_settings.txt").read_text())
    known = out / "frames.json"
    frames = json.loads(known.read_text()) if known.exists() else {}
    for drive in drives:
        folder = kitti_drive(data, drive)
        frames[drive] = len(list((folder[1] / "velodyne_points/data").glob("*.bin")))
        known.write_text(json.dumps(frames, indent=1, sort_keys=True) + "\n")
        for name, options in versions.items():
            run("monitor", *folder, *options, out=out / f"{name}_{drive}.csv")
            run("inject", *folder, *options, "--levels", "0,0.5,0.75,1" + (",3" if final else ""), "--trials", 1, out=out / f"{name}_errors_{drive}.csv")
            for deg in (0.5, 1):  # knocked half-way, in a random direction seeded by the drive's own number
                run("monitor", *folder, *options, "--knock-deg", deg, "--seed", int(drive[-4:]), out=out / f"{name}_knock{deg}_{drive}.csv")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["studied", "causes", "dev", "fixed", "kitti", "surroundings", "lasers", "large", "final", "why"])
    ap.add_argument("--data", type=lambda s: Path(s).expanduser(), required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--towns", nargs="*", default=TOWNS)
    ap.add_argument("--drives", nargs="*", default=[])
    ap.add_argument("--final", action="store_true", help="run knock/final_settings.txt as well")
    ap.add_argument("--jobs", type=int, default=1)
    a = ap.parse_args()
    if a.what in ("causes", "fixed", "final"):
        {"causes": causes, "fixed": fixed, "final": final}[a.what](a.data, a.out, a.towns)
    elif a.what == "kitti":
        kitti(a.data, a.out, a.drives, a.final)
    elif a.what == "why":
        why(a.data, a.out, a.drives)
    else:
        {"studied": studied, "dev": dev, "surroundings": surroundings, "lasers": lasers, "large": large}[a.what](a.data, a.out)
    with ThreadPoolExecutor(a.jobs) as pool:
        for done in [pool.submit(work, *one) for one in queue]:
            done.result()
