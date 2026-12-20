"""Lab 34 physical regression, runnable without torch or an EDA installation."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from copy import deepcopy

from tools import studio

opt = studio.module(studio.lab(34) / "optimize.py")
BASE = json.loads(opt.BASE.read_text())["results"]["measured"]
SLOW = "max_ss_100C_1v60"


class ClosureTests(unittest.TestCase):
    def setUp(self):
        self.row = deepcopy(BASE["stream"])
        self.row["recipe"] = opt.recipe("stream")
        self.design = self.row["design"]

    def verify(self):
        opt.audit("stream", self.row, BASE["stream"])

    def test_only_fold_post_grt_changes(self):
        old = json.loads(opt.BASE.read_text())["results"]["recipe"]
        self.assertEqual(old, opt.recipe("stream"))
        old.update(GRT_DESIGN_REPAIR_MAX_CAP_PCT=50, GRT_DESIGN_REPAIR_MAX_SLEW_PCT=50)
        self.assertEqual(old, opt.recipe("fold"))
        self.verify()

    def test_historical_fold_rejected_even_if_aggregate_cleared(self):
        row = deepcopy(BASE["fold"])
        row["recipe"] = opt.recipe("fold")
        d = row["design"]
        d.update(
            max_cap_violations=0, max_slew_violations=0, electrical_limits_met=True
        )
        with self.assertRaisesRegex(ValueError, SLOW):
            opt.audit("fold", row, BASE["fold"])

    def test_missing_substituted_or_inconsistent_corner(self):
        limits = self.design["electrical"]
        slow = limits.pop(SLOW)
        with self.assertRaisesRegex(ValueError, "electrical corners"):
            self.verify()
        limits["wrong"] = slow
        with self.assertRaisesRegex(ValueError, "electrical corners"):
            self.verify()
        limits[SLOW] = limits.pop("wrong")
        for key in ("cap", "slew"):
            slow[key] = 1
            with self.assertRaisesRegex(ValueError, SLOW):
                self.verify()
            slow[key] = 0

    def test_unrounded_slacks_and_constraints(self):
        for mode in ("setup", "hold"):
            slacks = self.design["timing"][mode]["corners_ns"]
            original = slacks[SLOW]
            for bad in (-1e-9, float("nan"), float("inf")):
                slacks[SLOW] = bad
                with self.assertRaisesRegex(ValueError, mode):
                    self.verify()
            slacks[SLOW] = original
        self.design["clock_ns"] = 80
        with self.assertRaisesRegex(ValueError, "conditions"):
            self.verify()

    def test_route_power_and_rtl(self):
        for obj, key, value in [
            (self.design, "detailed_route_errors", 1),
            (self.design["congestion"]["met1"], "overflow", 1),
            (self.design["input_hashes"], "timing.sdc", "altered"),
            (self.row["activity"][1], "input_toggles", 0.05),
            (self.row["activity"][1], "estimate_nJ", 0),
            (self.row["request"], "request_cycles", 1),
            (self.row["request"], "logits_sha256", "wrong"),
        ]:
            original = obj[key]
            obj[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.verify()
            obj[key] = original

    def test_stream_regressions(self):
        for key in ("stdcell_um2", "wire_um"):
            self.design[key] += 1
            with self.assertRaisesRegex(ValueError, "stream"):
                self.verify()
            self.design[key] -= 1
        power = self.row["activity"][1]
        power["watts"] += 1e-8
        power["estimate_nJ"] = (
            power["watts"] * self.row["request"]["request_cycles"] * 50
        )
        with self.assertRaisesRegex(ValueError, "stream power"):
            self.verify()

    def test_check_errors_are_actionable(self):
        archive = json.loads(opt.BASE.read_text())
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "copy.json"
            for data, message in [
                (json.dumps(archive), "missing baseline_sha256"),
                (
                    json.dumps({**archive, "baseline_sha256": studio.sha(opt.BASE)}),
                    "missing required field",
                ),
                ("[]", "expected a JSON object"),
                ("{", "invalid optimized report"),
            ]:
                with self.subTest(message=message):
                    path.write_text(data)
                    result = subprocess.run(
                        [sys.executable, opt.__file__, "--check", path],
                        text=True,
                        capture_output=True,
                    )
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(message, result.stderr)
                    self.assertNotIn("Traceback", result.stderr)

    def test_source_manifest(self):
        hashes = opt.source_hashes()
        opt.check_sources(hashes)
        for rel in ("labs/34-closure/optimize.py", "hardware/rtl/projection_mmio.sv"):
            with self.assertRaisesRegex(ValueError, rel):
                opt.check_sources({**hashes, rel: "0" * 64})
            with self.assertRaisesRegex(ValueError, rel):
                opt.check_sources({k: v for k, v in hashes.items() if k != rel})
        for bad in (None, [], {**hashes, "../extra": None}):
            with self.assertRaisesRegex(ValueError, "inputs"):
                opt.check_sources(bad)

    def test_recorded_first_run_is_not_a_delivery(self):
        path = studio.lab(34) / "first-measurement.json"
        doc = json.loads(path.read_text())
        with self.assertRaisesRegex(ValueError, "missing required field"):
            opt.check_sources(doc["inputs"])
        rows = doc["results"]["measured"]
        opt.audit("fold", rows["fold"], BASE["fold"])
        with self.assertRaisesRegex(ValueError, "stream setup"):
            opt.audit("stream", rows["stream"], BASE["stream"])
        with self.assertRaisesRegex(ValueError, "measurement did not pass"):
            opt.check_file(path)

    def test_cli_rejects_forged_source_claims(self):
        doc = json.loads((studio.lab(34) / "first-measurement.json").read_text())
        # Force the status gate open in an isolated negative fixture only.
        doc["status"] = "passed"
        doc["inputs"] = opt.source_hashes()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "invalid.json"
            for rel in (
                "labs/34-closure/optimize.py",
                "hardware/rtl/projection_mmio.sv",
            ):
                for wrong in (None, "0" * 64):
                    bad = deepcopy(doc)
                    if wrong is None:
                        del bad["inputs"][rel]
                    else:
                        bad["inputs"][rel] = wrong
                    path.write_text(json.dumps(bad))
                    result = subprocess.run(
                        [sys.executable, opt.__file__, "--check", path],
                        text=True,
                        capture_output=True,
                    )
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(rel, result.stderr)
                    self.assertNotIn("Traceback", result.stderr)

    def test_execution_limits(self):
        record = dict(
            jobs=2, drt_threads=16, antenna_nets=0, antenna_pins=0, antenna_errors=0
        )
        opt.check_execution(record)
        for key in record:
            with (
                self.subTest(key=key),
                self.assertRaisesRegex(ValueError, "threads or antenna"),
            ):
                opt.check_execution({**record, key: 1})

    def test_limiting_wrapper(self):
        wrapper = studio.lab(34) / "route-limited.sh"
        result = subprocess.check_output(
            [wrapper, "--manual-pdk"], env={"LAB34_LIBRELANE": "/bin/echo"}, text=True
        )
        self.assertEqual(result.strip(), "-j 2 -c DRT_THREADS=16 --manual-pdk")

    def test_fresh_dual_run(self):
        path = studio.lab(34) / "measured-optimized.json"
        opt.check_file(path)
        doc = json.loads(path.read_text())
        for name in ("fold", "stream"):
            altered = deepcopy(doc)
            altered["results"]["measured"][name]["execution"]["drt_threads"] = 2
            with (
                self.subTest(name=name),
                self.assertRaisesRegex(ValueError, "threads or antenna"),
            ):
                opt.validate(altered)
