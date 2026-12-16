"""Check a learner's implementation, then run a small attention-to-RTL exercise."""

import argparse
import copy
import hashlib
import json
import math
from pathlib import Path
import random
import runpy
import sys
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WORK = ROOT / "labs/my_solutions.py"
sys.path.insert(0, str(ROOT))
from reference.int8 import wrap_int32
from tools.learn.scheduling import open_tile, run_project


def compare(actual, expected, path="output"):
    """Report the first difference; do not accept a rounded float for an integer."""
    if isinstance(expected, (list, tuple)):
        if type(actual) is not type(expected) or len(actual) != len(expected):
            raise ValueError(f"{path} 应为长度 {len(expected)} 的 {type(expected).__name__}")
        for i, pair in enumerate(zip(actual, expected)):
            compare(*pair, f"{path}[{i}]")
    elif isinstance(expected, float):
        if type(actual) in (float, int) and math.isclose(actual, expected, rel_tol=1e-7, abs_tol=1e-13):
            return
        raise ValueError(f"{path} 预期 {expected}，得到 {actual!r}")
    elif type(actual) is not type(expected) or actual != expected:
        raise ValueError(f"{path} 预期 {expected!r}，得到 {actual!r}")


def check_mac(work, rng):
    for acc in [0, 2**31 - 1, -(2**31)]:
        for a in [-128, -1, 0, 1, 127]:
            for b in [-128, -1, 0, 1, 127]:
                compare(work.mac(acc, a, b), wrap_int32(acc + a*b), f"mac({acc},{a},{b})")


def check_fifo(work, rng):
    for depth in range(5):
        for incoming in [None, 0, 42]:
            for ready in [True, False]:
                for reset in [True, False]:
                    before = [rng.randrange(1, 256) for _ in range(depth)]
                    pop = bool(depth and ready and not reset)
                    expected = [] if reset else before[int(pop):]
                    if not reset and incoming is not None and len(expected) < 4:
                        expected.append(incoming)
                    args = (before, incoming, ready, reset)
                    output = before[0] if pop else None
                    compare(work.fifo(*args), (expected, output), f"fifo{args}")


def check_attention(work, rng):
    keys = [[1, 0], [0, 1], [100, 100]]
    values = [[1, 0, 2], [0, 1, 4], [50, 50, 50]]
    for query in [[0, 0], [2, 1], [2000, 2001], [-2000, -2001]]:
        ratio = math.exp((query[1] - query[0]) / math.sqrt(2))
        p = 1 / (1 + ratio)
        compare(work.attention(query, keys, values, 1), [p, 1 - p, 4 - 2*p], f"query={query}")
    compare(work.attention([1], [[0], [10]], [[4], [9]], 0), [4.0], "因果掩码")


def check_update(work, rng):
    x = [0.5, -1.5, 1.0]
    weights = [[rng.uniform(-1, 1) for _ in x] for _ in range(4)]
    label = 2

    def loss():
        logits = [sum(a*b for a, b in zip(row, x)) for row in weights]
        return math.log(sum(math.exp(s) for s in logits)) - logits[label]

    # Independent finite differences, with no use of the learner's softmax.
    expected = copy.deepcopy(weights)
    delta = 1e-5
    for i, row in enumerate(weights):
        for j, initial in enumerate(row):
            row[j] = initial + delta
            plus = loss()
            row[j] = initial - delta
            minus = loss()
            row[j] = initial
            expected[i][j] -= 0.1 * (plus - minus) / (2 * delta)
    snapshot = copy.deepcopy(weights)
    compare(work.update(weights, x, label, 0.1), expected, "有限差分对照")
    compare(weights, snapshot, "原始权重")
    compare(work.update([[1000.0], [1000.0]], [1.0], 1, 0.5), [[999.75], [1000.25]])


