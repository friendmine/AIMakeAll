import torch
from models.deploy import project, quantize_rows
from studio import check, reject, source


def validate(plan, graph):
    starts = {"x": -1}
    ends = {"x": -1}
    for i, (_, dst, args, _) in enumerate(graph):
        starts[dst] = ends[dst] = i
        for src in args:
            ends[src] = i
    for a, (base, size) in plan["slots"].items():
        m, n, b = plan["types"][a]
        check(
            base >= 0
            and base % 4 == 0
            and size >= m * n * b
            and base + size <= plan["peak"],
            "bounds",
        )
        for c, (other, count) in plan["slots"].items():
            if a != c and max(starts[a], starts[c]) <= min(ends[a], ends[c]):
                check(base + size <= other or other + count <= base, "live alias")


def graphs(t, model):
    def rand(m, n):
        return torch.randint(-128, 128, (m, n), dtype=torch.int8)

    def op(w, active=False):
        return (w, torch.randint(-90, 90, (len(w),), dtype=torch.int32), active)

    a, b = model.blocks[0].up, model.blocks[0].down
    w, v = [quantize_rows(layer.weight)[0] for layer in (a, b)]
    yield (
        rand(3, 32),
        [
            ("linear", "h", ["x"], op(w, True)),
            ("requant", "q", ["h"], 9),
            ("linear", "y", ["q"], op(v)),
            ("requant", "out", ["y"], 8),
        ],
    )
    k, n = 33 + t.seed % 21, 7 + t.seed % 14
    yield (
        rand(5 + t.seed % 3, k),
        [
            ("linear", "a", ["x"], op(rand(n, k))),
            ("linear", "b", ["x"], op(rand(n, k))),
            ("max", "z", ["b", "a"], None),
            ("requant", "q", ["z"], 9),
            ("linear", "pred", ["q"], op(rand(5, n))),
        ],
    )


@torch.no_grad()
def evaluate(t, impl, model, bins, limit):
    results = []
    for x, graph in graphs(t, model):
        gold = {"x": x.long()}
        for op, dst, args, attrs in graph:
            a = gold[args[0]]
            if op == "linear":
                w, b, relu = attrs
                y = a @ w.long().T + b
                gold[dst] = y.relu() if relu else y
            elif op == "requant":
                gold[dst] = torch.div(a, 2**attrs, rounding_mode="floor").clamp(
                    -127, 127
                )
            else:
                gold[dst] = torch.maximum(a, gold[args[1]])
        counters = {}
        for name, binary in bins.items():
            got = {}
            counter = {"commands": 0, "cycles": 0}

            def submit(a, w):
                check(a.size(1) <= limit, "K budget")
                data, events = project(binary, a.tolist(), w.tolist())
                for key in counter:
                    counter[key] += events[key]
                return torch.tensor(data, dtype=torch.int32)

            plan = impl.execute(x, graph, limit, submit, got.__setitem__)
            validate(plan, graph)
            check(
                list(got) == list(gold)[1:]
                and all(torch.equal(v, gold[k]) for k, v in got.items()),
                "intermediate",
            )
            check(
                counter["commands"] > 0
                and plan["peak"] < sum(b for _, b in plan["slots"].values()),
                "reuse",
            )
            check(
                all(
                    ("cpu" in i if i["op"] != "linear" else "epilogue" in i)
                    for i in plan["code"]
                ),
                "fallback",
            )
            counters[name] = counter
        results.append(dict(plan=plan, measured=counters))

    def forbidden(*_):
        raise AssertionError("bad graph reached device")

    faults = []
    for fault, tail, msg in [
        ("dangling", ("max", "bad", ["z", "?"], None), "SSA"),
        (
            "wrong K",
            (
                "linear",
                "bad",
                ["q"],
                (
                    torch.ones(1, 1, dtype=torch.int8),
                    torch.zeros(1, dtype=torch.int32),
                    False,
                ),
            ),
            "shape",
        ),
        (
            "float input",
            (
                "linear",
                "bad",
                ["q"],
                (
                    torch.ones(1, numeric_width(graph)),
                    torch.zeros(1, dtype=torch.int32),
                    False,
                ),
            ),
            "dtype",
        ),
    ]:
        faults.append(
            reject(
                fault,
                msg,
                lambda: impl.execute(x, graph + [tail], limit, forbidden, forbidden),
            )
        )
    plan["slots"]["a"] = plan["slots"]["b"]
    faults.append(reject("overlap", "live alias", lambda: validate(plan, graph)))
    return dict(graphs=results, limit=limit, faults=faults)


def numeric_width(graph):
    return graph[0][3][0].size(0)


def run(t):
    model = t.use(31, "device.py").checkpoint(t)
    bins = t.use(28, "run.py").tiles(t.out / "obj", source(28))
    return evaluate(t, t.use(), model, bins, 8 + 4 * (t.seed % 7))
