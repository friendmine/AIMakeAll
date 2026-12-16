"""Rebuild, run, and select under explicit constraints. Reference rehearsal only."""

import hashlib
import json
import random
import shutil
from unittest.mock import patch

import torch
import torch.nn.functional as F
from studio import ROOT, check, lab, module, reject, sha, source, write


def physical(t, name):
    if t.student:
        return t.use(34, "run.py").route_data(t, name, t.use(34).recipe())[0]
    path = lab(34) / "verified-run.json"
    t.inputs[str(path.relative_to(ROOT))] = sha(path)
    return json.loads(path.read_text())["results"]["measured"][name]["design"]


def freeze_bundle(t, out, images, model, chosen):
    for path in (model, *images):
        if path.parent != out:
            shutil.copy2(path, out / path.name)
    for rel in [
        *t.inputs,
        "hardware/rtl/mac_int8.sv",
        "hardware/rtl/projection_mmio.sv",
        "hardware/rtl/generation_soc.sv",
        "hardware/rtl/projection_stream.sv",
        "labs/17-language-soc/generate.c",
        "labs/27-scheduler/dispatch.h",
        "tools/studio.py",
    ]:
        dest = out / "sources" / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, dest)
    manifest = {
        str(p.relative_to(out)): sha(p)
        for p in sorted(out.rglob("*"))
        if p.is_file() and p.name != "manifest.json"
    }
    write(out / "manifest.json", dict(selected=chosen, freeze=t.freeze, files=manifest))
    check(all(sha(out / p) == h for p, h in manifest.items()), "bundle checksum")
    return sha(out / "manifest.json")


