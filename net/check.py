#!/usr/bin/env python3
"""Step 6. The exam: the network does the monitor's job, on whole roads it never practised on.

    python net/check.py --roads ~/datasets/knock_net --net ~/datasets/knock_net/runs/first/net.pt --out results/net_first.json

The same scenes and the same checks as the rules get: a scene counts once the car has moved a metre, a check looks at
the last 25 scenes, and there is a new check every five. One photo gives a rough answer. Adding up 25 of them, each
weighted by how sure it is, gives a fine one (the same sum as in model.py, over time instead of over patches).

These ten roads are for choosing and comparing, so they are not the final test. That is blind_drives_3.txt, once.
"""
import argparse
import json
from pathlib import Path

import torch

from model import Net, add_up
from pairs import Roads, angle_of, draw, even, look, send, straight, turn
from train import split

WINDOW, HOP, LIMIT = 25, 5, 0.4   # scenes per check, scenes between checks, degrees that count as knocked
# turns of the camera about its right, down and forward axes, as in cdm --knock
KNOCKS = {"nothing wrong": (0, 0, 0), "2 left": (0, 2, 0), "2 right": (0, -2, 0), "2 up": (-2, 0, 0), "2 down": (2, 0, 0), "1 left": (0, 1, 0), "1 right": (0, -1, 0), "0.5 left": (0, 0.5, 0), "0.5 right": (0, -0.5, 0)}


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


@torch.no_grad()
def answers(net, roads, which, knock, size=25):
    """The network's answer for each photo, as the camera's own turn in degrees, and how much it knows (n, 3, 3)."""
    found, known = [], []
    for i in range(0, len(which), size):
        photo, dots, K = send(roads.batch(which[i:i + size]))
        n = len(photo)
        W, k = straight(n), turn(torch.tensor(knock, dtype=torch.float32, device="cuda").expand(n, 3))
        with torch.autocast("cuda", dtype=torch.bfloat16):
            slide, log_var, _ = net(even(look(photo, K, W)), draw(dots, W @ k.transpose(1, 2)))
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
    a = a.parse_args()
    net = Net().cuda().eval()
    net.load_state_dict(torch.load(a.net, weights_only=True))
    roads = Roads(a.roads, split(a.roads)[1])
    table, single = {}, {}
    for name, knock in KNOCKS.items():
        rows, off = [], []
        for i, road in enumerate(roads.drives):
            first = roads.list.index((i, 0))
            chosen = scenes(road)
            found, known = answers(net, roads, [first + c for c in chosen], knock)
            off.append((found - torch.tensor(knock, device="cuda")).norm(dim=1))
            for end in range(WINDOW, len(chosen) + 1, HOP):
                turned, info = together(found[end - WINDOW:end], known[end - WINDOW:end])
                rows.append({"road": road["name"], "scene": end, "frame": chosen[end - 1], "turned": turned.tolist(), "size": turned.norm().item(),
                             "off": (turned - torch.tensor(knock, device="cuda")).norm().item(), "bad": turned.norm().item() >= LIMIT})
        off = torch.cat(off)
        single[name] = {"median": off.median().item(), "nine_in_ten": off.quantile(0.9).item()}
        table[name] = rows
        bad = sum(r["bad"] for r in rows)
        miss = torch.tensor([r["off"] for r in rows])
        print(f"{name:14s} {bad:3d} of {len(rows)} checks say knocked ({100 * bad / len(rows):3.0f}%); one photo is off by {off.median():.2f} deg, a check by {miss.median():.2f} (nine in ten under {miss.quantile(0.9):.2f})", flush=True)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps({"checks": table, "one_photo": single}))
