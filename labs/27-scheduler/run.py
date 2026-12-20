"""Lab 27. Public gate, isolated mutation, or a separate post-freeze transfer run."""

import argparse
import base64
import inspect
import json
import os
from pathlib import Path
import random
import runpy
import subprocess
import sys
import tempfile
from types import SimpleNamespace

from deploy import ROOT, MODEL, digest, run
from faults import FAULTS, challenge, check_controls
from tools.learn.build import frozen_model
from tools.learn.grade import check_project
from tools.learn.scheduling import open_tile, require_equal, run_project

HERE = Path(__file__).resolve().parent
TEACHER = ROOT / "tools/learn/solution.py"
TILE = ROOT / "build/projection/banked/Vprojection_tile"
PUBLIC = [(b"Th", 32), (b"Th", 13), (b"We ", 13)]
DIRECTED = [(5,48,31,13), (1,1,1,1), (4,32,4,32), (9,33,5,32), (1,48,32,32)]
FORMAT = "aimakeall.scheduler.v1"


def save(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def inputs():
    files = [
        "tools/learn/scheduling.py", "labs/02-trained-projection/tile_tb.cpp",
        "labs/03-rv32-generation/soc_tb.cpp", "labs/17-language-soc/generate.c",
        "labs/17-language-soc/guest.py", "labs/15-execution-plan/verified-plan-48.json",
        "labs/27-scheduler/dispatch.h", "labs/27-scheduler/deploy.py",
        "labs/27-scheduler/faults.py", "labs/27-scheduler/run.py",
        "hardware/rtl/projection_tile.sv", "hardware/rtl/mac_int8.sv",
        "hardware/rtl/projection_mmio.sv", "hardware/rtl/generation_soc.sv",
        "hardware/ip/picorv32/picorv32.v", "runtime/npu_v0.h",
    ]
    return {path: digest(ROOT/path) for path in files}


def shapes(seed):
    rng = random.Random(seed)
    cases = list(DIRECTED)
    while len(cases) < 105:
        test = (rng.randint(1,10), rng.randint(1,68), rng.randint(1,15), rng.randint(1,32))
        if test[:3] not in [row[:3] for row in cases]:
            cases.append(test)
    for index, (m,k,n,limit) in enumerate(cases):
        def matrix(size):
            a = [[rng.randint(-128,127) for _ in range(k)] for _ in range(size)]
            a[0][0] = -128 if index % 2 else 127
            return a
        yield matrix(m), matrix(n), limit


def exercise(project, seed, out):
    results = []
    with open_tile(TILE, out/"first.vcd") as tile, (out/"issues.jsonl").open("w") as log:
        for index, (x,w,limit) in enumerate(shapes(seed)):
            label = f"{index} MKN={len(x)},{len(x[0])},{len(w)} limit={limit}"
            _, meta, stats = run_project(project, x, w, limit, tile=tile, log=log, label=label)
            if not index:
                first = x,w
                _, altered, _ = run_project(project,x,w,limit,perturb=True,label="扰动")
                require_equal(altered, meta, "static", label)
            results.append(dict(limit=limit, **stats))
        controls = check_controls(project, *first, tile)
    save(out/"cases.json", results)
    totals = {key:sum(row[key] for row in results) for key in
              ("commands","cells","cycles","predicted_no_wait","handshake_wait_cycles",
               "mac_edges","useful_macs","input_bytes","output_bytes")}
    if totals["handshake_wait_cycles"] <= 0:
        raise ValueError("未覆盖停顿")
    return dict(directed=len(DIRECTED), random=len(results)-len(DIRECTED), totals=totals,
                first=results[0], issues_sha256=digest(out/"issues.jsonl"), rejected=controls)


def transfer(contract, source, *, rehearsal=False):
    """The reviewer supplies a fresh file only after receiving the source hash."""
    require_equal(contract["source_sha256"], source, "freeze", "作业摘要")
    seed, limit, prompt = contract["seed"], contract["limit"], contract["prompt"].encode()
    if not rehearsal and (seed == 8427 or prompt.strip().lower() == b"chip"):
        raise ValueError("公开演练题只能使用 --rehearsal")
    if (type(seed) is not int or not 0 <= seed < 2**32 or seed == 2701
            or type(limit) is not int or not 7 <= limit <= 31 or limit == 13
            or not 3 <= len(prompt) <= 8 or prompt in [p for p,_ in PUBLIC]):
        raise ValueError("迁移题需要新种子、7..31 的新上限（排除 13）、3..8 字节新提示")
    return seed, [(prompt,limit)]


def remember(seed, name, requests):
    history = ROOT / "build/lab27/learner/practice.jsonl"
    history.parent.mkdir(parents=True, exist_ok=True)
    with history.open("a", encoding="utf-8") as log:
        log.write(json.dumps(dict(seed=seed, run=name, requests=[
            [prompt.decode(), cap] for prompt, cap in requests
        ])) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, default=ROOT/"labs/my_solutions.py")
    parser.add_argument("--seed", type=int, default=2701)
    parser.add_argument("--archive", type=Path, help="评审专用的新迁移输出目录，禁止覆盖")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--transfer", type=Path)
    mode.add_argument("--rehearsal", type=Path, help="公开示例练习，不计独立评审")
    mode.add_argument("--fault", choices=FAULTS)
    mode.add_argument("--tiles-only", action="store_true")
    mode.add_argument("--software-only", action="store_true")
    args = parser.parse_args()
    if args.archive and not args.transfer:
        parser.error("--archive 仅用于迁移")
    if not args.file.is_file():
        parser.error("请先运行 make practice，并完成 labs/my_solutions.py 的 project")
    source = digest(args.file)
    project = runpy.run_path(str(args.file))["project"]
    try:
        inspect.signature(project).bind(None, None, None, None)
    except TypeError:
        parser.error("请把旧版 project 升级为四参数接口并使用 issue，见 tools/learn/starter.py")
    role = "teacher" if args.file.resolve() == TEACHER else "learner"
    if args.software_only:
        if role == "learner":
            remember(args.seed, "software", [])
        check_project(SimpleNamespace(project=project),random.Random(args.seed))
        print("软件对照通过，含返回值扰动。尚未验证 RTL。")
        return
    seed, requests = args.seed, PUBLIC
    name = "public"
    paper = args.transfer or args.rehearsal
    if paper:
        seed, requests = transfer(json.loads(paper.read_text()), source,
                                  rehearsal=bool(args.rehearsal))
        name = ("rehearsal-" if args.rehearsal else "transfer-") + digest(paper)[:12]
    elif args.tiles_only:
        name = "tiles"
    elif args.fault:
        name = "fault-" + args.fault
    if args.archive:
        out = args.archive
        out.mkdir(parents=True, exist_ok=False)
    else:
        out = ROOT / "build/lab27" / role / name
        out.mkdir(parents=True, exist_ok=True)
        if paper:
            out = Path(tempfile.mkdtemp(prefix="attempt-", dir=out))
        if role == "learner":
            # Keep practice history even if a later run overwrites report.json.
            remember(seed, name, requests)
    status = out / "report.json"
    report = dict(format=FORMAT, status="incomplete", source_sha256=source, seed=seed,
                  inputs=inputs(),
                  same_as_solution=source == digest(TEACHER), run=name,
                  purpose="review_evidence" if args.archive else "practice")
    save(status, report)
    if args.fault:
        x,w,_ = next(shapes(seed))
        try:
            with open_tile(TILE) as tile:
                challenge(project,x,w,args.fault,tile)
        except ValueError as error:
            save(status, {**report, "status":"rejected", "first_difference":str(error)})
            raise
        raise ValueError(f"漏检故障 {args.fault}")
    report["array"] = exercise(project,seed,out)
    print("阵列",report["array"]["totals"],flush=True)
    print("故障对照",len(report["array"]["rejected"]),flush=True)
    if not args.tiles_only:
        asset = frozen_model()
        plan, payload = asset["plan"], base64.b64decode(asset["payload"])
        cc = os.environ.get("RISCV_CC","riscv64-unknown-elf-gcc")
        report.update(model_sha256=plan["sha256"], ref_sha256=digest(MODEL/"ci-logits.f32"),
                      compiler=subprocess.check_output([cc,"--version"],text=True).splitlines()[0],
                      verilator=subprocess.check_output([os.environ.get("VERILATOR","verilator"),
                                                        "--version"],text=True).strip(),
                      python=sys.version.split()[0], generation=[])
        for prompt,cap in requests:
            folder = out / f"{prompt.hex()}-{cap}"
            record = run(project,folder,prompt,cap,plan,payload)
            report["generation"].append(record)
            print(prompt,cap,record["tokens"],[s["commands"] for s in record["steps"]],
                  record["cpu_request"],record["npu_request"],flush=True)
        if not paper:
            first, narrow, _ = report["generation"]
            require_equal(first["logits_sha256"], narrow["logits_sha256"], "cap", "Th")
            require_equal([s["commands"] for s in narrow["steps"]], [848,520,520], "cap", "13")
    require_equal(digest(args.file), source, "freeze", "运行时源码发生变化")
    require_equal(inputs(), report["inputs"], "freeze", "运行时依赖发生变化")
    report["status"] = "passed"
    save(status, report)
    print(status)


if __name__ == "__main__":
    try:
        main()
    except NotImplementedError:
        raise SystemExit("请完成 project(rows, weights, limit, issue)，从实验 27 的手算开始。")
    except (ValueError, KeyError, TypeError, FileNotFoundError) as e:
        raise SystemExit(f"实验 27 未通过 · {e}")
