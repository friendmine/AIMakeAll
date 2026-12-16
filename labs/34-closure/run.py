"""Analyze actual routed designs. Do not turn completed analysis into signoff."""

import json
import os
import re
import subprocess
import sys

import torch
from studio import ROOT, check, lab, program, reject, sha, source, write

sys.path.insert(0, str(lab(26)))
import route
import summarize


def power(out, run, activity):
    final = run / "final"
    (nl,) = final.glob("nl/*.nl.v")
    (spef,) = final.glob("spef/nom/*.spef")
    (lib,) = json.loads((run / "resolved.json").read_text())["LIB"]["*_tt_025C_1v80"]
    tcl = out / f"power-{activity}.tcl"
    tcl.write_text(f"""read_liberty "{lib}"
read_verilog "{nl}"
link_design projection_mmio
read_sdc "{lab(26) / "timing.sdc"}"
read_spef "{spef}"
set_propagated_clock [all_clocks]
set_power_activity -input -activity {activity} -duty 0.5
report_power -digits 8
exit
""")
    r = subprocess.run(
        [program("sta"), "-no_init", tcl],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        check=True,
    )
    tcl.with_suffix(".log").write_text(r.stdout)
    check("Error:" not in r.stdout, r.stdout[-700:])
    total = re.search(r"^Total\s+(.*)", r.stdout, re.M)
    return float(total[1].split()[3])


def route_data(t, name, recipe):
    # Only the resizer and repair parameters are exposed to the student.
    allowed = {
        "RSZ_CORNERS",
        "PNR_CORNERS",
        "RUN_POST_GRT_DESIGN_REPAIR",
        "GRT_DESIGN_REPAIR_MAX_CAP_PCT",
        "GRT_DESIGN_REPAIR_MAX_SLEW_PCT",
        "DESIGN_REPAIR_MAX_CAP_PCT",
        "DESIGN_REPAIR_MAX_SLEW_PCT",
    }
    check(bool(recipe) and set(recipe) <= allowed, "constraint change")
    root = (t.out.parent / t.role.split("-")[0] if t.exam else t.out) / name
    route.OUT = summarize.OUT = root
    folder = root / "word_dma"
    folded = source(28, t.student and t.n == 36) if name == "fold" else None
    inputs = [
        lab(26) / "route.py",
        lab(26) / "timing.sdc",
        ROOT / "hardware/rtl/mac_int8.sv",
        ROOT / "hardware/rtl/projection_mmio.sv",
        folded or ROOT / "hardware/rtl/projection_stream.sv",
    ]
    stamp = root / "cache.json"
    key = dict(hashes=[sha(p) for p in inputs], recipe=recipe)
    existing = sorted((folder / "runs").glob("RUN_*"))
    reusable = False
    if existing and (existing[-1] / "final/metrics.json").exists():
        resolved = json.loads((existing[-1] / "resolved.json").read_text())
        same_rtl = (folder / "projection_stream.sv").read_text() == inputs[
            -1
        ].read_text().replace("projection_fold", "projection_stream")
        same_io = (
            folder / "projection_mmio.sv"
        ).read_text() == "`define AIM_STREAM_SOC\n`define AIM_WORD_DMA\n" + inputs[
            -2
        ].read_text()
        reusable = (
            same_rtl
            and same_io
            and sha(inputs[2]) == sha(folder / "mac_int8.sv")
            and all(resolved.get(k) == v for k, v in recipe.items())
            and (folder / "repair.sdc").read_text()
            == inputs[1].read_text()
            + "\nset_max_fanout 12 [current_design]\nset_max_transition 0.85 [current_design]\n"
            and (not stamp.exists() or json.loads(stamp.read_text()) == key)
        )
    if not reusable or os.getenv("REROUTE"):
        route.route("word_dma", repair=recipe, folded=folded)
    run = sorted((folder / "runs").glob("RUN_*"))[-1]
    design = summarize.summarize("word_dma")
    check(
        design["input_hashes"]["timing.sdc"] == sha(lab(26) / "timing.sdc")
        and design["clock_ns"] == 50
        and design["die_um2"] == 650**2,
        "conditions",
    )
    cfg = json.loads((run / "resolved.json").read_text())
    check(all(cfg[k] == v for k, v in recipe.items()), "repair mismatch")
    metrics = json.loads((run / "final/metrics.json").read_text())
    electrical = {}
    for corner in cfg["STA_CORNERS"]:
        (checks,) = run.glob(f"*-openroad-stapostpnr/{corner}/checks.rpt")
        electrical[corner] = dict(
            cap=metrics[f"design__max_cap_violation__count__corner:{corner}"],
            slew=metrics[f"design__max_slew_violation__count__corner:{corner}"],
            first_violations=[
                line.split()[:4]
                for line in checks.read_text().splitlines()
                if "(VIOLATED)" in line
            ][:6],
        )
    for kind in ("cap", "slew"):
        check(
            max(r[kind] for r in electrical.values())
            == design[f"max_{kind}_violations"],
            "missing electrical corner",
        )
    design["electrical"] = electrical
    design["repair_sdc"] = sha(folder / "repair.sdc")
    write(stamp, key)
    check(
        design["detailed_route_errors"]
        == design["congestion"]["Total"]["overflow"]
        == 0
        and all(v["path"]["slack_ns"] >= 0 for v in design["timing"].values()),
        "route/timing",
    )
    return design, run


def accept(d):
    check(
        d["max_cap_violations"] == d["max_slew_violations"] == 0, "electrical failure"
    )


@torch.no_grad()
def run(t):
    impl = t.use()
    hw = t.use(31, "device.py")
    model = hw.checkpoint(t)
    images, plan = hw.package(t, model, t.out / "guest")
    base = json.loads((lab(26) / "verified-run.json").read_text())["variants"][
        "word_dma"
    ]
    faults = [
        reject("ignore slow corner", "electrical", lambda: accept(base)),
        reject(
            "relax clock",
            "constraint",
            lambda: route_data(t, "invalid", {"CLOCK_PERIOD": 80}),
        ),
    ]
    rows = {}
    for path in (
        lab(26) / "route.py",
        lab(26) / "summarize.py",
        lab(26) / "timing.sdc",
        lab(26) / "verified-run.json",
        source(28),
    ):
        t.inputs[str(path.relative_to(ROOT))] = sha(path)
    for name in ("fold", "stream"):
        d, path = route_data(t, name, impl.recipe())
        check(
            base["pdk"] == d["pdk"] and base["liberty_sha256"] == d["liberty_sha256"],
            "process",
        )
        rtl = (
            hw.soc()
            if name == "stream"
            else t.use(33, "platform_rtl.py").build(t.out / "obj", fold=True)
        )
        scores, info = hw.execute(
            t, images, t.out / name / "request", rtl, t.prompt.encode()
        )
        hw.verify(scores, hw.predict(model, t.prompt.encode()), info)
        rows[name] = dict(design=d, request=info, activity=[])
        for a in (0.01, 0.1, 0.2 + (t.seed % 7) * 0.01):
            watts = power(t.out / name, path, a)
            cycles = info["request_cycles"]
            nJ = impl.energy(watts, cycles, d["clock_ns"])
            check(abs(nJ - watts * cycles * 50) < 1e-6, "energy units")
            rows[name]["activity"].append(
                dict(input_toggles=a, watts=watts, estimate_nJ=nJ)
            )
    check(
        rows["fold"]["request"]["logits_sha256"]
        == rows["stream"]["request"]["logits_sha256"],
        "mismatch",
    )
    accept(rows["stream"]["design"])
    return dict(measured=rows, recipe=impl.recipe(), faults=faults)
