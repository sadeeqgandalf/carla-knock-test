#!/usr/bin/env python3
"""The page's opening scene and its first chart: one KITTI frame, and the reading of every window against speed.

    tools/export_page_data.py --kitti ~/datasets/kitti_raw --drive 2011_09_26_drive_0056 --frame 120
"""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "data"
TURN_S = 0.1  # one lidar turn


def key_values(path):
    out = {}
    for line in Path(path).read_text().splitlines():
        k, _, v = line.partition(":")
        try:
            out[k] = np.array([float(x) for x in v.split()])
        except ValueError:
            pass
    return out


def export_scene(root, drive, frame):
    date = drive.split("_drive_")[0]
    velo, cam = key_values(root / date / "calib_velo_to_cam.txt"), key_values(root / date / "calib_cam_to_cam.txt")
    folder = root / date / f"{drive}_sync"
    name = f"{frame:010d}"
    image = Image.open(folder / "image_02/data" / f"{name}.png").convert("RGB")
    points = np.fromfile(folder / "velodyne_points/data" / f"{name}.bin", np.float32).reshape(-1, 4)[:, :3]
    oxts = [float(x) for x in (folder / "oxts/data" / f"{name}.txt").read_text().split()]
    speed, yaw_rate = oxts[8], oxts[19]

    # Undo the motion of the real drive, so that the page's speed slider starts from a car standing still.
    t = -np.arctan2(points[:, 1], points[:, 0]) * TURN_S / (2 * np.pi)
    c, s = np.cos(yaw_rate * t), np.sin(yaw_rate * t)
    still = np.stack([c * points[:, 0] - s * points[:, 1] + speed * t, s * points[:, 0] + c * points[:, 1], points[:, 2]], 1)

    R, T = velo["R"].reshape(3, 3), velo["T"]
    depth = still @ R[2] + T[2]
    keep = (depth > 1.5) & (np.abs(np.arctan2(still[:, 1], still[:, 0])) < np.radians(52)) & (np.linalg.norm(still, axis=1) < 85)
    still = still[keep]
    np.round(still * 100).astype("<i2").tofile(OUT / "scene.bin")  # centimetres
    image.save(OUT / "scene.jpg", quality=90, subsampling=0)
    json.dump({"drive": drive, "frame": frame, "width": image.width, "height": image.height, "points": len(still),
               "speed_kmh": round(speed * 3.6, 1), "R": R.ravel().tolist(), "T": T.tolist(),
               "R_rect": cam["R_rect_00"].tolist(), "P": cam["P_rect_02"].tolist(), "turn_s": TURN_S}, open(OUT / "scene.json", "w"))
    print(f"scene: {len(still)} points, the car was doing {speed * 3.6:.0f} km/h")


def export_windows():
    motion = ROOT / "monitor/results/test/window_motion.csv"
    travelled = {(r["drive"], int(r["first_frame"])): float(r["metres_travelled"]) for r in csv.DictReader(open(motion))}
    rows = {}
    for mode in ("off", "cw", "ccw"):
        for path in sorted((ROOT / "results/studied" / mode).glob("*.csv")):
            drive = path.stem
            for r in csv.DictReader(open(path)):
                key = (drive, int(float(r["first_frame"])))
                row = rows.setdefault(key, {"drive": drive, "kmh": round(travelled[key] / 7.3 * 3.6, 1)})
                row[mode] = [round(float(r["cor_ry"]), 3), round(float(r["estimate_deg"]), 3)]
    json.dump(list(rows.values()), open(OUT / "windows.json", "w"))
    print(f"windows: {len(rows)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kitti", type=lambda s: Path(s).expanduser(), required=True)
    ap.add_argument("--drive", required=True)
    ap.add_argument("--frame", type=int, required=True)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    export_scene(a.kitti, a.drive, a.frame)
    export_windows()


main()
