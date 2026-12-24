"""Build or reproduce a reference capstone with an external Lab 34 measurement."""

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

if __package__:
    from .studio import BUILD, ROOT, Task, check, lab, module, sha, source, write
else:
    from studio import BUILD, ROOT, Task, check, lab, module, sha, source, write


EXTRA = (
    "tools/delivery.py",
    "tools/studio.py",
    "tools/learn/scheduling.py",
    "models/byte_lm.py",
    "models/deploy.py",
    "labs/10-language-model/python-help.json.gz",
    "labs/01-linear257/guest.ld",
    "labs/01-linear257/start.S",
    "labs/03-rv32-generation/build_guest.py",
    "labs/03-rv32-generation/soc_tb.cpp",
    "hardware/ip/picorv32/picorv32.v",
    "runtime/rv32_console.h",
    "runtime/rv32_cycle.h",
    "labs/24-design-challenge/profile.h",
    "labs/24-design-challenge/grouped.h",
)


def read(path):
    return json.loads(path.read_bytes())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def config_digest(recipe):
    """Reconstruct Lab 26 word_dma config bytes without invoking the routing flow."""
    config = {
        "DESIGN_NAME": "projection_mmio",
        "PDK": "sky130A",
        "STD_CELL_LIBRARY": "sky130_fd_sc_hd",
        "VERILOG_FILES": [
            f"dir::{name}.sv"
            for name in ("mac_int8", "projection_stream", "projection_mmio")
        ],
        "CLOCK_PORT": "clk",
        "CLOCK_PERIOD": 50,
        "FP_SIZING": "absolute",
        "DIE_AREA": [0, 0, 650, 650],
        "FALLBACK_SDC": "dir::timing.sdc",
        "PNR_SDC_FILE": "dir::repair.sdc",
        "SIGNOFF_SDC_FILE": "dir::timing.sdc",
        "PL_RESIZER_HOLD_SLACK_MARGIN": 0.4,
        "GRT_RESIZER_HOLD_SLACK_MARGIN": 0.45,
        **recipe,
    }
    return digest((json.dumps(config, indent=2) + "\n").encode())


def check_recipes(results):
    common = module(source(34)).recipe()
    expected = {
        "common": common,
        "stream": common,
        "fold": {
            **common,
            "GRT_DESIGN_REPAIR_MAX_CAP_PCT": 50,
            "GRT_DESIGN_REPAIR_MAX_SLEW_PCT": 50,
        },
    }
    for name, recipe in expected.items():
        row = results if name == "common" else results["measured"][name]
        # JSON comparison distinguishes true from 1 and integers from floats.
        check(
            json.dumps(row.get("recipe"), sort_keys=True)
            == json.dumps(recipe, sort_keys=True),
            f"Lab 34 {name} repair recipe",
        )
        if name != "common":
            check(
                row["design"]["input_hashes"].get("config.json")
                == config_digest(recipe),
                f"Lab 34 {name} config digest",
            )


def provenance(raw, tools, since):
    measured = json.loads(raw)["results"]["measured"]
    return {
        "tools": tools,
        "since": since,
        "lab34": digest(raw),
        "recipes": {name: measured[name]["recipe"] for name in ("stream", "fold")},
    }


