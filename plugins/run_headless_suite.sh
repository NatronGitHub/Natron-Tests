#!/bin/bash
# Runs the Natron tests of a plug-in suite whose tests are headless_*.py scripts (NatronRenderer -t):
# openfx-io's and openfx-arena's, whose run_tests.sh call it (see their README.md).
# Usage: run_headless_suite.sh SUITE_DIR BUNDLE OUT_VAR [test.py ...]
#   SUITE_DIR  the suite (plugins/<repository>), with functional/, regression/ and known_failures/
#   BUNDLE     the plug-in under test, e.g. IO for IO.ofx.bundle
#   OUT_VAR    the variable that gives each test its work directory, e.g. IO_TEST_OUT
#   test.py    the tests to run (default: every headless_*.py of functional/ and regression/)
# Environment:
#   NATRON_BIN_DIR       the directory of the NatronRenderer launcher (required; on Windows,
#                        NatronRenderer.exe)
#   OFX_PLUGIN_PATH      the plug-in directories (colon-separated, required): exactly one of them
#                        holds a BUNDLE.ofx.bundle, the plug-in under test. Natron gets only these (not
#                        its bundled plug-ins, the default OpenFX locations nor the user's Natron
#                        settings)
#   NATRON_COMMIT        the Natron commit whose Tests/gui helpers are fetched (default RB-2.6)
#   NATRON_TEST_WRAPPER  a command to run NatronRenderer with, e.g. a debugger script (optional; the
#                        tests run the NatronRenderer processes that they start with it too)
#   OUT                  the work directory (default ./natron-tests): logs, rendered files, caches
#   TEST_TIMEOUT         seconds per test (default 600)
#   NATRON_TESTS_NO_SKIP 1: a skipped test (exit status 77) is a failure, as in CI
#   KNOWN_FAILURES_ARCH  the architecture of the Natron under test, arm64 or x86_64 (default: the
#                        shell's, see known_failures.sh)
# A test listed in known_failures/ (see its README.md) that fails is a KNOWN FAIL, which doesn't fail
# the run; one that passes is an UNEXPECTED PASS, which does.
# Exit status: 1 if a test failed or passed unexpectedly, or if the plug-in under test is missing,
# 77 if NatronRenderer is missing or no test ran (every test was skipped), else 0.
set -u
[ $# -ge 3 ] || { sed -n 2,8p "$0"; exit 2; }
here=$(cd "$1" && pwd) || exit 2
bundle=$2.ofx.bundle
out_var=$3
shift 3
[[ $out_var =~ ^[A-Z_][A-Z0-9_]*$ ]] || { echo "FAIL: $out_var is not a variable name"; exit 2; }
out=${OUT:-$PWD/natron-tests}
tmo=${TEST_TIMEOUT:-600}
renderer=${NATRON_BIN_DIR:-}/NatronRenderer
# Windows (Git Bash, MSYS2): NatronRenderer.exe. Git Bash's tests also accept the name without .exe,
# but the Python that runs the tests needs the real file name
[ ! -f "$renderer.exe" ] || renderer=$renderer.exe
if [ -z "${NATRON_BIN_DIR:-}" ] || [ ! -x "$renderer" ]; then
  echo "SKIP: no NatronRenderer in NATRON_BIN_DIR (${NATRON_BIN_DIR:-unset})"
  exit 77
fi
renderer=$(cd "$(dirname "$renderer")" && pwd)/$(basename "$renderer")
no_skip=${NATRON_TESTS_NO_SKIP:-0}
plugin_path=${OFX_PLUGIN_PATH:-}
# the plug-in under test: exactly one $bundle in the plug-in directories, so that no other one
# is loaded instead (Natron skips its bundled plug-ins and the default OpenFX locations, see
# natron_settings below)
IFS=: read -r -a dirs <<< "$plugin_path"
bundles=()
for d in ${dirs[@]+"${dirs[@]}"}; do
  [ -n "$d" ] && [ -d "$d/$bundle" ] && bundles+=("$d/$bundle")
done
if [ ${#bundles[@]} != 1 ]; then
  echo "FAIL: not one $bundle in OFX_PLUGIN_PATH (${OFX_PLUGIN_PATH-unset}): ${bundles[*]:-none}"
  exit 1
fi
# absolute paths for the plug-in directories, OUT and the wrapper: the tests run in their own directories
plugin_path=
for d in ${dirs[@]+"${dirs[@]}"}; do
  [ -n "$d" ] || continue
  [ -d "$d" ] || { echo "FAIL: $d (in OFX_PLUGIN_PATH) is not a directory"; exit 1; }
  plugin_path=$plugin_path${plugin_path:+:}$(cd "$d" && pwd)
done
mkdir -p "$out" && out=$(cd "$out" && pwd) || exit 1
# shellcheck disable=SC2206  # a command and its arguments
wrapper=(${NATRON_TEST_WRAPPER:-})
if [ ${#wrapper[@]} != 0 ] && [[ ${wrapper[0]} == */* ]]; then
  d=$(cd "$(dirname "${wrapper[0]}")" && pwd) ||
    { echo "FAIL: the directory of NATRON_TEST_WRAPPER's ${wrapper[0]} does not exist"; exit 1; }
  wrapper[0]=$d/$(basename "${wrapper[0]}")
fi
# Natron's default settings, with its "Enable default OpenFX plugins location" and "Use bundled
# plug-ins" preferences off: only the plug-ins of OFX_PLUGIN_PATH (the tests give the same to the
# NatronRenderer processes that they start)
natron_settings=(--no-settings --setting useStdOFXPluginsLocation=False --setting useBundledPlugins=False)
# shellcheck source-path=SCRIPTDIR source=known_failures.sh
. "$(dirname "$0")/known_failures.sh" && known_failures_load "$here/known_failures" || exit 1

# the tests and Natron's helpers in one directory, which Natron puts on sys.path
scripts=$out/scripts
rm -rf "$scripts" && mkdir -p "$scripts" "$out/empty-natron-path" || exit 1
shopt -s nullglob
cases=("$here"/functional/*.py "$here"/regression/*.py)
shopt -u nullglob
cp "${cases[@]}" "$scripts/" || exit 1
curl -fsSL --retry 3 --retry-delay 10 --retry-all-errors -o "$scripts/natronheadless.py" \
  "https://raw.githubusercontent.com/NatronGitHub/Natron/${NATRON_COMMIT:-RB-2.6}/Tests/gui/natronheadless.py" ||
  { echo "FAIL: cannot fetch Tests/gui/natronheadless.py of Natron ${NATRON_COMMIT:-RB-2.6}"; exit 1; }

if [ $# = 0 ]; then
  shopt -s nullglob
  set -- "$here"/functional/headless_*.py "$here"/regression/headless_*.py
  shopt -u nullglob
fi
for t in "$@"; do
  [ -f "$t" ] || { echo "FAIL: no test $t (give the path of a test of functional/ or regression/)"; exit 1; }
done
pass=0 fail=0 skip=0 known=0 summary=""
for t in "$@"; do
  name=$(basename "$t" .py)
  o=$out/$name
  rm -rf "$o" && mkdir -p "$o" || exit 1
  start=$(date +%s)
  # (env: the name of the work directory's variable is the suite's, OUT_VAR)
  ( cd "$o" && env OFX_PLUGIN_PATH="$plugin_path" NATRON_PLUGIN_PATH="$out/empty-natron-path" \
      NATRON_DISK_CACHE_PATH="$o/cache" NATRON_RENDERER="$renderer" "$out_var=$o" NATRON_TEST_TIMEOUT="$tmo" \
      NATRON_TEST_WRAPPER="${wrapper[*]+${wrapper[*]}}" \
      timeout -s TERM -k 60 $((tmo + 60)) ${wrapper[@]+"${wrapper[@]}"} "$renderer" "${natron_settings[@]}" \
      --cache-dir "$o/cache" -t "$scripts/$name.py" < /dev/null > "$o/log.txt" 2>&1 )
  rc=$?
  case $rc in
    0) if known_failure "$name"; then r="UNEXPECTED PASS (listed in known_failures/)"; fail=$((fail + 1))
       else r=PASS; pass=$((pass + 1)); fi ;;
    77) if [ "$no_skip" = 1 ]; then r="FAIL (skipped, NATRON_TESTS_NO_SKIP=1)"; fail=$((fail + 1))
        else r=SKIP; skip=$((skip + 1)); fi ;;
    *) if known_failure "$name"; then r="KNOWN FAIL (exit status $rc)"; known=$((known + 1))
       else r="FAIL (exit status $rc)"; fail=$((fail + 1)); fi ;;
  esac
  line="$name: $r, $(($(date +%s) - start)) s"
  echo "$line"
  summary="$summary$line"$'\n'
  case $rc in
    0) ;;
    77) grep -m 3 "SKIP" "$o/log.txt" | sed 's/^/    /' ;;
    *) tail -n 40 "$o/log.txt" | sed 's/^/    /' ;;
  esac
done
echo "--- $pass passed, $fail failed, $known failed as known, $skip skipped (logs and files in $out)"
printf '%s' "$summary" > "$out/summary.txt"
[ $fail = 0 ] || exit 1
[ $((pass + known)) -gt 0 ] || exit 77
exit 0
