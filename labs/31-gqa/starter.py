"""先写出手算预期，再补全同目录教材中规定的接口。"""

import torch
from torch import nn
from models.byte_lm import Block, ByteLM


class SharedBlock(Block):
    def __init__(self, kv):
        raise NotImplementedError("TODO 31 · __init__")

    def forward(self, x, cache, project, prefix):
        raise NotImplementedError("TODO 31 · forward")


def create(kv):
    raise NotImplementedError("TODO 31 · create")


def export(plan, kv):
    raise NotImplementedError("TODO 31 · export")
