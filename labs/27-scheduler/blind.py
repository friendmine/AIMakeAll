"""Create a learner-only observation file from a checked lab 27 RTL trace."""

import argparse
import json
import os
import random
import secrets
from itertools import islice

from review import (check, digest, folder, identifiers, now, read, record,
                    verified_question)
from run import shapes
from tools.learn.scheduling import run_project


def observations(x, w, cap, rows, secret, mode):
    """Replay the clean trace first. Inject only in the offline observation copy."""
    rng = random.Random(secret)
    count = len(rows)
    check(count >= 6, "命令数不足")
    if mode == "middle":
        target = rng.randrange(count // 3, 2 * count // 3)
    elif mode == "tail":
        target = rng.randrange(3 * count // 4, count)
    else:
        raise ValueError("未知变体")
    trace = []
    answer = dict(secret=secret, mode=mode, seq=target)

    def replay(a, b, limit, issue):
        output = [[0] * len(b) for _ in a]
        for seq, row in enumerate(rows):
            meta = list(row["meta"])
            i, j, p, r, c, d, addr_a, addr_b, z = meta
            check(seq == row["seq"], "命令序号不连续")
            partial = issue(tuple(meta), row["words"])
            check(partial == row["partial"], "原始部分和不符")
            merged = []
            for lane, value in enumerate(partial):
                y, col = i + lane // c, j + lane % c
                output[y][col] += value
                merged.append(output[y][col])
            trace.append(dict(seq=seq, meta=meta, partial=partial, accumulated=merged))
        return output, count

    run_project(replay, x, w, cap)
    row = trace[target]
    if mode == "middle":
        original = row["meta"][7]
        row["meta"][7] += 1
        answer.update(field="meta[7]", expected=original, actual=original + 1)
    else:
        lane = rng.randrange(len(row["partial"]))
        # Propagate the changed accumulator to all later writes to the same cell.
        i, j, _, _, c = row["meta"][:5]
        original = row["accumulated"][lane]
        for later in trace[target:]:
            if later["meta"][:2] == [i, j]:
                later["accumulated"][lane] += 1
        answer.update(field="accumulated", lane=lane, cell=[i + lane // c, j + lane % c],
                      expected=original, actual=original + 1)
    return dict(x=x, w=w, limit=cap, trace=trace), answer


def create(out, mode=None, secret=None, *, replay=False):
    _, q = verified_question(out)
    result = read(out / "result.json")
    report = out / "evidence/report.json"
    check(result["status"] == "machine_passed" and
          digest(report) == result["report_sha256"], "需要本轮完整通过记录")
    array = read(report)["array"]
    issues = out / "evidence/issues.jsonl"
    check(digest(issues) == array["issues_sha256"], "轨迹已变")
    x, w, cap = next(shapes(q["seed"]))
    with issues.open() as stream:
        rows = [json.loads(line) for line in islice(stream, array["first"]["commands"])]
    if replay:
        key = read(out / "key.json")
        mode, secret = key["mode"], key["secret"]
    if secret is None:
        secret = secrets.randbits(128)
    if mode is None:
        mode = secrets.choice(["middle", "tail"])
    packet, answer = observations(x, w, cap, rows, secret, mode)
    # No command line, labels, filenames, paths, source, seed or diagnostics in the export.
    export = out / "export"
    if replay:
        path = export / "observations.json"
        check(digest(path) == key["packet_sha256"] and read(path) == packet and
              all(key[k] == v for k, v in answer.items()), "盲测包或答案无法复现")
        print("轨迹及首次分歧复验通过")
        return
    export.mkdir()
    record(export / "observations.json", packet)
    record(out / "key.json", dict(answer, generated_at=now(),
           packet_sha256=digest(export / "observations.json")))
    print(export / "observations.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    identifiers(parser)
    parser.add_argument("--mode", choices=["middle", "tail"])
    parser.add_argument("--secret", type=int, help="评审人私有复现种子，默认随机")
    parser.add_argument("--replay", action="store_true", help="从原始轨迹复算，核对包与答案")
    args = parser.parse_args()
    if args.replay and (args.mode or args.secret is not None):
        parser.error("--replay 使用原有私有参数")
    os.umask(0o077)
    create(folder(args.learner, args.attempt), args.mode, args.secret, replay=args.replay)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError) as e:
        raise SystemExit(f"盲测包未生成 · {e}")
