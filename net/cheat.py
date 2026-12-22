#!/usr/bin/env python3
"""Step 6b. Try to catch it cheating.

    python net/cheat.py --roads ~/datasets/knock_net --net ~/datasets/knock_net/runs/third/honest.pt --out results/net/cheat_third.csv

A network can score well for the wrong reason. So take away what it should need, one thing at a time, on roads it never
practised on, and see whether it still knows the answer. Every network gets the same tests, however it practised:

    everything      the photo turned, as in a car. Now it should know.
    black photo     and the dots turned. If it still knows, it reads the turn off the lidar's rings.
    wrong photo     a photo of another road. Nothing fits, so it should say that it has no idea. Once with that photo
                    turned, once with the dots turned.
    no dots         and the photo turned. If it still knows, it reads the turn off the photo alone, from the horizon perhaps.

A black photo with the *photo* turned, or no dots with the *dots* turned, would prove nothing: the turn isn't in the
picture any more, and no network could know it. (Our first version of this test did just that with networks 2 and 3.)

Our first network practised with turned dots instead of a turned photo. It read 45% of an up-down turn off a black photo:
the lidar's rings are level on every road, and they had turned along. In a car they never do.
"""
import argparse
import csv
from pathlib import Path

import numpy as np
import torch

from model import Net, add_up
from pairs import Roads, example, random_knock, send, straight
from train import split

AXES = ("up-down", "sideways", "tilt")
TESTS = (("everything", "photo"), ("everything", "dots"), ("black photo", "dots"), ("wrong photo", "photo"), ("wrong photo", "dots"), ("no dots", "photo"))

if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--roads", type=Path, required=True)
    a.add_argument("--net", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--photos", type=int, default=600)
    a = a.parse_args()
    net = Net().cuda().eval()
    net.load_state_dict(torch.load(a.net, weights_only=True))
    roads = Roads(a.roads, split(a.roads)[1])
    which = torch.randperm(len(roads), generator=torch.Generator().manual_seed(7))[:a.photos].tolist()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", newline="") as f, torch.no_grad():
        lines = csv.writer(f)
        lines.writerow(["shown", "turned", *(f"{k}_{x}" for k in ("true", "says", "give_or_take") for x in ("rx", "ry", "rz"))])
        for shown, turned in TESTS:
            torch.manual_seed(7)                                       # the same knocks every time
            rows = []
            for i in range(0, a.photos, 20):
                photo, dots, K = send(roads.batch(which[i:i + 20]))
                n = len(photo)
                if shown == "wrong photo":                             # swapped first and turned afterwards, so the turn is really in the picture
                    photo, K = photo.roll(1, 0), K.roll(1, 0)
                photo, dots, _, truth = example((photo, dots, K), straight(n), random_knock(n), practice=False, turned=turned)
                photo = torch.zeros_like(photo) if shown == "black photo" else photo
                dots = torch.zeros_like(dots) if shown == "no dots" else dots
                slide, log_var, _ = net(photo, dots)
                answer, info = add_up(slide, log_var, net.log_share)
                width = torch.linalg.inv(info).diagonal(dim1=1, dim2=2).sqrt()
                rows += torch.cat([-truth, -answer, width], 1).tolist()     # the camera's own turn, as in cdm --knock
            lines.writerows([shown, turned, *(f"{x:.3f}" for x in r)] for r in rows)
            r = np.array(rows)
            reads = [100 * np.polyfit(r[:, k], r[:, k + 3], 1)[0] for k in range(3)]
            print(f"{shown:12s} {turned:5s} turned: it reads " + ", ".join(f"{x:.0f}% of the {name}" for x, name in zip(reads, AXES)) +
                  f"; off by {np.median(np.linalg.norm(r[:, 3:6] - r[:, :3], axis=1)):.2f} deg, says give or take {np.median(np.linalg.norm(r[:, 6:], axis=1)):.1f}", flush=True)
