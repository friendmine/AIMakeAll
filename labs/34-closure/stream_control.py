"""Read one existing stream-only control run. Never launch routing or emit a Lab 36 input."""

import argparse
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import optimize as opt
from studio import BUILD, Task, check, sha, write


def analyze(work):
    import torch

    torch.set_num_threads(1)
    task = Task(34, SimpleNamespace(student=False, exam=None))
    task.out = work
    torch.manual_seed(task.seed)
    out = work / "stream"
    (expected_run,) = (out / "word_dma/runs").glob("RUN_*")
    runner = task.use(file="run.py")
    settings = opt.recipe("stream")
    with patch.object(
        runner.route, "route", side_effect=ValueError("missing control cache")
    ):
        design, run = runner.route_data(task, "stream", settings)
    check(run == expected_run, "unexpected control run")
    cfg = json.loads((run / "resolved.json").read_text())
    (env,) = run.glob("*-openroad-detailedrouting/_env.tcl")
    check(
        cfg["DRT_THREADS"] == 16
        and "set ::env(DRT_THREADS) 16" in env.read_text().splitlines(),
        "DRT threads",
    )
    check(
        sha(cfg["SIGNOFF_SDC_FILE"]) == design["input_hashes"]["timing.sdc"]
        and sha(cfg["PNR_SDC_FILE"]) == design["repair_sdc"]
        and cfg["DIE_AREA"] == [0, 0, 650, 650]
        and len(cfg["STA_CORNERS"]) == 9,
        "constraints",
    )
    metrics = json.loads((run / "final/metrics.json").read_text())
    antenna = {
        k: metrics[k]
        for k in (
            "antenna__violating__nets",
            "antenna__violating__pins",
            "route__antenna_violation__count",
        )
    }
    hw = task.use(31, "device.py")
    with torch.no_grad():
        model = hw.checkpoint(task)
        images, _ = hw.package(task, model, work / "guest")
        rtl = task.use(33, "platform_rtl.py").build(work / "stream-obj")
        prompt = task.prompt.encode()
        scores, info = hw.execute(task, images, out / "request", rtl, prompt)
        hw.verify(scores, hw.predict(model, prompt), info)
    activity = []
    for a in (0.01, 0.1, 0.25):
        watts = runner.power(out, run, a)
        activity.append(
            dict(
                input_toggles=a,
                watts=watts,
                estimate_nJ=watts * info["request_cycles"] * 50,
            )
        )
    row = dict(design=design, request=info, activity=activity, recipe=settings)
    return dict(
        experiment="stream-only DRT control",
        start=int((work / "start.txt").read_text()),
        plan=(work / "plan.txt").read_text(),
        run=run.name,
        drt_threads=cfg["DRT_THREADS"],
        antenna=antenna,
        metrics_sha256=sha(run / "final/metrics.json"),
        script_sha256=sha(Path(__file__)),
        inputs=opt.source_hashes(),
        stream=row,
    )


def verify(report):
    check(report["script_sha256"] == sha(Path(__file__)), "control script")
    opt.check_sources(report["inputs"])
    check(report["drt_threads"] == 16, "control threads")
    check(
        all(v == 0 for v in report["antenna"].values()) and len(report["antenna"]) == 3,
        "antenna",
    )
    old = json.loads(opt.BASE.read_text())["results"]["measured"]["stream"]
    opt.audit("stream", report["stream"], old)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=BUILD / "34/stream-recheck")
    parser.add_argument("--check", type=Path)
    args = parser.parse_args()
    if args.check:
        report = json.loads(args.check.read_text())
    else:
        report = analyze(args.work.resolve())
        write(args.work / "control.json", report)
    try:
        verify(report)
    except (ValueError, KeyError, TypeError) as exc:
        parser.error(f"stream control failed: {exc}")
    print("PASS stream control only")


if __name__ == "__main__":
    main()
