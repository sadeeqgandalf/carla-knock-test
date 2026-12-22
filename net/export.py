#!/usr/bin/env python3
"""Step 7. Out of PyTorch, into the car.

    python net/export.py pack   --net RUN/honest.pt --roads ~/datasets/knock_net --out DEPLOY     network -> net.onnx, and some examples
    python net/export.py shrink --out DEPLOY                                                    net.onnx -> net.int8.onnx
    python net/export.py time   --out DEPLOY --threads 1 2 4                                    how long does one photo take?

The C++ monitor runs either file: monitor/build/cdm network --net DEPLOY/net.int8.onnx --drive ...
`pack` needs PyTorch, the other two only onnxruntime. In the car there is no Python at all.

What is in the file: from the two pictures to the votes, one slide and one weight for every patch. Adding the votes up
is plain geometry and stays in C++, where it can be tested with numbers worked out by hand.

Shrinking stores each number in 8 bits instead of 32. For that you have to know how large the numbers get in every
layer, so a few hundred examples from the *practice* roads run through it first. That is called calibration too, but
has nothing to do with the camera's.

The weights use only 7 of their 8 bits. A processor without special instructions for such networks (VNNI) adds two
products in 16 bits, and with all 8 bits such a sum can overflow. It is then cut off, without a word. Our first file did
that: on the laptop it was 0.03 degrees away from PyTorch, on an older processor 0.18. Now both say the same.
monitor/tests/test_same_answers.cpp checks it on whatever processor it runs.
"""
import argparse
import json
import time
from pathlib import Path

import numpy as np

EXAMPLES = 160


def pack(a):
    import onnx
    import torch
    from model import Net
    from pairs import HIGH, WIDE, Roads, draw, look, random_knock, random_window, send, turn
    from train import split

    class Car(torch.nn.Module):
        """What the car runs: a grey picture from 0 to 1 and the drawn dots in, every patch's slide and weight out."""

        def __init__(self, net):
            super().__init__()
            self.net = net

        def forward(self, photo, dots):
            mean = photo.mean((2, 3), keepdim=True)
            spread = ((photo - mean) ** 2).sum((2, 3), keepdim=True) / (HIGH * WIDE - 1)
            slide, log_var, _ = self.net((photo - mean) / (spread.sqrt() + 0.02), dots)
            return slide, torch.exp(self.net.log_share - log_var)

    net = Net().eval()
    net.load_state_dict(torch.load(a.net, weights_only=True, map_location="cpu"))
    car, shapes = Car(net).eval(), (torch.rand(1, 1, HIGH, WIDE), torch.rand(1, 6, HIGH, WIDE))
    torch.onnx.export(car, shapes, a.out / "net.onnx", input_names=["photo", "dots"], output_names=["slide", "weight"], opset_version=20, dynamo=True, external_data=False)
    model = onnx.load(str(a.out / "net.onnx"))
    for node in model.graph.node:
        del node.metadata_props[:]        # PyTorch notes for every layer which line of which file it comes from, home folder and all
    onnx.checker.check_model(model)
    onnx.save(model, str(a.out / "net.onnx"))

    # Examples to measure the size of the numbers with, from the roads it practised on, turned as in practice.
    roads = Roads(a.roads, split(a.roads)[0])
    torch.manual_seed(5)
    photos, dots = [], []
    for some in torch.randperm(len(roads))[:EXAMPLES].view(-1, 16).tolist():
        photo, points, K = send(roads.batch(some))
        W = random_window(16)
        photos.append(look(photo, K, turn(random_knock(16)).transpose(1, 2) @ W).cpu().numpy())
        dots.append(draw(points, W).cpu().numpy())
    photos, dots = np.concatenate(photos), np.concatenate(dots)
    np.savez_compressed(a.out / "examples.npz", photo=photos.astype(np.float16), dots=dots.astype(np.float16))
    with torch.no_grad():
        slide, weight = car(torch.from_numpy(photos[:16].astype(np.float16)).float(), torch.from_numpy(dots[:16].astype(np.float16)).float())
    np.savez(a.out / "answers.npz", slide=slide.numpy(), weight=weight.numpy())
    print("net.onnx", (a.out / "net.onnx").stat().st_size // 1000, "KB")


def session(path, threads):
    import onnxruntime as ort
    options = ort.SessionOptions()
    options.intra_op_num_threads = threads
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")      # don't burn the processor between two photos
    return ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])


