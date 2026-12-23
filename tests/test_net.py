"""The parts of practice that fail in silence: a wrong label or a wrong loss gives no error, only a bad network."""
import math
import sys
from pathlib import Path

import pytest

torch = pytest.importorskip("torch")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "net"))
from loss import bell_curve_loss, patient_bell_curve_loss, place_loss, stranger_loss  # noqa: E402
from model import Net, add_up  # noqa: E402
from pairs import DEG, HIGH, LENS, WIDE, draw, example, random_knock, random_window, straight  # noqa: E402
from train import fewer  # noqa: E402

KITTI = torch.tensor([[360.0, 0.0, 305.0], [0.0, 360.0, 86.0], [0.0, 0.0, 1.0]])      # about the lens of KITTI's photos at half size


def listed(name):
    return set((ROOT / name).read_text().split())


def test_no_road_of_a_test_is_practised_on():
    roads, exam, blind = listed("net/roads.txt"), listed("knock/blind_drives_2.txt"), listed("knock/blind_drives_3.txt")
    assert exam < roads and not blind & roads and len(roads - exam) == 27


def test_a_smaller_draw_of_roads_is_part_of_a_larger_one():
    """Otherwise the comparison of 7, 14 and 27 roads would compare different roads, not more of them."""
    roads = sorted(listed("net/roads.txt") - listed("knock/blind_drives_2.txt"))
    assert set(fewer(roads, 7)) < set(fewer(roads, 14)) < set(roads) and fewer(roads, 27) == roads


def street(points, high=187, wide=621):
    """A black photo with a bright spot where each point is seen, and the points as lidar dots."""
    y, x = torch.meshgrid(torch.arange(high), torch.arange(wide), indexing="ij")
    photo = torch.zeros(len(points), 1, high, wide)
    for i, p in enumerate(points):
        u, v = (KITTI @ (p / p[2]))[:2]
        photo[i, 0] = torch.exp(-((x - u) ** 2 + (y - v) ** 2) / 8)
    dots = torch.cat([points, torch.full((len(points), 1), 128.0)], 1)[:, None]
    return photo, dots, KITTI.expand(len(points), 3, 3)


