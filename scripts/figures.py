#!/usr/bin/env python3
"""Draw the figures in the README from the CSV files in results/.

    uv run --with matplotlib --with pillow scripts/figures.py results docs

Expects what scripts/evaluate.sh and the commands in the README produce:
    results/test/inject_*.csv, results/test/monitor_*.csv, results/test/window_motion.csv
    results/reach/sweep_wide.csv, results/reach/sweep_sharp.csv
    results/overlay/correct.png, results/overlay/knocked.png
"""
import csv
import glob
import os
import statistics
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image, ImageDraw, ImageFont

ALARM_DEG = 0.4
INK, GOOD, BAD, QUIET = "#1b1f24", "#1a7f5a", "#c2410c", "#8a94a0"
plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": QUIET, "axes.labelcolor": INK, "text.color": INK,
                     "xtick.color": INK, "ytick.color": INK, "figure.dpi": 150})


def read(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def font(size):
    for path in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                 "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"):
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def overlay(results, docs):
    good = os.path.join(results, "overlay", "correct.png")
    bad = os.path.join(results, "overlay", "knocked.png")
    if not (os.path.exists(good) and os.path.exists(bad)):
        return
    a, b = Image.open(good).convert("RGB"), Image.open(bad).convert("RGB")
    w, h = a.size
    pad = 44
    out = Image.new("RGB", (w, 2 * (h + pad)), (20, 20, 24))
    draw = ImageDraw.Draw(out)
    draw.text((14, 9), "Calibration correct: laser points sit on the objects they hit", fill=(120, 230, 120), font=font(23))
    out.paste(a, (0, pad))
    draw.text((14, h + pad + 9), "Camera turned by 1.5 degrees: every point lands about 19 pixels to the side",
              fill=(255, 140, 110), font=font(23))
    out.paste(b, (0, h + 2 * pad))
    out.save(os.path.join(docs, "overlay.jpg"), quality=90)


def reach(results, docs):
    wide = os.path.join(results, "reach", "sweep_wide.csv")
    sharp = os.path.join(results, "reach", "sweep_sharp.csv")
    if not (os.path.exists(wide) and os.path.exists(sharp)):
        return
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.5), sharey=True)
    for ax, axis in zip(axes, ("pitch", "yaw", "roll")):
        for path, label, colour in ((wide, "34-pixel reach (paper)", BAD), (sharp, "3-pixel reach (this project)", GOOD)):
            rows = [r for r in read(path) if r["axis"] == axis and r["window"] == "0"]
            xs = [float(r["delta"]) for r in rows]
            ys = [float(r["score"]) for r in rows]
            centre = ys[min(range(len(xs)), key=lambda i: abs(xs[i]))]
            ys = [y / centre for y in ys]
            ax.plot(xs, ys, color=colour, lw=2, label=label)
            best = max(range(len(ys)), key=ys.__getitem__)
            ax.plot(xs[best], ys[best], "o", color=colour, ms=7)
        ax.axvline(0, color=QUIET, lw=1, ls="--")
        ax.set_title(axis)
    axes[0].set_ylabel("alignment score\n(1 = KITTI's calibration)")
    axes[1].legend(frameon=False, loc="lower center", fontsize=9)
    fig.supxlabel("change to KITTI's calibration (degrees); the dot marks each curve's highest point", fontsize=11, y=-0.04)
    fig.suptitle("Drive 0015, one 7.5 s window: the long-reach score peaks well away from KITTI's calibration", y=1.02)
    fig.savefig(os.path.join(docs, "reach.png"), bbox_inches="tight")
    plt.close(fig)


def detection(results, docs):
    rows = []
    for path in sorted(glob.glob(os.path.join(results, "test", "inject_*.csv"))):
        rows += read(path)
    if not rows:
        return
    levels = sorted({float(r["injected_deg"]) for r in rows})
    fig, (left, right) = plt.subplots(1, 2, figsize=(11, 4))
    data = [[float(r["estimate_deg"]) for r in rows if float(r["injected_deg"]) == level] for level in levels]
    top = max(levels) + 0.6
    left.plot([0, top], [0, top], color=QUIET, lw=1, ls="--", label="perfect estimate")
    left.axhline(ALARM_DEG, color=BAD, lw=1, label="alarm threshold (0.4 deg)")
    for level, values in zip(levels, data):
        inside = [v for v in values if v <= top]
        left.plot([level] * len(inside), inside, ".", color=INK, alpha=0.25, ms=6)
        left.plot(level, statistics.median(values), "_", color=GOOD, ms=22, mew=3)
        outside = len(values) - len(inside)
        if outside:
            left.annotate(f"+{outside}", (level, top), ha="center", va="bottom", fontsize=8, color=BAD)
    left.set_ylim(0, top)
    left.set_xlim(-0.15, max(levels) + 0.15)
    left.set_xlabel("rotation error added (degrees)")
    left.set_ylabel("error the monitor estimates (degrees)")
    left.set_title("Held-out drives: estimate against truth\n(+N: estimates above the top of the plot)", fontsize=11, pad=16)
    left.legend(frameon=False, loc="upper left", fontsize=9)

    flagged = [100 * sum(v >= ALARM_DEG for v in values) / len(values) for values in data]
    fixed = [100 * sum(float(r["residual_deg"]) < 0.3 for r in rows if float(r["injected_deg"]) == level) /
             sum(float(r["injected_deg"]) == level for r in rows) for level in levels]
    right.plot(levels, flagged, "o-", color=BAD, lw=2, label="window read as bad")
    right.plot(levels, fixed, "s-", color=GOOD, lw=2, label="corrected to within 0.3 deg")
    for x, y in zip(levels, flagged):
        right.annotate(f"{y:.0f}%", (x, y), textcoords="offset points", xytext=(0, 7), ha="center", fontsize=8, color=BAD)
    right.set_ylim(-3, 110)
    right.set_xlabel("rotation error added (degrees)")
    right.set_ylabel("share of windows (%)")
    right.set_title("Held-out drives: detection and correction", fontsize=11, pad=16)
    right.legend(frameon=False, loc="lower right", fontsize=9)
    fig.savefig(os.path.join(docs, "detection.png"), bbox_inches="tight")
    plt.close(fig)


