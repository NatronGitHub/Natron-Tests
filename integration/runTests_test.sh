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
# - the example data of Spaceship and BayMax is downloaded only for a run that renders them (BayMax's
#   for BayMax26 too, whose project reads it, and Spaceship's for Spaceship26), never by
#   "runTests.sh clean";
# - the log lists only the environment variables that the tests read (no token);
# - a conf without its optional quality line runs, and so does one whose last line has no newline;
#   a conf that lacks a required line fails, and so does the run (CONF ERRORS), even for a known
#   failure, but the other tests run;
# - a conf whose first line is "min-natron-version X.Y" runs only on Natron X.Y or later, read from
#   NatronRenderer --version (a stub that prints a given version, as Natron 2.5 and 2.6 print it),
#   and is skipped on an older one; a test whose every conf is skipped is a SKIP, neither a pass nor
#   a failure, a known failure included; a conf that needs a version fails when the version can't be
#   read, or when its field is not a version, and so does the run, even for a known failure;
# - a hung custom test is stopped at the time limit (TEST_TIME_LIMIT) and fails; with
#   RUN_WITH_BACKTRACE, the renders and custom tests run through it, with the limit first; a
#   RUN_WITH_BACKTRACE that is not a file stops the run before any test;
# - known_failures/macos-<major>.txt is read on that macOS major version only (from a stub
#   sw_vers), by runTests.sh and by the plug-in suites' ../plugins/known_failures.sh.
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
    'FakeShort # a known failure whose conf is too short' 'FakeBadField # a known failure whose min-natron-version is not a version' \
    'FakeKnownGated # a known failure that needs Natron 2.6' >> "$WORK/known_failures/common.txt"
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
# a run of BayMax26 alone downloads BayMax's data, which its project reads
rm -f "$WORK/curl.log"
bmstatus=0
(cd "$WORK" && unset SRCDIR TESTCUSTOM && PATH="$WORK/bin:$PATH" TEST=BayMax26 \
    "$BASH" runTests.sh "$WORK/renderer" < /dev/null > "$WORK/log-baymax26" 2>&1) || bmstatus=$?
check "TEST=BayMax26: the download of BayMax's data is tried, and its failure stops the run" \
    eval "[ $bmstatus != 0 ] && grep -q Natron_2.3.12_BayMax.zip '$WORK/curl.log'"
# and a run of Spaceship26 alone downloads Spaceship's
rm -f "$WORK/curl.log"
ss26status=0
(cd "$WORK" && unset SRCDIR TESTCUSTOM && PATH="$WORK/bin:$PATH" TEST=Spaceship26 \
    "$BASH" runTests.sh "$WORK/renderer" < /dev/null > "$WORK/log-spaceship26" 2>&1) || ss26status=$?
check "TEST=Spaceship26: the download of Spaceship's data is tried, and its failure stops the run" \
    eval "[ $ss26status != 0 ] && grep -q Natron_2.3.12_Spaceship.zip '$WORK/curl.log'"

# render tests, rendered by a stub NatronRenderer that writes output1.jpg and compared by a stub
# idiff that passes; the stub's --version prints "Natron version $FAKE_VERSION ..." and exits with
# status 1, as Natron 2.5 does (Natron 2.6 exits with status 0)
printf '%s\n' '#!/bin/sh' 'if [ "$1" = --version ]; then echo "Natron version $FAKE_VERSION at commit 0123abc on branch RB-2.6"; exit 1; fi' \
    'touch output1.jpg' > "$WORK/vrenderer"
