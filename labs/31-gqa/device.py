"""Shared deployment harness: build the actual RV32 program and parse UART data."""

import hashlib
import struct
import subprocess

import torch
from studio import BUILD, ROOT, check, sha, write

from models.deploy import QuantPlan


def checkpoint(t, kv=2):
    path = BUILD / f"31/reference/kv{kv}.pt"
    if not path.exists():
        subprocess.run(["make", "lab31"], cwd=ROOT, check=True)
    state = torch.load(path, weights_only=True)
    model = t.use(31).create(kv)
    model.load_state_dict(state["model"])
    return model


def package(t, model, out, flags=(), limit=32):
    out.mkdir(parents=True, exist_ok=True)
    plan = t.use(15, "compiler.py").compile_model(model, out, max_k=limit)
    plan = t.use(31).export(plan, model.kv)
    check(
        plan["format"] == 2
        and plan["kv_heads"] == model.kv
        and plan["cache_bytes"] == 96 * model.kv * 128
        and all(
            op["n"] == 32 + 16 * model.kv
            for op in plan["ops"]
            if op["name"].endswith("qkv")
        ),
        "KV layout",
    )
    write(out / "plan.json", plan)
    payload = (out / "model.bin").read_bytes()
    check(plan["sha256"] == sha(out / "model.bin"), "payload")
    images = t.use(17, "guest.py").build_firmware(
        out, plan, payload, [f"-DKV_D={8 * model.kv}", *flags]
    )
    return images, plan


def soc():
    target = "build/design-challenge/soc/Vgeneration_soc"
    subprocess.run(["make", target], cwd=ROOT, check=True)
    return ROOT / target


def execute(t, images, out, rtl, prompt, steps=3, device=True):
    fields = t.use(17, "guest.py").inspect(
        out, *images, prompt, steps, device, "rtl", rtl=rtl
    )
    raw = struct.pack(f"<{steps * 256}I", *fields["L"])
    scores = torch.frombuffer(bytearray(raw), dtype=torch.float32).view(-1, 256)
    cycles = [b - a for a, b in zip(fields["U"], fields["E"])]
    info = dict(
        tokens=fields["J"],
        hashes=fields["H"],
        commands=fields["N"],
        logits_sha256=hashlib.sha256(raw).hexdigest(),
        cycles=cycles,
        request_cycles=fields["E"][-1] - fields["U"][0],
        profile=fields.get("P", []),
    )
    check(all(n > 0 if device else n == 0 for n in fields["N"]), "command count")
    return scores, info


def predict(model, prompt, steps=3):
    ids = torch.tensor([list(prompt)])
    ref = []
    project = QuantPlan(model)
    cache = None
    for _ in range(steps):
        y, cache = model(ids, cache, project, last_only=True)
        ref.append(y[0, 0])
        ids = y.argmax(-1)
    return torch.stack(ref)


def verify(scores, ref, info, bound=0.002):
    error = float((scores - ref).abs().max())
    check(
        error < bound and info["tokens"] == ref.argmax(-1).tolist(),
        f"logits mismatch {error:.6g}",
    )
    info["max_error"] = error