@torch.no_grad()
def run(t):
    impl = t.use()
    hw = t.use(31, "device.py")
    lut = t.use(33)
    serving = t.use(35)
    compiler = t.use(32)
    deploy = t.use(27, "deploy.py")
    prompt = t.prompt.encode()
    limit = (16, 24, 32)[t.seed % 3]
    out = t.out / "delivery"
    out.mkdir(parents=True, exist_ok=True)
    budget = dict(
        area=180000,
        cycles=(len(prompt) + 2) * 4000000,
        cache=24576,
        test_ppl=12,
        errors=0,
        negative_slack=0,
    )
    write(
        out / "brief.json",
        dict(
            freeze=t.freeze,
            prompt=prompt.hex(),
            seed=t.seed,
            limit=limit,
            budget=budget,
            steps=3,
        ),
    )
    torch.manual_seed(1031)
    model = t.use(31).create(2)
    checkpt = t.out / "trained.pt"
    recipe = t.use(30, "run.py").train(
        t, t.use(29), t.use(30), t.use(10, "train.py"), model, 2, 1031, 1000, checkpt
    )
    table = lut.table()
    header = (
        "static const unsigned lut[]={"
        + ",".join("0x" + w for w in t.use(33, "run.py").words(table))
        + "};\n"
    )
    (out / "activation.h").write_text(header + lut.firmware())
    plan = t.use(31).export(
        t.use(15, "compiler.py").compile_model(model, out, limit), 2
    )
    write(out / "plan.json", plan)
    payload = (out / "model.bin").read_bytes()
    check(
        sha(out / "model.bin") == plan["sha256"]
        and plan["cache_bytes"] == 24576
        and plan["kv_heads"] == 2
        and len(plan["ops"]) == 9,
        "plan",
    )
    programs = impl.compile_ops(compiler, plan, payload, limit)
    schedules = deploy.compile_schedule(
        module(t.project).project, plan, payload, limit, out
    )
    check(
        len(programs) == 9
        and all(sorted(a) == sorted(b) for a, b in zip(programs, schedules)),
        "schedule",
    )
    images = t.use(17, "guest.py").build_firmware(
        out, plan, payload, ["-DKV_D=16", "-DAIM_GELU", "-DAIM_STUDENT_PLAN"]
    )
    rng = random.Random(t.seed)
    op = rng.choice(plan["ops"])
    j, k, bit = rng.randrange(op["n"]), rng.randrange(op["k"]), 1 << rng.randrange(8)
    corrupt = bytearray(payload)
    corrupt[op["w"] + j // 4 * 4 * op["k"] + k * 4 + j % 4] ^= bit
    location = impl.locate(plan, payload, corrupt)
    check(
        location == (op["name"], j, k, bit)
        and impl.locate(plan, payload, payload) is None,
        "fault coordinates",
    )

    def guard(data):
        check(hashlib.sha256(data).hexdigest() == plan["sha256"], "changed payload")

    guard(payload)
    faults = [reject("packed weight", "changed payload", lambda: guard(corrupt))]
    with patch.object(F, "gelu", lambda x: lut.approx(x, table)):
        ref = hw.predict(model, prompt)
        test = t.use(10, "train.py").corpus()[0]["test"]
        ppl = t.use(33, "run.py").evaluate(model, test)
    rows = {}
    details = {}
    for name in ("stream", "fold"):
        d = physical(t, name)
        rtl = (
            hw.soc()
            if name == "stream"
            else t.use(33, "platform_rtl.py").build(
                t.out / "obj", fold=True, fold_path=source(28, t.student)
            )
        )
        sv = ROOT / "hardware/rtl"
        compiled = (
            source(28, t.student)
            .read_text()
            .replace("projection_fold", "projection_stream")
            if name == "fold"
            else (sv / "projection_stream.sv").read_text()
        )
        mmio = (
            "`define AIM_STREAM_SOC\n`define AIM_WORD_DMA\n"
            + (sv / "projection_mmio.sv").read_text()
        )
        check(
            hashlib.sha256(mmio.encode()).hexdigest()
            == d["input_hashes"]["projection_mmio.sv"]
            and sha(sv / "mac_int8.sv") == d["input_hashes"]["mac_int8.sv"]
            and hashlib.sha256(compiled.encode()).hexdigest()
            == d["input_hashes"]["projection_stream.sv"]
            and d["clock_ns"] == 50,
            "physical RTL",
        )
        scores, info = hw.execute(t, images, t.out / name / "inference", rtl, prompt)
        hw.verify(scores, ref, info)
        count = sum(len(s) for s in schedules[:-1])
        check(
            info["commands"]
            == [count * m + len(schedules[-1]) for m in (len(prompt), 1, 1)],
            "command total",
        )
        rows[name] = dict(
            area=d["stdcell_um2"],
            cycles=info["request_cycles"],
            cache=plan["cache_bytes"],
            test_ppl=ppl,
            errors=d["max_cap_violations"]
            + d["max_slew_violations"]
            + d["congestion"]["Total"]["overflow"]
            + d["detailed_route_errors"],
            negative_slack=max(
                0, -min(v["path"]["slack_ns"] for v in d["timing"].values())
            ),
        )
        details[name] = info
    check(
        details["fold"]["logits_sha256"] == details["stream"]["logits_sha256"],
        "RTL disagreement",
    )
    # Synthetic policy probes are never used as physical measurements.
    from copy import deepcopy

    viable = next(
        (r for r in rows.values() if all(r[k] <= v for k, v in budget.items())), None
    )
    check(viable is not None, "no feasible simulation")
    for idx in range(12):
        names = ["a", "b", "c"]
        rng.shuffle(names)
        probes = {k: dict(viable, area=100 + idx, cycles=1000) for k in names}
        probes[names[0]]["area"] = 1
        probes[names[0]]["errors"] = 1
        probes[names[1]]["cycles"] = 1001
        if idx % 2:
            probes[names[1]]["area"] -= 1
        winner, rejections = impl.decide(deepcopy(probes), dict(budget))
        check(
            winner == names[1 if idx % 2 else 2] and names[0] in rejections,
            "policy gate",
        )
    choice, reasons = impl.decide(deepcopy(rows), dict(budget))
    feasible = sorted(
        (d["area"], d["cycles"], key)
        for key, d in rows.items()
        if all(d[k] <= v for k, v in budget.items())
    )
    check(
        choice == feasible[0][2]
        and all(
            key in reasons
            for key, d in rows.items()
            if any(d[k] > v for k, v in budget.items())
        ),
        "infeasible choice",
    )
    faults.append(
        reject(
            "zero area", "no feasible", lambda: impl.decide(rows, dict(budget, area=0))
        )
    )
    trace = t.use(35, "run.py").traffic(t)
    run = serving.serve(model, trace, 4, 8, 16384)
    from models.byte_lm import generate

    gold = {
        r["id"]: list(generate(model, r["prompt"], r["cancel"] or r["steps"]))
        if int(r["id"]) < 8
        else []
        for r in trace
    }
    t.use(35, "run.py").audit(trace, gold, run)
    write(
        out / "results.json",
        dict(choice=choice, details=details, rows=rows, recipe=recipe),
    )
    digest = freeze_bundle(t, out, images, checkpt, choice)
    return dict(
        choice=choice,
        policy_probes=12,
        rejected=reasons,
        budget=budget,
        limit=limit,
        rows=rows,
        rtl=details,
        recipe=recipe,
        host_peak_KV=run["peak"],
        faults=faults,
        location=location,
        bundle=digest,
        payload=plan["sha256"],
        independent_review="pending",
    )
