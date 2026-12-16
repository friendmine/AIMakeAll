"""先写出手算预期，再补全同目录教材中规定的接口。"""

import torch


def lower(shape, graph, limit):
    raise NotImplementedError("TODO 32 · lower")


def execute(x, graph, limit, submit, record):
    raise NotImplementedError("TODO 32 · execute")
