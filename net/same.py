#!/usr/bin/env python3
"""Step 8. Does the C++ program in the car say the same as PyTorch in the office?

    monitor/build/cdm network --drive DRIVE --net DEPLOY/net.int8.onnx --sweep cw --min-travel 1 --out checks.csv --photos photos.csv
    python net/same.py --drive DRIVE --net RUN/honest.pt --photos photos.csv

Everything is compared at once: reading and halving the photo, moving and drawing the dots, the network, and adding up.
A difference anywhere shows here, and the first time single answers were 0.1 degrees apart. Two reasons, both in the
office. For practice, prepare.py keeps 24,000 dots of each scan and rounds them to 2.5 mm, to save disk space; here
the drive is read afresh. And check.py let the graphics card calculate in 16 bits, which is fine for practice but moved
an answer by 0.08 degrees. In 32 bits the two agree to a thousandth of a degree.
"""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
import torch
from PIL import Image

from check import answers
from model import Net
from pairs import UNIT
from prepare import calibration, dots_of, half, half_lens


class Drive:
    """One raw drive, frame by frame, as the network wants it. Stands in for pairs.Roads."""

    def __init__(self, folder):
        self.folder, self.names = folder, [p.stem for p in sorted((folder / "velodyne_points/data").glob("*.bin")) if (folder / f"image_02/data/{p.stem}.png").exists()]
        self.K, self.R, self.t = calibration(folder.parent)

    def batch(self, which):
        photos, dots, lens = [], [], None
        for name in (self.names[i] for i in which):
            photo = Image.open(self.folder / f"image_02/data/{name}.png")
            lens = half_lens(self.K, *photo.size)
            photos.append(half(photo))
            scan = np.fromfile(self.folder / f"velodyne_points/data/{name}.bin", np.float32).reshape(-1, 4)
            p, shine = dots_of(scan, np.loadtxt(self.folder / f"oxts/data/{name}.txt"), self.R, self.t)
            dots.append(np.concatenate([p / UNIT, np.round(shine * 255)[:, None]], 1).astype(np.float32))
        most = max(map(len, dots))
        dots = np.stack([np.pad(d, ((0, most - len(d)), (0, 0))) for d in dots])
        return torch.from_numpy(np.stack(photos)[:, None]), torch.from_numpy(dots), torch.from_numpy(np.stack([lens] * len(photos)).astype(np.float32))


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--drive", type=Path, required=True)
    a.add_argument("--net", type=Path, required=True)
    a.add_argument("--photos", type=Path, required=True)
    a.add_argument("--knock", type=lambda s: tuple(map(float, s.split(","))), default=(0, 0, 0), help="as given to cdm network")
    a.add_argument("--knock-frame", type=int, default=0)
    a.add_argument("--out", type=Path, help="a JSON file; the result goes in under this drive and this name")
    a.add_argument("--name", default="int8")
    a.add_argument("--file", type=Path, help="the file the car ran; its size is noted too")
    a = a.parse_args()
    net = Net().cuda().eval()
    net.load_state_dict(torch.load(a.net, weights_only=True))
    rows, drive = list(csv.DictReader(open(a.photos))), Drive(a.drive)
    frames = [int(r["frame"]) for r in rows]
    car = np.array([[float(r[k]) for k in ("rx", "ry", "rz")] for r in rows])
    car_known = np.array([[float(r[k]) for k in ("known_xx", "known_yy", "known_zz")] for r in rows])
    office, office_known = [], []
    for knock, some in (((0, 0, 0), [f for f in frames if f < a.knock_frame]), (a.knock, [f for f in frames if f >= a.knock_frame])):
        if some:
            f, k = answers(net, drive, some, knock)
            office.append(f.cpu().numpy())
            office_known.append(k.diagonal(dim1=1, dim2=2).cpu().numpy())
    office, office_known = np.concatenate(office), np.concatenate(office_known)
    off, unsure = np.linalg.norm(car - office, axis=1), np.linalg.norm(1 / np.sqrt(office_known), axis=1)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        every = json.loads(a.out.read_text()) if a.out.exists() else {"drives": {}}
        every["drives"].setdefault(a.drive.name.removesuffix("_sync"), {})[a.name] = {"photos": len(rows), "typical_deg": round(float(np.median(off)), 5), "nine_in_ten_deg": round(float(np.quantile(off, 0.9)), 5),
                                                                            "most_deg": round(float(off.max()), 5), "give_or_take_deg": round(float(np.median(unsure)), 3)}
        if a.file:
            every.setdefault("bytes", {})[a.name] = a.file.stat().st_size
        a.out.write_text(json.dumps(every, indent=1, sort_keys=True) + "\n")
    print(f"{len(rows)} photos. Between the car and the office: typically {np.median(off):.4f} deg, nine in ten under {np.quantile(off, 0.9):.4f}, never more than {off.max():.4f}. "
          f"The network itself says give or take {np.median(unsure):.2f}. How sure it is differs by {100 * np.median(np.abs(car_known / office_known - 1)):.1f}%.")
