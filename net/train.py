#!/usr/bin/env python3
"""Step 5. Practise.

    python net/train.py --roads ~/datasets/knock_net --out RUNS/second --minutes 40
    python net/train.py --roads ~/datasets/knock_net --out RUNS/third  --minutes 40 --start RUNS/second/net.pt --same --view 2 6 2 --batch 32 --rate 1e-3

Learns on the first 27 roads and is checked on the ten of blind_drives_2.txt, whole roads that it never practises on:
photos of one road look so much alike that mixing them would only test its memory (D2L 3.6.3, UDL 8.5).
Adam: UDL 6.4. Minibatches: UDL 6.2. The step size rises for a moment and then falls slowly to zero.

The first network (--turn dots --view 2 6 1.5 --strangers 0 --same --last) did much better on roads it had practised on
than on new ones: 0.14 against 0.24 degrees. That is variance, UDL 8.2, and UDL 9.3 is the list of remedies. We use four:
more variety in every example, a few examples whose photo belongs to another road, weight decay, and an average over
the last thousand or so versions of the weights instead of the very last one (UDL page 158, stochastic weight averaging).

The second one was honest, but had not finished learning: 0.22 degrees off even on roads it had practised on. That is bias,
UDL 8.2 again, or underfitting, D2L 3.6.2. Its examples had been harder than the job: up to 60% of the dots missing, photos
out of focus. So the third run goes on where the second stopped, with examples like the ones it will meet in the car.
What it says about its own errors is put right afterwards: widths.py.
"""
import argparse
import copy
import json
import math
import queue
import random
import threading
import time
from pathlib import Path

import torch
import torch.nn.functional as F

from loss import bell_curve_loss, patient_bell_curve_loss, place_loss, stranger_loss, turn_loss
from model import Net, add_up
from pairs import Roads, example, random_knock, random_window, send, straight

HERE = Path(__file__).resolve().parent


def split(folder):
    """Whole roads: 27 to practise on, 10 to be checked on."""
    checked = (HERE.parent / "knock/blind_drives_2.txt").read_text().split()
    everything = sorted(p.stem for p in Path(folder).glob("*_drive_*.json"))
    return [n for n in everything if n not in checked], [n for n in checked if n in everything]


def fewer(names, count):
    """So many of these roads, drawn at random. A smaller draw is always a part of a larger one, so what is added is only roads."""
    return sorted(random.Random(7).sample(names, len(names))[:count])


def feeder(roads, size, seed, ahead=6):
    """Shuffles all photos, forever, and keeps a few batches ready."""
    waiting, dice = queue.Queue(ahead), torch.Generator().manual_seed(seed)

    def work():
        while True:
            order = torch.randperm(len(roads), generator=dice).tolist()
            for i in range(0, len(order) - size + 1, size):
                waiting.put(roads.batch(order[i:i + size]))

    for _ in range(2):
        threading.Thread(target=work, daemon=True).start()
    return waiting


@torch.no_grad()
def move_average(average, net, step):
    """The average takes a thousandth of every new version of the weights. At the start it takes more."""
    for old, new in zip(average.state_dict().values(), net.state_dict().values()):
        if old.is_floating_point():
            old.lerp_(new, max(0.001, 1 / (step + 1)))


def mean(rows, k):
    return sum(r[k] for r in rows) / max(1, len(rows))


