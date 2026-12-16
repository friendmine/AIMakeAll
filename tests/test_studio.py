"""Offline grading and course evidence checks. No EDA or training dependencies."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tools import studio as s


class StudioTests(unittest.TestCase):
    def test_blank_init_preserves_work_and_cannot_pass(self):
        with tempfile.TemporaryDirectory(dir=s.ROOT/"labs") as tmp:
            personal = Path(tmp) / "personal"
            with (
                patch.object(s, "PERSONAL", personal),
                patch.object(s, "BUILD", Path(tmp) / "build"),
                patch.object(sys, "argv", ["studio", "--init"]),
            ):
                s.main()
                self.assertEqual(len(list(personal.iterdir())), 9)
                for i in range(28, 37):
                    path = s.source(i, True)
                    self.assertNotEqual(path.read_bytes(), s.source(i).read_bytes())
                    if path.suffix == ".py":
                        compile(path.read_text(), str(path), "exec")
                (personal / "29.py").write_text("# saved")
                s.main()
                self.assertEqual((personal / "29.py").read_text(), "# saved")
                with (
                    patch.object(sys, "argv", ["studio", "30", "--student"]),
                    self.assertRaisesRegex(SystemExit, "空白"),
                ):
                    s.main()

    def test_frozen_capstone_binds_dependencies(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(s, "BUILD", Path(tmp)):
            args = SimpleNamespace(student=False, exam=None)
            base = s.Task(36, args)
            self.assertEqual(len(base.inputs), 10)
            args.exam = Path(tmp) / "exam.json"
            s.write(
                args.exam, dict(lab=36, sha256=base.freeze, seed=4999, prompt="abc")
            )
            self.assertNotEqual(s.Task(36, args).out, base.out)
            digest = s.sha
            with patch.object(
                s, "sha", lambda p: "0" * 64 if p == s.source(29) else digest(p)
            ):
                with self.assertRaisesRegex(ValueError, "冻结"):
                    s.Task(36, args)
            for seed, prompt in ((1001, "abc"), (4999, "Th"), (4999, "a" * 9)):
                s.write(
                    args.exam,
                    dict(lab=36, sha256=base.freeze, seed=seed, prompt=prompt),
                )
                with self.assertRaisesRegex(ValueError, "迁移"):
                    s.Task(36, args)

    def test_negative_controls_do_not_swallow_wrong_exceptions(self):
        with self.assertRaisesRegex(ValueError, "漏检"):
            s.reject("alias", "memory", lambda: None)
        with self.assertRaisesRegex(ValueError, "unrelated"):
            s.reject("alias", "memory", lambda: s.check(False, "unrelated"))

    def test_published_evidence_and_make_targets(self):
        for i in range(28, 37):
            for suffix in ("run", "transfer"):
                with self.subTest(lab=i, record=suffix):
                    d = json.loads((s.lab(i) / f"verified-{suffix}.json").read_text())
                    self.assertEqual(d["lab"], i)
                    self.assertEqual(d["status"], "passed")
                    self.assertTrue(d["results"]["faults"])
                    self.assertEqual(d["seed"] >= 2000, suffix == "transfer")
                    self.assertEqual(d["role"].startswith("reference"), True)
                    self.assertIn(str(s.source(i).relative_to(s.ROOT)), d["inputs"])
                    for path, digest in d["inputs"].items():
                        self.assertEqual(s.sha(s.ROOT / path), digest, path)
            command = subprocess.check_output(
                ["make", "-n", f"lab{i}-student"], cwd=s.ROOT, text=True
            )
            self.assertIn(f"tools/studio.py {i} --student", command)

    def test_physical_gate_beats_area_and_latency(self):
        physical = json.loads((s.lab(34) / "verified-run.json").read_text())["results"][
            "measured"
        ]
        for label in ("run", "transfer"):
            report = json.loads((s.lab(36) / f"verified-{label}.json").read_text())[
                "results"
            ]
            self.assertEqual(
                len({r["logits_sha256"] for r in report["rtl"].values()}), 1
            )
            for name, row in report["rows"].items():
                design = physical[name]["design"]
                self.assertEqual(row["area"], design["stdcell_um2"])
                self.assertEqual(
                    row["errors"],
                    design["max_cap_violations"] + design["max_slew_violations"],
                )
                for mode in ["hold", "setup"]:
                    self.assertEqual(len(design["timing"][mode]["corners_ns"]), 9)
            self.assertTrue(
                physical[report["choice"]]["design"]["electrical_limits_met"]
            )
            self.assertEqual(report["independent_review"], "pending")


if __name__ == "__main__":
    unittest.main()
