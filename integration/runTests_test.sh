#!/bin/bash
# Test of runTests.sh's result counting for the custom tests, which renders nothing and needs no
# NatronRenderer: runs runTests.sh in a copy of this folder with only fake custom tests
# (TESTCUSTOM), each a script.sh that appends sub-test results to $RESULTS and exits with a given
# status:
# - FakeCRLF writes its results with CRLF (on Windows, the Python of a custom test, such as
#   TestRotoParity/roto_parity.py, may write CRLF): each one must be counted (PASS, FAIL, KNOWN
#   FAIL, UNEXPECTED PASS) and rewritten without the CR;
# - a test with a failed sub-test (exit status 1), a known failure included (as in TestRotoParity),
#   gets no result of its own: its sub-tests are its results;
# - a test that exits with status 1 without a FAIL line, or with another status (a crash), fails
#   itself, and so does a test that writes no result (it tested nothing).
# Needs timeout (gtimeout on macOS) and seq, as runTests.sh does.
# Usage: bash runTests_test.sh (exit status 0 if every check passed)

set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=$(mktemp -d "${TMPDIR:-/tmp}/runTests_test.XXXXXX")
trap 'rm -rf "$WORK"' EXIT

cp "$HERE/runTests.sh" "$WORK/"
cp -R "$HERE/known_failures" "$WORK/"
# the example projects are present: no download
mkdir -p "$WORK/Spaceship/Sources" "$WORK/BayMax/Robot"
printf '%s\n' 'FakeCRLF/known # a known failure that fails' 'FakeCRLF/fixed # a known failure that passes' \
    'FakeKnown/known # a known failure that fails' >> "$WORK/known_failures/common.txt"
mkdir "$WORK/FakeCRLF"
cat > "$WORK/FakeCRLF/script.sh" << 'EOF'
printf '%s\r\n' 'FakeCRLF/pass : PASS' 'FakeCRLF/fail : FAIL' 'FakeCRLF/known : FAIL' 'FakeCRLF/fixed : PASS' >> "$RESULTS"
exit 1
EOF
# fake_test NAME EXIT_STATUS [RESULT_LINE...]: a custom test that appends the lines and exits
fake_test() {
    mkdir "$WORK/$1"
    {
        if [ $# -gt 2 ]; then
            printf 'printf "%%s\\n"'
            printf " '%s'" "${@:3}"
            printf ' >> "$RESULTS"\n'
        fi
        echo "exit $2"
    } > "$WORK/$1/script.sh"
}
fake_test FakeKnown 1 'FakeKnown/pass : PASS' 'FakeKnown/known : FAIL'
fake_test FakeNoFailLine 1 'FakeNoFailLine/pass : PASS'
fake_test FakeCrash 2 'FakeCrash/pass : PASS'
fake_test FakeNoResult 0
# runTests.sh only checks that the renderer is executable; a stub fc-cache, so that runTests.sh
# doesn't update the user's font cache
mkdir "$WORK/bin"
printf '#!/bin/sh\nexit 0\n' > "$WORK/renderer"
cp "$WORK/renderer" "$WORK/bin/fc-cache"
chmod +x "$WORK/renderer" "$WORK/bin/fc-cache"

status=0
(cd "$WORK" && PATH="$WORK/bin:$PATH" TESTCUSTOM="FakeCRLF FakeKnown FakeNoFailLine FakeCrash FakeNoResult" \
    bash runTests.sh "$WORK/renderer" < /dev/null > "$WORK/log" 2>&1) || status=$?

errors=0
check() { # check DESCRIPTION COMMAND...
    if "${@:2}"; then echo "ok: $1"; else echo "FAILED: $1"; errors=$((errors + 1)); fi
}
check "exit status 1 (failures and an unexpected pass)" [ "$status" = 1 ]
check "summary.txt written" [ -f "$WORK/summary.txt" ]
check "PASS: 4 (the four other PASS lines)" grep -qx 'PASS: 4' "$WORK/summary.txt"
check "FAIL: 4 (FakeCRLF/fail, FakeNoFailLine, FakeCrash and FakeNoResult)" \
    grep -qx 'FAIL: 4 ( FakeCRLF/fail FakeNoFailLine FakeCrash FakeNoResult )' "$WORK/summary.txt"
check "KNOWN FAIL: 2 (FakeCRLF/known and FakeKnown/known)" grep -qx 'KNOWN FAIL: 2' "$WORK/summary.txt"
check "UNEXPECTED PASS: 1 (FakeCRLF/fixed)" grep -q '^UNEXPECTED PASS: 1 ( FakeCRLF/fixed )' "$WORK/summary.txt"
check "RESULT: FAIL" grep -qx 'RESULT: FAIL' "$WORK/summary.txt"
check "result.txt has no CR" eval "! grep -q $'\r' '$WORK/result.txt'"
check "result.txt: FakeCRLF/known : KNOWN FAIL" grep -qx 'FakeCRLF/known : KNOWN FAIL' "$WORK/result.txt"
check "result.txt: no line for FakeCRLF or FakeKnown themselves" \
    eval "! grep -E -q '^Fake(CRLF|Known) : ' '$WORK/result.txt'"
check "result.txt: FakeNoResult : FAIL" grep -qx 'FakeNoResult : FAIL' "$WORK/result.txt"
if [ "$errors" != 0 ]; then
    echo "--- summary.txt:"; cat "$WORK/summary.txt" 2> /dev/null || true
    echo "--- result.txt:"; cat "$WORK/result.txt" 2> /dev/null || true
    echo "--- end of the output of runTests.sh:"; tail -n 30 "$WORK/log"
    echo "$errors check(s) failed"
    exit 1
fi
echo "all checks passed"
