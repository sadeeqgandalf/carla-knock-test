#!/usr/bin/env python3
"""Step 5. Practise.

    python net/train.py --roads ~/datasets/knock_net --out ~/datasets/knock_net/runs/first --minutes 25

Learns on the first 27 roads and is checked on the ten of blind_drives_2.txt, whole roads that it never practises on:
photos of one road look so much alike that mixing them would only test its memory (D2L 3.6.3, UDL 8.5).
Adam: UDL 6.4. Minibatches: UDL 6.2. The step size rises for a moment and then falls slowly to zero.
"""
import argparse
import json
import math
import queue
import threading
import time
from pathlib import Path

import torch
import torch.nn.functional as F

from loss import bell_curve_loss, patient_bell_curve_loss, place_loss, turn_loss
from model import Net, add_up
from pairs import Roads, example, random_knock, random_window, send, straight

HERE = Path(__file__).resolve().parent


def split(folder):
    """Whole roads: 27 to practise on, 10 to be checked on."""
    checked = (HERE.parent / "knock/blind_drives_2.txt").read_text().split()
    everything = sorted(p.stem for p in Path(folder).glob("*_drive_*.json"))
    return [n for n in everything if n not in checked], [n for n in checked if n in everything]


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


def mean(rows, k):
    return sum(r[k] for r in rows) / max(1, len(rows))


@torch.no_grad()
def check(net, roads, photos=480, size=24, shown="right"):
    """The same photos and the same knocks every time. How far off is one answer, and does it know?

    To see whether it cheats: show it a black photo, or the photo of another place. It should then be lost, and say so."""
    net.eval()
    dice = torch.Generator().manual_seed(7)
    which = torch.randperm(len(roads), generator=dice)[:photos].tolist()
    torch.manual_seed(7)
    off, sure = [], []
    for i in range(0, photos, size):
        batch = send(roads.batch(which[i:i + size]))
        n = len(batch[0])
        photo, dots, _, truth = example(batch, straight(n), random_knock(n), practice=False)
        photo = {"right": photo, "black": torch.zeros_like(photo), "wrong": photo.roll(1, 0)}[shown]
        with torch.autocast("cuda", dtype=torch.bfloat16):
            slide, log_var, _ = net(photo, dots)
        answer, info = add_up(slide, log_var, net.log_share)
        off.append(answer - truth)
        sure.append(torch.linalg.inv(info).diagonal(dim1=1, dim2=2).sqrt())
    net.train()
    off, sure = torch.cat(off), torch.cat(sure)
    size_of = off.norm(dim=1)
    return {"off": size_of.median().item(), "off_90": size_of.quantile(0.9).item(), "axes": off.abs().median(0).values.tolist(),
            "says": sure.norm(dim=1).median().item(), "surprise": ((off / sure) ** 2).mean().item()}   # 1 if the widths are honest


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--roads", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--minutes", type=float, default=25)
    a.add_argument("--batch", type=int, default=16)
    a.add_argument("--rate", type=float, default=2e-3)
    a.add_argument("--plain", action="store_true", help="the loss exactly as in the book, without patience")
    a.add_argument("--every", type=int, default=200)
    a = a.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)

    torch.manual_seed(1)
    practise, checked = split(a.roads)
    roads, exam = Roads(a.roads, practise), Roads(a.roads, checked)
    net = Net().cuda()
    print(f"{sum(p.numel() for p in net.parameters()) / 1e6:.2f} million weights; {len(roads)} photos from {len(practise)} roads to practise, {len(exam)} from {len(checked)} to check", flush=True)
    adam = torch.optim.AdamW(net.parameters(), a.rate, weight_decay=1e-2)
    batches = feeder(roads, a.batch, seed=1)
    vote_loss = bell_curve_loss if a.plain else patient_bell_curve_loss

    log = {"weights": sum(p.numel() for p in net.parameters()), "minutes": a.minutes, "photos": len(roads), "plain": a.plain, "steps": [], "started": time.time()}
    start, step, running = time.time(), 0, []
    while True:
        gone = (time.time() - start) / 60 / a.minutes            # 0 at the start, 1 at the end
        if step % a.every == 0 or gone >= 1:
            row = {"step": step, "seen": step * a.batch, "minute": gone * a.minutes, "loss": mean(running, 0), "place": mean(running, 1), **check(net, exam)}
            for shown in ("black", "wrong"):
                row[shown] = check(net, exam, 120, shown=shown)["off"]
            log["steps"].append(row)
            log["done"] = gone >= 1
            (a.out / "log.part").write_text(json.dumps(log))
            (a.out / "log.part").rename(a.out / "log.json")
            torch.save(net.state_dict(), a.out / "net.pt")
            print(f"step {step:6d}  {row['minute']:5.1f} min  loss {row['loss']:6.3f}, place {row['place']:.3f}  off {row['off']:.3f} deg (nine in ten under {row['off_90']:.2f}), says {row['says']:.3f}, surprise {row['surprise']:.2f}, black photo {row['black']:.2f}, wrong photo {row['wrong']:.2f}", flush=True)
            running = []
            if gone >= 1:
                break
        for group in adam.param_groups:
            group["lr"] = a.rate * (min(1, step / 300) * 0.5 * (1 + math.cos(math.pi * min(1, gone))) + 0.002)
        batch = send(batches.get())
        n = len(batch[0])
        photo, dots, truth_slide, truth = example(batch, random_window(n), random_knock(n))
        with torch.autocast("cuda", dtype=torch.bfloat16):
            slide, log_var, fits = net(photo, dots)
        votes = vote_loss(slide - truth_slide, log_var).sum(1).mean()
        answer, info = add_up(slide.float(), log_var.float(), net.log_share)
        whole = turn_loss(answer, info, truth).clamp(max=50).mean()
        place = place_loss(fits, truth_slide, F.max_pool2d(dots[:, 2:3], 8)[:, 0] > 0)
        loss = votes + 0.5 * place + 0.05 * min(1, step / 1000) * whole
        adam.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
        adam.step()
        running.append((votes.item(), place.item()))
        step += 1
    print(f"done: {step} steps, {step * a.batch} examples in {(time.time() - start) / 60:.1f} min", flush=True)
