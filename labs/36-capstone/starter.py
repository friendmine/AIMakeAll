"""先写出手算预期，再补全同目录教材中规定的接口。"""

import torch


def compile_ops(compiler, plan, blob, limit):
    raise NotImplementedError("TODO 36 · compile_ops")


def decide(rows, budget):
    raise NotImplementedError("TODO 36 · decide")


def locate(plan, original, received):
    raise NotImplementedError("TODO 36 · locate")
