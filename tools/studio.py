"""Run one lab with its own workspace, authenticated-by-hash input snapshot and negative controls."""

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.modules["studio"] = sys.modules[__name__]
PERSONAL = ROOT / "labs/my_design"
BUILD = ROOT / "build/studio"


def lab(n):
    (folder,) = (ROOT / "labs").glob(f"{n:02d}-*")
    return folder


def source(n, student=False):
    ext = ".sv" if n == 28 else ".py"
    return PERSONAL / (str(n) + ext) if student else lab(n) / ("reference" + ext)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    )


def module(path):
    spec = importlib.util.spec_from_file_location("lab_" + sha(path)[:12], path)
    mod = importlib.util.module_from_spec(spec)
    exec(compile(path.read_bytes(), str(path), "exec"), mod.__dict__)
    return mod


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def reject(name, cause, func):
    try:
        func()
    except ValueError as e:
        if cause not in str(e):
            raise
        return {"fault": name, "detected": str(e)}
    raise ValueError("漏检 " + name)


def program(name):
    tool = os.environ.get(name.upper()) or shutil.which(name)
    if not tool and Path("/nix/store").is_dir():
        glob = "*-opensta/bin/sta" if name == "sta" else "*-openroad-*/bin/openroad"
        tool = next(Path("/nix/store").glob(glob), None)
    check(tool, f"请配置 {name.upper()}")
    return str(tool)


class Task:
    def __init__(self, n, args):
        self.n = n
        self.student = args.student
        self.path = source(n, args.student)
        self.project = ROOT / (
            "labs/my_solutions.py" if args.student else "tools/learn/solution.py"
        )
        self.seed = 1000 + n
        self.prompt = "Th"
        self.role = "student" if args.student else "reference"
        self.exam = bool(args.exam)
        self.inputs = {str(self.path.relative_to(ROOT)): sha(self.path)}
        if n == 36:
            for p in [self.project] + [source(j, args.student) for j in range(28, 36)]:
                self.inputs[str(p.relative_to(ROOT))] = sha(p)
        self.freeze = hashlib.sha256(
            json.dumps(self.inputs, sort_keys=True).encode()
        ).hexdigest()
        if args.exam:
            doc = json.loads(args.exam.read_text())
            check(doc["lab"] == n and doc["sha256"] == self.freeze, "冻结摘要不符")
            self.seed, self.prompt = doc["seed"], doc["prompt"]
            check(
                type(self.seed) is int
                and 2000 <= self.seed < 2**31
                and 3 <= len(self.prompt.encode()) <= 8,
                "迁移需新种子与 3–8 字节提示",
            )
            self.role += "-" + sha(args.exam)[:12]
        self.out = BUILD / str(n) / self.role
        self.out.mkdir(parents=True, exist_ok=True)

    def use(self, n=None, file=None):
        n = n or self.n
        path = (
            lab(n) / file
            if file
            else (
                self.path if n == self.n else source(n, self.student and self.n == 36)
            )
        )
        self.inputs[str(path.relative_to(ROOT))] = sha(path)
        return module(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("lab", type=int, choices=range(28, 37), nargs="?")
    parser.add_argument("--init", action="store_true")
    parser.add_argument("--student", action="store_true")
    parser.add_argument("--exam", type=Path)
    parser.add_argument("--freeze", action="store_true")
    args = parser.parse_args()
    if args.init:
        PERSONAL.mkdir(exist_ok=True)
        for n in range(28, 37):
            dest = source(n, True)
            try:
                with dest.open("xb") as f:
                    f.write((lab(n) / ("starter" + dest.suffix)).read_bytes())
            except FileExistsError:
                continue
            print(dest)
        return
    if not args.lab:
        parser.error("请指定实验编号")
    if args.student and not source(args.lab, True).exists():
        parser.error("先运行 make studio-init")
    task = Task(args.lab, args)
    if args.freeze:
        print(json.dumps(dict(lab=task.n, sha256=task.freeze, seed=None, prompt=None)))
        return
    if (
        task.path.read_bytes()
        == (lab(task.n) / ("starter" + task.path.suffix)).read_bytes()
    ):
        sys.exit("空白作业还没有实现")
    import torch

    torch.set_num_threads(1)
    torch.manual_seed(task.seed)
    for rel in ["tools/studio.py", "models/byte_lm.py", "models/deploy.py"]:
        task.inputs[rel] = sha(ROOT / rel)
    if task.n in (31, 32, 33, 34, 35, 36):
        for rel in [
            "labs/17-language-soc/generate.c",
            "hardware/rtl/generation_soc.sv",
            "hardware/rtl/projection_mmio.sv",
            "hardware/rtl/projection_stream.sv",
        ]:
            task.inputs[rel] = sha(ROOT / rel)
    report = task.out / "report.json"
    info = dict(
        lab=task.n,
        role=task.role,
        seed=task.seed,
        prompt=task.prompt,
        freeze=task.freeze,
        inputs=task.inputs,
        python=sys.version.split()[0],
        torch=str(torch.__version__),
        reference_match=sha(task.path) == sha(source(task.n)),
        status="incomplete",
    )
    write(report, info)
    try:
        result = task.use(file="run.py").run(task)
    except NotImplementedError as e:
        sys.exit("待完成 " + str(task.path) + " " + str(e))
    check(all(sha(ROOT / k) == v for k, v in task.inputs.items()), "运行中输入变化")
    check(result.get("faults"), "缺少负例")
    write(report, dict(info, status="passed", results=result))
    print("PASS", report)


if __name__ == "__main__":
    main()
