"""Reviewer-owned lab 27 ledger. Never distribute this directory to a learner."""

import argparse
import ast
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unicodedata

from run import FORMAT, HERE, PUBLIC, ROOT, TEACHER, TILE, digest, inputs, transfer
from faults import FAULTS

BASE = ROOT / "build/lab27"
LEDGER = BASE / "review"
PRACTICE = BASE / "learner"
EXTRA = (
    "reference/int8.py", "tools/learn/build.py", "tools/learn/grade.py",
    "tools/learn/solution.py", "labs/01-linear257/guest.ld", "labs/01-linear257/start.S",
    "labs/03-rv32-generation/build_guest.py", "labs/17-language-soc/ci-logits.f32",
    "labs/17-language-soc/ci-model.bin.gz", "labs/17-language-soc/verified-run.json",
    "labs/24-design-challenge/profile.h", "labs/24-design-challenge/grouped.h",
    "runtime/rv32_console.h", "runtime/rv32_cycle.h", "labs/27-scheduler/review.py",
    "labs/27-scheduler/blind.py", "build/generation/soc/Vgeneration_soc",
    str(TILE.relative_to(ROOT)),
)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def now():
    return datetime.now(timezone.utc).isoformat()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def record(path, data):
    # Exclusive creation also makes an interrupted attempt non-reusable.
    with path.open("x", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
        file.write("\n")


def folder(learner, attempt):
    for part in (learner, attempt):
        check(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", part), "无效编号")
    return LEDGER / learner / attempt


def project_body(path):
    tree = ast.parse(path.read_bytes())
    for node in ast.walk(tree):
        if isinstance(node, (ast.ImportFrom, ast.Import)):
            module = getattr(node, "module", "") or ""
            check("solution" not in module.split(".") and
                  all("solution" not in alias.name.split(".") for alias in node.names),
                  "不得导入教师实现")
    functions = [node for node in tree.body
                 if isinstance(node, ast.FunctionDef) and node.name == "project"]
    check(len(functions) == 1, "需要一个本地 project 定义")
    return ast.dump(functions[0])


def verify_report(report, source, requests):
    check(report["format"] == FORMAT and report["status"] == "passed"
          and report["same_as_solution"] is False and source != digest(TEACHER)
          and report["source_sha256"] == source, "个人通过报告或源码摘要不符")
    check(report["inputs"] == inputs(), "报告依赖已变")
    array = report["array"]
    check((array["directed"], array["random"]) == (5, 100)
          and set(array["rejected"]) == set(FAULTS), "缺少阵列或故障记录")
    check([(bytes.fromhex(g["prompt_hex"]), g["limit"]) for g in report["generation"]]
          == requests and all(g["matched_scores"] == 768 and len(g["steps"]) == 3
                              for g in report["generation"]), "整机记录不完整")


def verify_evidence(base, report):
    check(digest(base / "issues.jsonl") == report["array"]["issues_sha256"]
          and len(read(base / "cases.json")) == 105, "阵列原始记录不符")
    for row in report["generation"]:
        work = base / f'{row["prompt_hex"]}-{row["limit"]}'
        check(digest(work / "schedule.json") == row["schedule_sha256"]
              and digest(work / "generation.elf") == row["elf_sha256"]
              and all(digest(work / "npu" / name) == row["traces"][name]
                      for name in ("mmio", "dma", "counters", "uart")), "整机原始记录不符")


def freeze(out, source, deps):
    source = source.resolve()
    report = PRACTICE / "public/report.json"
    public = read(report)
    check(public["run"] == "public" and public["purpose"] == "practice", "需要个人公开题")
    check(project_body(source) != project_body(TEACHER), "教师实现不得作为个人提交")
    verify_report(public, digest(source), PUBLIC)
    verify_evidence(report.parent, public)
    files = {source, *(p.resolve() for p in deps)}
    files.update(ROOT / name for name in (*inputs(), *EXTRA))
    # Store the submitted files and hashes of the fixed repository and simulators.
    manifest = {str(p.relative_to(ROOT)): digest(p) for p in sorted(files)}
    out.mkdir(parents=True, exist_ok=False)
    for path in [source, *[p.resolve() for p in deps]]:
        dest = out / "submission" / path.relative_to(ROOT)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest)
    shutil.copyfile(report, out / "public.json")
    record(out / "freeze.json", dict(
        frozen_at=now(), source=str(source.relative_to(ROOT)), files=manifest,
        submitted=[str(p.resolve().relative_to(ROOT)) for p in [source, *deps]],
        public_sha256=digest(out / "public.json"), public_seed=public["seed"]))
    print("source_sha256", digest(source), "freeze_sha256", digest(out / "freeze.json"))


def verify(out):
    frozen = read(out / "freeze.json")
    check(digest(out / "public.json") == frozen["public_sha256"], "公开报告已变")
    for name, value in frozen["files"].items():
        check(digest(ROOT / name) == value, f"冻结源码或依赖已变 {name}")
    for name in frozen["submitted"]:
        check(digest(out / "submission" / name) == frozen["files"][name], "提交副本已变")
    return frozen


def normalize(prompt):
    return unicodedata.normalize("NFKC", prompt).strip().casefold()


def fresh(q, frozen, out):
    check(set(q) == {"source_sha256", "seed", "limit", "prompt"}
          and isinstance(q["prompt"], str), "题面字段不符")
    transfer(q, frozen["files"][frozen["source"]])
    # Include published examples from exam.md and the cross-team RTL regression.
    seeds = {2701, 8427, 917203, frozen["public_seed"]}
    prompts = {normalize(p.decode()) for p, _ in PUBLIC} | {"chip", "羽", ""}
    limits = {13, 17, 32}
    history = PRACTICE / "practice.jsonl"
    if history.exists():
        for line in history.read_text().splitlines():
            item = json.loads(line)
            seeds.add(item["seed"])
            for prompt, limit in item["requests"]:
                prompts.add(normalize(prompt))
                limits.add(limit)
    for path in PRACTICE.glob("transfer-*/report.json"):
        old = read(path)
        seeds.add(old["seed"])
        for row in old.get("generation", []):
            prompts.add(normalize(bytes.fromhex(row["prompt_hex"]).decode()))
            limits.add(row["limit"])
    for path in LEDGER.glob("*/*/question.json"):
        if path.parent == out:
            continue
        old = read(path)
        seeds.add(old["seed"])
        prompts.add(normalize(old["prompt"]))
        if path.parent.parent == out.parent:
            limits.add(old["limit"])
    check(q["seed"] not in seeds and normalize(q["prompt"]) not in prompts
          and q["limit"] not in limits, "公开或重复的种子、提示或个人预算")


def reveal(out, question):
    frozen = verify(out)
    q = read(question)
    with (LEDGER / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        fresh(q, frozen, out)
        record(out / "question.json", q)
        record(out / "reveal.json", dict(revealed_at=now(),
               freeze_sha256=digest(out / "freeze.json"),
               question_sha256=digest(out / "question.json")))


def verified_question(out):
    frozen = verify(out)
    reveal_info = read(out / "reveal.json")
    for name in ("freeze", "question"):
        check(digest(out / (name + ".json")) == reveal_info[name + "_sha256"],
              f"{name} 摘要不符")
    return frozen, read(out / "question.json")


def execute(out, prediction):
    frozen, q = verified_question(out)
    fresh(q, frozen, out)
    content = prediction.read_bytes()
    check(content.strip(), "预测不能为空")
    with (out / "prediction.txt").open("xb") as file:
        file.write(content)
    record(out / "start.json", dict(started_at=now(),
           prediction_sha256=digest(out / "prediction.txt")))
    result = dict(status="failed", independent_grade=None)
    try:
        with (out / "run.log").open("x") as log:
            subprocess.run([sys.executable, HERE / "run.py", "--file", ROOT / frozen["source"],
                            "--transfer", out / "question.json", "--archive", out / "evidence"],
                           cwd=ROOT, check=True, stdout=log, stderr=subprocess.STDOUT)
        verified_question(out)
        path = out / "evidence/report.json"
        report = read(path)
        check(report["purpose"] == "review_evidence" and report["seed"] == q["seed"] and report["run"] ==
              "transfer-" + digest(out / "question.json")[:12], "题面与报告不符")
        verify_report(report, q["source_sha256"], [(q["prompt"].encode(), q["limit"])])
        verify_evidence(path.parent, report)
        result.update(status="machine_passed", report_sha256=digest(path))
    except Exception as error:
        result["error"] = str(error)
        raise
    finally:
        record(out / "result.json", dict(result, ended_at=now()))


def identifiers(parser):
    parser.add_argument("--learner", required=True, help="匿名学习者编号")
    parser.add_argument("--attempt", required=True, help="本轮唯一编号")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="action", required=True)
    start = modes.add_parser("freeze")
    start.add_argument("--file", type=Path, default=ROOT / "labs/my_solutions.py")
    start.add_argument("--dep", type=Path, action="append", default=[])
    show = modes.add_parser("reveal")
    show.add_argument("--question", type=Path, required=True)
    run = modes.add_parser("run")
    run.add_argument("--prediction", type=Path, required=True)
    for mode in (start, show, run):
        identifiers(mode)
    args = parser.parse_args()
    os.umask(0o077)
    out = folder(args.learner, args.attempt)
    if args.action == "freeze":
        freeze(out, args.file, args.dep)
    elif args.action == "reveal":
        reveal(out, args.question)
    else:
        execute(out, args.prediction)
    print(out)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError, SyntaxError, subprocess.CalledProcessError) as e:
        raise SystemExit(f"评审未通过 · {e}")
