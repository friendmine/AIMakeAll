"""Delivery rejection tests without Torch, RISC-V, Verilator or physical routing."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import delivery as d


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "report.json"
        self.doc = d.read(d.lab(34) / "verified-run.json")
        self.since = 1
        ctx = patch.object(d, "BUILD", self.root)
        ctx.start()
        self.addCleanup(ctx.stop)

    def sample(self):
        # A distinct inference fingerprint stands in for the current Lab 31 test.
        rows = self.doc["results"]["measured"]
        for row in rows.values():
            row["request"]["logits_sha256"] = "f" * 64
        d.write(
            self.root / "31/reference/report.json",
            {"results": {"heads": {"2": {"rtl": rows["stream"]["request"]}}}},
        )
        return rows["fold"]["design"]

    def load(self):
        d.write(self.path, self.doc)
        return d.physical(self.path, self.since)

    def test_copied_archive_even_with_changed_metadata(self):
        self.doc["python"] = "changed"
        with self.assertRaisesRegex(ValueError, "archived"):
            self.load()

    def test_round_start(self):
        self.sample()
        self.since = 10**11
        with self.assertRaisesRegex(ValueError, "stale"):
            self.load()

    def test_current_report_and_rtl_change(self):
        design = self.sample()
        self.assertEqual(self.load()[1]["fold"], design)
        design["input_hashes"]["projection_stream.sv"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "physical RTL"):
            self.load()

    def test_missing_or_changed_sources(self):
        self.sample()
        key = str(d.source(28).relative_to(d.ROOT))
        self.doc["inputs"][key] = "0" * 64
        with self.assertRaisesRegex(ValueError, "source mismatch"):
            self.load()
        del self.doc["inputs"][key]
        with self.assertRaisesRegex(ValueError, "missing Lab 34 inputs"):
            self.load()

    def test_bad_timing(self):
        self.sample()["timing"]["hold"]["corners_ns"].clear()
        with self.assertRaisesRegex(ValueError, "physical timing"):
            self.load()

    def test_electrical_summary_mismatch(self):
        self.sample()["max_slew_violations"] += 1
        with self.assertRaisesRegex(ValueError, "electrical count"):
            self.load()

    def test_wrong_checkpoint_request(self):
        self.sample()
        self.doc["results"]["measured"]["stream"]["request"]["tokens"] = []
        with self.assertRaisesRegex(ValueError, "inference mismatch"):
            self.load()

    def test_bound_files_tools_and_report(self):
        out = self.root / "delivery"
        raw = b"external report"
        tools = {"gcc": "example"}
        d.write(
            out / "provenance.json",
            {"tools": tools, "since": 1, "lab34": d.digest(raw)},
        )
        (out / "physical.json").write_bytes(raw)
        (out / "model.bin").write_bytes(b"weights")
        d.write(out / "manifest.json", {"files": d.files(out)})
        d.write(
            self.path,
            {
                "lab": 36,
                "status": "passed",
                "results": {"bundle": d.sha(out / "manifest.json")},
            },
        )
        d.validate(self.root, raw, tools, 1)
        for report, chain in [(raw + b"!", tools), (raw, {})]:
            with self.assertRaisesRegex(ValueError, "report or toolchain"):
                d.validate(self.root, report, chain, 1)
        (out / "model.bin").write_bytes(b"corrupt")
        with self.assertRaisesRegex(ValueError, "checksum"):
            d.validate(self.root, raw, tools, 1)

    def test_symlink(self):
        (self.root / "bad").symlink_to(self.path)
        with self.assertRaisesRegex(ValueError, "symlink"):
            d.files(self.root)
