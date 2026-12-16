import random

import torch
from studio import check, lab, reject

from models.byte_lm import ByteLM, generate


def wrap(engine, tensors):
    return {k: engine.Tensor(v.clone()) for k, v in tensors.items()}


def compare(engine, decoder, x, y):
    model = ByteLM(48).double()
    ref = []
    for block in model.blocks:
        block.register_forward_hook(lambda _, args, z: ref.append(z[0].detach()))
    p = wrap(engine, model.state_dict())
    with torch.no_grad():
        scores, layers = decoder.forward(p, x)
        scores.loss(y).backward()
    expected = model(x)[0]
    torch.nn.functional.cross_entropy(expected.reshape(-1, 256), y.flatten()).backward()
    opt = torch.optim.AdamW(model.parameters(), lr=0.003)
    errors = [
        (a - b).abs().max().item()
        for a, b in zip(layers + [scores.x], ref + [expected.detach()])
    ]
    grad = max(
        (p[k].grad - v.grad).abs().max().item() for k, v in model.named_parameters()
    )
    torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
    opt.step()
    engine.update(p, {})
    delta = max((p[k].x - v).abs().max().item() for k, v in model.state_dict().items())
    check(
        len(errors) == 3 and max(*errors, grad, delta) < 1e-8,
        "layer, gradient or update",
    )
    return dict(layers=errors, grad=grad, first_step=delta)


@torch.no_grad()
def train(t, engine, decoder, oracle, model, kv, seed, steps, out):
    data = decoder.split(lab(10) / "python-help.json.gz")
    expected, _, digest = oracle.corpus()
    for s, ds in expected.items():
        check(
            len(ds) == len(data[s])
            and all(torch.equal(a, b) for a, b in zip(ds, data[s])),
            "split",
        )
    p = wrap(engine, model.state_dict())
    state = {}
    history = []
    for i in range(steps):
        x, y = decoder.batch(data["train"], seed + i)
        if i == steps // 2:
            saved = t.out / "resume.pt"
            torch.save((state, {k: v.x for k, v in p.items()}, i), saved)
            other, weights, j = torch.load(saved, weights_only=True)
            q = wrap(engine, weights)
            decoder.step(engine, q, other, *decoder.batch(data["train"], seed + j), kv)
        loss = decoder.step(engine, p, state, x, y, kv)
        if i == steps // 2:
            check(all(torch.equal(p[k].x, q[k].x) for k in p), "resume")
            p, state = q, other
        if (i + 1) % 200 == 0:
            history.append(loss)
    weights = {k: v.x for k, v in p.items()}
    model.load_state_dict(weights)
    counts = torch.full((256, 256), 0.1, dtype=torch.float64)
    for doc in data["train"]:
        counts += torch.bincount(doc[:-1] * 256 + doc[1:], minlength=65536).reshape(
            256, 256
        )
    counts /= counts.sum(1, keepdim=True)
    quality = {
        s: oracle.evaluate(model, data[s], counts) for s in ("validation", "test")
    }
    text = decoder.generate(p, t.prompt.encode(), 8, kv)
    check(text == generate(model, t.prompt.encode(), 8), "greedy bytes")
    torch.save(dict(model=weights, kv=kv, seed=seed, steps=steps, corpus=digest), out)
    return dict(
        seed=seed,
        steps=steps,
        corpus=digest,
        loss_every_200=history,
        quality=quality,
        generated=text.hex(),
        resume=True,
        parameters=sum(x.numel() for x in weights.values()),
    )


def run(t):
    decoder, engine, oracle = t.use(), t.use(29), t.use(10, "train.py")
    x, y = decoder.batch(
        decoder.split(lab(10) / "python-help.json.gz")["train"], t.seed
    )
    a, b = oracle.batch(oracle.corpus()[0]["train"], random.Random(t.seed))
    check(torch.equal(x, a) and torch.equal(y, b), "label shift")
    report = compare(engine, decoder, x[:2], y[:2])
    torch.manual_seed(t.seed)
    model = ByteLM(48)
    report.update(
        train(t, engine, decoder, oracle, model, 4, t.seed, 1600, t.out / "decoder.pt")
    )
    v = report["quality"]["validation"]
    check(v["ppl"] < v["bigram_ppl"], "validation bigram")
    p = wrap(engine, model.state_dict())
    cut = 5 + t.seed % 30
    changed = x.clone()
    changed[:, cut:] = (changed[:, cut:] + 91) % 256

    def causal(z):
        check(
            torch.equal(decoder.forward(p, x)[0].x[:, :cut], z[:, :cut]),
            "future leaked",
        )

    causal(decoder.forward(p, changed)[0].x)
    bad = decoder.forward(p, x)[0].x.roll(-1, 1)
    report["faults"] = [
        reject("read next position", "future leaked", lambda: causal(bad))
    ]
    return report