printf '#!/bin/sh\ntouch "$4"\n' > "$WORK/bin/idiff"
chmod +x "$WORK/vrenderer" "$WORK/bin/idiff"
# fake_conf_test NAME [MIN_VERSION...]: a render test with one conf per MIN_VERSION ("-": none);
# no conf has the optional quality line
fake_conf_test() {
    local n=$1 c=conf v
    shift
    mkdir "$WORK/$n"
    for v in "$@"; do
        { [ "$v" = - ] || echo "min-natron-version $v"; printf '%s\n' test.ntp '1 1' Blur1 jpg; } > "$WORK/$n/$c"
        case $c in conf) c=conf2 ;; *) c=conf$((${c#conf} + 1)) ;; esac
    done
}
fake_conf_test FakePlain -
# a conf whose last line has no newline, and one that lacks its extension line
printf '%s\n%s\n%s\n%s' test.ntp '1 1' Blur1 jpg > "$WORK/FakePlain/conf2"
mkdir "$WORK/FakeShort"
printf '%s\n' test.ntp '1 1' Blur1 > "$WORK/FakeShort/conf"
rstatus=0
(cd "$WORK" && unset SRCDIR TESTCUSTOM && PATH="$WORK/bin:$PATH" FAKE_VERSION=2.6 TEST="FakePlain FakeShort" \
    "$BASH" runTests.sh "$WORK/vrenderer" < /dev/null > "$WORK/log-render" 2>&1) || rstatus=$?
check "confs without the optional quality line, and without a final newline: FakePlain : PASS" \
    grep -qx 'FakePlain : PASS' "$WORK/result.txt"
check "FakePlain/conf2 (no final newline) was rendered" grep -q 'START render FakePlain/conf2$' "$WORK/log-render"
check "a conf that is too short: FakeShort : KNOWN FAIL, and the run goes on to its summary" \
    eval "grep -qx 'FakeShort : KNOWN FAIL' '$WORK/result.txt' && grep -q 'too short' '$WORK/log-render'"
check "a conf that is too short fails the run, even for a known failure" \
    eval "[ $rstatus = 1 ] && grep -qx 'RESULT: FAIL' '$WORK/summary.txt' && grep -qx 'CONF ERRORS: FakeShort/conf -- see the errors in the output' '$WORK/summary.txt'"

# min-natron-version
fake_conf_test FakeNeeds26 2.6
fake_conf_test FakeNeeds210 2.10
fake_conf_test FakeMixed - 2.6
fake_conf_test FakeBadField two
fake_conf_test FakeKnownGated 2.6
vtests="FakePlain FakeNeeds26 FakeNeeds210 FakeMixed FakeBadField FakeKnownGated"
# check_version VERSION EXPECTED_SKIP_COUNT EXPECTED_CONF_ERRORS TEST:RESULT...: run the fake tests
# on Natron VERSION; FakeBadField's conf is always a conf error, which fails the run
check_version() {
    local v=$1 nskip=$2 errs=$3 r vstatus=0
    shift 3
    (cd "$WORK" && unset SRCDIR TESTCUSTOM && PATH="$WORK/bin:$PATH" FAKE_VERSION="$v" TEST="$vtests" \
        "$BASH" runTests.sh "$WORK/vrenderer" < /dev/null > "$WORK/log-version-$v" 2>&1) || vstatus=$?
    for r in "$@"; do
        check "Natron $v: ${r%%:*} : ${r#*:}" grep -qx "${r%%:*} : ${r#*:}" "$WORK/result.txt"
    done
    check "Natron $v: SKIP: $nskip in summary.txt" grep -E -q "^SKIP: $nskip( |\$)" "$WORK/summary.txt"
    check "Natron $v: CONF ERRORS:$errs" grep -qx "CONF ERRORS:$errs -- see the errors in the output" "$WORK/summary.txt"
    check "Natron $v: exit status 1 and RESULT: FAIL (conf errors)" \
        eval "[ $vstatus = 1 ] && grep -qx 'RESULT: FAIL' '$WORK/summary.txt'"
}
# 2.5: FakeBadField, a known failure, is the only failure: its conf error alone fails the run;
# FakeKnownGated, a known failure, is skipped: neither KNOWN FAIL nor UNEXPECTED PASS
check_version 2.5 3 " FakeBadField/conf" FakePlain:PASS FakeNeeds26:SKIP FakeNeeds210:SKIP FakeMixed:PASS \
    FakeBadField:"KNOWN FAIL" FakeKnownGated:SKIP
check "Natron 2.5: FAIL: 0 and no other failure counted" \
    eval "grep -qx 'FAIL: 0' '$WORK/summary.txt' && grep -qx 'UNEXPECTED PASS: 0' '$WORK/summary.txt' && grep -qx 'KNOWN FAIL: 1' '$WORK/summary.txt'"
check "Natron 2.5: the log says why FakeNeeds26 is skipped" \
    grep -q 'SKIP FakeNeeds26/conf: needs Natron 2.6 or later, this is Natron 2.5$' "$WORK/log-version-2.5"
check "Natron 2.5: FakeMixed/conf2 is skipped, FakeMixed/conf runs" \
    eval "grep -q 'SKIP FakeMixed/conf2:' '$WORK/log-version-2.5' && grep -q 'START render FakeMixed/conf\$' '$WORK/log-version-2.5'"
# 2.6 is older than 2.10
check_version 2.6 1 " FakeBadField/conf" FakePlain:PASS FakeNeeds26:PASS FakeNeeds210:SKIP FakeMixed:PASS \
    FakeBadField:"KNOWN FAIL" FakeKnownGated:"UNEXPECTED PASS"
check_version 2.10.1 0 " FakeBadField/conf" FakePlain:PASS FakeNeeds26:PASS FakeNeeds210:PASS FakeMixed:PASS \
    FakeBadField:"KNOWN FAIL" FakeKnownGated:"UNEXPECTED PASS"
# a run without a bad conf: the skipped confs don't fail it
cstatus=0
(cd "$WORK" && unset SRCDIR TESTCUSTOM && PATH="$WORK/bin:$PATH" FAKE_VERSION=2.5 TEST="FakePlain FakeNeeds26 FakeMixed" \
    "$BASH" runTests.sh "$WORK/vrenderer" < /dev/null > "$WORK/log-clean" 2>&1) || cstatus=$?
check "Natron 2.5, no bad conf: exit status 0 and RESULT: PASS" \
    eval "[ $cstatus = 0 ] && grep -qx 'RESULT: PASS' '$WORK/summary.txt'"
check "Natron 2.5, no bad conf: no CONF ERRORS line" eval "! grep -q '^CONF ERRORS' '$WORK/summary.txt'"
# a version that can't be read: the confs that need one fail, and so does the run, even for a
# known failure (FakeKnownGated); the others run
check_version garbage 0 " FakeNeeds26/conf FakeNeeds210/conf FakeMixed/conf2 FakeBadField/conf FakeKnownGated/conf" \
    FakePlain:PASS FakeNeeds26:FAIL FakeNeeds210:FAIL FakeMixed:FAIL FakeBadField:"KNOWN FAIL" FakeKnownGated:"KNOWN FAIL"
check "unreadable version: a warning in the log" grep -q '^WARNING: cannot read the Natron version' "$WORK/log-version-garbage"
# the time limit of each render and custom test: without RUN_WITH_BACKTRACE, timeout stops a hung
# one at TEST_TIME_LIMIT (SIGTERM), and it fails
mkdir "$WORK/FakeHang"
echo 'sleep 60' > "$WORK/FakeHang/script.sh"
hstart=$SECONDS
(cd "$WORK" && unset SRCDIR TEST RUN_WITH_BACKTRACE && PATH="$WORK/bin:$PATH" TESTCUSTOM=FakeHang TEST_TIME_LIMIT=1 \
    "$BASH" runTests.sh "$WORK/renderer" < /dev/null > "$WORK/log-hang" 2>&1) || true
check "a hung custom test is stopped at TEST_TIME_LIMIT and fails" \
    eval "[ $((SECONDS - hstart)) -lt 30 ] && grep -qx 'FakeHang : FAIL' '$WORK/result.txt'"
# with RUN_WITH_BACKTRACE, the renders and the custom tests run through it, with the time limit
# first (a stub that logs its arguments and runs the command)
printf '#!/bin/sh\necho "$*" >> "%s/rwb.log"\nshift\nexec "$@"\n' "$WORK" > "$WORK/rwb.sh"
(cd "$WORK" && unset SRCDIR TESTCUSTOM && PATH="$WORK/bin:$PATH" FAKE_VERSION=2.6 TEST=FakePlain \
    RUN_WITH_BACKTRACE="$WORK/rwb.sh" "$BASH" runTests.sh "$WORK/vrenderer" < /dev/null > "$WORK/log-rwb" 2>&1) || true
check "RUN_WITH_BACKTRACE: the renders run through it, with the default limit" \
    grep -q "^3600 $WORK/vrenderer " "$WORK/rwb.log"
check "RUN_WITH_BACKTRACE: a render's result is unchanged" grep -qx 'FakePlain : PASS' "$WORK/result.txt"
check "RUN_WITH_BACKTRACE is in the log" grep -q "^RUN_WITH_BACKTRACE=$WORK/rwb.sh\$" "$WORK/log-rwb"
(cd "$WORK" && unset SRCDIR TEST && PATH="$WORK/bin:$PATH" TESTCUSTOM=FakeKnown \
    RUN_WITH_BACKTRACE="$WORK/rwb.sh" "$BASH" runTests.sh "$WORK/renderer" < /dev/null > "$WORK/log-rwb-custom" 2>&1) || true
check "RUN_WITH_BACKTRACE: the custom tests run through it" grep -q '^3600 bash script.sh ' "$WORK/rwb.log"
check "RUN_WITH_BACKTRACE: a custom test's results are unchanged" grep -qx 'FakeKnown/known : KNOWN FAIL' "$WORK/result.txt"
mstatus=0
(cd "$WORK" && unset SRCDIR TEST && PATH="$WORK/bin:$PATH" TESTCUSTOM=FakeKnown RUN_WITH_BACKTRACE="$WORK/missing.sh" \
    "$BASH" runTests.sh "$WORK/renderer" < /dev/null > "$WORK/log-rwb-missing" 2>&1) || mstatus=$?
check "RUN_WITH_BACKTRACE that is not a file: an error, before any test" \
    eval "[ $mstatus = 1 ] && grep -q 'RUN_WITH_BACKTRACE is .*not a file' '$WORK/log-rwb-missing' && ! grep -q 'START FakeKnown' '$WORK/log-rwb-missing'"

# the optional list of a macOS version, macos-<major>.txt, read on that macOS version only (a stub
# sw_vers prints $FAKE_MACOS), by runTests.sh and by the plug-in suites' known_failures.sh
printf '#!/bin/sh\necho "$FAKE_MACOS"\n' > "$WORK/bin/sw_vers"
chmod +x "$WORK/bin/sw_vers"
echo 'FakeMacVersion/fails # fails on macOS 15 only' > "$WORK/known_failures/macos-15.txt"
fake_test FakeMacVersion 1 'FakeMacVersion/fails : FAIL'
# check_macos VERSION RESULT: FakeMacVersion/fails on macOS VERSION is RESULT
check_macos() {
    (cd "$WORK" && unset SRCDIR TEST && PATH="$WORK/bin:$PATH" FAKE_MACOS=$1 TESTCUSTOM=FakeMacVersion \
        "$BASH" runTests.sh "$WORK/renderer" < /dev/null > "$WORK/log-macos-$1" 2>&1) || true
    check "macOS $1: FakeMacVersion/fails : $2" grep -qx "FakeMacVersion/fails : $2" "$WORK/result.txt"
}
# known_failure_macos VERSION: whether known_failures.sh lists FakeMacVersion/fails on macOS VERSION
known_failure_macos() {
    (export PATH="$WORK/bin:$PATH" FAKE_MACOS=$1 && . "$HERE/../plugins/known_failures.sh" &&
        known_failures_load "$WORK/known_failures" > /dev/null && known_failure FakeMacVersion/fails)
}
if [ "$(uname -s)" = Darwin ]; then
    check_macos 15.7.3 "KNOWN FAIL"
    check "macOS 15.7.3: the summary names macos-15.txt" grep -q 'known failures: .*macos-15.txt' "$WORK/log-macos-15.7.3"
    check_macos 26.2 FAIL
    check "known_failures.sh, macOS 15.7.3: listed" known_failure_macos 15.7.3
    check "known_failures.sh, macOS 26.2: not listed" eval '! known_failure_macos 26.2'
else
    check_macos 15.7.3 FAIL
    check "known_failures.sh, not macOS: macos-15.txt is not read" eval '! known_failure_macos 15.7.3'
fi
if [ "$errors" != 0 ]; then
    echo "--- summary.txt:"; cat "$WORK/summary.txt" 2> /dev/null || true
    echo "--- result.txt:"; cat "$WORK/result.txt" 2> /dev/null || true
    echo "--- end of the output of runTests.sh:"; tail -n 30 "$WORK/log"
    echo "$errors check(s) failed"
    exit 1
fi
echo "all checks passed"