def check_quantize(work, rng):
    compare(work.quantize([0, 0]), ([0, 0], 1e-9/127), "全零行")
    compare(work.quantize([127, -127, -2.5, 3.5, -0.5]), ([127, -127, -2, 4, 0], 1.0),
            "最近偶数")
    compare(work.quantize([-63.5, 12.5]), ([-127, 25], 0.5), "负峰值")


def check_project(work, rng):
    for m, k, n, limit in [(1, 1, 1, 1), (5, 48, 31, 13), (4, 32, 4, 32), (9, 33, 5, 32)]:
        x = [[rng.randint(-128, 127) for _ in range(k)] for _ in range(m)]
        w = [[rng.randint(-128, 127) for _ in range(k)] for _ in range(n)]
        for perturb in (False, True):
            run_project(work.project, x, w, limit, perturb=perturb,
                        label=f"MKN={m},{k},{n} limit={limit} 扰动={perturb}")


def check_choose(work, rng):
    path = ROOT / "labs/18-joint-selection/verified-run.json"
    rows = json.loads(path.read_text())["candidates"]
    def exercise(rows, budget, ppl):
        expected = None
        for i, row in enumerate(rows):
            if row["payload_bytes"] <= budget and row["validation_ppl"] <= ppl:
                if expected is None or row["total"] < rows[expected]["total"]:
                    expected = i
        snapshot = copy.deepcopy(rows)
        compare(work.choose(rows, budget, ppl), expected, f"载荷 {budget}、PPL {ppl}")
        compare(rows, snapshot, "原候选顺序")
    for budget, ppl in [(75000, 8), (73500, 8.5), (73500, 8), (75000, 8.5)]:
        rng.shuffle(rows)
        exercise(rows, budget, ppl)
    for _ in range(32):
        # Vary costs independently of capacity, width and architecture.
        cases = [dict(payload_bytes=rng.randrange(1, 8), validation_ppl=rng.randrange(1, 8),
                      total=rng.randrange(1, 6)) for _ in range(rng.randrange(2, 10))]
        exercise(cases, rng.randrange(1, 8), rng.randrange(1, 8))
    equal = dict(payload_bytes=100, validation_ppl=2.0, total=300)
    exercise([equal, equal.copy()], 100, 2.0)
    exercise([], 100, 2.0)


CHECKS = {
    "mac": ("D01 / L00", check_mac), "fifo": ("D16 / L13", check_fifo),
    "attention": ("D10 / L16", check_attention), "update": ("D09 / L10", check_update),
    "quantize": ("D08 / L07", check_quantize), "project": ("L12 / L27", check_project),
    "choose": ("L18 / L19", check_choose),
}


