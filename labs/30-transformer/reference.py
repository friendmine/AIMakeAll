"""A byte decoder expressed entirely in the operators of lab 29."""

import gzip
import json
import random

import torch


def split(path):
    docs = json.loads(gzip.decompress(path.read_bytes()))
    names = sorted(k for k in docs if len(docs[k].encode()) > 48)
    random.Random(1011).shuffle(names)
    groups = dict(validation=names[:8], test=names[8:16], train=names[16:])
    return {
        key: [torch.tensor(list(docs[n].encode())) for n in group]
        for key, group in groups.items()
    }


def batch(docs, seed):
    rng = random.Random(seed)
    spans = [rng.choice(docs) for _ in range(16)]
    starts = [rng.randrange(len(d) - 48) for d in spans]
    data = torch.stack([d[i : i + 49] for i, d in zip(starts, spans)])
    return data[:, :48], data[:, 1:]


def forward(p, ids, kv=4):
    b, r = ids.shape
    if not 1 <= r <= 96:
        raise ValueError("context")
    pos = torch.arange(r)
    h = p["tokens.weight"].take(ids.flatten()).view(b, r, 32) + p[
        "positions.weight"
    ].take(pos)

    def norm(x, n):
        return x.normalize() * p[n + ".weight"] + p[n + ".bias"]

    def linear(x, n):
        return x @ p[n + ".weight"].swap(0, 1) + p[n + ".bias"]

    mask = torch.zeros(r, r).masked_fill(pos[:, None] < pos, -torch.inf)
    trace = []
    for i in range(2):
        base = f"blocks.{i}."
        qkv = (
            linear(norm(h, base + "norm1"), base + "qkv")
            .view(b, r, 4 + kv * 2, 8)
            .swap(1, 2)
        )
        heads = torch.arange(4)
        q = qkv.take(heads, 1)
        k = qkv.take(4 + heads // (4 // kv), 1)
        v = qkv.take(4 + kv + heads // (4 // kv), 1)
        a = ((q @ k.swap(-1, -2)) * (8**-0.5) + mask).softmax()
        h = h + linear((a @ v).swap(1, 2).view(b, r, 32), base + "out")
        up = linear(norm(h, base + "norm2"), base + "up")
        h = h + linear(up.gelu(), base + "down")
        trace.append(h.x)
    return linear(norm(h, "norm"), "head"), trace


def step(engine, p, state, x, y, kv):
    logits, _ = forward(p, x, kv)
    loss = logits.loss(y)
    loss.backward()
    engine.update(p, state)
    return loss.x.item()


def generate(p, prompt, n, kv):
    buf = list(prompt)
    for _ in range(n):
        scores, _ = forward(p, torch.tensor([buf]), kv)
        buf.append(int(scores.x[0, -1].argmax()))
    return bytes(buf[len(prompt) :])
