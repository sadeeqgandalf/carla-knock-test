#!/usr/bin/env python3
"""One photo and one scan for the page, where the network runs in the visitor's browser: docs/data/live.*

    python net/live.py --drive ~/datasets/kitti_fresh2/2011_09_26/2011_09_26_drive_0106_sync --photo 28 --net RUN/honest.pt --out docs/data

The road is one of the ten the network never practised on. live.json also holds what PyTorch answers for a few knocks,
so that tools/check_live.py can see whether docs/live-worker.js, which does every step again in the browser, says the same.
"""
import argparse
import json
import shutil
from pathlib import Path

import numpy as np
import torch
from PIL import Image

from check import answers
from model import Net
from pairs import HIGH, LENS, UNIT, WIDE, straight
from same import Drive

KNOCKS = [(0, 0, 0), (0, -2, 0), (0, 1, 0), (1.5, 0, 0), (-0.5, 0, 0), (0, 0, 2), (1, -2.5, -1.5)]

if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--drive", type=Path, required=True)
    a.add_argument("--photo", type=int, required=True)
    a.add_argument("--net", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    a = a.parse_args()
    drive = Drive(a.drive)
    photo, dots, half_lens = (x[0].numpy() for x in drive.batch([a.photo]))
    net = Net().cuda().eval()
    net.load_state_dict(torch.load(a.net, weights_only=True))

    # Only the dots the network can see. They never move: a knocked camera takes a different photo, and the car goes on drawing the dots where they always were.
    W = straight(1, "cpu")[0].numpy()
    p = dots[:, :3] * UNIT @ W.T
    u, v = LENS * p[:, 0] / p[:, 2].clip(0.1) + (WIDE - 1) / 2, LENS * p[:, 1] / p[:, 2].clip(0.1) + (HIGH - 1) / 2
    dots = dots[(dots[:, 2] * UNIT > 1) & (p[:, 2] > 1) & (u > -1) & (u < WIDE) & (v > -1) & (v < HIGH)]
    grey = photo[0].astype(np.uint8)
    (a.out / "live.bin").write_bytes(dots[:, :3].round().astype("<i2").tobytes() + dots[:, 3].astype(np.uint8).tobytes() + grey.tobytes())
    big = Image.open(a.drive / f"image_02/data/{drive.names[a.photo]}.png").convert("RGB")
    big.save(a.out / "live.jpg", quality=88)
    office = []
    for knock in KNOCKS:
        found, known = answers(net, drive, [a.photo], knock)
        office.append({"knock": knock, "says": [round(x, 4) for x in found[0].tolist()], "give_or_take": [round(x, 4) for x in torch.linalg.inv(known[0]).diagonal().sqrt().tolist()]})
        print(office[-1])
    (a.out / "live.json").write_text(json.dumps({"drive": a.drive.name.removesuffix("_sync"), "photo": drive.names[a.photo], "dots": len(dots), "unit": UNIT, "small": [grey.shape[1], grey.shape[0]], "large": list(big.size),
                                                 "small_lens": half_lens.round(4).tolist(), "large_lens": drive.K.round(4).tolist(), "office": office}) + "\n")
    shutil.copyfile(Path(__file__).resolve().parent / "knock.int8.onnx", a.out / "knock.int8.onnx")
    print({f.name: f.stat().st_size for f in sorted(a.out.glob("live.*"))})
