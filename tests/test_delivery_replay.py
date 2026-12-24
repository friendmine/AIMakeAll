"""Regression checks for the formal Lab 36 host service clock."""

import importlib.util
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tools import delivery as d


class ReplayTests(unittest.TestCase):
    def test_clock_advances_without_sleeping_on_the_host(self):
        first, second = d.ReplayClock(), d.ReplayClock()
        self.assertEqual(first.perf_counter_ns(), 0)
        first.sleep(0.0009)
        self.assertEqual(first.perf_counter_ns(), 1_000_000)
        self.assertEqual(second.perf_counter_ns(), 0)

    def test_only_fresh_serving_uses_logical_time(self):
        task = object.__new__(d.FreshTask)
        with patch.object(d.Task, "use", side_effect=lambda *_: SimpleNamespace(time=time)):
            a, b = task.use(35), task.use(35)
            self.assertIsInstance(a.time, d.ReplayClock)
            self.assertIsNot(a.time, b.time)
            self.assertIs(task.use(35, "run.py").time, time)
            self.assertIs(task.use(36).time, time)

    @unittest.skipUnless(importlib.util.find_spec("torch"), "requires CPU PyTorch")
    def test_real_scheduler_is_repeatable(self):
        import torch
        from models.byte_lm import generate

        task = object.__new__(d.FreshTask)
        task.n, task.student, task.inputs = 36, False, {}
        task.seed, task.prompt = 1036, "Th"
        old_threads = torch.get_num_threads()
        self.addCleanup(torch.set_num_threads, old_threads)
        torch.set_num_threads(1)
        with torch.random.fork_rng(devices=[]):
            torch.manual_seed(1031)
            model = task.use(31).create(2)
        self.assertIs(d.module(d.source(35)).time, time)
        audit = task.use(35, "run.py")
        trace = audit.traffic(task)
        gold = {
            r["id"]: list(generate(model, r["prompt"], r["cancel"] or r["steps"]))
            if int(r["id"]) < 8 else []
            for r in trace
        }
        first = task.use(35).serve(model, trace, 4, 8, 16384)
        audit.audit(trace, gold, first)
        self.assertGreater(first["peak"], 0)
        for _ in range(3):
            self.assertEqual(task.use(35).serve(model, trace, 4, 8, 16384), first)
        for changed in (dict(first, peak=16385), dict(first, remaining=256)):
            with self.assertRaisesRegex(ValueError, "KV leak"):
                audit.audit(trace, gold, changed)


if __name__ == "__main__":
    unittest.main()
