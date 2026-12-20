"""Re-route lab 34 independently of its frozen teaching and capstone evidence."""

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "tools"))
from studio import (
    BUILD,
    ROOT,
    Task,
    check,
    lab,
    module,
    program,
    reject,
    sha,
    source,
    write,
)

BASE = HERE / "verified-run.json"
CORNERS = {
    f"{rc}_{pvt}"
    for rc in ("min", "nom", "max")
    for pvt in ("tt_025C_1v80", "ss_100C_1v60", "ff_n40C_1v95")
}


def recipe(name):
    settings = module(HERE / "reference.py").recipe()
    if name == "fold":
        settings.update(
            GRT_DESIGN_REPAIR_MAX_CAP_PCT=50,
            GRT_DESIGN_REPAIR_MAX_SLEW_PCT=50,
        )
    return settings


def audit(name, row, before):
    d, old = row["design"], before["design"]
    check(row["recipe"] == recipe(name), "repair recipe")
    check(d["clock_ns"] == 50 and d["die_um2"] == 650**2, "conditions")
    for key in (
        "librelane",
        "pdk",
        "liberty_sha256",
        "repair_sdc",
        "hold_repair_margin_ns",
    ):
        check(d[key] == old[key], key)
    for key, digest in old["input_hashes"].items():
        if key != "config.json" or name == "stream":
            check(d["input_hashes"][key] == digest, key)
    for key in ("stdcell_um2", "wire_um"):
        check(math.isfinite(d[key]) and d[key] > 0, key)
        if name == "stream":
            check(d[key] <= old[key], f"stream {key}")
    check(d["detailed_route_errors"] == 0, "DRC")
    check(set(d["congestion"]) == set(old["congestion"]), "layers")
    check(all(v["overflow"] == 0 for v in d["congestion"].values()), "overflow")
    for mode in ("setup", "hold"):
        data = d["timing"][mode]
        ns = data["corners_ns"]
        check(set(ns) == CORNERS, f"{mode} corners")
        check(all(math.isfinite(x) and x >= 0 for x in ns.values()), mode)
        worst = min(ns.values())
        if name == "stream":
            check(
                worst >= min(old["timing"][mode]["corners_ns"].values()),
                f"stream {mode}",
            )
        slack = data["path"]["slack_ns"]
        check(
            ns[data["worst_corner"]] == worst
            and slack >= 0
            and abs(worst - slack) < 1e-4,
            f"{mode} path",
        )
    check(set(d["electrical"]) == CORNERS, "electrical corners")
    for corner, limits in d["electrical"].items():
        check(
            all(type(limits[k]) is int and limits[k] == 0 for k in ("cap", "slew"))
            and limits["first_violations"] == [],
            f"{corner} electrical {limits}",
        )
    check(
        d["electrical_limits_met"] is True
        and d["max_cap_violations"] == d["max_slew_violations"] == 0,
        "electrical",
    )
    check(row["request"] == before["request"], "RTL request")
    check(
        [p["input_toggles"] for p in row["activity"]] == [0.01, 0.1, 0.25], "activity"
    )
    for p, ref in zip(row["activity"], before["activity"], strict=True):
        watts = p["watts"]
        if name == "stream":
            check(watts <= ref["watts"], "stream power")
        check(
            math.isfinite(watts)
            and watts > 0
            and abs(p["estimate_nJ"] - watts * row["request"]["request_cycles"] * 50)
            < 1e-6,
            "power or energy",
        )


def probe(run, out):
    """Check the old driver on the new SPEF, independently of top-N paths."""
    cfg = json.loads((run / "resolved.json").read_text())
    (lib,) = cfg["LIB"]["*_ss_100C_1v60"]
    (nl,) = run.glob("final/nl/*.nl.v")
    (spef,) = run.glob("final/spef/max/*.spef")
    tcl = out / "driver.tcl"
    tcl.write_text(f"""read_liberty "{lib}"
read_verilog "{nl}"
link_design projection_mmio
read_sdc "{cfg["SIGNOFF_SDC_FILE"]}"
read_spef "{spef}"
set_propagated_clock [all_clocks]
set net [get_full_name [get_nets -of_objects [get_pins _07980_/Y]]]
puts "DRIVER $net"
report_net -digits 6 $net
report_check_types -max_slew -max_capacitance -net $net -digits 6
set sta_report_default_digits 6
foreach pin [get_pins -of_objects [get_nets $net]] {{ report_slews $pin }}
exit
""")
    log = subprocess.check_output(
        [program("sta"), "-no_init", tcl], text=True, stderr=subprocess.STDOUT
    )
    tcl.with_suffix(".log").write_text(log)
    check("Error:" not in log and "DRIVER _03555_" in log, "driver probe")
    return log.split("DRIVER ")[1].strip().splitlines()


