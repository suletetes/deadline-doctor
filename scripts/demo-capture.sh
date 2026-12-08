#!/bin/bash
# One-command demo capture for the video (runs inside WSL/Linux).
#
#   scripts/demo-capture.sh [sem|mutex-pi] [seconds]
#
# Prereqs: the QNX target is reachable on localhost:$PORT (scripts/boot-qemu.sh),
# sshpass is installed, and the QNX SDP is at $QNX_BASE (default /mnt/c/qnx800).
set -eu

VARIANT=${1:-sem}
SECONDS_TO_RUN=${2:-6}
WORK_SECONDS=$((SECONDS_TO_RUN > 3 ? SECONDS_TO_RUN - 2 : 1))

HOST=127.0.0.1
PORT=${PORT:-2222}
TARGET_USER=${TARGET_USER:-qnxuser}
TARGET_PW=${TARGET_PW:-qnxuser}
SSH_OPTS="-o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR"
SSH="sshpass -p $TARGET_PW ssh $SSH_OPTS -p $PORT $TARGET_USER@$HOST"
SCP="sshpass -p $TARGET_PW scp $SSH_OPTS -P $PORT"

REPO=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
QNX_BASE=${QNX_BASE:-/mnt/c/qnx800}
TRACEPRINTER=${TRACEPRINTER:-$QNX_BASE/host/linux/x86_64/usr/bin/traceprinter}

echo "=== 1/3  build the workload on the QNX target ==="
$SSH "mkdir -p /tmp/dd"
$SCP "$REPO/qnx/inversion.c" "$REPO/qnx/markers.h" "$TARGET_USER@$HOST:/tmp/dd/"
$SSH "cd /tmp/dd && gcc -O2 -Wall -o inversion inversion.c && echo build OK"

echo
echo "=== 2/3  trace '$VARIANT' for ${SECONDS_TO_RUN}s with tracelogger -w ==="
$SSH "cd /tmp/dd && echo $TARGET_PW | sudo -S -p '' sh -c 'tracelogger -w -s $SECONDS_TO_RUN -f /tmp/$VARIANT.kev & sleep 1; ./inversion --lock=$VARIANT --seconds=$WORK_SECONDS; wait'"

echo
echo "=== 3/3  pull the trace back ==="
$SCP "$TARGET_USER@$HOST:/tmp/$VARIANT.kev" "$REPO/samples/$VARIANT.kev"
if [ -x "$TRACEPRINTER" ]; then
    "$TRACEPRINTER" -f "$REPO/samples/$VARIANT.kev" -o "$REPO/samples/$VARIANT.trace.txt"
    echo "wrote samples/$VARIANT.trace.txt"
else
    echo "traceprinter not found at $TRACEPRINTER (decode on the Windows host)"
fi

echo
echo "Next (Windows terminal):"
echo "  .\\scripts\\demo-session.ps1 -DecodeOnly -Variant $VARIANT"
echo "  python -m dd analyze samples/$VARIANT.trace.txt --rules samples/rules.json --out $VARIANT.html --open"
