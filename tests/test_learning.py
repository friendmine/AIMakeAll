"""Check study materials, learner-owned files, and regression detection."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools.learn.build import build_data

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "tools/learn"


def grade(work, *extra):
    return subprocess.run(
        [sys.executable, str(HERE / "grade.py"), "--file", str(work), *extra],
        cwd=ROOT, capture_output=True, text=True, timeout=30,
    )


class LearningTests(unittest.TestCase):
    def test_route_and_sources(self):
        data = build_data()
        keys = [key for stage in data["stages"] for key in stage["ids"]]
        self.assertCountEqual(keys, data["chapters"].keys())
        self.assertEqual(len(keys), 76)
        self.assertGreaterEqual(len(data["modules"]), 287)
        for row in data["modules"].values():
            self.assertIn(row["lesson"], keys)
            self.assertTrue((ROOT / row["path"]).is_file())

    def test_setup_preserves_both_copies_and_rejects_empty_work(self):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp) / "my_solutions.py"
            mac = work.parent / "my_rtl/mac_int8.sv"
            self.assertEqual(grade(work, "--init").returncode, 0)
            self.assertEqual(mac.read_bytes(), (HERE / "starter/mac_int8.sv").read_bytes())
            result = grade(work)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout.count("待实现"), 7)
            work.write_text("# keep this")
            mac.write_text("// keep this")
            self.assertEqual(grade(work, "--init").returncode, 0)
            self.assertEqual(work.read_text(), "# keep this")
            self.assertEqual(mac.read_text(), "// keep this")

    def test_fault_is_localized_before_pipeline(self):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp) / "wrong.py"
            work.write_text("from tools.learn.solution import *\n"
                            "def mac(acc, a, b): return acc + a * b\n")
            result = grade(work)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("D01 / L00", result.stdout)
            self.assertIn("2147483647", result.stdout)
            self.assertNotIn("int8_correct", result.stdout)

    def test_alternate_training_seed(self):
        with tempfile.TemporaryDirectory() as temp:
            result = grade(HERE / "solution.py", "--seed", "12345", "--reports", temp)
            self.assertEqual(result.returncode, 0, result.stderr)
            path, = Path(temp).glob("python-12345-*.json")
            report = json.loads(path.read_text())
        self.assertTrue(report["same_as_solution"])
        self.assertEqual(report["seed"], 12345)
        self.assertGreaterEqual(min(report["float_correct"], report["int8_correct"]), 34)
        self.assertEqual((report["commands"], report["integers"]), (9, 144))