def timeline(results, docs):
    """Two replays: a knock that is caught, and a false alarm while the car stands still."""
    caught = os.path.join(results, "test", "monitor_2011_09_26_drive_0009_knock1.0_seed1.csv")
    false_alarm = os.path.join(results, "test", "monitor_2011_09_28_drive_0002_clean.csv")
    if not (os.path.exists(caught) and os.path.exists(false_alarm)):
        return
    fig, axes = plt.subplots(2, 1, figsize=(11, 6.4))
    panels = ((axes[0], caught, "Held-out drive 0009 (the longest): camera knocked by 1 degree part-way through", True),
              (axes[1], false_alarm, "Held-out drive 09_28 0002: nothing changed, car standing still for most of the drive", False))
    for ax, path, title, has_knock in panels:
        rows = read(path)
        t = [float(r["time_s"]) for r in rows]
        err = [float(r["error_deg"]) for r in rows]
        ax.plot(t, err, "o-", color=INK, lw=1.5, ms=4)
        ax.axhline(ALARM_DEG, color=BAD, lw=1, label="alarm threshold (0.4 deg)")
        if has_knock:
            ax.axhline(1.0, color=QUIET, lw=1, ls="--", label="size of the knock (1 deg)")
            knocked = [r["knocked"] == "1" for r in rows]
            if any(knocked):
                ax.axvspan(t[knocked.index(True)], t[-1], color=BAD, alpha=0.06)
                ax.annotate("checks after the knock", (t[knocked.index(True)] + 0.3, 1.14), fontsize=9, color=BAD)
        alarm = [i for i, r in enumerate(rows) if r["health"] == "drifted"]
        if alarm:
            label = "alarm raised" if has_knock else "false alarm raised"
            ax.plot(t[alarm[0]], err[alarm[0]], "o", color=BAD, ms=12, mfc="none", mew=2, label=label)
        ax.set_ylim(0, 1.3)
        ax.set_ylabel("estimated error (degrees)")
        ax.set_title(title, fontsize=11)
        ax.legend(frameon=False, loc="upper left" if has_knock else "lower right", fontsize=9)
    axes[1].set_xlabel("time into the drive (seconds)")
    fig.tight_layout()
    fig.savefig(os.path.join(docs, "timeline.png"), bbox_inches="tight")
    plt.close(fig)


def motion(results, docs):
    path = os.path.join(results, "test", "window_motion.csv")
    if not os.path.exists(path):
        return
    rows = read(path)
    bins = ((0, 2, "under 2 m\n(standing still)"), (2, 50, "2 to 50 m"), (50, 100, "50 to 100 m"),
            (100, float("inf"), "over 100 m\n(about 50 km/h and up)"))
    labels, shares, counts = [], [], []
    for low, high, label in bins:
        group = [float(r["estimate_deg"]) for r in rows if low <= float(r["metres_travelled"]) < high]
        if not group:
            continue
        bad = sum(e >= ALARM_DEG for e in group)
        labels.append(label)
        shares.append(100 * bad / len(group))
        counts.append((bad, len(group)))
    fig, ax = plt.subplots(figsize=(7.5, 3.8))
    bars = ax.bar(labels, shares, color=[BAD if share > 25 else GOOD for share in shares], width=0.62)
    for bar, (bad, total) in zip(bars, counts):
        ax.annotate(f"{bad} of {total}", (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                    textcoords="offset points", xytext=(0, 5), ha="center", fontsize=10)
    ax.set_ylim(0, max(shares) * 1.25 + 5)
    ax.set_ylabel("windows read as bad\nwith nothing wrong (%)")
    ax.set_xlabel("distance the car covered during the 7.5 s window")
    ax.set_title("Held-out drives: where the false readings come from", fontsize=11)
    fig.savefig(os.path.join(docs, "motion.png"), bbox_inches="tight")
    plt.close(fig)


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    results, docs = sys.argv[1], sys.argv[2]
    os.makedirs(docs, exist_ok=True)
    overlay(results, docs)
    reach(results, docs)
    detection(results, docs)
    timeline(results, docs)
    motion(results, docs)
    print("figures written to", docs)


if __name__ == "__main__":
    main()