@pytest.mark.parametrize("turned", ["photo", "dots"])
def test_the_label_slides_every_dot_onto_the_thing_it_hit(turned):
    """The one that matters most. Turn the camera, slide the dot as the label says, and it has to sit on its bright spot again."""
    torch.manual_seed(1)
    n = 40
    points = torch.stack([torch.rand(n) * 6 - 3, torch.rand(n) * 1.2 + 0.4, torch.rand(n) * 10 + 12], 1)
    photo, drawn, slide, _ = example(street(points), straight(n, "cpu"), random_knock(n, 2.5, "cpu"), practice=False, turned=turned)
    for i in range(n):
        dot = drawn[i, 2].flatten().argmax()
        spot = photo[i, 0].flatten().argmax()
        at, there = ((k % WIDE, k // WIDE) for k in (dot, spot))
        moved = [at[k] + slide[i, k, at[1] // 8, at[0] // 8] * DEG * LENS for k in (0, 1)]      # degrees to pixels
        assert math.dist(moved, there) < 1.6, f"example {i}"      # one label for a patch of 8 pixels, and whole pixels only


@pytest.mark.parametrize("turned", ["photo", "dots"])
def test_votes_as_the_labels_say_add_up_to_the_answer(turned):
    """In practice with everything random: half of the examples are mirrored, and their labels must be mirrored too."""
    torch.manual_seed(2)
    n = 60
    points = torch.tensor([[0.0, 1.0, 15.0]]).expand(n, 3)
    _, _, slide, truth = example(street(points), random_window(n, device="cpu"), random_knock(n, device="cpu"), practice=True, turned=turned)
    found, _ = add_up(slide, torch.zeros_like(slide), torch.tensor(0.0))
    assert (found - truth).norm(dim=1).max() < 0.02


def test_the_nearer_dot_is_the_one_that_is_drawn():
    dots = torch.tensor([[[0.0, 1.0, 10.0, 10.0], [0.0, 4.0, 40.0, 200.0]]])
    nearness, shine = draw(dots, straight(1, "cpu"))[0, :2]
    assert (nearness > 0).sum() == 1 and shine.max() == pytest.approx(10 / 255)


def widths():
    return torch.linspace(-6, 6, 2401)      # log(sigma^2)


@pytest.mark.parametrize("error", [0.1, 0.5, 2.0])
def test_it_is_cheapest_to_say_the_true_width(error):
    """UDL 5.3.4: for a given error the best sigma is the size of that error. So being honest pays."""
    best = widths()[bell_curve_loss(torch.tensor(error), widths()).argmin()]
    assert torch.exp(best / 2) == pytest.approx(error, rel=0.01)


def test_the_patient_loss_pulls_a_vote_that_gave_up():
    """Same best answer, but a vote that says "no idea" feels its error 50 times less with the plain loss than one that is sure. With the patient one, 7 times."""
    def pull(loss, sigma):
        error = torch.tensor(1.0, requires_grad=True)
        loss(error, torch.tensor(2 * math.log(sigma))).backward()
        return error.grad.item()
    assert pull(bell_curve_loss, 1) / pull(bell_curve_loss, 50 ** 0.5) == pytest.approx(50, rel=0.01)
    assert pull(patient_bell_curve_loss, 1) / pull(patient_bell_curve_loss, 50 ** 0.5) == pytest.approx(50 ** 0.5, rel=0.01)


def test_with_a_strangers_photo_the_best_answer_is_no_idea():
    guesses, logs = torch.linspace(-3, 3, 61)[:, None], widths()[None]
    k = stranger_loss(guesses, logs).argmin().item()
    assert guesses[k // logs.shape[1], 0] == pytest.approx(0, abs=1e-6) and torch.exp(logs[0, k % logs.shape[1]] / 2) == pytest.approx(10, rel=0.01)


def test_the_first_loss_wants_the_true_place():
    slide = torch.zeros(1, 2, 14, 56)
    slide[:, 0] = 4 / (LENS * DEG)                                  # every patch is one place off sideways: 4 pixels
    there, places = torch.ones(1, 14, 56, dtype=torch.bool), torch.arange(196)
    losses = [place_loss(torch.where((places == k)[None, :, None, None], 10.0, 0.0).expand(1, 196, 14, 56), slide, there) for k in range(196)]
    around = [(6 + dy) * 14 + 6 + dx for dy in (0, 1) for dx in (1, 2)]      # "no slide" lies between the four places in the middle; now one further
    assert set(torch.stack(losses).topk(4, largest=False).indices.tolist()) == set(around)


def test_a_sure_vote_counts_more():
    """Half of the patches say that something slid to the side, the other half say that nothing did."""
    slide = torch.zeros(1, 2, 14, 56)
    slide[:, 0, :, ::2] = 1.0
    unsure = torch.zeros_like(slide)
    unsure[:, :, :, 1::2] = math.log(100.0)                         # ten times the give or take
    sideways = lambda votes, log_var: add_up(votes, log_var, torch.tensor(0.0))[0][0, 1].item()
    everyone = sideways(torch.stack([torch.ones(1, 14, 56), torch.zeros(1, 14, 56)], 1), torch.zeros_like(slide))
    assert sideways(slide, torch.zeros_like(slide)) / everyone == pytest.approx(0.5, abs=0.02)
    assert sideways(slide, unsure) / everyone == pytest.approx(100 / 101, abs=0.01)


def test_a_patch_hears_its_neighbours_up_to_23_patches_away():
    """flattened() in tools/summarise.py counts on that number."""
    photo, dots = torch.rand(1, 1, HIGH, WIDE), torch.rand(1, 6, HIGH, WIDE)
    other = dots.clone()
    other[..., :8] = torch.rand(1, 6, HIGH, 8)                      # only the patches at the left edge
    torch.manual_seed(1)
    net = Net().eval()
    torch.nn.init.normal_(net.vote[-1].weight, std=0.1)             # it starts at zero, and would say nothing at all
    with torch.no_grad():
        moved = (net(photo, dots)[0] - net(photo, other)[0]).abs().amax((0, 1, 2))
    assert moved.nonzero().max().item() == 23


def test_what_the_network_gives_back():
    net = Net().eval()
    with torch.no_grad():
        slide, log_var, fits = net(torch.randn(2, 1, HIGH, WIDE), torch.rand(2, 6, HIGH, WIDE))
        answer, info = net.answer(torch.randn(1, 1, HIGH, WIDE), torch.rand(1, 6, HIGH, WIDE))
    assert slide.shape == log_var.shape == (2, 2, 14, 56) and fits.shape == (2, 196, 14, 56)
    assert answer.shape == (1, 3) and torch.linalg.eigvalsh(info).min() > 0
