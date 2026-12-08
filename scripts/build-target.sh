#!/bin/sh
# Cross-compile the QNX workload with qcc.
#
#   QNX_ENV=~/qnx800/qnxsdp-env.sh scripts/build-target.sh
set -eu

: "${QNX_ENV:?set QNX_ENV to the path of qnxsdp-env.sh}"

# shellcheck disable=SC1090
. "$QNX_ENV"

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
make -C "$ROOT/qnx" clean all
echo "built $ROOT/qnx/inversion"
