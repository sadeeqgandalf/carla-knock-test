#!/usr/bin/env python3
"""Step 11. Too few roads, bad luck, or the recipe?

    python net/unseen.py --roads ~/datasets/knock_net --runs RUNS --rules results/net/rules --out results/net/unseen.json

On the ten check roads, 27 practice roads are hardly better than 7. That left three questions.

Is it true for other roads? The networks that practised on 7 and on 14 roads have never seen the other 13 practice roads
either, so those can be a second exam for them.

If too few roads isn't the reason, what is? UDL 8.2 (page 122) splits an error into three: noise in the label, bias, and
variance. Two networks that differ only in their random start show how much is luck. If their errors are a and b, then the
average of a * b is what they get wrong together, and the average of (a - b)^2 / 2 is where they differ. The two add up to
the average squared error.

Is the label to blame? With nothing wrong, the networks read some roads as tilted from beginning to end. The rules work in
a completely different way. If the label were off, they would read the same tilt. Their side of it (--rules) comes from

    monitor/build/cdm monitor --drive DRIVE $(cat knock/repaired_settings.txt) --out results/net/rules/DRIVE.csv

Where that tilt comes from I don't know yet. The road with the largest one has deep shade on one side, and a tilt needs
both sides. So every road is read once more with its shadows lifted.
"""
import argparse
import csv
import json
from pathlib import Path
from statistics import mean, median

import torch

from check import answers, scenes
from model import Net, add_up
from pairs import Roads, example, random_knock, send, straight
from train import fewer, split

TILT = 2
AXES = {"tilt": TILT, "sideways": 1, "up or down": 0}
PAIRS = {7: ("roads_7", "roads_7_2"), 14: ("roads_14", "roads_14_2"), 27: ("plain", "plain_2")}       # two random starts each


class Brighter(Roads):
    """The same roads with their shadows lifted: a grey of 10 becomes 70, white stays white."""

    def batch(self, which):
        photo, dots, K = super().batch(which)
        return (255 * (photo / 255) ** 0.4).round().byte(), dots, K


def whole_road(net, road):
    """The tilt it reads on a road where nothing is wrong."""
    return round(answers(net, road, scenes(road.drives[0]), (0, 0, 0))[0][:, TILT].median().item(), 3)


@torch.no_grad()
def errors(net, road, photos=200, size=25):
    """The same photos and the same knocks for every network."""
    which = torch.randperm(len(road), generator=torch.Generator().manual_seed(7))[:photos].tolist()
    torch.manual_seed(7)
    out = []
    for i in range(0, len(which), size):
        batch = send(road.batch(which[i:i + size]))
        n = len(batch[0])
        photo, dots, _, truth = example(batch, straight(n), random_knock(n), practice=False)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            slide, log_var, _ = net(photo, dots)
        out.append((add_up(slide, log_var, net.log_share)[0] - truth).cpu())
    return torch.cat(out)


def shared(one, two, k):
    """How much of the squared error two networks have in common. Every road counts the same, and a photo that went completely wrong counts as 1.5 degrees."""
    a, b = ([e[:, k].clamp(-1.5, 1.5) for e in q] for q in (one, two))
    both = mean((x * y).mean().item() for x, y in zip(a, b))
    whole = mean(((x ** 2 + y ** 2) / 2).mean().item() for x, y in zip(a, b))
    return {"off": round(whole ** 0.5, 3), "shared": round(both / whole, 3)}


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--roads", type=Path, required=True)
    a.add_argument("--runs", type=Path, required=True, help="the folder with plain, plain_2, roads_7, roads_7_2, roads_14 and roads_14_2")
    a.add_argument("--rules", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    a = a.parse_args()
    practise, checked = split(a.roads)
    unseen = [r for r in practise if r not in fewer(practise, 14)]                                      # the 7 are a part of the 14
    exams = {"check roads": checked, "other roads": unseen}
    out = {"names": exams, "each": {k: {n: {} for n in names} for k, names in exams.items()}, "mean": {k: {} for k in exams}, "shared": {k: {} for k in exams}, "whole_road": {n: {} for n in unseen}}
    for count, runs in PAIRS.items():
        nets = []
        for run in runs:
            net = Net().cuda().eval()
            net.load_state_dict(torch.load(a.runs / run / "net.pt", weights_only=True))
            nets.append(net)
        for kind, names in exams.items():
            if count == 27 and kind == "other roads":
                continue                                                                               # those have practised on them
            found = [[errors(net, Roads(a.roads, [name])) for name in names] for net in nets]
            typical = [[e.norm(dim=1).median().item() for e in q] for q in found]
            for i, name in enumerate(names):
                out["each"][kind][name][count] = [round(q[i], 3) for q in typical]
            out["mean"][kind][count] = [round(mean(q), 3) for q in typical]
            out["shared"][kind][count] = {axis: shared(*found, k) for axis, k in AXES.items()}
            if kind == "other roads":
                for name in names:
                    for key, kind_of in ((str(count), Roads), (f"{count} brighter", Brighter)):
                        out["whole_road"][name][key] = [whole_road(net, kind_of(a.roads, [name])) for net in nets]
            if count == 27:
                out["photos"] = [[round(x, 2), round(y, 2)] for one, two in zip(*found) for x, y in zip(one[:40, TILT].tolist(), two[:40, TILT].tolist())]     # 40 of every road, for the picture
            print(f"{count} roads, on the {kind}: off by {out['mean'][kind][count]}, " + ", ".join(f"{axis} {o['off']} of which {100 * o['shared']:.0f}% shared" for axis, o in out["shared"][kind][count].items()), flush=True)
    for name in unseen:
        checks = [float(r["err_rz"]) for r in csv.DictReader(open(a.rules / f"{name}.csv"))]
        out["whole_road"][name]["rules"] = round(median(checks), 3) if checks else None                # no checks: the car was parked
    a.out.write_text(json.dumps(out, indent=1) + "\n")
