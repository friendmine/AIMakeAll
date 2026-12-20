#!/bin/sh
# Dedicated host only. Run from the repository root, in a disposable checkout.
set -eu
export PYTHON="${PYTHON:-python3}"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
unset REROUTE
# Never inherit -j, --dry-run or an exam from the invoking make.
unset MAKEFLAGS MFLAGS MAKEOVERRIDES LAB_ARGS

case "${1:-}" in
    --check-only) ;;
    --run)
        if [ -e build/studio ]; then
            echo "build/studio already exists. Use a separate clean checkout for reproduction." >&2
            exit 1
        fi ;;
    *) echo "Expected --check-only or --run" >&2; exit 2 ;;
esac

make -j1 doctor-lab27
"$PYTHON" - <<'PY'
import os
from pathlib import Path
import shutil
from tools.studio import program

home = Path.home() / "asic-lab"
pdk = Path(os.environ.get("PDK_ROOT", home / "pdks")) / "sky130A"
lib = Path(os.environ.get("AIM_LIBERTY", home / "pdks/sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib"))
lane = os.environ.get("LIBRELANE") or shutil.which("librelane") or str(home / "toolchain/bin/librelane")
for tool in ("verilator", "yosys", program("sta"), lane):
    if not shutil.which(tool):
        raise SystemExit(f"Missing executable: {tool}")
if not pdk.is_dir() or not lib.is_file():
    raise SystemExit(f"Check PDK_ROOT and AIM_LIBERTY: {pdk}, {lib}")

import numpy
import torch
print("NumPy", numpy.__version__, "PyTorch", torch.__version__)
PY

if [ "$1" = --check-only ]; then
    exit 0
fi

test -f tools/delivery.py && test -f labs/34-closure/optimize.py || {
    echo "Missing tools/delivery.py or labs/34-closure/optimize.py" >&2
    exit 1
}
mkdir build/studio
ROUND_START=$(date +%s)
REPORT34=build/studio/34/reference/optimized.json
export ROUND_START REPORT34
printf '%s\n' "$ROUND_START" > build/studio/round-start
echo "ROUND_START=$ROUND_START REPORT34=$REPORT34"

for n in 28 29 30 31 32 33 34 35; do
    if [ "$n" -gt 31 ]; then
        for file in report.json kv2.pt rv2/model.bin; do
            test -s "build/studio/31/reference/$file" || {
                echo "Missing Lab 31 artifact: $file" >&2
                exit 1
            }
        done
    fi
    if [ "$n" = 34 ]; then
        "$PYTHON" labs/34-closure/optimize.py --work build/studio/34/reference
        test -s "$REPORT34" || { echo "Missing $REPORT34" >&2; exit 1; }
        "$PYTHON" labs/34-closure/optimize.py --check "$REPORT34"
        continue
    fi
    echo "Running lab$n reference"
    make -j1 "lab$n" LAB_ARGS=""
    "$PYTHON" - "$n" <<'PY'
import json
from pathlib import Path
import sys

lab = int(sys.argv[1])
path = Path(f"build/studio/{lab}/reference/report.json")
report = json.loads(path.read_text())
if (report["lab"] != lab or report["role"] != "reference"
        or report["status"] != "passed" or not report["results"]["faults"]):
    raise SystemExit(f"Invalid reference report: {path}")
PY
done
make -j1 lab36-fresh
make -j1 verify-delivery
echo "28-36 passed with $REPORT34 and independent delivery replay."
