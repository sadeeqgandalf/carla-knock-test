#!/usr/bin/env python3
"""One photo on its way through the network, as a picture for the README: docs/network.jpg.

    python net/picture.py --drive ~/datasets/kitti_fresh2/2011_09_26/2011_09_26_drive_0106_sync --photo 28 --roads ~/datasets/knock_net --net RUN/honest.pt --out docs/network.jpg --card docs/preview.jpg

The camera is turned 2 degrees to the right, so the photo has moved to the left under the dots. The road is one of the
ten the network never practised on.
"""
import argparse
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image, ImageDraw, ImageFont

from model import Net, add_up
from pairs import HIGH, WIDE, Roads, angle_of, draw, even, look, send, straight, turn
from same import Drive
from train import split

GROUND, TEXT, WARM, COOL = "#0f1112", "#f3f1ec", (255, 138, 92), (92, 200, 255)
CLOSE = (655, 128, 392, 196)         # the two cyclists: left, top, width and height on the full photo


def letters(size, bold=False):
    for name in (("Ubuntu-M.ttf", "DejaVuSans-Bold.ttf") if bold else ("Ubuntu-R.ttf", "DejaVuSans.ttf")):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def colours(eyes, others):
    """32 features are too many to look at. Take the three directions in which both eyes agree best on other roads, as red, green and blue."""
    a, b = others
    u, _, v = torch.linalg.svd((a - a.mean(0)).T @ (b - b.mean(0)) / len(a))
    out = []
    for x, all_of, axes in zip(eyes, others, (u[:, :3], v[:3].T)):
        zero, wide = all_of.mean(0), ((all_of - all_of.mean(0)) @ axes).std(0)
        out.append((((F.normalize(x, dim=0).permute(1, 2, 0) - zero) @ axes / wide) / 5 + 0.5).clamp(0, 1))
    return out


def close_up(photo, K, points, knock, believed, size, part=CLOSE):
    """The part of the photo with the cyclists as the turned camera takes it, and the dots where the car draws them if it
    believes the camera to be turned by `believed`. What stands on the road is warm when near; the road itself is faint."""
    x0, y0, w, h = part
    wide, high = size
    y, x = torch.meshgrid((torch.arange(high) + 0.5) * h / high + y0 - 0.5, (torch.arange(wide) + 0.5) * w / wide + x0 - 0.5, indexing="ij")
    ray = torch.stack([(x - K[0, 2]) / K[0, 0], (y - K[1, 2]) / K[1, 1], torch.ones_like(x)], -1) @ knock      # back to the camera as it was
    u, v = K[0, 0] * ray[..., 0] / ray[..., 2] + K[0, 2], K[1, 1] * ray[..., 1] / ray[..., 2] + K[1, 2]
    grid = torch.stack([(2 * u + 1) / photo.shape[2] - 1, (2 * v + 1) / photo.shape[1] - 1], -1)[None].float()
    seen = F.grid_sample(photo[None], grid, mode="bicubic", align_corners=False)[0].clamp(0, 255) * 0.88
    out = Image.fromarray(seen.permute(1, 2, 0).numpy().astype(np.uint8))
    layer = Image.new("RGBA", out.size)
    pen, p = ImageDraw.Draw(layer), points @ believed.T
    order = torch.argsort(p[:, 2], descending=True)
    for (a, b, z), level in zip(p[order].tolist(), points[order, 1].tolist()):
        if z < 2:
            continue
        x, y = ((K[0, 0] * a / z + K[0, 2]).item() - x0 + 0.5) * wide / w, ((K[1, 1] * b / z + K[1, 2]).item() - y0 + 0.5) * high / h
        t, road = min(1.0, max(0.0, np.log(z / 11) / np.log(2.2))), level > 1.4
        r = 1.3 if road else 2.7 - 1.1 * t
        pen.ellipse([x - r, y - r, x + r, y + r], fill=(*(int(m + (n - m) * t) for m, n in zip((255, 122, 60), COOL)), 70 if road else 255 - int(165 * t)))
    return Image.alpha_composite(out.convert("RGBA"), layer).convert("RGB")


def card(before, after, says):
    """What people see when somebody shares the link: 1200 x 630 pixels, readable when it is small."""
    out = Image.new("RGB", (1200, 630), GROUND)
    pen = ImageDraw.Draw(out)
    pen.text((40, 22), "The camera got knocked.", font=letters(58, True), fill=TEXT)
    pen.text((40, 92), "A small network notices, and by how much.", font=letters(40), fill=TEXT)
    for x, picture, words in ((40, before, "Knocked by 2°: the dots miss"), (610, after, f"It says {says:.1f}°: now they fit")):
        out.paste(picture, (x, 222))
        pen.text((x, 172), words, font=letters(32, True), fill=WARM if x < 100 else COOL)
    return out


