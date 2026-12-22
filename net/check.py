#!/usr/bin/env python3
"""Step 6. The exam: the network does the monitor's job, on whole roads it never practised on.

    python net/check.py --roads ~/datasets/knock_net --net ~/datasets/knock_net/runs/second/net.pt --out results/net/exam_second.csv

The same scenes and the same checks as the rules get: a scene counts once the car has moved a metre, a check looks at
the last 25 scenes, and there is a new check every five. One photo gives a rough answer. Adding up 25 of them, each
weighted by how sure it is, gives a fine one (the same sum as in model.py, over time instead of over patches).

A knocked camera takes a different photo, and the car still draws the dots where they always were. So the photo has to
turn here, not the dots. Our first exam turned the dots (--turn dots), and that helped the network cheat: the lidar's
rings turned along, and it could read a part of the answer off them without looking at the photo.

A check is bad when the average dot is 5 pixels off or more, not when the angle is large: one degree of tilt moves the
average dot by 6.5 pixels, one degree sideways by 16. What hurts is a dot that misses the cyclist.

These ten roads are for choosing and comparing, so they are not the final test. That is blind_drives_3.txt, once.
"""
import argparse
import csv
import math
from pathlib import Path

import torch

from model import Net, add_up
from pairs import Roads, angle_of, draw, even, look, send, straight, turn
from train import split

WINDOW, HOP, LIMIT = 25, 5, 0.4   # scenes per check, scenes between checks, and what counts as knocked: 0.4 degrees in the middle of the photo, 5 pixels
# turns of the camera about its right, down and forward axes, as in cdm --knock
KNOCKS = {"nothing wrong": (0, 0, 0), "2 left": (0, 2, 0), "2 right": (0, -2, 0), "2 up": (-2, 0, 0), "2 down": (2, 0, 0), "1 left": (0, 1, 0), "1 right": (0, -1, 0), "0.5 left": (0, 0.5, 0), "0.5 right": (0, -0.5, 0),
          "0.5 up": (-0.5, 0, 0), "0.5 down": (0.5, 0, 0), "2 tilt": (0, 0, 2), "1 tilt": (0, 0, 1)}


def half(many=12, seed=0):
    """Turns by half a degree in random directions, as in the blind tests. Turned straight along one axis, as above, nearly every one is noticed, and that can't tell two networks apart."""
    way = torch.randn(many, 3, generator=torch.Generator().manual_seed(seed))
    return {"nothing wrong": (0, 0, 0)} | {f"half {k + 1}": tuple(v) for k, v in enumerate((0.5 * way / way.norm(dim=1, keepdim=True)).tolist())}


def scenes(road, step=3, metres=1.0):
    """The photos a check may use: at least three apart, and only once the car has moved. As choose_frames() in C++."""
    chosen, moved = [], 0.0
    for i, speed in enumerate(road["speed"]):
        moved += speed / 10
        if chosen and (i - chosen[-1] < step or moved < metres):
            continue
        chosen.append(i)
        moved = 0.0
    return chosen


def dots_off(turned, road):
    """How far a turn moves the average dot, in pixels of the full photo, and the limit. As dots_off_px() in C++."""
    K = torch.tensor(road["K"], dtype=torch.float32) * 2                     # the photos here are half as large as the real ones
    high, wide = (2 * x for x in road["photos"].shape[1:])
    v, u = torch.meshgrid((torch.arange(8) + 0.5) / 8 * high, (torch.arange(24) + 0.5) / 24 * wide, indexing="ij")
    d = torch.stack([(u - K[0, 2]) / K[0, 0], (v - K[1, 2]) / K[1, 1], torch.ones_like(u)], -1)
    p = d @ turn(turned.cpu()[None])[0].T
    off = torch.stack([K[0, 0] * (p[..., 0] / p[..., 2] - d[..., 0]), K[1, 1] * (p[..., 1] / p[..., 2] - d[..., 1])], -1)
    return (off ** 2).sum(-1).mean().sqrt().item(), LIMIT * math.pi / 180 * K[0, 0].item()


@torch.no_grad()
def answers(net, roads, which, knock, size=25, what="photo"):
    """The network's answer for each photo, as the camera's own turn in degrees, and how much it knows (n, 3, 3)."""
    found, known = [], []
    for i in range(0, len(which), size):
        photo, dots, K = send(roads.batch(which[i:i + size]))
        n = len(photo)
        W, k = straight(n), turn(torch.tensor(knock, dtype=torch.float32, device="cuda").expand(n, 3))
        views = (W @ k, W) if what == "photo" else (W, W @ k.transpose(1, 2))          # the turn between the two is the same
        slide, log_var, _ = net(even(look(photo, K, views[0])), draw(dots, views[1]))      # in 32 bits: 16 move an answer by 0.08 degrees, see same.py
        answer, info = add_up(slide, log_var, net.log_share)
        found.append(angle_of(W.transpose(1, 2) @ turn(answer) @ W))          # from the window back to the camera
        known.append(W.transpose(1, 2) @ info @ W)
    return torch.cat(found), torch.cat(known)


def together(found, known):
    """Many answers, one turn: weighted by what each one knows."""
    info = known.sum(0)          # known is 1 / variance, for each photo
    return torch.linalg.solve(info, torch.einsum("nij,nj->i", known, found)), info


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--roads", type=Path, required=True)
    a.add_argument("--net", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--turn", choices=["photo", "dots"], default="photo")
    a.add_argument("--half", action="store_true", help="twelve turns by half a degree in random directions instead")
    a = a.parse_args()
    net = Net().cuda().eval()
    net.load_state_dict(torch.load(a.net, weights_only=True))
    roads = Roads(a.roads, split(a.roads)[1])
    table = []
    for name, knock in (half() if a.half else KNOCKS).items():
        rows, off = [], []
        for i, road in enumerate(roads.drives):
            first = roads.list.index((i, 0))
            chosen = scenes(road)
            found, known = answers(net, roads, [first + c for c in chosen], knock, what=a.turn)
            off.append((found - torch.tensor(knock, device="cuda")).norm(dim=1))
            for end in range(WINDOW, len(chosen) + 1, HOP):
                turned, info = together(found[end - WINDOW:end], known[end - WINDOW:end])
                px, most = dots_off(turned, road)
                miss = (turned - torch.tensor(knock, device="cuda")).norm().item()
                rows.append({"knock": name, "road": road["name"], "frame": road["frames"][chosen[end - 1]], **{k: round(x, 4) for k, x in zip(("rx", "ry", "rz"), turned.tolist())},
                             "off_deg": round(miss, 4), "dots_px": round(px, 3), "bad": int(px >= most), **({"true_px": round(dots_off(torch.tensor(knock, dtype=torch.float32), road)[0], 3)} if a.half else {})})
        off = torch.cat(off)
        table += rows
        bad = sum(r["bad"] for r in rows)
        miss = torch.tensor([r["off_deg"] for r in rows])
        print(f"{name:14s} {bad:3d} of {len(rows)} checks say knocked ({100 * bad / len(rows):3.0f}%); one photo is off by {off.median():.2f} deg, a check by {miss.median():.2f} (nine in ten under {miss.quantile(0.9):.2f})", flush=True)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", newline="") as f:
        lines = csv.DictWriter(f, table[0])
        lines.writeheader()
        lines.writerows(table)
