"""Independent CLI checks. Run from a Git checkout, never import the implementation."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path("tools/learn/solution.py")
LAB = Path("labs/27-scheduler")
PY = sys.executable
CLI = [PY, LAB / "run.py", "--file", SOURCE]
PUBLIC = [(b"Th", 32), (b"Th", 13), (b"We ", 13)]
CEILINGS = [15070329, 15487017, 19359269]
NEW = dict(seed=917203, limit=19, prompt="羽 ")
failures = []


def check(ok, label):
    if not ok:
        raise ValueError(label)


def gate(ok, label):
    print("PASS" if ok else "FAIL", label, flush=True)
    if not ok:
        failures.append(label)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(*args, **env):
    proc = subprocess.run(args, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          env=dict(os.environ, **env), timeout=300)
    if proc.returncode:
        raise RuntimeError(proc.stdout[-1500:])
    return proc.stdout


def rejected(*args, reason, **env):
    try:
        run(*args, **env)
    except RuntimeError as error:
        check(re.search(reason, str(error)), str(error))
        return True
    return False


def uart(folder, prompt, device):
    check((folder / "input").read_bytes() == bytes([device, len(prompt), 3]) + prompt, "request")
    fields = {key: [] for key in "UEJHNL"}
    for line in (folder / "uart").read_text().splitlines():
        fields[line[0]].append(int(line[1:], 16))
    check(all(len(v) == (768 if k == "L" else 3) for k, v in fields.items()), "UART length")
    return fields


def performance(cycles, ceiling):
    check(type(cycles) is int and 0 < cycles <= ceiling, f"NPU cycles {cycles} > {ceiling}")


def evidence(path, seed, requests):
    doc = json.loads(path.read_text())
    check(doc["status"] == "passed" and doc["seed"] == seed, "status/seed")
    check(doc["source_sha256"] == digest(SOURCE), "source")
    base = path.parent
    check((base / "issues.jsonl").is_file(), "no issue log")
    check(digest(base / "issues.jsonl") == doc["array"]["issues_sha256"], "issues")
    check(len(json.loads((base / "cases.json").read_text())) == 105, "cases")
    check(len(doc["array"]["rejected"]) == 8, "controls")
    ops = json.loads(Path("labs/15-execution-plan/verified-plan-48.json").read_text())["ops"]
    for i, ((prompt, cap), row) in enumerate(zip(requests, doc["generation"], strict=True)):
        check((row["prompt_hex"], row["limit"]) == (prompt.hex(), cap), "wrong paper")
        folder = base / f"{prompt.hex()}-{cap}"
        for name in ("dma", "mmio", "uart", "counters"):
            check(digest(folder / "npu" / name) == row["traces"][name], name)
        cpu, npu = [uart(folder / mode, prompt, flag) for flag, mode in enumerate(("cpu", "npu"))]
        check(cpu["N"] == [0]*3 and all(cpu[k] == npu[k] for k in "JHL"), "CPU vs NPU")
        check(row["tokens"] == npu["J"] and row["integer_hashes"] == npu["H"], "output")
        check(hashlib.sha256(struct.pack("<768I", *npu["L"])).hexdigest() == row["logits_sha256"],
              "scores")
        blocks = [((op["n"]+3)//4)*((op["k"]+cap-1)//cap) for op in ops]
        counts = [sum(blocks[:-1])*n+blocks[-1] for n in (len(prompt), 1, 1)]
        check(npu["N"] == counts == [s["commands"] for s in row["steps"]], "commands")
        for mode, fields in (("cpu", cpu), ("npu", npu)):
            check(fields["E"][-1]-fields["U"][0] == row[mode+"_request"], mode+" window")
        if requests == PUBLIC:
            performance(row["npu_request"], CEILINGS[i])
            check(row["tokens"] == ([101, 32, 97] if i < 2 else [97, 32, 115]), "public tokens")
        print(prompt, cap, npu["J"], counts, row["cpu_request"], row["npu_request"], flush=True)


def transfer(**changes):
    paper = Path("paper.json")
    paper.write_text(json.dumps(dict(source_sha256=digest(SOURCE), **NEW) | changes))
    return [*CLI, "--transfer", paper]


def light():
    print(run("make", "-j1", "learn", f"PYTHON={PY}").strip())
    print(run("node", "tools/learn/check.cjs").strip())
    print(run(*CLI, "--software-only", "--seed", str(NEW["seed"])).strip())
    for change, reason in [({"source_sha256": "0"*64}, "freeze|摘要"),
                           ({"prompt": "We "}, "迁移|公开"), ({"seed": 2701}, "迁移|公开"),
                           ({"limit": 13}, "迁移|公开")]:
        gate(rejected(*transfer(**change), reason=reason), str(change))
    fake = Path("build/fake/report.json")
    fake.parent.mkdir(parents=True)
    shutil.copyfile(LAB / "verified-run.json", fake)
    try:
        evidence(fake, 2701, PUBLIC)
    except ValueError as error:
        gate(str(error) == "no issue log", "archive alone rejected by verifier")
    else:
        gate(False, "archive alone rejected by verifier")
    try:
        performance(CEILINGS[0]+1, CEILINGS[0])
    except ValueError:
        gate(True, "+1 cycle rejected by verifier")
    else:
        gate(False, "+1 cycle rejected by verifier")


def records():
    run(PY, "tools/learn/grade.py", "--file", SOURCE, "--reports", "fixtures")
    report, = Path("fixtures").glob("*.json")
    html = Path("build/learn/index.html").read_text()
    probe = (ROOT / "tests/verification/records.js").read_text()
    page = Path("probe.html").resolve()
    page.write_text(html.replace("</body>", '<script id="fixture" type="application/json">'
                                 + report.read_text() + "</script><script>" + probe + "</script></body>"))
    chrome = os.environ.get("CHROME") or shutil.which("chromium") or shutil.which("google-chrome") or (
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    dom = run(chrome, "--headless", "--disable-background-networking", "--no-first-run",
              "--user-data-dir=" + str(Path("profile").resolve()), "--dump-dom",
              "--virtual-time-budget=4000", page.as_uri() + "#record")
    result = re.search(r">CHECK-COUNTS (\d+) (\d+)<", dom)
    check(result, dom[-500:])
    gate(result[1] == "1", "direct import count " + result[1])
    gate(result[2] == "1", "restored backup count " + result[2])


def rtl():
    run("make", "-j1", "lab27-reference", f"PYTHON={PY}")
    out = Path("build/lab27/teacher")
    public = out / "public/report.json"
    evidence(public, 2701, PUBLIC)
    gate(rejected(*transfer(seed=8427, limit=17, prompt="Chip"), reason="公开|演练|迁移|示例"),
         "published Chip/8427/17 rejected as fresh transfer")
    # Keep an actual first failure, then replay the same bytes with the compiler available.
    gate(rejected(*transfer(), reason="missing-rv32", RISCV_CC="missing-rv32"),
         "missing compiler on new paper")
    initial = {p: digest(p) for p in out.rglob("report.json")
               if json.loads(p.read_text()).get("seed") == NEW["seed"]}
    gate(all(json.loads(p.read_text())["status"] != "passed" for p in initial),
         "no false pass after missing compiler")
    log = run(*transfer())
    report = Path(log.strip().splitlines()[-1])
    evidence(report, NEW["seed"], [(NEW["prompt"].encode(), NEW["limit"])])
    gate(bool(initial) and all(p.exists() and digest(p) == h for p, h in initial.items()),
         "first failure preserved after successful replay")
    original = digest(report)
    gate(rejected(*transfer(), reason="missing-rv32|重复|已存在|已使用", RISCV_CC="missing-rv32"),
         "retry without compiler cannot pass")
    gate(report.exists() and digest(report) == original, "successful transfer preserved after failed retry")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rtl", action="store_true")
    parser.add_argument("--records", action="store_true")
    args = parser.parse_args()
    os.chdir(ROOT)
    with tempfile.TemporaryDirectory() as tmp:
        for rel in run("git", "ls-files", "-z").split("\0"):
            if rel and Path(rel).is_file():
                dst = Path(tmp) / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(rel, dst)
        os.chdir(tmp)
        try:
            light()
            if args.records:
                records()
            if args.rtl:
                rtl()
        finally:
            os.chdir(ROOT)
    if failures:
        raise SystemExit("Failed gates: " + ", ".join(failures))


if __name__ == "__main__":
    main()
