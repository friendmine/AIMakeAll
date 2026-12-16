"""Lab 27 issue protocol. Only commands from the submitted project() reach the tile."""

from contextlib import contextmanager
import json
from math import ceil
import select
import subprocess

from reference.int8 import matmul_int8, wrap_int32


class Divergence(ValueError):
    def __init__(self, stage, where, expected, actual):
        self.stage = stage
        super().__init__(f"{stage} · {where} · 预期 {expected!r}，实际 {actual!r}")


def require_equal(actual, expected, stage, where):
    if actual != expected:
        raise Divergence(stage, where, expected, actual)


@contextmanager
def open_tile(binary, trace=None):
    """One interactive Verilator process. Never reconstruct or sort a command."""
    args = [binary, "--bubbles"]
    if trace is not None:
        args.extend(["--trace", trace])
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          text=True, bufsize=1) as child:
        def invoke(shape, words):
            r, c, d = shape
            child.stdin.write(f"{r} {c} {d}\n" + "".join(f"{a:x} {b:x}\n" for a, b in words))
            child.stdin.flush()
            if not select.select([child.stdout], [], [], 10)[0]:
                raise TimeoutError("RTL 未返回本条命令")
            line = child.stdout.readline()
            result = list(map(int, line.split()))
            require_equal(len(result), r*c+4, "response", "RTL 返回长度")
            return result[:-4], result[-4:]
        try:
            yield invoke
            child.stdin.close()
            require_equal(child.wait(timeout=10), 0, "response", "RTL 返回码")
            require_equal(child.stdout.read(), "", "response", "多余返回")
        finally:
            if child.poll() is None:
                child.kill()


def run_project(project, x, w, limit, *, tile=None, log=None, label="", perturb=False):
    """Check every issue and response, then the student's reduction and coverage.

    perturb is a separate software-only dependency test. A deliberately changed
    return value must reach precisely the corresponding final matrix element.
    """
    if type(limit) is not int or not 1 <= limit <= 32 or (perturb and tile):
        raise ValueError("limit 必须为 1..32，扰动只可用于软件检查")
    m, n, k = len(x), len(w), len(x[0])
    oracle = matmul_int8(x, [list(col) for col in zip(*w, strict=True)])
    count = ceil(m/4)*ceil(n/4)*ceil(k/limit)
    seen, descriptors = set(), []
    stats = dict(shape_mkn=[m,k,n], commands=0, cells=m*n, cycles=0,
                 predicted_no_wait=0, handshake_wait_cycles=0, mac_edges=0,
                 input_bytes=0, local_read_bytes=0, output_bytes=0, useful_macs=m*n*k)

    def issue(meta, pairs):
        number = len(descriptors)
        where = f"{label} cmd[{number}]"
        if (type(meta) is not tuple or len(meta) != 9 or
                any(type(t) is not int for t in meta)):
            raise Divergence("descriptor", where, "9 个整数的元组", meta)
        i, j, p, r, c, d, a, b, z = meta
        key = i, j, p
        if not (0 <= i < m and 0 <= j < n and 0 <= p < k
                and i % 4 == j % 4 == p % limit == 0):
            raise Divergence("origin", where, "合法分块起点", key)
        if key in seen:
            raise Divergence("duplicate", where, "尚未提交", key)
        require_equal((r,c,d), (min(m-i,4),min(n-j,4),min(k-p,limit)), "shape", where)
        require_equal((a,b,z), (i*k+p, j*k+p*c, 4*(i*n+j)), "address", where)
        require_equal(len(pairs), d, "depth", where)
        words = []
        for t, pair in enumerate(pairs):
            if len(pair) != 2 or any(type(v) is not int or not 0 <= v < 2**32 for v in pair):
                raise Divergence("word", where, "两个无符号 32 位字", pair)
            for side, word, matrix, start, lanes in (
                    ("A",pair[0],x,i,r), ("B",pair[1],w,j,c)):
                expected = bytes(matrix[s][p+t] & 255 for s in range(start,start+lanes))
                require_equal(word.to_bytes(4,"little"), expected.ljust(4,b"\0"),
                              "packing", f"{where} {side} k={p+t}")
            words.append(tuple(pair))
        # Derive the oracle directly from the original tensors, never from words.
        expected = [sum(x[u][q]*w[v][q] for q in range(p,p+d))
                    for u in range(i,i+r) for v in range(j,j+c)]
        predicted = 2 + 3*d + r*c
        if tile:
            partial, counters = tile((r,c,d), words)
            cycles, reads, edges, waits = counters
            require_equal((cycles-waits,reads,edges), (predicted,2*d,d), "cycles", where)
            if waits < 0:
                raise Divergence("cycles", where, "等待非负", waits)
            stats["cycles"] += cycles
            stats["handshake_wait_cycles"] += waits
            stats["mac_edges"] += edges
            stats["local_read_bytes"] += reads*4
        else:
            partial, counters = expected.copy(), None
        require_equal(len(partial), r*c, "partial", where)
        for t, value in enumerate(partial):
            require_equal(value, expected[t], "partial", f"{where} lane={t}")
        if perturb:
            # An independent tag on every partial exposes recomputing XW on the host.
            for t in range(r*c):
                u, v = i+t//c, j+t%c
                delta = 1 + (u*17 + v*5 + p*3) % 103
                partial[t] += delta
                oracle[u][v] = wrap_int32(oracle[u][v]+delta)
        seen.add(key)
        descriptors.append(meta)
        stats["commands"] += 1
        stats["predicted_no_wait"] += predicted
        stats["input_bytes"] += 8*d
        stats["output_bytes"] += 4*r*c
        if log:
            log.write(json.dumps(dict(case=label, seq=number, meta=meta, words=words,
                                      partial=partial, counters=counters))+"\n")
        return partial

    output = project([row[:] for row in x], [row[:] for row in w], limit, issue)
    # Every valid start is unique and all blocks are maximal. Exact cardinality
    # therefore proves complete coverage without supplying any schedule.
    require_equal(len(seen), count, "coverage", label)
    matrix, claimed = output
    require_equal(claimed, count, "count", label)
    require_equal(len(matrix), m, "merge", label)
    for i, row in enumerate(matrix):
        require_equal(len(row), n, "merge", f"{label} row={i}")
        for j, value in enumerate(row):
            if type(value) is not int or value != oracle[i][j]:
                raise Divergence("merge", f"{label} output[{i},{j}]", oracle[i][j], value)
    return matrix, descriptors, stats
