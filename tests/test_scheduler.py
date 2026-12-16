"""Regressions for the old count-only scheduler and size-first selection policy."""

from pathlib import Path
import random
import sys
from types import SimpleNamespace
import unittest

from tools.learn import grade, solution
from tools.learn.scheduling import Divergence, run_project

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "labs/27-scheduler"))
from faults import check_controls
from run import shapes, transfer


class SchedulerTests(unittest.TestCase):
    def test_plain_multiply_and_count_is_not_a_schedule(self):
        def plain(x, w, limit, issue):
            return [[11]], 1
        with self.assertRaisesRegex(Divergence, "coverage"):
            run_project(plain, [[1,-2,3]], [[2,-3,1]], 32)

    def test_ignored_device_response(self):
        def ignored(x, w, limit, issue):
            _, count = solution.project(x,w,limit,issue)
            return [[11]], count
        with self.assertRaisesRegex(Divergence, "merge"):
            run_project(ignored, [[1,-2,3]], [[2,-3,1]], 2, perturb=True)

    def test_order_preserved_and_extremes(self):
        issued = []
        def last_first(x, w, limit, issue):
            tail = issue((0,0,1,1,1,1,1,1,0), [(128,127)])
            head = issue((0,0,0,1,1,1,0,0,0), [(255,128)])
            return [[tail[0]+head[0]]], 2
        def device(shape, words):
            issued.append(words[0])
            return [(-128*127 if len(issued) == 1 else 128)], [7,2,1,1]
        output, _, stats = run_project(last_first,[[-1,-128]],[[-128,127]],1,tile=device)
        self.assertEqual(issued,[(128,127),(255,128)])
        self.assertEqual(output, [[-16128]])
        self.assertEqual(stats["cycles"],14)

    def test_controls_and_mixed_tails(self):
        x,w,limit = next(shapes(2701))
        def software_tile(shape, words):
            r,c,d = shape
            result = [0]*(r*c)
            for a,b in words:
                aa,bb = [word.to_bytes(4,"little",signed=False) for word in (a,b)]
                for t in range(r*c):
                    result[t] += ((aa[t//c]^128)-128)*((bb[t%c]^128)-128)
            return result,[2+3*d+r*c,2*d,d,0]
        _, commands, stats = run_project(solution.project,x,w,limit,tile=software_tile)
        self.assertEqual(len(commands),64)
        self.assertEqual(stats["cycles"],3052)
        self.assertIn((4,28,39,1,3,9,231,1461,608), commands)
        self.assertEqual(len(check_controls(solution.project,x,w,software_tile)),8)

    def test_largest_feasible_model_can_be_slower(self):
        def wrong(rows, budget, ppl):
            feasible = [i for i,r in enumerate(rows)
                        if r["payload_bytes"] <= budget and r["validation_ppl"] <= ppl]
            return min(feasible,key=lambda i:(-rows[i]["payload_bytes"],rows[i]["total"]),
                       default=None)
        for seed in (2701,12345):
            with self.assertRaisesRegex(ValueError, "75000、PPL 8.5"):
                grade.check_choose(SimpleNamespace(choose=wrong), random.Random(seed))
            grade.check_choose(solution, random.Random(seed))

    def test_transfer_rejects_changed_source_and_public_inputs(self):
        cfg = dict(source_sha256="frozen",seed=500,limit=17,prompt="new")
        self.assertEqual(transfer(cfg,"frozen"), (500,[(b"new",17)]))
        with self.assertRaisesRegex(Divergence, "freeze"):
            transfer(cfg,"changed")
        for changed in (dict(limit=13),dict(prompt="We "),dict(seed=2701),dict(prompt="测试题")):
            with self.assertRaises(ValueError):
                transfer(cfg | changed, "frozen")
