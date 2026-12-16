"""Design policy, mapping graph tiles to RV32 descriptors, and first divergence."""

import torch


def compile_ops(compiler, plan, blob, limit):
    programs = []
    for op in plan["ops"]:
        start = op["w"]
        n, k = op["n"], op["k"]
        raw = torch.frombuffer(bytearray(blob[start : start + n * k]), dtype=torch.int8)
        w = raw.reshape(n // 4, k, 4).transpose(1, 2).reshape(n, k)
        ir = [("linear", "sum", ["x"], (w, torch.zeros(n, dtype=torch.int32), False))]
        inst = compiler.lower((1, k), ir, limit)["code"][0]
        # Exact floating bias and rescale remain after the complete INT32 reduction.
        programs.append(
            [
                (0, j, p, 1, 4, end - p, p, j * k + 4 * p, 4 * j)
                for j in range(0, n, 4)
                for p, end in inst["slices"]
            ]
        )
    return programs


def decide(rows, budget):
    viable = []
    reasons = {}
    for name, d in rows.items():
        failures = [key for key, value in budget.items() if d[key] > value]
        if failures:
            reasons[name] = failures
        else:
            viable.append((d["area"], d["cycles"], name))
    if not viable:
        raise ValueError("no feasible simulation")
    choice = min(viable)[-1]
    return choice, reasons


def locate(plan, original, received):
    for i, (a, b) in enumerate(zip(original, received, strict=True)):
        if a == b:
            continue
        for op in plan["ops"]:
            rel = i - op["w"]
            if 0 <= rel < op["k"] * op["n"]:
                group, rem = divmod(rel, 4 * op["k"])
                return op["name"], group * 4 + rem % 4, rem // 4, a ^ b
        raise ValueError("outside weights")
    return None
