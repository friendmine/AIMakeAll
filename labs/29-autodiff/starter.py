"""先写出手算预期，再补全同目录教材中规定的接口。"""

import math
import torch


class Tensor:
    def __init__(self, x, edges=()):
        self.x = x.detach()
        self.edges = edges
        self.grad = None

    def backward(self):
        raise NotImplementedError("TODO 29 · backward")

    def map(self, x, pull):
        return Tensor(x, ((self, pull),))

    def __add__(self, b):
        raise NotImplementedError("TODO 29 · __add__")

    def __mul__(self, b):
        raise NotImplementedError("TODO 29 · __mul__")

    def __matmul__(self, b):
        raise NotImplementedError("TODO 29 · __matmul__")

    def sum(self, axis=None):
        raise NotImplementedError("TODO 29 · sum")

    def view(self, *shape):
        raise NotImplementedError("TODO 29 · view")

    def swap(self, a, b):
        raise NotImplementedError("TODO 29 · swap")

    def take(self, ids, axis=0):
        raise NotImplementedError("TODO 29 · take")

    def softmax(self):
        raise NotImplementedError("TODO 29 · softmax")

    def gelu(self):
        raise NotImplementedError("TODO 29 · gelu")

    def normalize(self):
        raise NotImplementedError("TODO 29 · normalize")

    def loss(self, labels):
        raise NotImplementedError("TODO 29 · loss")


def update(params, state, lr=0.003):
    raise NotImplementedError("TODO 29 · update")
