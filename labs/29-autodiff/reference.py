"""First-order reverse mode. Raw tensor kernels only, no torch gradient tape."""

import math

import torch


class Tensor:
    def __init__(self, x, edges=()):
        self.x = x.detach()
        self.edges = edges
        self.grad = None

    def backward(self):
        seen, order = set(), []

        def visit(node):
            if node in seen:
                return
            seen.add(node)
            for parent, _ in node.edges:
                visit(parent)
            order.append(node)

        visit(self)
        if self.x.numel() != 1:
            raise ValueError("scalar objective required")
        for node in order:
            if node.edges:
                node.grad = None
        self.grad = torch.ones_like(self.x)
        for node in reversed(order):
            for parent, pull in node.edges:
                grad = pull(node.grad).sum_to_size(parent.x.shape)
                parent.grad = grad if parent.grad is None else parent.grad + grad

    def map(self, x, pull):
        return Tensor(x, ((self, pull),))

    def __add__(self, b):
        if not isinstance(b, Tensor):
            return self.map(self.x + b, lambda g: g)
        return Tensor(self.x + b.x, ((self, lambda g: g), (b, lambda g: g)))

    def __mul__(self, b):
        if not isinstance(b, Tensor):
            return self.map(self.x * b, lambda g: g * b)
        return Tensor(
            self.x * b.x, ((self, lambda g: g * b.x), (b, lambda g: g * self.x))
        )

    def __matmul__(self, b):
        return Tensor(
            self.x @ b.x, ((self, lambda g: g @ b.x.mT), (b, lambda g: self.x.mT @ g))
        )

    def sum(self, axis=None):
        if axis is None:
            return self.map(self.x.sum(), lambda g: g.expand_as(self.x))
        return self.map(self.x.sum(axis, keepdim=True), lambda g: g.expand_as(self.x))

    def view(self, *shape):
        return self.map(self.x.reshape(*shape), lambda g: g.reshape_as(self.x))

    def swap(self, a, b):
        return self.map(self.x.transpose(a, b), lambda g: g.transpose(a, b))

    def take(self, ids, axis=0):
        def pull(g):
            return torch.zeros_like(self.x).index_add_(axis, ids, g)

        return self.map(self.x.index_select(axis, ids), pull)

    def softmax(self):
        y = self.x.softmax(-1)
        return self.map(y, lambda g: y * (g - (g * y).sum(-1, keepdim=True)))

    def gelu(self):
        x = self.x
        cdf = 0.5 * (1 + (x / math.sqrt(2)).erf())
        return self.map(
            x * cdf,
            lambda g: g * (cdf + x * (-0.5 * x * x).exp() / math.sqrt(2 * math.pi)),
        )

    def normalize(self):
        centered = self + self.sum(-1) * (-1 / self.x.size(-1))
        var = (centered * centered).sum(-1) * (1 / self.x.size(-1)) + 1e-5
        inv = var.x.rsqrt()
        return centered * var.map(inv, lambda g: -0.5 * g * inv**3)

    def loss(self, labels):
        logits = self.x.reshape(-1, self.x.size(-1))
        i, j = torch.arange(len(logits)), labels.flatten()
        lp = logits.log_softmax(-1)

        def pull(g):
            diff = lp.exp()
            diff[i, j] -= 1
            return (diff * (g / len(i))).reshape_as(self.x)

        return self.map(-lp[i, j].mean(), pull)


def update(params, state, lr=0.003):
    """Clip global norm, decoupled weight decay, then clear gradients."""
    t = state["step"] = state.get("step", 0) + 1
    norm = torch.stack([p.grad.norm() for p in params.values()]).norm()
    scale = min(1.0, 1.0 / (float(norm) + 1e-6))
    for key, p in params.items():
        if key not in state:
            state[key] = (torch.zeros_like(p.x), torch.zeros_like(p.x))
        m, v = state[key]
        g = p.grad * scale
        m.lerp_(g, 0.1)
        v.mul_(0.999).addcmul_(g, g, value=0.001)
        den = v.sqrt() / math.sqrt(1 - 0.999**t) + 1e-8
        p.x.mul_(1 - lr * 0.01).addcdiv_(m, den, value=-lr / (1 - 0.9**t))
        p.grad = None
