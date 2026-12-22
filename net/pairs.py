"""Step 2. Make training examples. Nobody labels anything.

The camera was fine on these roads, so we turn the photo ourselves by a random angle. That angle is the label.

It has to be the photo. A knocked camera takes a different photo, and the car goes on drawing the dots where they
always were. Our first network practised with turned dots, which is just as easy and gives the same labels. But then
the lidar's rings turn along, and that never happens in a car. Shown a black photo, that network still read 45% of an
up-down knock and 42% of a tilt off the rings. (D2L 4.7 is about this: practice that differs from the job. It opens
with a bank whose model judges people by their shoes.)

The whole scene, photo and dots together, is also seen through a window turned a little at random. So the horizon is
not always in the same row, and learning that row by heart does not pay.

Everything here runs on the graphics card, for a whole batch at once.
"""
import json
import math
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

WIDE, HIGH, LENS = 448, 112, 360.0   # the window: 64 by 18 degrees, one degree is 6.3 pixels
DOWN = 3.0                           # it looks a little down, because the lidar has no beams above the horizon
DEG = math.pi / 180
UNIT = 0.0025                        # metres per step in the stored dots, see prepare.py


def turn(w):
    """Rotation vectors (n, 3) in degrees, as right-down-ahead: x tilts up or down, y turns sideways, z rolls. To matrices."""
    w = w * DEG
    x, y, z = w.unbind(-1)
    o = torch.zeros_like(x)
    W = torch.stack([o, -z, y, z, o, -x, -y, x, o], -1).view(*w.shape[:-1], 3, 3)
    size = ((w ** 2).sum(-1) + 1e-16).sqrt()[..., None, None]
    return torch.eye(3, device=w.device) + torch.sin(size) / size * W + (1 - torch.cos(size)) / size ** 2 * (W @ W)   # Rodrigues


def angle_of(R):
    """The way back: matrices to rotation vectors in degrees. For the small turns used here."""
    w = torch.stack([R[..., 2, 1] - R[..., 1, 2], R[..., 0, 2] - R[..., 2, 0], R[..., 1, 0] - R[..., 0, 1]], -1) / 2
    s = w.norm(dim=-1, keepdim=True).clamp(max=1)
    return w * torch.where(s > 1e-6, torch.asin(s) / s.clamp(min=1e-6), torch.ones_like(s)) / DEG


