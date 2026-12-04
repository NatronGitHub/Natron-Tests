#!/bin/bash
# TestRotoParity: Roto and RotoPaint scenes compared with the renders of the reference host (see README.md).
# Run by runTests.sh (CUSTOM_DIRS): script.sh <NatronRenderer> <ffmpeg> <idiff>; one result per case,
# "TestRotoParity/<case> : PASS|FAIL", appended to $RESULTS; the renders of the failed cases go to $FAILED_DIR.

set -e # Exit immediately if a command exits with a non-zero status.
set -u # Treat unset variables as an error when substituting.

if [ $# != 3 ]; then
    echo "Usage: $0 <absolute path to NatronRenderer binary> <ffmpeg binary> <idiff binary>"
    exit 1
fi
RENDERER_BIN="$1"
CWD="$PWD"
if [ "$(uname)" = "Darwin" ]; then
    TIMEOUT="gtimeout"
else
    TIMEOUT="timeout"
fi
OPTS=("--no-settings")
if [ -n "${OFX_PLUGIN_PATH:-}" ]; then
    OPTS=(${OPTS[@]+"${OPTS[@]}"} "--setting" "useStdOFXPluginsLocation=False")
fi
results="${RESULTS:-$CWD/result.txt}"
before=$(wc -l < "$results" 2>/dev/null || echo 0)
status=0
env ROTO_PARITY_DIR="$CWD" ROTO_PARITY_RESULTS="$results" ROTO_PARITY_FAILED="${FAILED_DIR:-}" \
    $TIMEOUT -s KILL 1800 "$RENDERER_BIN" ${OPTS[@]+"${OPTS[@]}"} -t "$CWD/roto_parity.py" < /dev/null || status=1
after=$(wc -l < "$results" 2>/dev/null || echo 0)
# the script ran and wrote one line per case
if [ "$status" != 0 ] || [ "$after" -le "$before" ]; then
    echo "TestRotoParity: NatronRenderer failed (status $status) or wrote no result"
    exit 1
fi