def physical(path, since):
    check(path.is_file() and not path.is_symlink(), "missing Lab 34 report")
    check(0 < since <= path.stat().st_mtime <= time.time(), "stale Lab 34 report")
    raw = path.read_bytes()
    doc = json.loads(raw)
    check(
        doc["lab"] == 34
        and doc["role"] == "reference"
        and doc["status"] == "passed"
        and doc["reference_match"] is True
        and doc["prompt"] == "Th"
        and doc["seed"] == 1034
        and doc["freeze"]
        == digest(
            json.dumps(
                {str(source(34).relative_to(ROOT)): sha(source(34))}, sort_keys=True
            ).encode()
        ),
        "Lab 34 status",
    )
    for archive in lab(34).glob("verified-*.json"):
        archived = read(archive)["results"]["measured"]
        check(
            any(
                doc["results"]["measured"][name]["request"]["logits_sha256"]
                != archived[name]["request"]["logits_sha256"]
                or doc["results"]["measured"][name]["design"]
                != archived[name]["design"]
                for name in ("stream", "fold")
            ),
            "archived Lab 34 results",
        )
    check_recipes(doc["results"])
    base = read(lab(26) / "verified-run.json")["variants"]["word_dma"]
    rtl = ROOT / "hardware/rtl"
    timing = lab(26) / "timing.sdc"
    repair = (
        timing.read_bytes()
        + b"\nset_max_fanout 12 [current_design]\nset_max_transition 0.85 [current_design]\n"
    )
    designs = {}
    for name in ("stream", "fold"):
        d = doc["results"]["measured"][name]["design"]
        sv = source(28) if name == "fold" else rtl / "projection_stream.sv"
        hashes = {
            "timing.sdc": sha(timing),
            "mac_int8.sv": sha(rtl / "mac_int8.sv"),
            "projection_stream.sv": digest(
                sv.read_bytes().replace(b"projection_fold", b"projection_stream")
            ),
            "projection_mmio.sv": digest(
                b"`define AIM_STREAM_SOC\n`define AIM_WORD_DMA\n"
                + (rtl / "projection_mmio.sv").read_bytes()
            ),
        }
        check(
            hashes.items() <= d["input_hashes"].items()
            and d["repair_sdc"] == digest(repair),
            "physical RTL or constraints",
        )
        check(
            d["clock_ns"] == 50
            and d["die_um2"] == 650**2
            and d["stdcell_um2"] > 0
            and d["librelane"]
            and all(d[k] == base[k] for k in ("pdk", "liberty_sha256")),
            "physical process",
        )
        electrical = d["electrical"]
        check(
            len(electrical) == 9
            and d["congestion"]["Total"]["overflow"] == d["detailed_route_errors"] == 0,
            "routing or corners",
        )
        for mode in ("setup", "hold"):
            row = d["timing"][mode]
            corners = row["corners_ns"]
            check(
                corners.keys() == electrical.keys()
                and all(math.isfinite(x) and x >= 0 for x in corners.values())
                and math.isclose(
                    min(corners.values()), row["path"]["slack_ns"], abs_tol=1e-4
                ),
                "physical timing",
            )
        for kind in ("cap", "slew"):
            values = [r[kind] for r in electrical.values()]
            check(
                all(type(x) is int and x >= 0 for x in values)
                and max(values) == d[f"max_{kind}_violations"],
                "electrical count",
            )
        clean = d["max_cap_violations"] == d["max_slew_violations"] == 0
        check(
            d["electrical_limits_met"] is clean and (name != "stream" or clean),
            "electrical gate",
        )
        designs[name] = d
    requests = doc["results"]["measured"]
    check(
        requests["stream"]["request"]["logits_sha256"]
        == requests["fold"]["request"]["logits_sha256"],
        "Lab 34 RTL disagreement",
    )
    # check_file includes the complete source allowlist, execution, run and
    # driver evidence in addition to the design audit. Never reopen the path
    # between delivery checks and chip checks, or hash report-supplied paths.
    chip = module(lab(34) / "optimize.py")
    snapshot = SimpleNamespace(read_text=lambda: raw.decode("utf-8"))
    try:
        chip.check_file(snapshot)
    except KeyError as exc:
        raise ValueError(f"Lab 34 missing required field {exc}") from exc
    except (TypeError, AttributeError, OverflowError, ValueError) as exc:
        raise ValueError(f"Lab 34 audit: {exc}") from exc
    check(
        requests["stream"]["request"]
        == read(BUILD / "31/reference/report.json")["results"]["heads"]["2"]["rtl"],
        "Lab 34 inference mismatch",
    )
    return raw, designs


