#!/bin/sh
# Copy a workload to the QNX guest, capture a wide-mode trace, bring it back.
#
#   TARGET_IP=192.168.122.10 scripts/run-capture.sh sem 10
#   TARGET_IP=192.168.122.10 scripts/run-capture.sh hog-sporadic 10
#
# Variants: sem | mutex-pi | mutex-none | hog-fifo | hog-sporadic
# Requires passwordless ssh to root@$TARGET_IP (root/root on the QEMU
# quick-start image).
set -eu

: "${TARGET_IP:?set TARGET_IP to the QNX guest address}"
VARIANT=${1:-sem}
SECONDS=${2:-10}
WORK_SECONDS=$((SECONDS > 3 ? SECONDS - 2 : 1))

case "$VARIANT" in
    sem|mutex-pi|mutex-none) BIN_NAME=inversion; RUN_ARGS="--lock=$VARIANT" ;;
    hog-fifo|hog-sporadic)   BIN_NAME=hog;       RUN_ARGS="--policy=${VARIANT#hog-}" ;;
    *) echo "error: unknown variant $VARIANT" >&2; exit 1 ;;
esac

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
BIN="$ROOT/qnx/$BIN_NAME"
OUT="$ROOT/samples/$VARIANT.kev"

test -x "$BIN" || { echo "error: build the workload first (scripts/build-target.sh)" >&2; exit 1; }
mkdir -p "$ROOT/samples"

scp "$BIN" "root@$TARGET_IP:/tmp/$BIN_NAME"
ssh "root@$TARGET_IP" "tracelogger -w -s $SECONDS -f /tmp/$VARIANT.kev & sleep 0.5; /tmp/$BIN_NAME $RUN_ARGS --seconds=$WORK_SECONDS; wait"
scp "root@$TARGET_IP:/tmp/$VARIANT.kev" "$OUT"
echo "captured $OUT"
