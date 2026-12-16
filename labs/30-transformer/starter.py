"""先写出手算预期，再补全同目录教材中规定的接口。"""

import gzip
import json
import random
import torch


def split(path):
    raise NotImplementedError("TODO 30 · split")


def batch(docs, seed):
    raise NotImplementedError("TODO 30 · batch")


def forward(p, ids, kv=4):
    raise NotImplementedError("TODO 30 · forward")


def step(engine, p, state, x, y, kv):
    raise NotImplementedError("TODO 30 · step")


def generate(p, prompt, n, kv):
    raise NotImplementedError("TODO 30 · generate")
