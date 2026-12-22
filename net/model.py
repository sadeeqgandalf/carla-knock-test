"""Step 3. The network: two eyes, compare, vote, add up.

    photo -> eye --.
                    >-- compare: slide one over the other -- vote: every patch says how far, and how sure -- add up -> the turn
    dots  -> eye --'

The first three are learned. The last is plain geometry, so the network never has to learn what a rotation is, or
how this particular car was put together. (CMRNext, 2025, splits the problem the same way; networks that guess the
angle in one go tend to learn the car by heart.)
"""
import torch
import torch.nn as nn
import torch.nn.functional as F

from pairs import DEG, angle_of, rays, turn


class Block(nn.Module):
    """A residual block: learn only what to add. D2L 8.6.2, UDL 11.2. Batch normalization: D2L 8.5, UDL 11.4."""

    def __init__(self, a, b, step=1, apart=1):
        super().__init__()
        self.one, self.two = nn.Conv2d(a, b, 3, step, apart, apart, bias=False), nn.Conv2d(b, b, 3, 1, apart, apart, bias=False)
        self.n1, self.n2 = nn.BatchNorm2d(b), nn.BatchNorm2d(b)
        self.skip = nn.Identity() if a == b and step == 1 else nn.Sequential(nn.Conv2d(a, b, 1, step, bias=False), nn.BatchNorm2d(b))

    def forward(self, x):
        return F.relu(self.skip(x) + self.n2(self.two(F.relu(self.n1(self.one(x))))))


def eye(inputs, out, last_step, width=64):
    """Our rules find edges with a filter made by hand (D2L 7.2.3). This learns its filters (D2L 7.2.4).
    If the picture slides, so do its features: UDL 10.1. That is why comparing by sliding works at all."""
    return nn.Sequential(nn.Conv2d(inputs, 32, 5, 2, 2, bias=False), nn.BatchNorm2d(32), nn.ReLU(),
                         Block(32, width, 2), Block(width, width, last_step), Block(width, width, apart=2), nn.Conv2d(width, out, 1))


class Net(nn.Module):
    def __init__(self, features=32, width=96, reach=14):
        super().__init__()
        self.reach = reach                                       # 14 slides each way, 4 pixels apart: 4 degrees to every side
        self.photo_eye, self.dots_eye = eye(1, features, 1), eye(6, features, 2)      # a feature every 4 pixels, one every 8
        self.vote = nn.Sequential(nn.Conv2d(reach ** 2 + features, width, 1, bias=False), nn.BatchNorm2d(width), nn.ReLU(),
                                  Block(width, width), Block(width, width, apart=2), Block(width, width, apart=4), Block(width, width), nn.Conv2d(width, 4, 1))
        nn.init.zeros_(self.vote[-1].weight)
        nn.init.zeros_(self.vote[-1].bias)
        self.log_share = nn.Parameter(torch.tensor(-3.0))        # neighbouring patches see the same things, so their votes count for less
        self.log_sharp = nn.Parameter(torch.tensor(2.0))         # dot products lie between -1 and 1: stretch them before the softmax

    def compare(self, p, d):
        """How well does a patch of dots fit the photo if I slide it this much? One dot product for each of 196 slides:
        D2L 11.3.1, UDL 12.2."""
        r, (n, c, h, w) = self.reach, d.shape
        p, d = F.pad(F.normalize(p, dim=1), [r // 2 - 1] * 4), F.normalize(d, dim=1)
        around = p.unfold(2, r, 2).unfold(3, r, 2)               # for every patch, the photo's features around it
        fits = d.permute(0, 2, 3, 1).reshape(-1, 1, c) @ around.permute(0, 2, 3, 1, 4, 5).reshape(-1, c, r * r)
        return fits.view(n, h, w, r * r).permute(0, 3, 1, 2)     # (n, 196, h, w), "no slide" in the middle

    def forward(self, photo, dots):
        """For every patch: its slide in degrees (sideways, up-down), the log of its variance, and how well each place fits."""
        p, d = self.photo_eye(photo), self.dots_eye(dots)        # look
        with torch.autocast(photo.device.type, enabled=False):   # from here on in 32 bits: a slide is found from tiny differences between neighbouring fits
            p, d = p.float(), d.float()
            fits = self.compare(p, d) * self.log_sharp.exp()     # compare: 196 places for every patch
            out = self.vote(torch.cat([fits, d], 1))             # vote: how far, and how sure
        return out[:, :2], out[:, 2:].clamp(-7, 5), fits

    def answer(self, photo, dots):
        slide, log_var, _ = self(photo, dots)
        return add_up(slide, log_var, self.log_share)


def add_up(slide, log_var, log_share, rounds=3):
    """The one turn that agrees best with all votes. A sure vote counts more: each is weighted by 1 / variance.

    That is not a trick. If every vote is a bell curve, the turn that makes all votes together most likely is exactly
    this weighted least squares: UDL 5.3.4 with the answer shared by all patches.

    Returns the turn (n, 3) in degrees and how much is known about it (n, 3, 3) in 1/degrees^2. Its inverse is the covariance.
    """
    n, _, h, w = slide.shape
    cells = rays(8, slide.device).view(-1, 3)
    target = cells[None, :, :2] + slide.flatten(2).transpose(1, 2) * DEG
    weight = torch.exp(log_share - log_var).flatten(2).transpose(1, 2)                  # (n, cells, 2)
    R = torch.eye(3, device=slide.device).expand(n, 3, 3)
    for _ in range(rounds):
        q = torch.einsum("nij,kj->nki", R, cells)
        x, y = q[..., 0] / q[..., 2], q[..., 1] / q[..., 2]
        one = torch.ones_like(x)
        sideways = torch.stack([-x * y, one + x * x, -y], -1)                           # what a small turn about each axis does to a patch
        updown = torch.stack([-(one + y * y), x * y, x], -1)
        J = torch.stack([sideways, updown], 2)                                          # (n, cells, 2, 3)
        miss = (target - torch.stack([x, y], -1)) / DEG
        info = torch.einsum("nkai,nka,nkaj->nij", J, weight, J) + 1e-4 * torch.eye(3, device=slide.device)
        push = torch.linalg.solve(info, torch.einsum("nkai,nka,nka->ni", J, weight, miss))
        R = turn(push) @ R
    return angle_of(R), info
