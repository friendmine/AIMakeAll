import os
import subprocess

import torch
from studio import check, reject, sha


@torch.no_grad()
def run(t):
    impl, engine, decoder = t.use(), t.use(29), t.use(30)
    trainer = t.use(30, "run.py")
    oracle = t.use(10, "train.py")
    hw = t.use(file="device.py")
    rtl = hw.soc()
    result = {}
    faults = []
    for kv in (4, 2):
        trials = []
        for seed in range(t.seed + 2, t.seed - 1, -1):
            torch.manual_seed(seed)
            model = impl.create(kv)
            path = t.out / f"kv{kv}.pt"
            trial = trainer.train(
                t, engine, decoder, oracle, model, kv, seed, 1000, path
            )
            trials.append(trial)
        ids = torch.tensor([list(t.prompt.encode()) + list(b" prefix")])
        p = trainer.wrap(engine, model.state_dict())
        expected = decoder.forward(p, ids, kv)[0].x
        cache = None
        outputs = []
        for i in range(ids.size(1)):
            scores, cache = model(ids[:, i : i + 1], cache)
            outputs.append(scores)
        live = sum(a.untyped_storage().nbytes() for pair in cache for a in pair)
        check(live == ids.size(1) * 128 * kv, "compact cache")
        diff = float((torch.cat(outputs, 1) - expected).abs().max())
        check(diff < 2e-5, "cached vs full")
        images, plan = hw.package(t, model, t.out / f"rv{kv}")
        gcc = os.environ.get("RISCV_CC", "riscv64-unknown-elf-gcc")
        nm = subprocess.check_output([gcc, "-print-prog-name=nm"], text=True).strip()
        symbols = subprocess.check_output([nm, "-S", images[0]], text=True).splitlines()
        actual = sum(
            int(row.split()[1], 16)
            for row in symbols
            if row.endswith((" keys", " values"))
        )
        check(actual == plan["cache_bytes"], "ELF storage")
        scores, info = hw.execute(
            t, images, t.out / f"test{kv}", rtl, t.prompt.encode()
        )
        ref = hw.predict(model, t.prompt.encode())
        hw.verify(scores, ref, info)
        faults.append(
            reject("swap head count", "KV shape", lambda: impl.export(plan, 6 - kv))
        )
        result[str(kv)] = dict(
            trials=trials,
            bytes_per_position=live // ids.size(1),
            max_difference=diff,
            allocated=actual,
            payload=plan["sha256"],
            elf=sha(images[0]),
            rtl=info,
        )
    return dict(heads=result, faults=faults)