def compare(a, name):
    """The same examples through PyTorch and through this file. Weighted, because a patch that says "no idea" may say it either way."""
    examples, right = np.load(a.out / "examples.npz"), np.load(a.out / "answers.npz")
    run = session(a.out / name, 4)
    got = [run.run(None, {"photo": examples["photo"][i:i + 1].astype(np.float32), "dots": examples["dots"][i:i + 1].astype(np.float32)}) for i in range(len(right["slide"]))]
    slide, weight = (np.concatenate(x) for x in zip(*got))
    off = np.abs(slide - right["slide"])
    print(f"{name}: a vote differs from PyTorch's by {np.average(off, weights=right['weight']):.5f} deg, its weight by {100 * np.median(np.abs(weight / right['weight'] - 1)):.2f}%")


def shrink(a):
    from onnxruntime.quantization import CalibrationDataReader, CalibrationMethod, QuantFormat, QuantType, quantize_static
    from onnxruntime.quantization.shape_inference import quant_pre_process
    examples = np.load(a.out / "examples.npz")
    photo, dots = examples["photo"], examples["dots"]

    class Reader(CalibrationDataReader):
        def __init__(self):
            self.at = 0

        def get_next(self):
            i, self.at = self.at, self.at + 1
            return None if i >= len(photo) else {"photo": photo[i:i + 1].astype(np.float32), "dots": dots[i:i + 1].astype(np.float32)}

    compare(a, "net.onnx")
    quant_pre_process(str(a.out / "net.onnx"), str(a.out / "ready.onnx"), skip_symbolic_shape=True)   # every size is fixed, nothing to work out
    quantize_static(str(a.out / "ready.onnx"), str(a.out / "net.int8.onnx"), Reader(), quant_format=QuantFormat.QDQ, per_channel=True, activation_type=QuantType.QUInt8, weight_type=QuantType.QInt8,
                    reduce_range=a.bits == 7, calibrate_method=CalibrationMethod.MinMax, op_types_to_quantize=["Conv", "MatMul", "Add", "Relu"] if a.ops is None else a.ops, nodes_to_exclude=a.leave)
    (a.out / "ready.onnx").unlink()
    compare(a, "net.int8.onnx")
    print("size:", ", ".join(f"{n} {(a.out / n).stat().st_size / 1e6:.2f} MB" for n in ("net.onnx", "net.int8.onnx")))


def clock(a):
    """The typical time, and the slowest in a hundred: a late answer is a wrong answer."""
    examples, table = np.load(a.out / "examples.npz"), {}
    photo, dots = examples["photo"][:32].astype(np.float32), examples["dots"][:32].astype(np.float32)
    for name in ("net.onnx", "net.int8.onnx"):
        for threads in a.threads:
            run, times = session(a.out / name, threads), []
            for i in range(a.rounds + 20):
                start = time.perf_counter()
                run.run(None, {"photo": photo[i % 32:i % 32 + 1], "dots": dots[i % 32:i % 32 + 1]})
                times.append(1000 * (time.perf_counter() - start))
            typical, slow = np.percentile(times[20:], (50, 99))
            table[f"{name} {threads}"] = {"typical": round(typical, 2), "slow": round(slow, 2)}
            print(f"{name:14s} {threads} threads: {typical:5.1f} ms, the slowest in a hundred {slow:5.1f} ms", flush=True)
    (a.out / "times.json").write_text(json.dumps(table, indent=1) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=["pack", "shrink", "time"])
    p.add_argument("--net", type=Path)
    p.add_argument("--roads", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--threads", type=int, nargs="*", default=[1, 2, 4])
    p.add_argument("--rounds", type=int, default=400)
    p.add_argument("--bits", type=int, choices=[7, 8], default=7, help="how many bits of a weight to use")
    p.add_argument("--ops", nargs="*", help="which kinds of layers to shrink")
    p.add_argument("--leave", nargs="*", default=[], help="layers to leave alone, by name")
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    {"pack": pack, "shrink": shrink, "time": clock}[a.what](a)