@torch.no_grad()
def check(net, roads, photos=480, size=24, shown="right", coarse=1):
    """The same photos and the same knocks every time. How far off is one answer, and does it know?

    To see whether it cheats: take the dots away, or show it the photo of another place. It should then be lost, and say
    so. (A black photo proves nothing any more: the dots stay as they are, whatever happens to the camera.)
    The random numbers of the training go on afterwards as if nothing had happened. In the first run they started again
    from the same seed after every check, so it practised the same few thousand knocks over and over."""
    net.eval()
    dice = torch.Generator().manual_seed(7)
    which = torch.randperm(len(roads), generator=dice)[:photos].tolist()
    off, sure, asked = [], [], []
    with torch.random.fork_rng(devices=["cuda"]):
        torch.manual_seed(7)
        for i in range(0, photos, size):
            batch = send(roads.batch(which[i:i + size]))
            n = len(batch[0])
            photo, dots, _, truth = example(batch, straight(n), random_knock(n), practice=False, coarse=coarse)
            photo = photo.roll(1, 0) if shown == "wrong" else photo
            dots = torch.zeros_like(dots) if shown == "blank" else dots
            with torch.autocast("cuda", dtype=torch.bfloat16):
                slide, log_var, _ = net(photo, dots)
            answer, info = add_up(slide, log_var, net.log_share)
            off.append(answer - truth)
            asked.append(truth)
            sure.append(torch.linalg.inv(info).diagonal(dim1=1, dim2=2).sqrt())
    net.train()
    off, sure, asked = torch.cat(off), torch.cat(sure), torch.cat(asked)
    size_of = off.norm(dim=1)
    return {"off": size_of.median().item(), "off_90": size_of.quantile(0.9).item(), "axes": off.abs().median(0).values.tolist(),
            "nothing": asked.norm(dim=1).median().item(),                                              # if it always said "not turned"
            "says": sure.norm(dim=1).median().item(), "surprise": ((off / sure) ** 2).mean().item()}   # 1 if the widths are honest


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--roads", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--minutes", type=float, default=25)
    a.add_argument("--steps", type=int, help="stop after so many steps instead of so many minutes. The same on every computer")
    a.add_argument("--of", type=int, help="practise on only so many of the roads, to see what more roads are worth")
    a.add_argument("--batch", type=int, default=16)
    a.add_argument("--rate", type=float, default=2e-3)
    a.add_argument("--start", type=Path, help="go on from these weights instead of from random ones")
    a.add_argument("--plain", action="store_true", help="the loss exactly as in the book, without patience. It did a little better, see net/README.md")
    a.add_argument("--flat", action="store_true", help="turns anywhere up to 3.5 degrees, without the extra helping of small ones. Is that what makes it timid? See timid.py")
    a.add_argument("--coarse", type=int, default=1, help="2: with half the detail, to see what more detail may be worth")
    a.add_argument("--turn", choices=["photo", "dots"], default="photo", help="what gets turned in practice. In a car it is the photo")
    a.add_argument("--view", type=float, nargs=3, default=(3.0, 8.0, 3.0), help="how far the whole view turns at random, in degrees")
    a.add_argument("--strangers", type=int, default=2, help="so many of every batch get the photo of another road")
    a.add_argument("--same", action="store_true", help="without the extra variety")
    a.add_argument("--last", action="store_true", help="keep the last weights, not the average")
    a.add_argument("--every", type=int, default=200)
    a.add_argument("--seed", type=int, default=1, help="another random start, to see how much of a result is luck")
    a = a.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)

    torch.manual_seed(a.seed)
    practise, checked = split(a.roads)
    practise = fewer(practise, a.of) if a.of else practise
    roads, exam = Roads(a.roads, practise), Roads(a.roads, checked)
    net = Net().cuda()
    if a.start:
        net.load_state_dict(torch.load(a.start, weights_only=True))
    average = copy.deepcopy(net)
    print(f"{sum(p.numel() for p in net.parameters()) / 1e6:.2f} million weights; {len(roads)} photos from {len(practise)} roads to practise, {len(exam)} from {len(checked)} to check", flush=True)
    adam = torch.optim.AdamW(net.parameters(), a.rate, weight_decay=1e-2)
    batches = feeder(roads, a.batch, seed=a.seed)
    vote_loss = bell_curve_loss if a.plain else patient_bell_curve_loss

    log = {"weights": sum(p.numel() for p in net.parameters()), "minutes": a.minutes, "photos": len(roads), "roads": practise, "plain": a.plain, "flat": a.flat, "coarse": a.coarse, "seed": a.seed, "turn": a.turn, "view": a.view, "strangers": a.strangers, "same": a.same, "last": a.last, "batch": a.batch, "start": a.start and a.start.parent.name, "steps": [], "started": time.time()}
    start, step, running = time.time(), 0, []
    while True:
        minute = (time.time() - start) / 60
        gone = step / a.steps if a.steps else minute / a.minutes  # 0 at the start, 1 at the end
        if step % a.every == 0 or gone >= 1:
            best = net if a.last else average
            row = {"step": step, "seen": step * a.batch, "minute": minute, "loss": mean(running, 0), "place": mean(running, 1), **check(best, exam, coarse=a.coarse)}
            for shown in ("blank", "wrong"):
                lost = check(best, exam, 240, shown=shown, coarse=a.coarse)
                row[shown], row[f"{shown}_says"] = lost["off"], lost["says"]
            row["practised"] = check(best, roads, 480, coarse=a.coarse)["off"]
            log["steps"].append(row)
            log["done"], log["minutes"] = gone >= 1, minute if a.steps else a.minutes
            (a.out / "log.part").write_text(json.dumps(log))
            (a.out / "log.part").rename(a.out / "log.json")
            torch.save(best.state_dict(), a.out / "net.pt")
            print(f"step {step:6d}  {row['minute']:5.1f} min  loss {row['loss']:6.3f}, place {row['place']:.3f}  off {row['off']:.3f} deg (nine in ten under {row['off_90']:.2f}), says {row['says']:.3f}, surprise {row['surprise']:.2f}, practice roads {row['practised']:.3f}, no dots {row['blank']:.2f} (says {row['blank_says']:.1f}), wrong photo {row['wrong']:.2f} (says {row['wrong_says']:.1f}), knowing nothing {row['nothing']:.2f}", flush=True)
            running = []
            if gone >= 1:
                break
        for group in adam.param_groups:
            group["lr"] = a.rate * (min(1, step / 300) * 0.5 * (1 + math.cos(math.pi * min(1, gone))) + 0.002)
        batch = send(batches.get())
        n, own = len(batch[0]), len(batch[0]) - a.strangers      # the last few of the batch swap photos, so nothing fits
        photo, dots, truth_slide, truth = example(batch, random_window(n, a.view), random_knock(n, flat=a.flat), variety=not a.same, turned=a.turn, coarse=a.coarse)
        photo = torch.cat([photo[:own], photo[own:].roll(1, 0) if a.strangers > 1 else photo[own:]])
        with torch.autocast("cuda", dtype=torch.bfloat16):
            slide, log_var, fits = net(photo, dots)
        votes = vote_loss(slide[:own] - truth_slide[:own], log_var[:own]).sum(1).mean()
        answer, info = add_up(slide[:own].float(), log_var[:own].float(), net.log_share)
        whole = turn_loss(answer, info, truth[:own]).clamp(max=50).mean()
        place = place_loss(fits[:own], truth_slide[:own], F.max_pool2d(dots[:own, 2:3], 8)[:, 0] > 0)
        loss = votes + 0.5 * place + 0.05 * min(1, step / 1000) * whole
        if a.strangers > 1:
            loss = loss + 0.1 * stranger_loss(slide[own:], log_var[own:]).sum(1).mean()
        adam.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
        adam.step()
        move_average(average, net, step)
        running.append((votes.item(), place.item()))
        step += 1
    print(f"done: {step} steps, {step * a.batch} examples in {(time.time() - start) / 60:.1f} min", flush=True)
