#!/usr/bin/env python3
"""Step 9. Does the file in the car give the same answers on another processor?

    python net/processors.py --tests monitor/build/cdm_tests --file "8 bits=OLD/net.int8.onnx" --file "7 bits=net/knock.int8.onnx" --out results/net/processors.json

A network in 8 bits runs on special instructions where the processor has them (VNNI), and on older ones where not. The older
ones can overflow, see net/export.py. Nobody has ten kinds of car computers on the desk, but QEMU can pretend to be
one of them, slowly. The test itself is monitor/tests/test_same_answers.cpp: one photo, seven knocks, PyTorch's answers.
"""
import argparse
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

KINDS = {"this laptop, with VNNI": None, "AMD Zen 3, without": "EPYC-Milan", "Intel Skylake server, without": "Skylake-Server"}

if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--tests", type=Path, required=True, help="the test program, built with -DCDM_NETWORK=ON")
    a.add_argument("--file", action="append", required=True, help="NAME=FILE, as often as you like")
    a.add_argument("--qemu", default=shutil.which("qemu-x86_64") or "qemu-x86_64")
    a.add_argument("--out", type=Path, required=True)
    a = a.parse_args()
    out = {}
    for name, file in (x.split("=", 1) for x in a.file):
        out[name] = {}
        for kind, cpu in KINDS.items():
            with tempfile.NamedTemporaryFile(suffix=".json") as told:
                subprocess.run([*([a.qemu, "-cpu", cpu] if cpu else []), a.tests.resolve(), "--gtest_filter=SameAnswers.AsPyTorchForSevenKnocks", f"--gtest_output=json:{told.name}"],
                               env={**os.environ, "KNOCK_NET": str(Path(file).resolve())}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                test = json.load(told)["testsuites"][0]["testsuite"][0]
            apart, wider = ([float(v) for k, v in test.items() if k.startswith(start)] for start in ("apart_", "wider_"))
            assert len(apart) == len(wider) == 7, f"{kind}: the test did not run"
            out[name][kind] = {"most_deg": max(apart), "typical_deg": sorted(apart)[3], "width_off": round(max(abs(x - 1) for x in wider), 4), "passes": "failures" not in test}
            print(f"{name:8s} {kind:30s} at most {max(apart):.3f} deg from PyTorch, its give or take off by up to {100 * out[name][kind]['width_off']:.0f}%")
    a.out.write_text(json.dumps(out, indent=1) + "\n")
