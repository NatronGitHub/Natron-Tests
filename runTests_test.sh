#!/bin/bash
# Test of runTests.sh's result counting with CRLF result lines (on Windows, the Python of a custom
# test, such as TestRotoParity/roto_parity.py, may write CRLF): a fake custom test writes its
# results with CRLF, and each one must be counted (PASS, FAIL, KNOWN FAIL, UNEXPECTED PASS) and
# rewritten without the CR. Renders nothing and needs no NatronRenderer: runs runTests.sh in a
# copy of this folder with only the fake test (TESTCUSTOM). Needs timeout (gtimeout on macOS) and
# seq, as runTests.sh does.
# Usage: bash runTests_test.sh (exit status 0 if every check passed)

set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=$(mktemp -d "${TMPDIR:-/tmp}/runTests_test.XXXXXX")
trap 'rm -rf "$WORK"' EXIT

cp "$HERE/runTests.sh" "$WORK/"
cp -R "$HERE/known_failures" "$WORK/"
# the example projects are present: no download
mkdir -p "$WORK/Spaceship/Sources" "$WORK/BayMax/Robot"
printf '%s\n' 'FakeCRLF/known # a known failure that fails' 'FakeCRLF/fixed # a known failure that passes' >> "$WORK/known_failures/common.txt"
mkdir "$WORK/FakeCRLF"
cat > "$WORK/FakeCRLF/script.sh" << 'EOF'
printf '%s\r\n' 'FakeCRLF/pass : PASS' 'FakeCRLF/fail : FAIL' 'FakeCRLF/known : FAIL' 'FakeCRLF/fixed : PASS' >> "$RESULTS"
EOF
# runTests.sh only checks that the renderer is executable; a stub fc-cache, so that runTests.sh
# doesn't update the user's font cache
mkdir "$WORK/bin"
printf '#!/bin/sh\nexit 0\n' > "$WORK/renderer"
cp "$WORK/renderer" "$WORK/bin/fc-cache"
chmod +x "$WORK/renderer" "$WORK/bin/fc-cache"

status=0
(cd "$WORK" && PATH="$WORK/bin:$PATH" TESTCUSTOM=FakeCRLF bash runTests.sh "$WORK/renderer" < /dev/null > "$WORK/log" 2>&1) || status=$?

errors=0
check() { # check DESCRIPTION COMMAND...
    if "${@:2}"; then echo "ok: $1"; else echo "FAILED: $1"; errors=$((errors + 1)); fi
}
check "exit status 1 (a failure and an unexpected pass)" [ "$status" = 1 ]
check "summary.txt written" [ -f "$WORK/summary.txt" ]
check "PASS: 2 (FakeCRLF/pass and FakeCRLF itself)" grep -qx 'PASS: 2' "$WORK/summary.txt"
check "FAIL: 1 (FakeCRLF/fail)" grep -qx 'FAIL: 1 ( FakeCRLF/fail )' "$WORK/summary.txt"
check "KNOWN FAIL: 1 (FakeCRLF/known)" grep -qx 'KNOWN FAIL: 1' "$WORK/summary.txt"
check "UNEXPECTED PASS: 1 (FakeCRLF/fixed)" grep -q '^UNEXPECTED PASS: 1 ( FakeCRLF/fixed )' "$WORK/summary.txt"
check "RESULT: FAIL" grep -qx 'RESULT: FAIL' "$WORK/summary.txt"
check "result.txt has no CR" eval "! grep -q $'\r' '$WORK/result.txt'"
check "result.txt: FakeCRLF/known : KNOWN FAIL" grep -qx 'FakeCRLF/known : KNOWN FAIL' "$WORK/result.txt"
if [ "$errors" != 0 ]; then
    echo "--- summary.txt:"; cat "$WORK/summary.txt" 2> /dev/null || true
    echo "--- end of the output of runTests.sh:"; tail -n 30 "$WORK/log"
    echo "$errors check(s) failed"
    exit 1
fi
echo "all checks passed"
