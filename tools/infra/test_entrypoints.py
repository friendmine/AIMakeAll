"""Exercise Make boundaries without training or routing."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class Entrypoints(unittest.TestCase):
    def test_optimizer_recipes_match_delivery(self):
        from tools import delivery, studio

        optimizer = studio.module(studio.lab(34) / "optimize.py")
        results = json.loads(optimizer.BASE.read_bytes())["results"]
        rows = results["measured"]
        for name in ("stream", "fold"):
            rows[name]["recipe"] = optimizer.recipe(name)
        # Known fold config digest for the two approved post-GRT changes.
        rows["fold"]["design"]["input_hashes"]["config.json"] = (
            "ea4cc3c55ae3714f1c6d3f0046ed518997f010d576ebc2ac3c98026eaa45d6b3"
        )
        delivery.check_recipes(results)
        rows["fold"]["recipe"] = rows["stream"]["recipe"]
        with self.assertRaisesRegex(ValueError, "fold repair recipe"):
            delivery.check_recipes(results)

    def test_bad_delivery_inputs(self):
        from tools import studio

        optimizer = studio.module(studio.lab(34) / "optimize.py")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "optimized report.json"
            for action in ("lab36-fresh", "verify-delivery"):
                def reject(message, since="1", report=path):
                    result = subprocess.run(
                        ["make", action, f"PYTHON={sys.executable}",
                         f"ROUND_START={since}", f"REPORT34={report}"],
                        cwd=ROOT, text=True, capture_output=True,
                    )
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(message, result.stderr)

                with self.subTest(action=action):
                    path.unlink(missing_ok=True)
                    reject("ROUND_START", since="")
                    reject("REPORT34", report="")
                    reject("missing Lab 34 report")
                    archive = ROOT / "labs/34-closure/verified-run.json"
                    path.write_bytes(archive.read_bytes())
                    os.utime(path, (1, 1))
                    reject("stale Lab 34 report", since="2")
                    reject("archived Lab 34 results")
                    # Reach the source gate with complete per-design recipes.
                    # This synthetic negative fixture never leaves the temporary directory.
                    data = json.loads((archive.parent / "first-measurement.json").read_bytes())
                    data.update(status="passed", inputs=optimizer.source_hashes())
                    source = "labs/28-folded/reference.sv"
                    data["inputs"][source] = "0" * 64
                    path.write_text(json.dumps(data))
                    reject(f"source hash mismatch: {source}")

    def test_review_and_blind_argument_forwarding(self):
        with tempfile.TemporaryDirectory() as tmp:
            lab = Path(tmp) / "labs/27-scheduler"
            lab.mkdir(parents=True)
            for command, args in [
                ("review", "freeze --learner S01 --attempt r1"),
                ("review", "reveal --learner S01 --attempt r1 --question q.json"),
                ("review", "run --learner S01 --attempt r1 --prediction p.json"),
                ("blind", "--learner S01 --attempt r1 --mode tail --secret 91234567"),
            ]:
                (lab / f"{command}.py").write_text(
                    "import sys\nif sys.argv[1:] != " + repr(args.split()) + ": sys.exit(1)\n"
                )
                result = subprocess.run(
                    ["make", "-f", ROOT / "Makefile", f"lab27-{command}",
                     f"PYTHON={sys.executable}", f"{command.upper()}_ARGS={args}"],
                    cwd=tmp, text=True, capture_output=True, check=True,
                )
                self.assertNotIn("91234567", result.stdout + result.stderr)

    def test_serial_round_requires_optimized_report(self):
        # Simulate the expensive programs in an empty tree, exercising real make and sh.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "Makefile").write_bytes((ROOT / "Makefile").read_bytes())
            for file in ("tools/delivery.py", "labs/34-closure/optimize.py"):
                path = root / file
                path.parent.mkdir(parents=True)
                path.touch()
            stub = root / "fixture"
            stub.write_text("""#!/bin/sh
set -eu
echo "$*" >> trace
case "$1" in
    tools/infra/doctor_lab27.py) mkdir build ;;
    -) if [ "$#" = 1 ]; then cat >/dev/null; else exec "$REAL_PYTHON" "$@"; fi ;;
    tools/studio.py)
        dir=build/studio/$2/reference
        mkdir -p "$dir/rv2"
        echo "{\\"lab\\":$2,\\"status\\":\\"passed\\",\\"role\\":\\"reference\\",\\"results\\":{\\"faults\\":[1]}}" > "$dir/report.json"
        echo checkpoint > "$dir/kv2.pt"
        echo payload > "$dir/rv2/model.bin" ;;
    labs/34-closure/optimize.py)
        test "$ROUND_START" = "$(cat build/studio/round-start)"
        test "$REPORT34" = build/studio/34/reference/optimized.json
        if [ "$2" = --work ]; then
            mkdir -p "$3"
            echo archive > "$3/report.json"
            if [ "$PRODUCE" = yes ]; then echo current > "$3/optimized.json"; fi
        else
            test "$2" = --check && test "$3" = "$REPORT34"
        fi ;;
    tools/delivery.py)
        test "$3" = --since && test "$4" = "$(cat build/studio/round-start)"
        test "$5" = --physical && test "$6" = "$REPORT34"
        test "$(cat "$6")" = current ;;
    *) exit 3 ;;
esac
""")
            stub.chmod(0o755)
            for produce in ("no", "yes"):
                work = root / produce
                work.mkdir()
                for item in ("Makefile", "labs", "tools"):
                    (work / item).symlink_to(root / item)
                result = subprocess.run(
                    ["sh", ROOT / "tools/infra/reproduce_studio.sh", "--run"],
                    cwd=work, capture_output=True, text=True,
                    env=dict(os.environ, PYTHON=str(stub), REAL_PYTHON=sys.executable, PRODUCE=produce),
                )
                trace = (work / "trace").read_text()
                self.assertEqual(trace.count("tools/studio.py 31"), 1)
                self.assertNotIn("tools/studio.py 36", trace)
                if produce == "no":
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("optimized.json", result.stderr)
                    self.assertNotIn("tools/delivery.py", trace)
                else:
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertLess(trace.index("lab36-fresh"), trace.index("verify-delivery"))
