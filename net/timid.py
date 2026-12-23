#!/usr/bin/env python3
"""Step 10. Why does it read a turn a little too small?

    python net/timid.py --roads ~/datasets/knock_net --net tested=RUNS/third/honest.pt --net plain=RUNS/plain/net.pt --out results/net/timid.json

In the third blind test the network missed more half-degree turns than the rules, because it read them as a little less
than half a degree. That is no accident. For one photo many turns are possible, and the loss is lowest at their average
(UDL 5.3, page 61). In practice small turns came up more often than large ones. So where the photo leaves a doubt, that
average lies closer to zero than the truth. How much closer can be calculated from the loss and the practice turns
alone: by_the_book() in tools/summarise.py.

So the test is: does it see less of a turn where it is less sure? Every photo of the ten roads it never practised on is
turned one way and then the other, by the same angle. What matters is the way between the two answers, so an error that
does not depend on the turn cancels out. The photos are sorted by how sure the network is of the tilt, the angle that it
finds hardest, in eight groups of the same size. Adding up 25 photos does not help: they all lean the same way. That is
bias, not variance (UDL 8.2, page 122).

Then the same for turns up or down and sideways, each sorted by its own doubt. If doubt is all it takes, they have to
shrink too.
"""
import argparse
import json
from pathlib import Path

import torch

from check import answers, scenes
from model import Net
from pairs import Roads
from train import split

AXES = {"sideways": 1, "up or down": 0, "tilt": 2}


def turned(net, roads, which, axis, size):
    """The share of a turn that every photo shows: the way between the two answers, over the way between the two turns."""
    one, other = ([s * size if k == axis else 0.0 for k in range(3)] for s in (1, -1))
    return (answers(net, roads, which, tuple(one))[0][:, axis] - answers(net, roads, which, tuple(other))[0][:, axis]) / (2 * size)


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--roads", type=Path, required=True)
    a.add_argument("--net", action="append", required=True, metavar="NAME=FILE")
    a.add_argument("--out", type=Path, required=True)
    a = a.parse_args()
    roads = Roads(a.roads, split(a.roads)[1])
    which = [roads.list.index((i, 0)) + k for i, road in enumerate(roads.drives) for k in scenes(road)]
    out = json.loads(a.out.read_text()) if a.out.exists() else {"nets": {}}
    out["photos"] = len(which)
    for name, file in (n.split("=", 1) for n in a.net):
        net = Net().cuda().eval()
        net.load_state_dict(torch.load(Path(file).expanduser(), weights_only=True))
        still, info = answers(net, roads, which, (0, 0, 0))
        doubt = torch.linalg.inv(info.double()).diagonal(dim1=1, dim2=2).sqrt()
        seen = {k: {size: turned(net, roads, which, axis, size) for size in (0.25, 0.5, 1.0, 2.0)} for k, axis in AXES.items()}
        by_doubt = {k: [[round(doubt[g, axis].median().item(), 3), round(seen[k][1.0][g].mean().item(), 3)] for g in doubt[:, axis].contiguous().argsort().chunk(8)] for k, axis in AXES.items()}
        groups = by_doubt.pop("tilt")
        out["nets"][name] = {"tilt": groups, "others": by_doubt, "small": {k: {str(size): round(share.mean().item(), 3) for size, share in q.items()} for k, q in seen.items()},
                             "nothing_wrong_deg": [round(x, 3) for x in still.pow(2).mean(0).sqrt().tolist()]}                       # how far off with the camera as it was
        o = out["nets"][name]
        print(f"{name}: from the surest photos to the least sure it sees {', '.join(f'{100 * s:.0f}' for _, s in groups)}% of a tilt. "
              f"Sideways {', '.join(f'{100 * s:.0f}% of {k}' for k, s in o['small']['sideways'].items())}. With nothing wrong it is off by {o['nothing_wrong_deg']}", flush=True)
    a.out.write_text(json.dumps(out, indent=1) + "\n")
