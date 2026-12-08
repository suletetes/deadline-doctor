#!/bin/sh
# Capture and decode every lock variant.
#
#   TARGET_IP=192.168.122.10 scripts/capture-all.sh [seconds]
set -eu

: "${TARGET_IP:?set TARGET_IP to the QNX guest address}"
SECONDS=${1:-10}
ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)

for variant in sem mutex-pi mutex-none hog-fifo hog-sporadic; do
    echo "== $variant =="
    TARGET_IP="$TARGET_IP" "$ROOT/scripts/run-capture.sh" "$variant" "$SECONDS"
    "$ROOT/scripts/decode.sh" "$ROOT/samples/$variant.kev" "$ROOT/samples/$variant.trace.txt"
done
