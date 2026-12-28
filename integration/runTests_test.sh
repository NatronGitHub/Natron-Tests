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
#   itself, and so does a test that writes no result (it tested nothing);
# - the example data of Spaceship and BayMax is downloaded only for a run that renders them, never
#   by "runTests.sh clean";
# - the log lists only the environment variables that the tests read (no token);
# - a conf without its optional quality line runs, and so does one whose last line has no newline;
#   a conf that lacks a required line fails, and so does the run (CONF ERRORS), even for a known
#   failure, but the other tests run.
# Needs timeout (gtimeout on macOS) and seq, as runTests.sh does. runTests.sh runs with the bash
# that runs this script.
# Usage: bash runTests_test.sh (exit status 0 if every check passed)

set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=$(mktemp -d "${TMPDIR:-/tmp}/runTests_test.XXXXXX")
trap 'rm -rf "$WORK"' EXIT

cp "$HERE/runTests.sh" "$WORK/"
cp -R "$HERE/known_failures" "$WORK/"
printf '%s\n' 'FakeCRLF/known # a known failure that fails' 'FakeCRLF/fixed # a known failure that passes' \
    'FakeKnown/known # a known failure that fails' \
    'FakeShort # a known failure whose conf is too short' >> "$WORK/known_failures/common.txt"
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
# doesn't update the user's font cache, and a stub curl, which logs its arguments and fails: the
# example data of Spaceship and BayMax must be downloaded only for a run that renders them
mkdir "$WORK/bin" "$WORK/Spaceship" "$WORK/BayMax"
printf '#!/bin/sh\nexit 0\n' > "$WORK/renderer"
cp "$WORK/renderer" "$WORK/bin/fc-cache"
printf '#!/bin/sh\necho "$*" >> "%s/curl.log"\nexit 1\n' "$WORK" > "$WORK/bin/curl"
chmod +x "$WORK/renderer" "$WORK/bin/fc-cache" "$WORK/bin/curl"

status=0
(cd "$WORK" && unset SRCDIR TEST && PATH="$WORK/bin:$PATH" GH_TOKEN=runTests-test-not-logged TESTCUSTOM="FakeCRLF FakeKnown FakeNoFailLine FakeCrash FakeNoResult" \
    "$BASH" runTests.sh "$WORK/renderer" < /dev/null > "$WORK/log" 2>&1) || status=$?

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
check "the log has the variables that the tests read, not the others (GH_TOKEN)" \
    eval "grep -q '^TESTCUSTOM=FakeCRLF' '$WORK/log' && ! grep -q runTests-test-not-logged '$WORK/log'"
check "no download for the custom tests" [ ! -e "$WORK/curl.log" ]
# "runTests.sh clean" downloads nothing
(cd "$WORK" && unset SRCDIR TEST TESTCUSTOM && PATH="$WORK/bin:$PATH" \
    "$BASH" runTests.sh clean < /dev/null > "$WORK/log-clean" 2>&1) || true
check "clean: no download" [ ! -e "$WORK/curl.log" ]
# a run of Spaceship alone downloads its data (the stub curl fails, and so does the run), not BayMax's
spstatus=0
(cd "$WORK" && unset SRCDIR TESTCUSTOM && PATH="$WORK/bin:$PATH" TEST=Spaceship \
    "$BASH" runTests.sh "$WORK/renderer" < /dev/null > "$WORK/log-spaceship" 2>&1) || spstatus=$?
check "TEST=Spaceship: the download of its data is tried, and its failure stops the run" \
    eval "[ $spstatus != 0 ] && grep -q Natron_2.3.12_Spaceship.zip '$WORK/curl.log'"
check "TEST=Spaceship: no download of BayMax's data" eval "! grep -q BayMax '$WORK/curl.log'"

# render tests, rendered by a stub NatronRenderer that writes output1.jpg and compared by a stub
# idiff that passes
printf '%s\n' '#!/bin/sh' 'touch output1.jpg' > "$WORK/vrenderer"
printf '#!/bin/sh\ntouch "$4"\n' > "$WORK/bin/idiff"
chmod +x "$WORK/vrenderer" "$WORK/bin/idiff"
# fake_conf_test NAME: a render test whose conf has no optional quality line
fake_conf_test() {
    mkdir "$WORK/$1"
    printf '%s\n' test.ntp '1 1' Blur1 jpg > "$WORK/$1/conf"
}
fake_conf_test FakePlain
# a conf whose last line has no newline, and one that lacks its extension line
printf '%s\n%s\n%s\n%s' test.ntp '1 1' Blur1 jpg > "$WORK/FakePlain/conf2"
mkdir "$WORK/FakeShort"
printf '%s\n' test.ntp '1 1' Blur1 > "$WORK/FakeShort/conf"
rstatus=0
(cd "$WORK" && unset SRCDIR TESTCUSTOM && PATH="$WORK/bin:$PATH" TEST="FakePlain FakeShort" \
    "$BASH" runTests.sh "$WORK/vrenderer" < /dev/null > "$WORK/log-render" 2>&1) || rstatus=$?
check "confs without the optional quality line, and without a final newline: FakePlain : PASS" \
    grep -qx 'FakePlain : PASS' "$WORK/result.txt"
check "FakePlain/conf2 (no final newline) was rendered" grep -q 'START render FakePlain/conf2$' "$WORK/log-render"
check "a conf that is too short: FakeShort : KNOWN FAIL, and the run goes on to its summary" \
    eval "grep -qx 'FakeShort : KNOWN FAIL' '$WORK/result.txt' && grep -q 'too short' '$WORK/log-render'"
check "a conf that is too short fails the run, even for a known failure" \
    eval "[ $rstatus = 1 ] && grep -qx 'RESULT: FAIL' '$WORK/summary.txt' && grep -qx 'CONF ERRORS: FakeShort/conf -- see the errors in the output' '$WORK/summary.txt'"
if [ "$errors" != 0 ]; then
    echo "--- summary.txt:"; cat "$WORK/summary.txt" 2> /dev/null || true
    echo "--- result.txt:"; cat "$WORK/result.txt" 2> /dev/null || true
    echo "--- end of the output of runTests.sh:"; tail -n 30 "$WORK/log"
    echo "$errors check(s) failed"
    exit 1
fi
echo "all checks passed"