@torch.no_grad()
def pairs_of_features(net, roads, batches=6):
    """What the two eyes say about the same places, on roads where nothing is wrong."""
    torch.manual_seed(3)
    seen, felt = [], []
    for some in torch.randperm(len(roads))[:16 * batches].view(-1, 16).tolist():
        photo, dots, K = send(roads.batch(some))
        W = straight(16)
        drawn = draw(dots, W)
        full = F.max_pool2d(drawn[:, 2:3], 8)[:, 0] > 0
        seen.append(F.avg_pool2d(F.normalize(net.photo_eye(even(look(photo, K, W))), dim=1), 2).permute(0, 2, 3, 1)[full])
        felt.append(F.normalize(net.dots_eye(drawn), dim=1).permute(0, 2, 3, 1)[full])
    return torch.cat(seen), torch.cat(felt)


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--roads", type=Path, required=True)
    a.add_argument("--net", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--drive", type=Path, required=True)
    a.add_argument("--photo", type=int, required=True)
    a.add_argument("--card", type=Path, help="also make the picture for shared links")
    a = a.parse_args()
    net = Net().cuda().eval()
    net.load_state_dict(torch.load(a.net, weights_only=True))
    raw = Drive(a.drive)
    photo, dots, K = send(raw.batch([a.photo]))
    W, k = straight(1), turn(torch.tensor([[0.0, -2.0, 0.0]], device="cuda"))
    window, drawn = look(photo, K, W @ k), draw(dots, W)
    with torch.no_grad():
        slide, log_var, _ = net(even(window), drawn)
        answer, info = add_up(slide, log_var, net.log_share)
        eyes = net.photo_eye(even(window))[0], net.dots_eye(drawn)[0]
    turned = angle_of(W.transpose(1, 2) @ turn(answer) @ W)[0].tolist()
    sure = torch.linalg.inv(info)[0].diagonal().sqrt().tolist()
    print("it says", [round(x, 2) for x in turned], "give or take", [round(x, 2) for x in sure])

    big = 2
    grey = Image.fromarray((window[0, 0].clamp(0, 1).cpu().numpy() * 255).astype(np.uint8)).resize((WIDE * big, HIGH * big), Image.BICUBIC).convert("RGB")
    dark = Image.eval(grey, lambda v: int(v * 0.62))

    # Zoomed in on the cyclists: the same photo twice, and only the dots move.
    colour = torch.from_numpy(np.asarray(Image.open(a.drive / f"image_02/data/{raw.names[a.photo]}.png").convert("RGB")).copy()).permute(2, 0, 1).float()
    lens, points = torch.from_numpy(raw.K).float(), dots[0, dots[0, :, 2] > 1, :3].cpu()
    knock, still, found = k[0].cpu(), torch.eye(3), turn(torch.tensor([turned]))[0]
    tall = 2 * HIGH * big
    pictures = [close_up(colour, lens, points, knock, believed, (WIDE * big, tall)) for believed in (still, found)]
    if a.card:
        card(*(close_up(colour, lens, points, knock, believed, (550, 378), (742, 152, 262, 180)) for believed in (still, found)), np.linalg.norm(turned)).save(a.card, quality=90)

    there = F.max_pool2d(drawn[:, 2:3], 8)[0, 0] > 0
    one, two = colours(eyes, pairs_of_features(net, Roads(a.roads, split(a.roads)[1])))
    paint = lambda c: Image.fromarray((c.cpu().numpy() * 255).astype(np.uint8)).resize((WIDE * big, HIGH * big), Image.NEAREST)
    pictures += [paint(one), paint(two * there[..., None])]
    for axis, colour in ((0, WARM), (1, COOL)):   # who is sure: a patch glows as much as its vote weighs, 1 / variance
        weight = torch.exp(-log_var[0, axis])
        mask = Image.fromarray((weight / weight.max() * 215).cpu().numpy().astype(np.uint8)).resize((WIDE * big, HIGH * big), Image.NEAREST)
        pictures.append(Image.composite(Image.new("RGB", dark.size, colour), dark, mask))

    pad, gap, head, w = 28, 28, 46, WIDE * big
    words = ["The camera got turned 2° to the right. The dots miss the cyclists.", f"The network says {abs(turned[1]):.1f}° to the {'right' if turned[1] < 0 else 'left'}, give or take {sure[1]:.1f}°. Now they fit.",
             "One eye looks at the photo", "The other looks at the dots: the same colours, a little further right", "Whose vote counts for sideways?", "Whose vote counts for up and down?"]
    sheet = Image.new("RGB", (2 * w + 2 * pad + gap, sum(p.height + head + 20 for p in pictures[::2]) + 2 * pad - 20), GROUND)
    pen, y = ImageDraw.Draw(sheet), pad
    for i, (image, told) in enumerate(zip(pictures, words)):
        x = pad + (i % 2) * (w + gap)
        pen.text((x, y), told, font=letters(29 if i < 2 else 26, i < 2), fill=TEXT)
        sheet.paste(image, (x, y + head))
        y += (image.height + head + 20) * (i % 2)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(a.out, quality=86)
    print(a.out, sheet.size, a.out.stat().st_size // 1000, "KB")
