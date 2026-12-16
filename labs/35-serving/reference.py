"""One event loop, real batched inference, explicit KV ownership."""

import time

import torch


@torch.no_grad()
def serve(model, trace, width, capacity, budget):
    waiting = []
    active = {}
    completions = {}
    clock = time.perf_counter_ns
    start = clock()
    arrivals = iter(trace)
    pending = next(arrivals, None)
    peak = reserved = largest = 0
    timeline = []
    while pending or waiting or active:
        now = clock() - start
        while pending and pending["at"] <= now:
            r = pending
            name = r["id"]
            cost = (len(r["prompt"]) + r["steps"] - 1) * 256
            if (
                len(waiting) + len(active) >= capacity
                or cost > budget
                or cost > 96 * 256
            ):
                completions[name] = dict(status="rejected", tokens=[], times=[])
            else:
                waiting.append(dict(r, cost=cost, cache=None, tokens=[], times=[]))
            pending = next(arrivals, None)
        while (
            waiting and len(active) < width and reserved + waiting[0]["cost"] <= budget
        ):
            r = waiting.pop(0)
            active[r["id"]] = r
            reserved += r["cost"]
        if not active:
            if pending:
                time.sleep(max(0, pending["at"] - (clock() - start)) * 1e-9)
            continue

        def key(r):
            return (len(r["prompt"]), len(r["tokens"]))

        first = key(next(iter(active.values())))
        batch = [r for r in active.values() if key(r) == first]
        largest = max(largest, len(batch))
        if first[1]:
            ids = torch.tensor([[r["tokens"][-1]] for r in batch])
            cache = [
                tuple(torch.cat([r["cache"][l][j] for r in batch], 0) for j in (0, 1))
                for l in range(2)
            ]
        else:
            ids = torch.tensor([list(r["prompt"]) for r in batch])
            cache = None
        logits, updated = model(ids, cache, last_only=True)
        emitted = logits[:, -1].argmax(-1).tolist()
        for i, r in enumerate(batch):
            r["cache"] = [
                tuple(a[i : i + 1].clone() for a in layer) for layer in updated
            ]
            r["tokens"].append(emitted[i])
            r["times"].append(clock() - start)
        used = sum(
            a.untyped_storage().nbytes()
            for r in active.values()
            if r["cache"] is not None
            for pair in r["cache"]
            for a in pair
        )
        if used > reserved or reserved > budget:
            raise ValueError("KV budget")
        peak = max(used, peak)
        timeline.append([len(batch), used, reserved])
        for r in batch:
            name = r["id"]
            del active[name]
            amount = len(r["tokens"])
            if amount in (r["steps"], r["cancel"]):
                reserved -= r["cost"]
                r.pop("cache")
                completions[name] = dict(
                    status="done" if amount == r["steps"] else "cancelled",
                    tokens=r["tokens"],
                    times=r["times"],
                )
            else:
                active[name] = r
    return dict(
        requests=completions,
        peak=peak,
        remaining=reserved,
        max_batch=largest,
        elapsed_ns=clock() - start,
        timeline=timeline,
    )