def toolchain():
    import numpy
    import torch

    gcc = os.getenv("RISCV_CC", "riscv64-unknown-elf-gcc")
    objcopy = (
        os.getenv("RISCV_OBJCOPY")
        or subprocess.check_output([gcc, "-print-prog-name=objcopy"], text=True).strip()
    )
    result = {
        "python": sys.version,
        "torch": str(torch.__version__),
        "numpy": numpy.__version__,
    }
    for name, cmd in (
        ("gcc", gcc),
        ("objcopy", objcopy),
        ("verilator", "verilator"),
        ("cxx", os.getenv("CXX", "c++")),
    ):
        path = shutil.which(cmd)
        check(path, f"missing {cmd}")
        result[name] = {
            "sha256": sha(path),
            "version": subprocess.check_output(
                [path, "--version"], text=True
            ).splitlines()[0],
        }
    return result


class ReplayClock:
    """Logical time for Lab 36 isolation checks only. Never use for latency."""

    tick_ns = 100_000

    def __init__(self):
        self.now = 0

    def perf_counter_ns(self):
        current = self.now
        self.now += self.tick_ns
        return current

    def sleep(self, seconds):
        self.now += round(seconds * 1_000_000_000)


class FreshTask(Task):
    def use(self, n=None, file=None):
        mod = super().use(n, file)
        if (n, file) == (31, "device.py"):
            # Avoid the shared Make cache even for the stream candidate.
            mod.soc = lambda: self.use(33, "platform_rtl.py").build(
                self.out / "stream-obj"
            )
        if (n, file) == (35, None):
            # Task.use creates an isolated module. Keep Lab 35 benchmarks and
            # the process-wide time module on the real host clock.
            mod.time = ReplayClock()
        return mod


def files(folder):
    result = {}
    for path in folder.rglob("*"):
        check(not path.is_symlink(), "bundle symlink")
        if path.is_file() and path != folder / "manifest.json":
            result[str(path.relative_to(folder))] = sha(path)
    return result


def check_checkpoint(out, physical_doc):
    """Match the Lab 34 exact-GELU request against freshly trained weights."""
    import torch

    state = torch.load(out / "trained.pt", weights_only=True)
    check(
        (state["kv"], state["seed"], state["steps"], state["corpus"])
        == (2, 1031, 1000, sha(lab(10) / "python-help.json.gz")),
        "checkpoint recipe",
    )
    baseline = BUILD / "31/reference"
    report = read(baseline / "report.json")
    check(
        report["lab"] == 31
        and report["status"] == "passed"
        and report["role"] == "reference"
        and report["prompt"] == "Th"
        and report["seed"] == 1031,
        "Lab 31 baseline",
    )
    for rel, h in report["inputs"].items():
        p = (ROOT / rel).resolve()
        check(p.is_relative_to(ROOT) and sha(p) == h, f"Lab 31 mismatch {rel}")
    head = report["results"]["heads"]["2"]
    previous = torch.load(baseline / "kv2.pt", weights_only=True)
    check(
        {k: v for k, v in state.items() if k != "model"}
        == {k: v for k, v in previous.items() if k != "model"}
        and state["model"].keys() == previous["model"].keys()
        and all(
            torch.equal(v, previous["model"][k]) for k, v in state["model"].items()
        ),
        "Lab 31 checkpoint mismatch",
    )
    check(
        head["payload"] == sha(out / "model.bin") == sha(baseline / "rv2/model.bin")
        and head["allocated"] == 24576,
        "Lab 31 payload or KV",
    )
    measured = physical_doc["results"]["measured"]
    check(measured["stream"]["request"] == head["rtl"], "Lab 34 inference mismatch")
    for key in ("tokens", "commands", "hashes", "max_error"):
        check(
            measured["fold"]["request"][key] == head["rtl"][key],
            "Lab 34 folded inference mismatch",
        )
    shutil.copyfile(baseline / "report.json", out / "baseline31.json")
    gcc = os.getenv("RISCV_CC", "riscv64-unknown-elf-gcc")
    nm = subprocess.check_output([gcc, "-print-prog-name=nm"], text=True).strip()
    rows = subprocess.check_output(
        [nm, "-S", out / "generation.elf"], text=True
    ).splitlines()
    sizes = {
        row.split()[-1]: int(row.split()[1], 16)
        for row in rows
        if row.endswith((" keys", " values"))
    }
    check(sizes == {"keys": 12288, "values": 12288}, "ELF KV allocation")


