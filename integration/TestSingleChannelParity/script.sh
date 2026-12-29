#!/bin/bash
# TestSingleChannelParity: one-channel EXR files read and merged, compared with the reference host's samples (see
# README.md). Run by runTests.sh (CUSTOM_DIRS): script.sh <NatronRenderer> <ffmpeg> <idiff>; one result per case,
# "TestSingleChannelParity/<case> : PASS|FAIL", appended to $RESULTS; the measures of the failed cases go to
# $FAILED_DIR. Exit status 0 if every case passed, 1 if one failed, 2 if NatronRenderer failed or wrote no result:
# runTests.sh then also fails the test itself.

set -e # Exit immediately if a command exits with a non-zero status.
set -u # Treat unset variables as an error when substituting.

if [ $# != 3 ]; then
    echo "Usage: $0 <absolute path to NatronRenderer binary> <ffmpeg binary> <idiff binary>"
    exit 1
fi
RENDERER_BIN="$1"
CWD="$PWD"
HERE=$(cd "$(dirname "$0")" && pwd)
NAME=TestSingleChannelParity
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
env SINGLE_CHANNEL_DIR="$HERE" SINGLE_CHANNEL_RESULTS="$results" SINGLE_CHANNEL_FAILED="${FAILED_DIR:-}" \
    $TIMEOUT -s KILL 600 "$RENDERER_BIN" ${OPTS[@]+"${OPTS[@]}"} -t "$HERE/single_channel_parity.py" < /dev/null || status=1
after=$(wc -l < "$results" 2>/dev/null || echo 0)
if [ "$status" != 0 ] || [ "$after" -le "$before" ]; then
    echo "$NAME: NatronRenderer failed (status $status) or wrote no result"
    exit 2
fi
# exit status 1 if a case failed (see runTests.sh); the Python of Windows may write CRLF
if tail -n +$((before + 1)) "$results" | tr -d '\r' | grep -q ' : FAIL$'; then
    exit 1
fi
