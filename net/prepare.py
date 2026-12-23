#!/usr/bin/env python3
"""Step 1. Get the photos and the lidar dots ready, once, so that training never waits for the disk.

    python net/prepare.py --data ~/datasets --out ~/datasets/knock_net

Per drive: every photo at half size in grey, every dot in front of the car as the left camera sees it (in metres),
and how fast the car was going. A photo is taken in one instant, but the lidar needs a tenth of a second for its
round, so each dot is first moved to where it was when the photo was taken (the first cause in the README).

The drives are the 37 of roads.txt: 27 to practise on, and the ten of knock/blind_drives_2.txt to be checked on. They may lie in
any folder below --data. The drives of the third blind test stay shut: D2L 4.6.2, test set reuse.
"""
import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

MOST_DOTS = 24000   # per scan; a random choice if there are more
UNIT = 0.0025       # dots are stored in steps of 2.5 mm


def numbers(path):
    lines = (line.split(":", 1) for line in open(path) if ":" in line)
    return {k: np.array(v.split(), float) for k, v in lines if k not in ("calib_time", "corner_dist")}


def calibration(day):
    """KITTI's own: the lens K of the left colour camera, and the turn R and shift t from the lidar to it."""
    cam, velo = numbers(day / "calib_cam_to_cam.txt"), numbers(day / "calib_velo_to_cam.txt")
    level, P = cam["R_rect_00"].reshape(3, 3), cam["P_rect_02"].reshape(3, 4)
    K = P[:, :3]
    return K, level @ velo["R"].reshape(3, 3), level @ velo["T"] + np.linalg.solve(K, P[:, 3])


def at_photo_time(dots, motion):
    """The lidar turns clockwise in 0.1 s and looks straight ahead when the photo is taken. Same as correct_sweep() in C++.

    Only the speed ahead and to the side counts. A car goes where its nose points, so in its own frame it doesn't rise. The GPS unit
    has a number for that as well, measured from the earth, and in narrow streets it can be 7 m/s wrong: knock/falling_car.md."""
    t = -np.arctan2(dots[:, 1], dots[:, 0]) * 0.1 / (2 * np.pi)
    c, s = np.cos(motion[19] * t), np.sin(motion[19] * t)
    x, y, z = dots[:, 0], dots[:, 1], dots[:, 2]
    return np.stack([c * x - s * y, s * x + c * y, z], 1) + np.append(motion[8:10], 0) * t[:, None]


def lost(motions):
    """On how many photos does the GPS unit say that the car climbs or falls, although its nose points somewhere else? More than 1 m/s apart.
    The gyros measure the nose, so they can catch the GPS. Column 24 is how sure the unit is of its speed, and it can be sure and 7 m/s wrong."""
    return int((abs(motions[:, 10] + motions[:, 8] * np.tan(motions[:, 4])) > 1).sum())       # a nose down counts as plus


def half(photo):
    """In grey, at half the size."""
    return np.asarray(photo.convert("L").resize((photo.width // 2, photo.height // 2), Image.BOX))


def half_lens(K, wide, high):
    small = K.copy()
    small[0] *= (wide // 2) / wide
    small[1] *= (high // 2) / high
    small[:2, 2] -= 0.25   # pixel centres: 0 in the big photo is -0.25 in the small one
    return small


def dots_of(scan, motion, R, t):
    """One scan, as the left camera sees it when the photo is taken: metres to the right, down and ahead, and the shine."""
    scan = scan.astype(np.float64)
    far = np.linalg.norm(scan[:, :3], axis=1)
    scan = scan[(scan[:, 0] > 1) & (far > 2.5) & (far < 80)]
    p = at_photo_time(scan[:, :3], motion) @ R.T + t
    # what the camera sees, and some 7 degrees around it, because the view will be turned later
    near_view = (p[:, 2] > 1.5) & (np.abs(p[:, 0]) < p[:, 2] * 1.1) & (np.abs(p[:, 1]) < p[:, 2] * 0.45)
    return p[near_view], scan[near_view, 3]


def prepare(job):
    drive, out = job
    name = drive.name.removesuffix("_sync")
    if (out / f"{name}.json").exists():
        return name, 0, 0
    K, R, t = calibration(drive.parent)
    scans = sorted((drive / "velodyne_points/data").glob("*.bin"))
    frames = [s.stem for s in scans if (drive / f"image_02/data/{s.stem}.png").exists()]
    wide, high = Image.open(drive / f"image_02/data/{frames[0]}.png").size
    size = (wide // 2, high // 2)
    photos = np.lib.format.open_memmap(out / f"{name}.photos.part.npy", "w+", np.uint8, (len(frames), size[1], size[0]))
    dots = np.lib.format.open_memmap(out / f"{name}.dots.part.npy", "w+", np.int16, (len(frames), MOST_DOTS, 4))
    count, speed, rng = [], [], np.random.default_rng(0)
    motions = np.array([np.loadtxt(drive / f"oxts/data/{frame}.txt") for frame in frames])
    for i, frame in enumerate(frames):
        photos[i] = half(Image.open(drive / f"image_02/data/{frame}.png"))
        p, shine = dots_of(np.fromfile(drive / f"velodyne_points/data/{frame}.bin", np.float32).reshape(-1, 4), motions[i], R, t)
        if len(p) > MOST_DOTS:
            keep = np.sort(rng.choice(len(p), MOST_DOTS, replace=False))
            p, shine = p[keep], shine[keep]
        dots[i, :len(p), :3] = np.round(p / UNIT)
        dots[i, :len(p), 3] = np.round(shine * 255)
        count.append(len(p))
        speed.append(float(np.linalg.norm(motions[i, 8:10])))
    del photos, dots
    for kind in ("photos", "dots"):
        (out / f"{name}.{kind}.part.npy").rename(out / f"{name}.{kind}.npy")
    (out / f"{name}.json").write_text(json.dumps({"name": name, "frames": frames, "K": half_lens(K, wide, high).tolist(), "count": count, "speed": speed}))
    return name, len(frames), lost(motions)


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--data", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--jobs", type=int, default=5)
    a = a.parse_args()
    here = Path(__file__).resolve().parent
    names, unseen = (here / "roads.txt").read_text().split(), (here.parent / "knock/blind_drives_3.txt").read_text().split()
    assert not set(names) & set(unseen)
    found = {d.name.removesuffix("_sync"): d for deep in ("*/*_sync", "*/*/*_sync") for d in a.data.glob(deep)}
    if missing := [n for n in names if n not in found]:
        raise SystemExit(f"{len(missing)} of {len(names)} drives are not below {a.data}. To get them:\n    monitor/scripts/get_kitti_partial.py {a.data}/kitti {' '.join(missing)}")
    drives = [found[n] for n in names]
    a.out.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(a.jobs) as pool:
        for name, n, wrong in pool.map(prepare, [(d, a.out) for d in drives]):
            print(name, n, f"photos. On {wrong} of them the GPS unit has the car climb or fall where its nose doesn't point. See knock/falling_car.md" if wrong else "photos", flush=True)
