import torch
import torch.nn.functional as F
from studio import check, reject


def run(t):
    engine = t.use()
    width = 3 + t.seed % 4
    labels = torch.randint(width, (2, 3))
    ids = torch.tensor([0, 1, 1])
    results = {}
    for name in ("matmul", "normalization", "cross_entropy", "shared"):
        vals = [
            torch.randn(*s, dtype=torch.float64)
            for s in [(2, 3, 4), (4, width), (width,)]
        ]

        def oracle(x, w, b):
            y = x @ w + b
            if name == "matmul":
                return y.square().sum()
            if name == "normalization":
                return F.layer_norm(y, (width,)).sin().sum()
            if name == "cross_entropy":
                return F.cross_entropy(y.flatten(0, 1), labels.flatten())
            z = F.gelu(y).softmax(-1).index_select(1, ids)
            return (z * z + z).sum()

        params = [engine.Tensor(x.clone()) for x in vals]
        with torch.no_grad():
            x, w, b = params
            y = x @ w + b
            if name == "matmul":
                loss = (y * y).sum()
            elif name == "normalization":
                z = y.normalize()
                loss = z.map(z.x.sin(), lambda g: g * z.x.cos()).sum()
            elif name == "cross_entropy":
                loss = y.loss(labels)
            else:
                z = y.gelu().softmax().take(ids, 1)
                loss = (z * z + z).sum()
            loss.backward()
        refs = [x.clone().requires_grad_() for x in vals]
        target = oracle(*refs)
        target.backward()
        check(abs(float(target.detach() - loss.x)) < 1e-10, "forward")
        delta = 1e-5
        diffs = []
        for p, v, r in zip(params, vals, refs):
            diff = torch.zeros_like(v)
            for q, d in zip(v.flatten(), diff.flatten()):
                old = q.clone()
                q.copy_(old + delta)
                a = oracle(*vals)
                q.copy_(old - delta)
                d.copy_((a - oracle(*vals)) / (2 * delta))
                q.copy_(old)
            check(p.grad.shape == v.shape, "gradient shape")
            diffs.append(
                [
                    (p.grad - r.grad).abs().max().item(),
                    (p.grad - diff).abs().max().item(),
                ]
            )
        results[name] = dict(
            torch=max(a for a, b in diffs), central=max(b for a, b in diffs)
        )
        check(
            results[name]["torch"] < 1e-9 and results[name]["central"] < 1e-6,
            "gradient",
        )

    def validate():
        check(
            torch.allclose(b.grad, refs[2].grad, atol=1e-10, rtol=1e-9),
            "shared bias gradient",
        )

    validate()
    b.grad.mul_(0.5)
    fault = reject("lost shared edge", "shared bias", validate)
    b.grad.mul_(2)
    state = {}
    opt = torch.optim.AdamW(refs, lr=0.003)
    for i in range(3):
        if i:
            for p, r in zip(params, refs):
                p.grad = torch.randn_like(p.x)
                r.grad = p.grad.clone()
        torch.nn.utils.clip_grad_norm_(refs, 1.0)
        opt.step()
        engine.update(dict(enumerate(params)), state)
        check(
            all(
                p.grad is None and torch.allclose(p.x, r, atol=1e-10, rtol=1e-10)
                for p, r in zip(params, refs)
            ),
            "optimizer or zero_grad",
        )
    return dict(width=width, gradients=results, steps=state["step"], faults=[fault])