def rays(step=1, device="cuda"):
    """Where every pixel of the window looks (or the middle of every cell of `step` pixels): (h, w, 3), third number 1."""
    u = (torch.arange(WIDE // step, device=device) + 0.5) * step - 0.5
    v = (torch.arange(HIGH // step, device=device) + 0.5) * step - 0.5
    v, u = torch.meshgrid(v, u, indexing="ij")
    return torch.stack([(u - (WIDE - 1) / 2) / LENS, (v - (HIGH - 1) / 2) / LENS, torch.ones_like(u)], -1)


def look(photo, K, view):
    """The photo through a window turned by `view`. Turning a camera only slides and stretches its picture."""
    d = torch.einsum("nij,hwi->nhwj", view, rays(device=photo.device))   # view^T times ray: back to the real camera
    u = K[:, 0, 0, None, None] * d[..., 0] / d[..., 2] + K[:, 0, 2, None, None]
    v = K[:, 1, 1, None, None] * d[..., 1] / d[..., 2] + K[:, 1, 2, None, None]
    h, w = photo.shape[-2:]
    grid = torch.stack([(2 * u + 1) / w - 1, (2 * v + 1) / h - 1], -1)
    return F.grid_sample(photo, grid, mode="bilinear", padding_mode="border", align_corners=False)


def draw(dots, R, coarse=1):
    """The dots as the car believes them to be: a picture of nearness and shine. Where two meet, the nearer one wins. For `coarse`, see example()."""
    n = len(dots)
    p = torch.einsum("nij,nkj->nki", R, dots[..., :3])
    z = p[..., 2].clamp(min=0.1)
    u = (LENS * p[..., 0] / z + (WIDE - 1) / 2).round().long()
    v = (LENS * p[..., 1] / z + (HIGH - 1) / 2).round().long()
    seen = (dots[..., 2] > 1) & (p[..., 2] > 1) & (u >= 0) & (u < WIDE) & (v >= 0) & (v < HIGH)
    near = (1 - z.log() / math.log(80)).clamp(0.001, 1)            # 0 at 80 m, about a half at 10 m
    both = (near * 10000).round() * 256 + dots[..., 3]             # one number, so that shine travels with nearness
    high, wide = HIGH // coarse, WIDE // coarse
    flat = torch.zeros(n, high * wide, device=dots.device).scatter_reduce_(1, torch.where(seen, v // coarse * wide + u // coarse, 0), torch.where(seen, both, 0.0), "amax")
    flat = flat.view(n, 1, high, wide).repeat_interleave(coarse, 2).repeat_interleave(coarse, 3)
    full = F.max_pool2d(flat, (5, 3), 1, (2, 1))                   # the rings are 3 pixels apart: fill the gaps
    parts = [f(x) for x in (flat, full) for f in (lambda x: (x / 256).floor() / 10000, lambda x: x % 256 / 255, lambda x: (x > 0).float())]
    return torch.cat(parts, 1)                                     # nearness, shine, is there a dot; as measured and filled


def slide_of(knock, step=8):
    """What every cell should answer: how far, in degrees, its dots must slide to be right again. (n, 2, h, w)"""
    d = rays(step, knock.device)
    back = torch.einsum("nij,hwi->nhwj", knock, d)                 # knock^T times ray
    return ((back[..., :2] / back[..., 2:] - d[..., :2]) / DEG).permute(0, 3, 1, 2)


class Roads:
    """The prepared drives, as one long list of (drive, photo number)."""

    def __init__(self, folder, names):
        self.drives = [json.loads((Path(folder) / f"{n}.json").read_text()) for n in names]
        for d in self.drives:
            d["photos"] = np.load(Path(folder) / f"{d['name']}.photos.npy", mmap_mode="r")
            d["dots"] = np.load(Path(folder) / f"{d['name']}.dots.npy", mmap_mode="r")
        self.list = [(i, k) for i, d in enumerate(self.drives) for k in range(len(d["frames"]))]

    def __len__(self):
        return len(self.list)

    def batch(self, which, high=190, wide=624):
        """Photos padded to one size, dots in metres, lenses. On the processor, ready to be sent over."""
        photo = np.zeros((len(which), 1, high, wide), np.uint8)
        dots = np.zeros((len(which), self.drives[0]["dots"].shape[1], 4), np.int16)
        K = np.zeros((len(which), 3, 3), np.float32)
        for j, w in enumerate(which):
            i, k = self.list[w]
            d = self.drives[i]
            h, b = d["photos"].shape[1:]
            photo[j, 0, :h, :b] = d["photos"][k]
            photo[j, 0, :h, b:] = photo[j, 0, :h, b - 1:b]
            photo[j, 0, h:] = photo[j, 0, h - 1]
            dots[j] = d["dots"][k]
            K[j] = d["K"]
        return torch.from_numpy(photo), torch.from_numpy(dots), torch.from_numpy(K)


def send(batch, device="cuda"):
    photo, dots, K = (x.pin_memory().to(device, non_blocking=True) for x in batch)
    dots = dots.float()
    dots[..., :3] *= UNIT
    return photo.float() / 255, dots, K


def even(photo):
    """Every photo with the same average and the same contrast."""
    mean, spread = photo.mean((2, 3), keepdim=True), photo.std((2, 3), keepdim=True)
    return (photo - mean) / (spread + 0.02)


def straight(n, device="cuda"):
    """The window as it is used in the car: only looking a little down."""
    return turn(torch.tensor([[DOWN, 0.0, 0.0]], device=device).expand(n, 3))


def random_window(n, most=(3.0, 8.0, 3.0), device="cuda"):
    """The whole view turned a little at random, photo and dots together."""
    w = (torch.rand(n, 3, device=device) * 2 - 1) * torch.tensor(most, device=device)
    return turn(w) @ straight(n, device)


def random_knock(n, most=3.5, device="cuda", flat=False):
    """Half of them anywhere up to 3.5 degrees on each axis, a third small, the rest straight along one axis. If `flat`, all of them anywhere."""
    w = (torch.rand(n, 3, device=device) * 2 - 1) * most
    if flat:
        return w
    kind = torch.rand(n, device=device)
    small = torch.randn(n, 3, device=device) * 0.6
    one = F.one_hot(torch.randint(3, (n,), device=device), 3) * w
    return torch.where((kind < 0.5)[:, None], w, torch.where((kind < 0.83)[:, None], small, one)).clamp(-most, most)


def example(batch, window, knock, practice=True, variety=True, turned="photo", coarse=1):
    """One batch: the photo, the drawn dots, and the answers. In practice the light and the side of the road vary too,
    and with `variety` also how sharp the photo is, how many dots there are, and where exactly the lidar sits.
    With coarse=2 photo and dots are drawn at half the size and stretched again: the same network, with half the detail."""
    photo, dots, K = batch
    if coarse > 1:
        photo = F.interpolate(F.avg_pool2d(photo, coarse, ceil_mode=True), scale_factor=coarse, mode="bilinear", align_corners=False)
    if practice and variety:
        n, m, on = *dots.shape[:2], dots.device
        kept = torch.rand(n, m, 1, device=on) > torch.rand(n, 1, 1, device=on) * 0.6                  # up to 60% of the dots missing
        moved = torch.cat([torch.randn(n, 1, 3, device=on) * 0.02, torch.zeros(n, 1, 1, device=on)], 2)
        dots = (dots + moved * (dots[..., 2:3] > 0)) * kept                                           # give or take 2 cm: nobody measures it better
    # How far every patch of dots has to slide to sit right again is the label. It is the same either way.
    R = turn(knock)
    if turned == "photo":
        seen, drawn, slide = look(photo, K, R.transpose(1, 2) @ window), draw(dots, window, coarse), slide_of(R)
    else:
        seen, drawn, slide = look(photo, K, window), draw(dots, R @ window, coarse), slide_of(R)
    if practice:
        n, on = len(photo), photo.device
        if variety:
            seen = torch.lerp(seen, F.avg_pool2d(seen, 3, 1, 1), torch.rand(n, 1, 1, 1, device=on))   # out of focus
        seen = seen.clamp(0.001, 1) ** torch.exp(torch.randn(n, 1, 1, 1, device=on) * 0.35)           # darker or lighter
        seen = seen + torch.randn_like(seen) * torch.rand(n, 1, 1, 1, device=on) * 0.04               # grain
        flip = torch.rand(n, device=on) < 0.5                                                         # as if in a mirror
        seen, drawn = (torch.where(flip[:, None, None, None], x.flip(-1), x) for x in (seen, drawn))
        slide = torch.where(flip[:, None, None, None], slide.flip(-1) * torch.tensor([-1.0, 1.0], device=on)[:, None, None], slide)
        knock = torch.where(flip[:, None], knock * torch.tensor([1.0, -1.0, -1.0], device=on), knock)
    return even(seen), drawn, slide, -knock
