"""Cycle-level differential test, post-synthesis area and timing."""

import json
import os
import random
import subprocess
import sys
from pathlib import Path

from studio import ROOT, check, lab, program, reject, sha

sys.path.insert(0, str(lab(2)))
from replay import project


def tiles(out, path):
    base = Path("build/array-design/stream/Vprojection_stream")
    subprocess.run(["make", str(base)], cwd=ROOT, check=True)
    out.mkdir(exist_ok=True, parents=True)
    bench = out / "fold.cpp"
    original = (lab(2) / "tile_tb.cpp").read_text()
    # Reset in A/B, inside EXEC, and after the first pending output.
    bench.write_text(
        original.replace("Vprojection_stream", "Vprojection_fold")
        .replace("macs == k", "macs == m*k")
        .replace(
            "(phase == 0 ? 3 : (streaming && phase == 1 ? 5 : 6))",
            "(phase == 0 ? 1 : (phase == 1 ? 3 : 12))",
        )
    )
    subprocess.run(
        [
            "verilator",
            "--cc",
            "--exe",
            "--build",
            "--trace",
            "-Wno-UNSIGNED",
            "--top-module",
            "projection_fold",
            "--Mdir",
            out,
            "-CFLAGS",
            "-DSTREAM_TILE",
            path,
            bench,
        ],
        check=True,
        cwd=ROOT,
    )
    return {"stream": ROOT / base, "fold": out / "Vprojection_fold"}


def run(t):
    synth = t.use(14, "compare.py").synth
    lib = Path(
        os.environ.get(
            "AIM_LIBERTY",
            Path.home()
            / "asic-lab/pdks/sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib",
        )
    )
    bins = tiles(t.out / "obj", t.path)
    fixture = lab(2) / "projection-fixture.json"
    cases = [
        (str(item["width"]) + name, x, item["weight_i8"])
        for item in json.loads(fixture.read_text())["models"]
        for name, x in item["inputs"].items()
    ]
    rng = random.Random(t.seed)

    def data(m, k):
        return [[rng.randint(-128, 127) for _ in range(k)] for _ in range(m)]

    for m in range(1, 6):
        for n in range(1, 6):
            for k in (1, rng.randint(2, 31), 32):
                cases.append(("", data(m, k), data(n, k)))
    result = {}
    for name, b in bins.items():
        out = t.out / name
        out.mkdir(exist_ok=True)
        perf = synth(
            "projection_" + name,
            lib,
            program("sta"),
            out,
            t.path if name == "fold" else None,
        )
        check(perf["setup_slack_ns"] >= 0, "setup")
        for label, x, w in cases:
            m, k, n = len(x), len(x[0]), len(w)
            _, row = project(
                b,
                x,
                w,
                bubbles=not label,
                trace=out / (label + ".vcd") if label else None,
            )
            count = (
                sum(
                    1 + 2 * k + k * (min(4, m - i) if name == "fold" else 0)
                    for i in range(0, m, 4)
                )
                * ((n + 3) // 4)
                + m * n
            )
            check(
                row["cycles"] == count + row["handshake_wait_cycles"],
                "cycle prediction",
            )
            if label:
                row["lane_use_all_cycles"] = (
                    m * n * k / row["cycles"] / (4 if name == "fold" else 16)
                )
                perf[label] = row
        result[name] = perf

    def flip():
        expected = project(bins["fold"], [[-128, 1]], [[127, -1]])[0]
        actual = project(bins["fold"], [[-128, 1]], [[127, 127]])[0]
        check(actual == expected, "weight sign bit output[0,0]")

    return dict(
        cases=len(cases),
        clock_ns=50,
        liberty=sha(lib),
        fixture=sha(fixture),
        perf=result,
        faults=[reject("flip B[1].7", "sign bit", flip)],
    )
