"""Small infrastructure controls that require neither EDA nor PyTorch."""

import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools import studio
from tools.infra import doctor_lab27 as doctor


class InfrastructureTests(unittest.TestCase):
    def test_missing_tools_fail_together(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(doctor, "ROOT", Path(tmp)):
            with patch.dict(os.environ, {"PATH": ""}, clear=True), contextlib.redirect_stdout(io.StringIO()):
                self.assertNotEqual(doctor.main(), 0)
            report = json.loads((Path(tmp) / "build/lab27/doctor.json").read_text())
            self.assertFalse(report["ok"])
            for name in ("make", "CXX", "VERILATOR", "RISCV_CC", "RISCV_OBJCOPY", "nm"):
                self.assertFalse(report["checks"][name]["ok"])

    def test_published_freezes_match_current_reference(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(studio, "BUILD", Path(tmp)):
            for lab in range(28, 37):
                task = studio.Task(lab, SimpleNamespace(student=False, exam=None))
                for record in ("run", "transfer"):
                    with self.subTest(lab=lab, record=record):
                        path = studio.lab(lab) / f"verified-{record}.json"
                        self.assertEqual(json.loads(path.read_text())["freeze"], task.freeze)
