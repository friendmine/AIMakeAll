"""供教师核对的参考解。先完成个人副本，再比较实现。"""

import math

from reference.int8 import wrap_int32


def mac(acc, a, b):
    return wrap_int32(acc + a * b)


def fifo(queue, incoming, ready, reset):
    if reset:
        return [], None
    pending = queue.copy()
    value = pending.pop(0) if ready and pending else None
    if incoming is not None and len(pending) < 4:
        pending.append(incoming)
    return pending, value


def dot(left, right):
    return sum(a * b for a, b in zip(left, right))


def softmax(scores):
    largest = max(scores)
    numerators = [math.exp(score - largest) for score in scores]
    total = sum(numerators)
    return [value / total for value in numerators]


def attention(query, keys, values, position):
    scores = [dot(query, k) / math.sqrt(len(query)) for k in keys[:position + 1]]
    probs = softmax(scores)
    return [dot(probs, column) for column in zip(*values[:position + 1])]


def update(weights, x, label, rate):
    probs = softmax([dot(w, x) for w in weights])
    result = []
    for i, row in enumerate(weights):
        change = rate * (probs[i] - int(i == label))
        result.append([w - change * feature for w, feature in zip(row, x)])
    return result


def quantize(row):
    scale = max(max(map(abs, row)), 1e-9) / 127
    return [max(-127, min(127, round(v / scale))) for v in row], scale


def project(rows, weights, limit):
    result = [[0] * len(weights) for _ in rows]
    commands = 0
    for i in range(0, len(rows), 4):
        for j in range(0, len(weights), 4):
            for first in range(0, len(rows[0]), limit):
                commands += 1
                for r in range(i, min(i + 4, len(rows))):
                    for c in range(j, min(j + 4, len(weights))):
                        acc = result[r][c]
                        for k in range(first, min(first + limit, len(rows[0]))):
                            acc = mac(acc, rows[r][k], weights[c][k])
                        result[r][c] = acc
    return result, commands


def choose(candidates, budget, max_ppl):
    feasible = [i for i, c in enumerate(candidates)
                if c["payload_bytes"] <= budget and c["validation_ppl"] <= max_ppl]
    return min(feasible, key=lambda i: candidates[i]["total"], default=None)
