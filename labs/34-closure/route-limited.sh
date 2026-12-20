#!/bin/sh
# LibreLane 3.0.17 reads the job limit and tool defaults separately.
set -eu
export _OPENLANE_MAX_CORES=2 OMP_NUM_THREADS=2
exec "$LAB34_LIBRELANE" -j 2 -c DRT_THREADS=16 "$@"
