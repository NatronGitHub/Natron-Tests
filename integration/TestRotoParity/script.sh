#!/bin/bash
# TestRotoParity: Roto and RotoPaint scenes compared with the renders of the reference host (see README.md).
# Run by runTests.sh (CUSTOM_DIRS): script.sh <NatronRenderer> <ffmpeg> <idiff>; one result per case,
# "TestRotoParity/<case> : PASS|FAIL", appended to $RESULTS; the renders of the failed cases go to $FAILED_DIR.
# Exit status 0 if every case passed, 1 if one failed, 2 if NatronRenderer failed (a case raised, or it crashed)
# or wrote no result: runTests.sh then also fails the test itself.

set -e # Exit immediately if a command exits with a non-zero status.
set -u # Treat unset variables as an error when substituting.

if [ $# != 3 ]; then
    echo "Usage: $0 <absolute path to NatronRenderer binary> <ffmpeg binary> <idiff binary>"
    exit 1
fi
RENDERER_BIN="$1"
CWD="$PWD"
# the folder of this script (roto_parity.py), and the prefix of the results: another folder of cases (e.g.
# ../TestRotoPaintParity) runs this script from its own folder with ROTO_PARITY_NAME set
HERE=$(cd "$(dirname "$0")" && pwd)
NAME="${ROTO_PARITY_NAME:-TestRotoParity}"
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
env ROTO_PARITY_DIR="$CWD" ROTO_PARITY_NAME="$NAME" ROTO_PARITY_RESULTS="$results" \
    ROTO_PARITY_FAILED="${FAILED_DIR:-}" \
    $TIMEOUT -s KILL 1800 "$RENDERER_BIN" ${OPTS[@]+"${OPTS[@]}"} -t "$HERE/roto_parity.py" < /dev/null || status=1
after=$(wc -l < "$results" 2>/dev/null || echo 0)
# the script ran and wrote one line per case
if [ "$status" != 0 ] || [ "$after" -le "$before" ]; then
    echo "$NAME: NatronRenderer failed (status $status) or wrote no result"
    exit 2
fi
# exit status 1 if a case failed (see runTests.sh); the Python of Windows may write CRLF
if tail -n +$((before + 1)) "$results" | tr -d '\r' | grep -q ' : FAIL$'; then
    exit 1
fi
