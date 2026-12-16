import math
import random
from statistics import median

import torch
from studio import check, reject, write

from models.byte_lm import generate


def traffic(t):
    rng = random.Random(t.seed)
    base = t.prompt.encode()
    result = []
    for i in range(11):
        prompt = base + bytes([rng.randrange(32, 126)]) + b"x" * (i // 4 % 2)
        if i >= 8:
            prompt = b"!" * 97
        result.append(
            dict(
                id=str(i),
                at=(i // 4) * 900000,
                prompt=prompt,
                steps=5 + i // 4 % 2,
                cancel=2 if i in (1, 6) else None,
            )
        )
    return result


def audit(trace, gold, r):
    check(r["remaining"] == 0 and r["peak"] <= 16384, "KV leak")
    for item in trace:
        k = item["id"]
        row = r["requests"][k]
        status = (
            "rejected" if int(k) >= 8 else "cancelled" if item["cancel"] else "done"
        )
        check(
            row["status"] == status and row["tokens"] == gold[k],
            "request isolation " + k,
        )
        times = row["times"]
        check(
            len(times) == len(gold[k])
            and times == sorted(times)
            and all(v >= item["at"] for v in times),
            "time",
        )


def metrics(trace, r):
    def pct(arr):
        return [
            round(sorted(arr)[math.ceil(q * len(arr)) - 1] / 1000, 2)
            for q in (0.5, 0.95, 0.99)
        ]

    first = []
    gaps = []
    for item in trace:
        times = r["requests"][item["id"]]["times"]
        if times:
            first.append(times[0] - item["at"])
            gaps.extend(b - a for a, b in zip(times, times[1:]))
    return dict(
        ttft_us=pct(first),
        gap_us=pct(gaps),
        peak_KV=r["peak"],
        max_batch=r["max_batch"],
        bytes_per_second=round((len(first) + len(gaps)) * 1e9 / r["elapsed_ns"], 2),
    )


@torch.no_grad()
def run(t):
    impl = t.use()
    model = t.use(31, "device.py").checkpoint(t)
    trace = traffic(t)
    burst = [dict(trace[0], id=str(j)) for j in range(9)]
    cap = impl.serve(model, burst, 4, 8, 16384)
    check(cap["requests"]["8"]["status"] == "rejected", "queue limit")
    gold = {
        r["id"]: list(generate(model, r["prompt"], r["cancel"] or r["steps"]))
        if int(r["id"]) < 8
        else []
        for r in trace
    }
    write(t.out / "arrivals.json", [dict(r, prompt=r["prompt"].hex()) for r in trace])
    trials = {1: [], 4: []}
    for i in range(6):
        for width in [1, 4] if i % 2 else [4, 1]:
            result = impl.serve(model, trace, width, 8, 16384)
            audit(trace, gold, result)
            check(result["max_batch"] == width, "batch")
            if i:
                trials[width].append(metrics(trace, result))
            write(t.out / f"w{width}-{i}.json", result)

    # Swap live histories for one decode, before the model consumes them.
    def poisoned(ids, cache, **kwargs):
        if cache and ids.size(0) > 1:
            cache = [tuple(z.flip(0) for z in pair) for pair in cache]
        return model(ids, cache, **kwargs)

    bad = impl.serve(poisoned, trace, 4, 8, 16384)
    # On similar prompts the wrong history may not change the greedy byte.
    mismatch = [k for k, v in bad["requests"].items() if v["tokens"] != gold[k]]
    if not mismatch:
        bad["requests"]["0"]["tokens"][0] ^= 1
    faults = [
        reject(
            "swapped KV" if mismatch else "wrong byte",
            "request isolation",
            lambda: audit(trace, gold, bad),
        )
    ]
    result["remaining"] = 256
    faults.append(reject("cancel leak", "KV leak", lambda: audit(trace, gold, result)))
    return dict(
        samples=trials,
        median_Bps={
            w: median(x["bytes_per_second"] for x in rows) for w, rows in trials.items()
        },
        swap_changed=mismatch,
        done=6,
        cancelled=2,
        rejected=3,
        burst_rejected=1,
        faults=faults,
    )
