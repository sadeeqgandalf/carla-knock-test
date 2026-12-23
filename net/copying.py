#!/usr/bin/env python3
"""Step 12. Do the patches decide for themselves?

    python net/copying.py --roads ~/datasets/knock_net --net flat=RUNS/flat/net.pt --net flat_2=RUNS/flat_2/net.pt --out results/net/copying.json

Practice with even turns did not cure the timidness (timid.py). Turns up, down and sideways are seen in full, only a tilt
is not. What is special about it? A tilt slides the dots up on one side of the photo and down on the other, and most of
all at the edges.

At the edge, a tilt by one degree slides the dots by half a degree. A turn up by half a degree does the same. A patch that
only looks at itself would have to say the same both times. So if it does not, it listens to its neighbours. That is the
first measurement.

The second one is how far it listens. For that I need a picture that no camera can take: in the left half the dots of a
camera that looks one degree too high, in the right half of one that looks one degree too low. A patch that decides for
itself jumps in the middle. A patch that listens makes a slope, and its shape says to whom. What that makes of a tilt can
be calculated from the slope alone: flattened() in tools/summarise.py.

Listening is what the vote layers in model.py are for: their filters reach further and further. How far a patch can see
that way is its receptive field, UDL 10.2.6 (page 167) and D2L 7.2.6 (page 247).
"""
import argparse
import json
from pathlib import Path

import torch

from check import scenes
from model import Net
from pairs import WIDE, Roads, draw, even, look, send, slide_of, straight, turn
from train import split

SAME_AT_THE_EDGE = {"tilt": (0.0, 0.0, 1.0), "up or down": (0.5, 0.0, 0.0)}


def camera(knock, n):
    return turn(torch.tensor([knock], device="cuda").expand(n, 3))


def knocked(knock):
    """The camera is turned, and the dots stay where they were. As in a car."""
    def scene(photo, dots, K):
        W = straight(len(photo))
        return even(look(photo, K, W @ camera(knock, len(photo)))), draw(dots, W)
    return scene


def two_halves(left, right):
    """The camera is fine, and each half of the dots is drawn for another one. No camera can do that."""
    def scene(photo, dots, K):
        n = len(photo)
        W = straight(n)
        one, other = (draw(dots, camera((up, 0.0, 0.0), n) @ W) for up in (left, right))
        return even(look(photo, K, W)), torch.cat([one[..., :WIDE // 2], other[..., WIDE // 2:]], -1)
    return scene


@torch.no_grad()
def columns(net, roads, which, scene, size=25):
    """What the patches of every column say about up and down, over all photos, sure votes counting more. And how much they count."""
    said = weight = 0
    for i in range(0, len(which), size):
        slide, log_var, _ = net(*scene(*send(roads.batch(which[i:i + size]))))
        sure = torch.exp(net.log_share - log_var)[:, 1].double()
        said, weight = said + (slide[:, 1] * sure).sum((0, 1)), weight + sure.sum((0, 1))
    return said / weight, weight / weight.sum()


def rounded(x):
    return [round(v, 4) for v in x.tolist()]


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--roads", type=Path, required=True)
    a.add_argument("--net", action="append", required=True, metavar="NAME=FILE")
    a.add_argument("--out", type=Path, required=True)
    a = a.parse_args()
    roads = Roads(a.roads, split(a.roads)[1])
    which = [roads.list.index((i, 0)) + k for i, road in enumerate(roads.drives) for k in scenes(road)]
    out = json.loads(a.out.read_text()) if a.out.exists() else {"nets": {}}
    W = straight(1)
    out["photos"] = len(which)
    out["should"] = {name: rounded(slide_of(W.transpose(1, 2) @ camera(knock, 1).transpose(1, 2) @ W)[0, 1].mean(0)) for name, knock in SAME_AT_THE_EDGE.items()}
    for name, file in (n.split("=", 1) for n in a.net):
        net = Net().cuda().eval()
        net.load_state_dict(torch.load(Path(file).expanduser(), weights_only=True))
        half_way = lambda one, other: (one[0] - other[0]) / 2                       # between two opposite turns, so what does not depend on the turn cancels out
        found = out["nets"][name] = {"says": {}}
        for turned, knock in SAME_AT_THE_EDGE.items():
            one, other = columns(net, roads, which, knocked(knock)), columns(net, roads, which, knocked(tuple(-x for x in knock)))
            found["says"][turned], found["weight"] = rounded(half_way(one, other)), rounded((one[1] + other[1]) / 2)
        found["two_halves"] = rounded(half_way(columns(net, roads, which, two_halves(-1.0, 1.0)), columns(net, roads, which, two_halves(1.0, -1.0))))
        print(name, {k: [round(v[0] / s[0], 2), round(v[-1] / s[-1], 2)] for k, v in found["says"].items() for s in [out["should"][k]]}, "of what they should say at the two edges; two halves:", found["two_halves"][::5], flush=True)
    a.out.write_text(json.dumps(out) + "\n")
