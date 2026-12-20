"""Lab 27 independent review gates. No compiler, learner submission or RTL required."""

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tools.learn import solution
from tools.learn.scheduling import run_project

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "labs/27-scheduler"))
import blind
import review
from run import PUBLIC, shapes, transfer


class ReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.root = root
        self.source = root / "learner.py"
        self.source.write_text("def project(x,w,k,issue): pass\n")
        self.dep = root / "helper.py"
        self.dep.write_text("value=1\n")
        self.public = root / "learner/public/report.json"
        self.public.parent.mkdir(parents=True)
        mocks = patch.multiple(review, ROOT=root, PRACTICE=root / "learner",
                               LEDGER=root / "review", EXTRA=(), inputs=lambda: {})
        mocks.start()
        self.addCleanup(mocks.stop)
        self.out = review.folder("S01", "r1")
        self.q = dict(source_sha256=review.digest(self.source), seed=78912, limit=19,
                      prompt="Sky")
        self.question = root / "q.json"
        review.record(self.question, self.q)
        self.report = dict(format=review.FORMAT, status="passed", seed=2701, run="public",
                           purpose="practice",
                           source_sha256=self.q["source_sha256"], same_as_solution=False,
                           inputs={}, array=dict(directed=5, random=100, rejected=review.FAULTS),
                           generation=[dict(prompt_hex=p.hex(), limit=k, matched_scores=768,
                                            steps=[1, 2, 3]) for p, k in PUBLIC])
        base = self.public.parent
        review.record(base / "cases.json", list(range(105)))
        (base / "issues.jsonl").write_bytes(b"mock")
        digest = review.digest(base / "issues.jsonl")
        self.report["array"]["issues_sha256"] = digest
        for row in self.report["generation"]:
            work = base / f'{row["prompt_hex"]}-{row["limit"]}'
            (work / "npu").mkdir(parents=True)
            traces = dict.fromkeys(("mmio", "dma", "uart", "counters"), digest)
            for name in traces:
                (work / "npu" / name).write_bytes(b"mock")
            for name in ("schedule.json", "generation.elf"):
                (work / name).write_bytes(b"mock")
            row.update(schedule_sha256=digest, elf_sha256=digest, traces=traces)
        review.record(self.public, self.report)

    def test_archive_without_raw_evidence_is_not_enough(self):
        (self.public.parent / "issues.jsonl").unlink()
        with self.assertRaises(FileNotFoundError):
            self.freeze()

    def freeze(self):
        with redirect_stdout(io.StringIO()):
            review.freeze(self.out, self.source, [self.dep])

    def test_public_gate_and_reference(self):
        for bad in (dict(run="tiles"), dict(status="incomplete"),
                    dict(same_as_solution=True), dict(inputs={"old": "abc"}),
                    dict(generation=[]), dict(source_sha256="changed")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.public.write_text(json.dumps(self.report | bad))
                self.freeze()
        self.public.write_text(json.dumps(self.report))
        self.source.write_text("# another file\n" + review.TEACHER.read_text())
        with self.assertRaisesRegex(ValueError, "教师"):
            self.freeze()
        self.source.write_text("from tools.learn import solution\ndef project(*a): return solution.project(*a)")
        with self.assertRaisesRegex(ValueError, "教师"):
            self.freeze()

    def test_rehearsal_requires_explicit_opt_in(self):
        cfg = self.q | dict(prompt="Chip", seed=8427, limit=17)
        with self.assertRaisesRegex(ValueError, "演练"):
            transfer(cfg, cfg["source_sha256"])
        self.assertEqual(transfer(cfg, cfg["source_sha256"], rehearsal=True),
                         (8427, [(b"Chip", 17)]))

    def test_freeze_detects_changes_to_source_dependency_or_copy(self):
        self.freeze()
        for path in [self.source, self.dep, self.out / "submission/helper.py",
                     self.out / "public.json"]:
            original = path.read_bytes()
            path.write_bytes(original + b"#")
            with self.assertRaisesRegex(ValueError, "已变"):
                review.reveal(self.out, self.question)
            path.write_bytes(original)
        review.reveal(self.out, self.question)
        (self.out / "question.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "摘要"):
            review.verified_question(self.out)

    def test_reject_public_history_and_reused_even_after_failure(self):
        self.freeze()
        (review.PRACTICE / "practice.jsonl").write_text(json.dumps(
            dict(seed=8123, requests=[["Lake", 21]])) + "\n")
        frozen = review.verify(self.out)
        for change in (dict(seed=8427), dict(limit=17), dict(prompt="Chip"),
                       dict(prompt=" We "), dict(prompt="CHIP "), dict(prompt="Lake"),
                       dict(prompt="羽 "), dict(seed=917203),
                       dict(seed=8123), dict(limit=21), dict(prompt="   "),
                       dict(source_sha256="bad"), dict(extra=True)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                review.fresh(self.q | change, frozen, self.out)
        review.reveal(self.out, self.question)
        other = review.folder("S01", "r2")
        for change in (dict(prompt="Sky"), dict(limit=19), dict(seed=78912)):
            with self.assertRaisesRegex(ValueError, "重复"):
                review.fresh(self.q | dict(prompt="Mist", seed=3124, limit=11) | change,
                             frozen, other)
        review.fresh(self.q | dict(prompt="Mist", seed=3124, limit=11), frozen, other)
        with self.assertRaises(ValueError):
            review.folder("../other", "r1")

    def test_first_failure_and_prediction_survive_retry(self):
        self.freeze()
        prediction = self.root / "prediction.txt"
        prediction.write_text("  ")
        with self.assertRaises(FileNotFoundError):
            review.execute(self.out, prediction)
        review.reveal(self.out, self.question)
        with self.assertRaisesRegex(ValueError, "预测"):
            review.execute(self.out, prediction)
        prediction.write_text("my estimate")
        with patch.object(review.subprocess, "run",
                          side_effect=subprocess.CalledProcessError(1, "runner")):
            with self.assertRaises(subprocess.CalledProcessError):
                review.execute(self.out, prediction)
        result = review.read(self.out / "result.json")
        self.assertEqual(result["status"], "failed")
        self.assertIsNone(result["independent_grade"])
        prediction.write_text("second estimate")
        with self.assertRaises(FileExistsError):
            review.execute(self.out, prediction)
        self.assertEqual(review.read(self.out / "result.json"), result)
        self.assertEqual((self.out / "prediction.txt").read_text(), "my estimate")
        self.assertTrue((self.out / "run.log").exists())
        with self.assertRaises(FileExistsError):
            self.freeze()

    def test_blind_replay_and_export_allowlist(self):
        self.freeze()
        review.reveal(self.out, self.question)
        evidence = self.out / "evidence"
        evidence.mkdir()
        issues = evidence / "issues.jsonl"
        x, w, cap = next(shapes(self.q["seed"]))
        with issues.open("w") as log:
            _, _, stats = run_project(solution.project, x, w, cap, log=log, label="SECRET")
        rows = [json.loads(line) for line in issues.read_text().splitlines()]
        for mode, lo, hi in (("middle", 21, 42), ("tail", 48, 64)):
            args = x, w, cap, rows, 777, mode
            packet, key = blind.observations(*args)
            self.assertEqual(blind.observations(*args), (packet, key))
            self.assertTrue(lo <= key["seq"] < hi)
            self.assertEqual(set(packet), {"x", "w", "limit", "trace"})
            diffs = []
            sums = {}
            for before, obs in zip(rows, packet["trace"], strict=True):
                self.assertEqual(set(obs), {"seq", "meta", "partial", "accumulated"})
                self.assertEqual(before["partial"], obs["partial"])
                origin = tuple(before["meta"][:2])
                sums[origin] = [u + v for u, v in zip(
                    sums.get(origin, [0]*len(obs["partial"])), obs["partial"], strict=True)]
                if before["meta"] != obs["meta"] or sums[origin] != obs["accumulated"]:
                    diffs.append(obs["seq"])
            self.assertEqual(diffs[0], key["seq"])
            self.assertNotIn("SECRET", json.dumps(packet))
        report = evidence / "report.json"
        review.record(report, dict(array=dict(first=stats, issues_sha256=review.digest(issues))))
        review.record(self.out / "result.json", dict(status="machine_passed",
                                                     report_sha256=review.digest(report)))
        with redirect_stdout(io.StringIO()):
            blind.create(self.out, "tail", 777)
        export = self.out / "export"
        self.assertEqual(list(export.iterdir()), [export / "observations.json"])
        self.assertEqual(review.read(export / "observations.json"), packet)
        self.assertEqual(review.read(self.out / "key.json")["seq"], key["seq"])
        with self.assertRaises(FileExistsError):
            blind.create(self.out, "middle", 990)
        with redirect_stdout(io.StringIO()):
            blind.create(self.out, replay=True)
        (export / "observations.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "无法复现"):
            blind.create(self.out, replay=True)
        issues.write_text("")
        with self.assertRaisesRegex(ValueError, "轨迹"):
            blind.create(self.out)
