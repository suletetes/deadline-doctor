#!/bin/sh
# Decode a .kev trace into traceprinter text (runs on the host).
#
#   scripts/decode.sh samples/sem.kev [samples/sem.trace.txt]
#
# traceprinter ships with QNX SDP for Linux, Windows and QNX. If it is not
# on PATH, source the SDP environment first.
set -eu

IN=${1:?usage: decode.sh file.kev [out.txt]}
OUT=${2:-${IN%.kev}.trace.txt}

traceprinter -f "$IN" -o "$OUT"
echo "wrote $OUT"