def build(work, raw, designs, tools, since):
    import torch

    torch.set_num_threads(1)
    t = FreshTask(36, SimpleNamespace(student=False, exam=None))
    t.out = work
    torch.manual_seed(t.seed)
    t.inputs.update({rel: sha(ROOT / rel) for rel in EXTRA})
    runner = t.use(file="run.py")
    runner.physical = lambda task, name: designs[name]
    out = work / "delivery"
    out.mkdir()
    (out / "physical.json").write_bytes(raw)
    write(out / "provenance.json", provenance(raw, tools, since))
    result = runner.run(t)
    result["host_clock"] = {"mode": "logical", "tick_ns": ReplayClock.tick_ns}
    check_checkpoint(out, json.loads(raw))
    for name in designs:
        uart = work / name / "inference" / "uart"
        check(
            sum(line.startswith(b"L") for line in uart.read_bytes().splitlines())
            == 768,
            "expected 768 logits",
        )
        shutil.copyfile(uart, out / f"{name}.uart")
    check(all(sha(ROOT / k) == v for k, v in t.inputs.items()), "source changed")
    check(toolchain() == tools, "toolchain changed")
    manifest = read(out / "manifest.json")
    manifest["files"] = files(out)
    write(out / "manifest.json", manifest)
    result["bundle"] = sha(out / "manifest.json")
    write(
        work / "report.json",
        {
            "lab": 36,
            "role": "reference",
            "status": "passed",
            "inputs": t.inputs,
            "freeze": t.freeze,
            "results": result,
        },
    )
    return out


def validate(folder, raw, tools, since):
    out = folder / "delivery"
    check(
        not out.is_symlink() and not (folder / "report.json").is_symlink(),
        "bundle symlink",
    )
    manifest = read(out / "manifest.json")
    report = read(folder / "report.json")
    check(
        report["status"] == "passed"
        and report["lab"] == 36
        and report["results"]["bundle"] == sha(out / "manifest.json"),
        "bundle digest",
    )
    check(files(out) == manifest["files"], "bundle inventory or checksum")
    check(
        (out / "physical.json").read_bytes() == raw
        and read(out / "provenance.json") == provenance(raw, tools, since),
        "physical report or toolchain mismatch",
    )
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["lab36-fresh", "verify-delivery"])
    parser.add_argument(
        "--physical", type=Path, default=BUILD / "34/reference/report.json"
    )
    parser.add_argument(
        "--since", type=int, required=True, help="round start, Unix seconds"
    )
    parser.add_argument("--out", type=Path, default=BUILD / "36/fresh")
    args = parser.parse_args()
    os.environ["MAKEFLAGS"] = "-j1"
    try:
        raw, designs = physical(args.physical, args.since)
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        OverflowError,
    ) as exc:
        parser.error(f"{args.physical}: {exc}")
    tools = toolchain()
    dest = args.out.resolve()
    verify = args.action == "verify-delivery"
    if verify:
        original = validate(dest, raw, tools, args.since)
    else:
        check(not dest.exists(), "output exists, select a new --out")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        work = Path(tmp)
        out = build(work, raw, designs, tools, args.since)
        check(args.physical.read_bytes() == raw, "Lab 34 changed during run")
        rebuilt = validate(work, raw, tools, args.since)
        if verify:
            check(original == rebuilt, "replayed bundle mismatch")
            check(
                read(dest / "report.json") == read(work / "report.json"),
                "replayed report mismatch",
            )
        else:
            publish = work / "publish"
            publish.mkdir()
            out.rename(publish / "delivery")
            (work / "report.json").rename(publish / "report.json")
            publish.rename(dest)
    print("PASS", args.action, dest, sha(dest / "delivery/manifest.json"))


if __name__ == "__main__":
    main()
