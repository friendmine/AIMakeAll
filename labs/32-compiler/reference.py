"""Static linear graph compiler. Single assignment, aligned scratch, explicit CPU edges."""

import torch


def lower(shape, graph, limit):
    if not 1 <= limit <= 32 or len(shape) != 2 or min(shape) <= 0 or not graph:
        raise ValueError("shape")
    types = {"x": (*shape, 1)}
    end = {"x": -1}
    code = []
    for i, (op, dst, args, attrs) in enumerate(graph):
        if dst in types or not args or any(a not in types for a in args):
            raise ValueError("SSA")
        for a in args:
            end[a] = i
        m, k, size = types[args[0]]
        inst = dict(op=op, dst=dst, args=args)
        if op == "linear" and len(args) == 1:
            w, b, relu = attrs
            if (
                size != 1
                or w.ndim != 2
                or w.size(1) != k
                or w.size(0) == 0
                or b.shape != (len(w),)
            ):
                raise ValueError("shape")
            if w.dtype != torch.int8 or b.dtype != torch.int32:
                raise ValueError("dtype")
            if 16384 * k + int(b.long().abs().max()) > 2147483647:
                raise ValueError("overflow")
            types[dst] = (m, len(w), 4)
            inst.update(
                slices=[(p, min(k, p + limit)) for p in range(0, k, limit)],
                epilogue="bias_relu" if relu else "bias",
            )
        elif (
            op == "requant"
            and len(args) == 1
            and size == 4
            and type(attrs) == int
            and 0 <= attrs <= 30
        ):
            types[dst] = (m, k, 1)
            inst.update(cpu="signed shift and saturation")
        elif op == "max" and len(args) == 2 and types[args[0]] == types[args[1]]:
            types[dst] = (m, k, size)
            inst.update(cpu="elementwise join")
        else:
            raise ValueError("shape or opcode")
        end[dst] = i
        code.append(inst)
    # First-fit among all still-live byte intervals, including current inputs.
    slots = {}
    for i, (name, (m, n, size)) in enumerate(types.items(), -1):
        need = (m * n * size + 3) // 4 * 4
        offset = 0
        for base, length in sorted(slot for a, slot in slots.items() if end[a] >= i):
            if offset + need <= base:
                break
            offset = max(offset, base + length)
        slots[name] = (offset, need)
    return dict(
        types=types, slots=slots, peak=max(a + b for a, b in slots.values()), code=code
    )


def execute(x, graph, limit, submit, record):
    plan = lower(x.shape, graph, limit)
    if x.dtype != torch.int8:
        raise ValueError("dtype")
    arena = torch.empty(plan["peak"], dtype=torch.uint8)

    def buf(key):
        offset, _ = plan["slots"][key]
        m, n, size = plan["types"][key]
        return (
            arena[offset : offset + m * n * size]
            .view(torch.int8 if size == 1 else torch.int32)
            .view(m, n)
        )

    buf("x").copy_(x)
    for inst, (_, dst, args, attrs) in zip(plan["code"], graph):
        a = buf(args[0])
        y = buf(dst)
        if inst["op"] == "linear":
            w, b, activation = attrs
            y.zero_()
            for lo, hi in inst["slices"]:
                y.add_(submit(a[:, lo:hi], w[:, lo:hi]))
            y.add_(b)
            if activation:
                y.clamp_min_(0)
        elif inst["op"] == "requant":
            y.copy_((a >> attrs).clamp(-127, 127))
        else:
            torch.maximum(a, buf(args[1]), out=y)
        record(dst, y.clone())
    return plan
