"""Compile validated student descriptors into the lab 17 guest and audit the real bus."""

import hashlib
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / "labs/17-language-soc"
sys.path[:0] = [str(ROOT), str(MODEL)]
from guest import build_firmware, inspect
from tools.learn.scheduling import Divergence, require_equal, run_project


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compile_schedule(project, plan, payload, cap, out):
    """Specialize by shape, not by value. Do not synthesize a replacement loop."""
    schedules, starts, entries = [], [0], []
    for op in plan["ops"]:
        n, k = op["n"], op["k"]
        w = [[signed(payload[op["w"] + (j//4*k+t)*4 + j%4]) for t in range(k)]
             for j in range(n)]
        limit = min(cap, op["max_k"])
        def capture(row):
            return run_project(project, [row], w, limit, label=op["name"])[1]
        meta = capture([0]*k)
        require_equal(capture([t-27 for t in range(k)]), meta, "static", op["name"])
        schedules.append(meta)
        for command in meta:
            entries.append("{" + ",".join(map(str, command[3:])) + "}")
        starts.append(len(entries))
    out.mkdir(parents=True, exist_ok=True)
    (out / "schedule.json").write_text(json.dumps(schedules)+"\n")
    (out / "issued.h").write_text(
        "static const struct tile27 issued27[] = {\n" + ",\n".join(entries)
        + "\n};\nstatic const unsigned begin27[] = {" + ",".join(map(str, starts)) + "};\n")
    return schedules


def symbols(elf):
    cc = os.environ.get("RISCV_CC", "riscv64-unknown-elf-gcc")
    nm = subprocess.check_output([cc, "-print-prog-name=nm"], text=True).strip()
    table = {}
    for line in subprocess.check_output([nm, str(elf)], text=True).splitlines():
        fields = line.split()
        if len(fields) == 3:
            table[fields[-1]] = int(fields[0],16)
    return {name:table[name] for name in ("activation", "blob", "target27")}


def signed(byte):
    return byte-256 if byte >= 128 else byte


def audit(out, fields, length, ops, schedules, payload, base):
    """Recompute each partial from accepted reads, then hash in logical order."""
    mmio = iter((out / "mmio").read_text().splitlines())
    tiles = iter(line for line in (out / "counters").read_text().splitlines()
                 if line.startswith("tile "))
    dma = iter((out / "dma").read_text().splitlines())
    steps = []
    previous = -1

    def beat(kind, addr):
        nonlocal previous
        line = next(dma, "")
        if len(line.split()) != 4:
            raise Divergence("dma", loc, "一次成功传输", line)
        when, rw, address, data = line.split()
        require_equal((rw,int(address,16)), (kind,addr), "dma", loc)
        if not (previous < int(when) <= t1 and t0 <= int(when)):
            raise Divergence("dma-time", loc, (t0,t1), when)
        previous = int(when)
        word = int(data,16)
        return word if kind == "W" else (word >> (8*(addr % 4))) & 255

    for step, (start,end) in enumerate(zip(fields["U"], fields["E"], strict=True)):
        rows = length if not step else 1
        opids = list(range(len(ops)-1))*rows + [len(ops)-1]
        h = 2166136261
        commands = reads = writes = stalls = busy = 0
        for index, oid in enumerate(opids):
            op = ops[oid]
            sums = [0]*op["n"]
            activations = {}
            for i,j,p,r,c,d,a,b,z in schedules[oid]:
                loc = f"step={step} op[{index}]={op['name']} cmd[{commands}]"
                aa, bb, zz = base["activation"]+a, base["blob"]+op["w"]+b, base["target27"]+z
                regs = []
                for offset, value in zip((16,20,24,28,32,36,4,4), (aa,bb,zz,r,c,d,1,2)):
                    line = next(mmio, "")
                    if len(line.split()) != 3:
                        raise Divergence("mmio", loc, "寄存器写", line)
                    addr, data, cycle = line.split()
                    require_equal((int(addr,16),int(data,16)), (0x10010000+offset,value),
                                  "mmio", f"{loc} +{offset}")
                    regs.append(int(cycle))
                line = next(tiles, "")
                if len(line.split()) != 6:
                    raise Divergence("counter", loc, "一条计数记录", line)
                t0,t1,rd,wr,wait = map(int,line.split()[1:])
                if not (start <= regs[0] and previous < regs[0] and
                        all(x < y for x,y in zip(regs,regs[1:])) and
                        regs[6] <= t0 < t1 <= regs[7] < end):
                    raise Divergence("mmio-time", loc, (start,end), (regs,t0,t1))
                require_equal((rd,wr), (d*(1+c),c), "beats", loc)
                expected = [0]*c
                for t in range(d):
                    av = signed(beat("R",aa+t))
                    require_equal(av, activations.setdefault(p+t,av), "activation", loc)
                    for lane in range(c):
                        addr = bb+t*c+lane
                        bv = beat("R",addr)
                        require_equal(bv, payload[addr-base["blob"]], "weight", loc)
                        expected[lane] += av*signed(bv)
                for lane, partial in enumerate(expected):
                    actual = beat("W",zz+lane*4)
                    require_equal(actual, partial & 0xffffffff, "dma-partial", f"{loc} lane={lane}")
                    sums[j+lane] += partial
                commands += 1
                reads += rd
                writes += wr
                stalls += wait
                busy += t1-t0
            for value in sums:
                h = ((h ^ value) * 16777619) & 0xffffffff
        require_equal((commands,h), (fields["N"][step],fields["H"][step]), "digest", step)
        steps.append(dict(commands=commands, read_beats=reads, partials=writes,
                          stalls=stalls, busy_cycles=busy, cycles=end-start))
    for name, stream in (("mmio",mmio),("dma",dma),("tile",tiles)):
        require_equal(next(stream,None), None, "unexpected", name)
    return steps


def run(project, out, prompt, cap, plan, payload):
    schedules = compile_schedule(project, plan, payload, cap, out)
    elf, image = build_firmware(out, plan, payload, ("-DAIM_STUDENT_PLAN",))
    base = symbols(elf)
    cpu = inspect(out/"cpu", elf, image, prompt, 3, False, "rtl")
    npu = inspect(out/"npu", elf, image, prompt, 3, True, "rtl", dma_trace=True)
    for key in ("U","E","N","H","J"):
        require_equal((len(cpu[key]),len(npu[key])), (3,3), "step-count", key)
    require_equal(cpu["N"], [0,0,0], "cpu", "设备命令")
    steps = audit(out/"npu", npu, len(prompt), plan["ops"], schedules, payload, base)
    for key in ("J","H","L"):
        for pos,(a,b) in enumerate(zip(cpu[key],npu[key],strict=True)):
            require_equal(b, a, "cpu-vs-npu", f"{key}[{pos}]")
    result = dict(prompt_hex=prompt.hex(), limit=cap, tokens=npu["J"],
                  integer_hashes=npu["H"], matched_scores=len(npu["L"]), steps=steps,
                  cpu_cycles=[v-u for u,v in zip(cpu["U"],cpu["E"])],
                  cpu_request=cpu["E"][-1]-cpu["U"][0], npu_request=npu["E"][-1]-npu["U"][0],
                  schedule_sha256=digest(out/"schedule.json"), elf_sha256=digest(elf),
                  addresses=base, traces={k:digest(out/"npu"/k) for k in ("mmio","dma","counters","uart")})
    packed = struct.pack("<768I", *npu["L"])
    result["logits_sha256"] = hashlib.sha256(packed).hexdigest()
    scores = struct.unpack("<768f", packed)
    if not all(map(math.isfinite, scores)):
        raise ValueError("nonfinite logits")
    if prompt == b"Th":
        gold = json.loads((MODEL/"verified-run.json").read_text())["runs"]["rtl-npu"]
        require_equal(npu["J"], gold["tokens"], "archive", "tokens")
        require_equal(npu["H"], gold["integer_hashes"], "archive", "hashes")
        if cap == 32:
            require_equal(npu["N"], gold["commands"], "archive", "commands")
        ref = struct.unpack("<768f", (MODEL/"ci-logits.f32").read_bytes())
        error = max(abs(a-b) for a,b in zip(ref,scores))
        if not error <= 1e-4:
            raise Divergence("archive", "logits", "<=0.0001", error)
        result["max_abs_error"] = error
    return result
