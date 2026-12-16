"""先写出手算预期，再补全同目录教材中规定的接口。"""

import time
import torch


@torch.no_grad()
def serve(model, trace, width, capacity, budget):
    raise NotImplementedError("TODO 35 · serve")