def source_hashes():
    """Use local paths only. Never open a pathname supplied by a report."""
    paths = (
        Path(__file__).resolve(),
        HERE / "route-limited.sh",
        BASE,
        source(28),
        source(34),
        HERE / "run.py",
        lab(31) / "device.py",
        source(31),
        lab(15) / "compiler.py",
        lab(17) / "guest.py",
        lab(33) / "platform_rtl.py",
        lab(26) / "route.py",
        lab(26) / "summarize.py",
        lab(26) / "timing.sdc",
        ROOT / "hardware/rtl/projection_stream.sv",
        ROOT / "hardware/rtl/projection_mmio.sv",
        ROOT / "hardware/rtl/mac_int8.sv",
        ROOT / "hardware/rtl/generation_soc.sv",
        ROOT / "tools/studio.py",
        ROOT / "models/deploy.py",
        ROOT / "models/byte_lm.py",
        lab(17) / "generate.c",
    )
    expected = {}
    for path in paths:
        check(path.resolve().is_relative_to(ROOT), f"external source {path}")
        expected[str(path.relative_to(ROOT))] = sha(path)
    return expected


def check_sources(inputs):
    check(isinstance(inputs, dict), "inputs must be an object")
    expected = source_hashes()
    missing = expected.keys() - inputs.keys()
    extra = inputs.keys() - expected.keys()
    check(not missing, f"missing required field in inputs: {sorted(missing)}")
    check(not extra, f"unexpected inputs: {sorted(extra)}")
    for rel, digest in expected.items():
        check(inputs[rel] == digest, f"source hash mismatch: {rel}")


def execution_record(run, cfg):
    (step,) = run.glob("*-openroad-detailedrouting")
    env = (step / "_env.tcl").read_text().splitlines()
    check("set ::env(DRT_THREADS) 16" in env, "actual DRT threads")
    check(
        json.loads((step / "config.json").read_text())["DRT_THREADS"] == 16,
        "step DRT threads",
    )
    check(cfg["STA_THREADS"] in (None, 2), "STA threads")
    metrics = json.loads((run / "final/metrics.json").read_text())
    return dict(
        jobs=2,
        drt_threads=cfg["DRT_THREADS"],
        antenna_nets=metrics["antenna__violating__nets"],
        antenna_pins=metrics["antenna__violating__pins"],
        antenna_errors=metrics["route__antenna_violation__count"],
    )


def check_execution(record):
    expected = dict(
        jobs=2, drt_threads=16, antenna_nets=0, antenna_pins=0, antenna_errors=0
    )
    check(
        record == expected and all(type(x) is int for x in record.values()),
        "threads or antenna",
    )


