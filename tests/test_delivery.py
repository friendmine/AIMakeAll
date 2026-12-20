"""Delivery rejection tests without Torch, RISC-V, Verilator or physical routing."""

import tempfile
import unittest
from copy import deepcopy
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
        for row in rows.values():
            row["recipe"] = deepcopy(self.doc["results"]["recipe"])
        rows["fold"]["recipe"].update(
            GRT_DESIGN_REPAIR_MAX_CAP_PCT=50, GRT_DESIGN_REPAIR_MAX_SLEW_PCT=50
        )
        rows["fold"]["design"]["input_hashes"]["config.json"] = (
            "ea4cc3c55ae3714f1c6d3f0046ed518997f010d576ebc2ac3c98026eaa45d6b3"
        )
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

    def test_approved_recipes_bound_in_provenance(self):
        self.sample()
        raw, _ = self.load()
        recipes = d.provenance(raw, {}, 1)["recipes"]
        common = self.doc["results"]["recipe"]
        self.assertEqual(recipes["stream"], common)
        self.assertEqual(
            recipes["fold"],
            {
                **common,
                "GRT_DESIGN_REPAIR_MAX_CAP_PCT": 50,
                "GRT_DESIGN_REPAIR_MAX_SLEW_PCT": 50,
            },
        )

    def test_missing_recipes_and_fields(self):
        self.sample()
        results = self.doc["results"]
        for name in ("common", "stream", "fold"):
            row = results if name == "common" else results["measured"][name]
            recipe = row.pop("recipe")
            with (
                self.subTest(name=name),
                self.assertRaisesRegex(ValueError, name + " repair recipe"),
            ):
                self.load()
            row["recipe"] = recipe.copy()
            del row["recipe"]["GRT_DESIGN_REPAIR_MAX_CAP_PCT"]
            with (
                self.subTest(name=name),
                self.assertRaisesRegex(ValueError, name + " repair recipe"),
            ):
                self.load()
            row["recipe"] = recipe

    def test_swapped_recipes(self):
        self.sample()
        rows = self.doc["results"]["measured"]
        stream, fold = rows["stream"], rows["fold"]
        stream["recipe"], fold["recipe"] = fold["recipe"], stream["recipe"]
        with self.assertRaisesRegex(ValueError, "stream repair recipe"):
            self.load()

    def test_unauthorized_recipe_changes(self):
        self.sample()
        fold = self.doc["results"]["measured"]["fold"]
        for key, bad in (
            ("GRT_DESIGN_REPAIR_MAX_CAP_PCT", 40),
            ("GRT_DESIGN_REPAIR_MAX_SLEW_PCT", 51),
            ("DESIGN_REPAIR_MAX_CAP_PCT", 50),
            ("RUN_POST_GRT_DESIGN_REPAIR", 1),
            ("PNR_CORNERS", []),
            ("CLOCK_PERIOD", 80),
        ):
            with (
                self.subTest(key=key),
                patch.dict(fold["recipe"], {key: bad}),
                self.assertRaisesRegex(ValueError, "fold repair recipe"),
            ):
                self.load()

    def test_configuration_not_bound_to_recipe(self):
        self.sample()
        rows = self.doc["results"]["measured"]
        for name, other in (("stream", "fold"), ("fold", "stream")):
            inputs = rows[name]["design"]["input_hashes"]
            other_digest = rows[other]["design"]["input_hashes"]["config.json"]
            for value in (None, other_digest, "a" * 64):
                with (
                    self.subTest(name=name, value=value),
                    patch.dict(inputs),
                    self.assertRaisesRegex(ValueError, name + " config digest"),
                ):
                    if value is None:
                        del inputs["config.json"]
                    else:
                        inputs["config.json"] = value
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
        self.sample()
        raw, _ = self.load()
        tools = {"gcc": "example"}
        d.write(
            out / "provenance.json",
            d.provenance(raw, tools, 1),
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
        # Re-sealing a false recipe must not override the external Lab 34 report.
        provenance = d.read(out / "provenance.json")
        provenance["recipes"]["fold"]["GRT_DESIGN_REPAIR_MAX_CAP_PCT"] = 40
        d.write(out / "provenance.json", provenance)
        d.write(out / "manifest.json", {"files": d.files(out)})
        report = d.read(self.path)
        report["results"]["bundle"] = d.sha(out / "manifest.json")
        d.write(self.path, report)
        with self.assertRaisesRegex(ValueError, "report or toolchain"):
            d.validate(self.root, raw, tools, 1)
        (out / "model.bin").write_bytes(b"corrupt")
        with self.assertRaisesRegex(ValueError, "checksum"):
            d.validate(self.root, raw, tools, 1)

    def test_symlink(self):
        (self.root / "bad").symlink_to(self.path)
        with self.assertRaisesRegex(ValueError, "symlink"):
            d.files(self.root)