def pipeline(work, seed, rtl=None, trace=None):
    """Train a four-class readout from three noisy slots, then replay its real inputs."""
    def samples(split_seed, size):
        rng = random.Random(split_seed)
        result = []
        for i in range(size):
            label = i % 4
            slots = rng.sample([j for j in range(4) if j != label], 2) + [label]
            rng.shuffle(slots)
            keys = [[int(j == label), 1] for j in slots]
            values = [[int(k == j) + rng.uniform(-0.2, 0.2) for k in range(5)] for j in slots]
            result.append((work.attention([4, 0], keys, values, 2), label))
        rng.shuffle(result)
        return result

    rng = random.Random(seed)
    train, test = samples(seed + 1, 128), samples(seed + 2, 36)
    weights = [[rng.uniform(-0.1, 0.1) for _ in range(5)] for _ in range(4)]
    for row, label in train:
        weights = work.update(weights, row, label, 0.2)
    features, labels = zip(*test)
    activations, sx = zip(*(work.quantize(row) for row in features))
    packed, sw = zip(*(work.quantize(row) for row in weights))
    x, w = list(activations), list(packed)
    if rtl:
        with open_tile(rtl, trace) as tile:
            sums, _, stats = run_project(work.project, x, w, 32, tile=tile, label="留出集")
    else:
        sums, _, stats = run_project(work.project, x, w, 32, label="留出集")
    count = stats["commands"]
    compare(count, 9, "留出集命令数")
    baseline = [[sum(a*b for a, b in zip(row, weight)) for weight in weights] for row in features]
    restored = [[value*sx[i]*sw[j] for j, value in enumerate(row)] for i, row in enumerate(sums)]

    def accuracy(scores):
        return sum(row.index(max(row)) == label for row, label in zip(scores, labels))

    result = dict(seed=seed, train=len(train), test=len(test), float_correct=accuracy(baseline),
                  int8_correct=accuracy(restored), commands=count, integers=len(test)*len(w))
    if min(result["float_correct"], result["int8_correct"]) < 34:
        raise ValueError(f"留出集未达 34/36，检查尺度和训练更新 {result}")
    if rtl:
        compare(stats["mac_edges"], 45, "九条命令各累加五拍")
        if not stats["handshake_wait_cycles"]:
            raise ValueError("没有覆盖握手等待")
        compare(stats["cycles"] - stats["handshake_wait_cycles"], 297, "扣除等待后的周期")
        result["rtl"] = stats
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--init", action="store_true")
    parser.add_argument("--file", type=Path, default=WORK)
    parser.add_argument("--rtl", type=Path)
    parser.add_argument("--mac", type=Path)
    parser.add_argument("--trace", type=Path)
    parser.add_argument("--reports", type=Path, help="output directory for successful runs")
    parser.add_argument("--seed", type=int, default=2701)
    args = parser.parse_args()
    if args.init:
        for src, dest in ((HERE / "starter.py", args.file),
                          (HERE / "starter/mac_int8.sv", args.file.parent / "my_rtl/mac_int8.sv")):
            dest.parent.mkdir(parents=True, exist_ok=True)
            try:
                with dest.open("xb") as f:
                    f.write(src.read_bytes())
                print("已创建", dest)
            except FileExistsError:
                print("沿用已有个人副本", dest)
        return
    if not args.rtl and (args.mac or args.trace):
        parser.error("--mac 和 --trace 需指定 --rtl")
    if not args.file.is_file():
        parser.error("先运行 make practice 建立个人副本。")
    if abs(args.seed) >= 2**53:
        parser.error("请使用小于 2^53 的整数种子（按绝对值计）。")
    source = args.file.read_bytes()
    work = SimpleNamespace(**runpy.run_path(str(args.file)))
    failures = []
    for name, (lesson, check) in CHECKS.items():
        try:
            check(work, random.Random(args.seed))
            print(f"通过  {name}")
        except Exception as error:
            failures.append(name)
            message = "待实现" if isinstance(error, NotImplementedError) else str(error)
            print(f"回看  {lesson} · {name} · {message}")
    if failures:
        raise SystemExit(f"还需完成 {len(failures)} 项。")
    result = pipeline(work, args.seed, args.rtl, args.trace)
    if args.file.read_bytes() != source:
        raise ValueError("检查过程中源文件发生变化，请重新运行")
    result["format"] = "aimakeall.practice.v2"
    result["source_sha256"] = hashlib.sha256(source).hexdigest()
    result["same_as_solution"] = source == (HERE / "solution.py").read_bytes()
    if args.mac:
        mac = args.mac.read_bytes()
        result["mac_sha256"] = hashlib.sha256(mac).hexdigest()
        result["same_as_mac"] = mac == (ROOT / "hardware/rtl/mac_int8.sv").read_bytes()
    if args.trace:
        result["waveform"] = str(args.trace)
    encoded = json.dumps(result, ensure_ascii=False, indent=2)
    if args.reports:
        kind = "chip" if args.mac else "rtl" if args.rtl else "python"
        digest = hashlib.sha256(encoded.encode()).hexdigest()[:12]
        args.reports.mkdir(parents=True, exist_ok=True)
        path = args.reports / f"{kind}-{args.seed}-{digest}.json"
        path.write_text(encoded + "\n")
        print("可在学习页的“我的记录”载入", path)
    print(encoded)


if __name__ == "__main__":
    main()
