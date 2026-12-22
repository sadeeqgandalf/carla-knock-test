"""Step 4. The two losses, both straight from the recipe in UDL 5.2 (page 60).

FIRST LOSS: which of these 196 places fits best? The answer is one of 196 classes, so the distribution is a softmax,
and -log probability is the cross-entropy of D2L 4.1.2 (page 130) and UDL 5.5 (page 67). It teaches the two eyes to
give matching things matching features.

SECOND LOSS: exactly how far, and how sure? The answer is a number.

1. Choose a distribution for the answer.       A bell curve: "about 2 degrees, give or take 0.1".
2. Let the network predict its parameters.     The middle (mu) and the width (sigma). Both change from photo to photo.
3. Loss = -log probability of the true answer. Below.
4. When it runs in the car, use the middle.    And the width: it says whether to trust the answer.

Written out, this is UDL equation 5.15 (page 64):

    loss = error^2 / (2 sigma^2) + log(sigma) + a constant

The first part punishes being wrong while sure. The second punishes being unsure. For a given error the cheapest width
is sigma = |error| (set the derivative to zero), so the network pays least by being honest. With sigma fixed, only
error^2 is left: that is the ordinary squared loss of D2L 3.1.3 (page 88).
"""
import torch
import torch.nn.functional as F

from pairs import DEG, LENS


def place_loss(fits, slide, there):
    """Cross-entropy over the places. The true place lies between four of them, so they share the label.
    `there` marks the patches that have dots at all."""
    n, ways, h, w = fits.shape
    r = int(ways ** 0.5)
    at = slide * (LENS * DEG / 4) + (r - 1) / 2                              # places are 4 pixels apart, no slide is in the middle
    low = at.floor().clamp(0, r - 2)
    part = (at - low).clamp(0, 1)
    label = torch.zeros_like(fits)
    for dy in (0, 1):
        for dx in (0, 1):
            share = (part[:, 0] if dx else 1 - part[:, 0]) * (part[:, 1] if dy else 1 - part[:, 1])
            label.scatter_add_(1, ((low[:, 1] + dy) * r + low[:, 0] + dx).long()[:, None], share[:, None])
    inside = there & (at > 0).all(1) & (at < r - 1).all(1)
    return (-(label * F.log_softmax(fits, 1)).sum(1) * inside).sum() / inside.sum().clamp(min=1)


def bell_curve_loss(error, log_var):
    """One number per vote. log_var is log(sigma^2), so sigma can never become negative."""
    return 0.5 * (error ** 2 * torch.exp(-log_var) + log_var)


def patient_bell_curve_loss(error, log_var, patience=0.5):
    """The same, with each vote weighted by its own variance^patience (not followed by the gradient).

    With the plain loss, a patch that starts out wrong soon learns to say "I don't know". Its error is then divided by
    a large variance, hardly pulls any more, and it never learns to look. (Seitzer et al., 2022, "On the pitfalls of
    heteroscedastic uncertainty estimation".) The best answer stays the same; only the way there changes.

    It didn't help here. After 16,000 steps the plain loss was 0.30 and 0.33 degrees off on new roads, this one 0.33 and
    0.35 (two random starts each, net/README.md). Networks 1 to 3 have it inside. The next one won't: train.py --plain.
    """
    return bell_curve_loss(error, log_var) * torch.exp(log_var.detach() * patience)


def stranger_loss(slide, log_var, anything=10.0):
    """The photo belongs to another road, so nobody can know the slide: it could be anything within +-10 degrees.
    This is the bell curve loss, averaged over all those answers. It is lowest at "0, give or take 10"."""
    return 0.5 * ((slide ** 2 + anything ** 2) * torch.exp(-log_var) + log_var)


def turn_loss(turn, info, truth):
    """The same recipe for the final answer, three numbers with one 3 x 3 covariance: error^2 / variance becomes e' info e."""
    e = turn - truth
    return 0.5 * (torch.einsum("ni,nij,nj->n", e, info, e) - torch.linalg.slogdet(info)[1])
