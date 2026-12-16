import torch
from torch import nn

from models.byte_lm import Block, ByteLM


class SharedBlock(Block):
    def __init__(self, kv):
        super().__init__(48)
        if kv not in (2, 4):
            raise ValueError("KV heads")
        self.kv = kv
        self.qkv = nn.Linear(32, 32 + 16 * kv)

    def forward(self, x, cache, project, prefix):
        b, r, _ = x.shape
        q, k, v = (
            project(prefix + "qkv", self.qkv, self.norm1(x))
            .reshape(b, r, 4 + self.kv * 2, 8)
            .transpose(1, 2)
            .split([4, self.kv, self.kv], dim=1)
        )
        pos = 0
        if cache is not None:
            pos = cache[0].shape[2]
            k = torch.cat((cache[0], k), 2)
            v = torch.cat((cache[1], v), 2)
        # Compact the first view too. Never retain the entire QKV storage.
        compact = (
            k.clone(memory_format=torch.contiguous_format),
            v.clone(memory_format=torch.contiguous_format),
        )
        expand = lambda z: z.repeat_interleave(4 // self.kv, dim=1)
        scores = q @ expand(k).mT * (8**-0.5)
        mask = torch.arange(pos + r) > pos + torch.arange(r)[:, None]
        probs = scores.masked_fill(mask, -torch.inf).softmax(-1)
        y = (probs @ expand(v)).transpose(1, 2).reshape(b, r, 32)
        x = x + project(prefix + "out", self.out, y)
        h = project(prefix + "up", self.up, self.norm2(x))
        return x + project(
            prefix + "down", self.down, torch.nn.functional.gelu(h)
        ), compact


def create(kv):
    model = ByteLM(48)
    model.blocks = nn.ModuleList(SharedBlock(kv) for _ in range(2))
    model.kv = kv
    return model.eval()


def export(plan, kv):
    if any(op["n"] != 32 + 16 * kv for op in plan["ops"] if op["name"].endswith("qkv")):
        raise ValueError("KV shape")
    return dict(plan, format=2, kv_heads=kv, cache_bytes=96 * 128 * kv)