def measure(work, cached_only):
    import torch

    torch.set_num_threads(1)
    task = Task(34, SimpleNamespace(student=False, exam=None))
    task.out = work
    torch.manual_seed(task.seed)
    lane = (
        os.getenv("LIBRELANE")
        or shutil.which("librelane")
        or str(Path.home() / "asic-lab/toolchain/bin/librelane")
    )
    environment = patch.dict(
        os.environ, LAB34_LIBRELANE=lane, LIBRELANE=str(HERE / "route-limited.sh")
    )
    runner = task.use(file="run.py")
    guard = (
        patch.object(
            runner.route,
            "route",
            side_effect=ValueError("missing or stale route cache"),
        )
        if cached_only
        else nullcontext()
    )

    task.inputs.update(source_hashes())
    hw = task.use(31, "device.py")
    rows = {}
    with torch.no_grad(), guard, environment:
        model = hw.checkpoint(task)
        images, _ = hw.package(task, model, work / "guest")
        for name in ("fold", "stream"):
            settings = recipe(name)
            d, run = runner.route_data(task, name, settings)
            cfg = json.loads((run / "resolved.json").read_text())
            check(
                len(cfg["STA_CORNERS"]) == 9 and set(cfg["STA_CORNERS"]) == CORNERS,
                "STA corners",
            )
            check(
                cfg["DIE_AREA"] == [0, 0, 650, 650]
                and sha(cfg["SIGNOFF_SDC_FILE"]) == sha(lab(26) / "timing.sdc")
                and sha(cfg["PNR_SDC_FILE"]) == d["repair_sdc"],
                "resolved constraints",
            )
            config = json.loads((run.parents[1] / "config.json").read_text())
            rtl = (
                hw.soc()
                if name == "stream"
                else task.use(33, "platform_rtl.py").build(work / "obj", fold=True)
            )
            prompt = task.prompt.encode()
            scores, info = hw.execute(
                task, images, work / name / "request", rtl, prompt
            )
            hw.verify(scores, hw.predict(model, prompt), info)
            activity = []
            for a in (0.01, 0.1, 0.25):
                watts = runner.power(work / name, run, a)
                activity.append(
                    dict(
                        input_toggles=a,
                        watts=watts,
                        estimate_nJ=watts * info["request_cycles"] * 50,
                    )
                )
            rows[name] = dict(
                recipe=settings,
                config=config,
                execution=execution_record(run, cfg),
                run=run.name,
                design=d,
                request=info,
                activity=activity,
            )
            if name == "fold":
                rows[name]["driver"] = probe(run, work / name)
    check(
        all(sha(ROOT / rel) == digest for rel, digest in task.inputs.items()),
        "input drift",
    )
    check(
        rows["stream"]["request"]
        == json.loads((BUILD / "31/reference/report.json").read_text())["results"][
            "heads"
        ]["2"]["rtl"],
        "lab31 mismatch",
    )
    history = json.loads(BASE.read_text())["results"]["measured"]["fold"]
    faults = [
        reject(
            "folded baseline", "electrical", lambda: runner.accept(history["design"])
        ),
        reject(
            "relax clock",
            "constraint",
            lambda: runner.route_data(task, "invalid", {"CLOCK_PERIOD": 80}),
        ),
    ]
    return dict(
        lab=task.n,
        role=task.role,
        seed=task.seed,
        prompt=task.prompt,
        freeze=task.freeze,
        inputs=task.inputs,
        python=sys.version.split()[0],
        torch=str(torch.__version__),
        reference_match=sha(task.path) == sha(source(34)),
        status="incomplete",
        baseline_sha256=sha(BASE),
        results=dict(recipe=recipe("stream"), measured=rows, faults=faults),
    )


def validate(report):
    check_sources(report["inputs"])
    check(report["baseline_sha256"] == sha(BASE), "baseline")
    check(report["results"]["recipe"] == recipe("stream"), "base recipe")
    check(
        report["lab"] == 34 and report["seed"] == 1034 and report["prompt"] == "Th",
        "workload",
    )
    old = json.loads(BASE.read_text())["results"]["measured"]
    for name in ("stream", "fold"):
        row = report["results"]["measured"][name]
        check_execution(row["execution"])
        audit(name, row, old[name])
        config = row["config"]
        check(all(config[k] == v for k, v in row["recipe"].items()), "effective recipe")
        # Undo only the repair margins and verify the remaining configuration byte for byte.
        for settings, design in (
            (row["recipe"], row["design"]),
            (recipe("stream"), old[name]["design"]),
        ):
            raw = (json.dumps({**config, **settings}, indent=2) + "\n").encode()
            check(
                hashlib.sha256(raw).hexdigest()
                == design["input_hashes"]["config.json"],
                "config drift",
            )


def check_file(path):
    report = json.loads(path.read_text())
    check(isinstance(report, dict), "expected a JSON object")
    check(
        "baseline_sha256" in report,
        "missing baseline_sha256: expected optimized.json, not a teaching archive",
    )
    check(report["status"] == "passed", "measurement did not pass")
    check(
        report["role"] == "reference" and report["reference_match"] is True, "reference"
    )

    validate(report)
    check(report["results"]["faults"], "missing negative controls")
    for name in ("fold", "stream"):
        row = report["results"]["measured"][name]
        check(row["run"].startswith("RUN_"), f"{name} run")
    check(report["results"]["measured"]["fold"]["driver"], "missing driver report")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=BUILD / "34/optimized")
    parser.add_argument("--check", type=Path, help="audit an existing JSON without EDA")
    parser.add_argument(
        "--cached-only",
        action="store_true",
        help="fail instead of starting any routing",
    )
    args = parser.parse_args()
    if args.check:
        try:
            check_file(args.check)
        except KeyError as exc:
            parser.error(f"{args.check}: missing required field {exc}")
        except (OSError, ValueError, TypeError, AttributeError, OverflowError) as exc:
            parser.error(f"{args.check}: invalid optimized report: {exc}")
    else:
        work = args.work.resolve()
        write(work / "optimized.json", {"status": "incomplete"})
        report = measure(work, args.cached_only)
        write(work / "optimized.json", report)
        validate(report)
        write(work / "optimized.json", dict(report, status="passed"))
    print("PASS stream and fold")


if __name__ == "__main__":
    main()
