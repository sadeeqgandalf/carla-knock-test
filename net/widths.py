#!/usr/bin/env python3
"""Step 5b. Is "give or take 0.1 degrees" true?

    python net/widths.py --roads ~/datasets/knock_net --net RUNS/third/net.pt --out RUNS/third/honest.pt --log results/net/widths.json

Together with every answer the network says how far off it may be. If that is honest, the truth lies inside the give or
take in 68 of 100 cases, and inside twice as much in 95: that is what a bell curve means (UDL 5.3).

On roads it had practised on, it was honest. On new roads it was too sure of itself: errors grow there, and the widths
do not know. "The maximum likelihood approach is generally overconfident", UDL 9.3.5 (page 150). The usual remedy is one
number that stretches all widths alike, found on roads it never practised on by the same rule as every other weight:
make the true answers as likely as possible. (Guo et al., 2017, "On calibration of modern neural networks", do the same
to a softmax and call the number its temperature.) For a bell curve that number has a formula, the average of
(error / width)^2, and it changes no answer, because every vote loses the same share of its weight.

One number can hardly learn ten roads by heart. Still, each road is also judged with the number found on the other nine.
"""
import argparse
import json
from pathlib import Path

import torch

from model import Net, add_up
from pairs import Roads, example, random_knock, send, straight
from train import split

SHARES = (0.5, 0.683, 0.9, 0.954)            # so many in a hundred should lie inside the width for that


@torch.no_grad()
def errors(net, roads, photos=200, size=25):
    """For every road: how far off each axis is, divided by its own width, and e' info e for all three together."""
    out = {}
    torch.manual_seed(13)
    for i, road in enumerate(roads.drives):
        first, dice = roads.list.index((i, 0)), torch.Generator().manual_seed(i)
        which = [first + k for k in torch.randperm(len(road["frames"]), generator=dice)[:photos].tolist()]
        rows = []
        for k in range(0, len(which), size):
            batch = send(roads.batch(which[k:k + size]))
            n = len(batch[0])
            photo, dots, _, truth = example(batch, straight(n), random_knock(n), practice=False)
            slide, log_var, _ = net(photo, dots)
            answer, info = add_up(slide, log_var, net.log_share)
            e = answer - truth
            z = e / torch.linalg.inv(info).diagonal(dim1=1, dim2=2).sqrt()
            rows.append(torch.cat([z, torch.einsum("ni,nij,nj->n", e, info, e)[:, None] / 3], 1))
        out[road["name"]] = torch.cat(rows).cpu()
    return out


def inside(rows, stretch=1.0):
    """Of the three axes together, how many true answers lie inside the width that should hold so many?"""
    z = rows[:, :3].abs().flatten() / stretch
    return [round((z <= torch.special.ndtri(torch.tensor((1 + s) / 2)).item()).float().mean().item(), 3) for s in SHARES]


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--roads", type=Path, required=True)
    a.add_argument("--net", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--log", type=Path)
    a = a.parse_args()
    weights = torch.load(a.net, weights_only=True)
    net = Net().cuda().eval()
    net.load_state_dict(weights)
    practised, new = (errors(net, Roads(a.roads, names)) for names in split(a.roads))

    each = {name: rows[:, 3].mean().item() for name, rows in new.items()}               # every road counts the same
    stretch = (sum(each.values()) / len(each)) ** 0.5
    others = {name: ((sum(each.values()) - own) / (len(each) - 1)) ** 0.5 for name, own in each.items()}
    left_out = torch.cat([torch.cat([rows[:, :3] / others[name], rows[:, 3:]], 1) for name, rows in new.items()])
    result = {"stretch": round(stretch, 3), "should": SHARES, "practised": inside(torch.cat(list(practised.values()))), "before": inside(torch.cat(list(new.values()))),
              "after": inside(torch.cat(list(new.values())), stretch), "left_out": inside(left_out), "found_without": {name: round(x, 3) for name, x in others.items()},
              "photos": sum(len(rows) for rows in new.values())}

    weights["log_share"] = weights["log_share"] - 2 * torch.tensor(stretch).log()       # width^2 = 1 / weight
    torch.save(weights, a.out)
    if a.log:
        a.log.write_text(json.dumps(result, indent=1) + "\n")
    line = lambda shares: ", ".join(f"{100 * s:.0f}" for s in shares)
    print(f"All widths times {stretch:.2f}, found on {result['photos']} photos of {len(each)} roads it never practised on; without one of them, {min(others.values()):.2f} to {max(others.values()):.2f}.\n"
          f"Of 100 true answers, inside the width that should hold {line(SHARES)}:\n"
          f"   roads it practised on   {line(result['practised'])}\n   new roads               {line(result['before'])}\n"
          f"   new roads, stretched    {line(result['after'])}\n   with the number from the other nine roads   {line(result['left_out'])}")
