import math
import subprocess
from unittest.mock import patch

import torch
import torch.nn.functional as F
from studio import check, lab, reject, sha

from models.deploy import QuantPlan


def words(x):
    return [f"{v & 0xFFFFFFFF:08x}" for v in x.view(torch.int32).tolist()]


def sweep(t, impl, lut, path):
    out = t.out / "sweep"
    subprocess.run(
        [
            "verilator",
            "--cc",
            "--exe",
            "--build",
            "--top-module",
            "gelu_rom",
            "--Mdir",
            out,
            path,
            lab(33) / "rom_tb.cpp",
        ],
        check=True,
    )
    edge = torch.tensor([0.0, 2**-14, 4.0, 1e-30, 1e9])
    pos = torch.cat(
        [
            edge,
            edge.nextafter(torch.zeros_like(edge)),
            torch.linspace(0, 5, 10001),
            torch.rand(1024) * 6,
        ]
    )
    x = torch.cat([pos, -pos])
    result = subprocess.check_output(
        [out / "Vgelu_rom"], input="\n".join(words(x)), text=True
    )
    y = impl.approx(x, lut)
    check(
        [int(a, 16) for a in result.split()] == [int(a, 16) for a in words(y)],
        "ROM bits",
    )

    def verify(values):
        error = float((values - F.gelu(x.double())).abs().max())
        check(error <= 0.0046, "GELU pointwise")
        return error

    err = verify(y)
    corrupted = lut.clone()
    corrupted[0] = 10
    fault = reject(
        "ROM word 0", "GELU pointwise", lambda: verify(impl.approx(x, corrupted))
    )
    return len(x), err, fault


def evaluate(model, data):
    quant = QuantPlan(model)
    total = nll = 0
    for doc in data:
        for i in range(0, len(doc) - 1, 48):
            s = doc[i : i + 49]
            y, _ = model(s[None, :-1], project=quant)
            nll += F.cross_entropy(y[0], s[1:], reduction="sum").item()
            total += len(s) - 1
    return math.exp(nll / total)


@torch.no_grad()
def run(t):
    impl = t.use()
    hw = t.use(31, "device.py")
    model = hw.checkpoint(t)
    lut = impl.table()
    mem = t.out / "gelu.hex"
    mem.write_text("\n".join(words(lut)) + "\n")
    path = t.out / "gelu_rom.sv"
    path.write_text(impl.rtl().replace("ROM_FILE", str(mem)))
    n, error, fault = sweep(t, impl, lut, path)
    docs = t.use(10, "train.py").corpus()[0]["test"]
    ppl = evaluate(model, docs)
    activation = lambda x: impl.approx(x, lut)
    with patch.object(F, "gelu", activation):
        approx = evaluate(model, docs)
    check(approx / ppl <= 1.01, "test perplexity")
    plain = hw.soc()
    assisted = t.use(file="platform_rtl.py").build(t.out / "soc", path)
    images = {}
    for kind in ("exact", "table", "rom"):
        out = t.out / kind
        out.mkdir(exist_ok=True)
        flags = ["-DAIM_PROFILE"]
        if kind != "exact":
            flags.append("-DAIM_GELU")
            header = ""
            if kind == "table":
                header = (
                    "static const unsigned lut[]={"
                    + ",".join("0x" + w for w in words(lut))
                    + "};\n"
                )
            else:
                flags.append("-DUSE_ROM")
            (out / "activation.h").write_text(header + impl.firmware())
        images[kind] = hw.package(t, model, out, flags)[0]
    results = {}
    for length, prompt in [
        ("short", t.prompt.encode()),
        ("long", t.prompt.encode() + b"e value of x"),
    ]:
        ref = hw.predict(model, prompt)
        with patch.object(F, "gelu", activation):
            approx_ref = hw.predict(model, prompt)
            changed = hw.predict(model, prompt + b"!")
            check(torch.isfinite(changed).all(), "unstable attention")
            ids = torch.tensor([list(prompt)])
            check(
                torch.allclose(
                    model(ids)[0],
                    model(torch.tensor([list(prompt + b"!")]))[0][:, :-1],
                    atol=1e-5,
                    rtol=1e-5,
                ),
                "mask",
            )
        rows = {}
        for name, kind, device in [
            ("cpu", "exact", False),
            ("npu", "exact", True),
            ("software", "table", True),
            ("rom_only", "rom", False),
            ("both", "rom", True),
        ]:
            scores, info = hw.execute(
                t,
                images[kind],
                t.out / length / name,
                assisted if kind == "rom" else plain,
                prompt,
                device=device,
            )
            hw.verify(scores, ref if kind == "exact" else approx_ref, info)
            check(info["tokens"] == ref.argmax(-1).tolist(), "GELU changed greedy")
            rows[name] = info
        for group in [("cpu", "npu"), ("software", "rom_only", "both")]:
            check(
                len({rows[k]["logits_sha256"] for k in group}) == 1, "RV32 differential"
            )
        results[length] = dict(prompt=prompt.hex(), runs=rows)
    return dict(
        rom_sha256=sha(mem),
        test_ppl=[ppl, approx],
        sweep=n,
        max_error=error,
        measured=results,
        faults=[fault],
    )
