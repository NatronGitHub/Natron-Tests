#!/bin/bash
# Runs openfx-gmic's Natron tests (see README.md): headless_*.py with NatronRenderer -t, test_*.py
# (GUI) with Natron --test.
# Usage: run_tests.sh [test.py ...]   (default: every headless_*.py and test_*.py of functional/ and
#        regression/; a test's .gmic and .json files are next to it)
# Environment:
#   NATRON_BIN_DIR       the directory of the Natron and NatronRenderer launchers (required; on
#                        Windows, Natron.exe and NatronRenderer.exe)
#   OFX_PLUGIN_PATH      the plug-in directories (colon-separated, required): exactly one of them
#                        holds a GMICn.ofx.bundle, the plug-in under test; the others add plug-ins,
#                        e.g. openfx-misc's, for its Constant generator. Natron gets only these (not
#                        its bundled plug-ins, the default OpenFX locations nor the user's Natron
#                        settings)
#   NATRON_COMMIT        the Natron commit whose Tests/gui helpers are fetched (default RB-2.6)
#   NATRON_TEST_WRAPPER  a command to run Natron and NatronRenderer with, e.g. a debugger script (optional)
#   OUT                  the work directory (default ./natron-tests): logs, screenshots, caches
#   TEST_TIMEOUT         seconds per test (default 600)
#   NATRON_TESTS_NO_SKIP 1: a skipped test (exit status 77) is a failure, as in CI
#   KNOWN_FAILURES_ARCH  the architecture of the Natron under test, arm64 or x86_64 (default: the
#                        shell's, see ../known_failures.sh)
# A test listed in known_failures/ (see its README.md) that fails is a KNOWN FAIL, which doesn't fail
# the run; one that passes is an UNEXPECTED PASS, which does.
# Exit status: 1 if a test failed or passed unexpectedly, 77 if Natron is missing or no test ran
# (every test was skipped), else 0.
set -u
here=$(cd "$(dirname "$0")" && pwd)
out=${OUT:-$PWD/natron-tests}
tmo=${TEST_TIMEOUT:-600}
natron=${NATRON_BIN_DIR:-}/Natron
renderer=${NATRON_BIN_DIR:-}/NatronRenderer
# Windows (Git Bash, MSYS2): NatronRenderer.exe and Natron.exe. Git Bash's tests also accept the
# names without .exe, but the Python that runs the tests needs the real file names
[ ! -f "$renderer.exe" ] || renderer=$renderer.exe
[ ! -f "$natron.exe" ] || natron=$natron.exe
if [ -z "${NATRON_BIN_DIR:-}" ] || [ ! -x "$renderer" ]; then
  echo "SKIP: no NatronRenderer in NATRON_BIN_DIR (${NATRON_BIN_DIR:-unset})"
  exit 77
fi
# absolute paths for the executables, the plug-in directories, OUT and the wrapper: the tests run in
# their own directories
bin_dir=$(cd "$NATRON_BIN_DIR" && pwd) || exit 1
renderer=$bin_dir/$(basename "$renderer")
natron=$bin_dir/$(basename "$natron")
no_skip=${NATRON_TESTS_NO_SKIP:-0}
plugin_path=${OFX_PLUGIN_PATH:-}
# the plug-in under test: exactly one GMICn.ofx.bundle in the plug-in directories, so that no other
# one is loaded instead (Natron skips its bundled plug-ins and the default OpenFX locations, see
# natron_settings below)
IFS=: read -r -a dirs <<< "$plugin_path"
bundles=()
for d in ${dirs[@]+"${dirs[@]}"}; do
  [ -n "$d" ] || continue
  for b in "$d"/GMIC*.ofx.bundle; do
    [ -d "$b" ] && bundles+=("$b")
  done
done
if [ ${#bundles[@]} != 1 ]; then
  echo "FAIL: not one GMICn.ofx.bundle in OFX_PLUGIN_PATH (${OFX_PLUGIN_PATH-unset}): ${bundles[*]:-none}"
  exit 1
fi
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
# Natron's default settings (--test implies --no-settings; NatronRenderer would read the user's, with
# their OpenFX plug-in paths), with its "Enable default OpenFX plugins location" preference off: no
# plug-ins from the default OpenFX locations (/usr/OFX/Plugins, /Library/OFX/Plugins or
# Common Files\OFX\Plugins, nor /usr/OFX/Natron, /usr/OFX/Nuke and their equivalents), which would
# change what the tests run with, or clutter their logs with load errors (openfx-gmic#285); and its "Use
# bundled plug-ins" preference off: not the plug-ins bundled with Natron, e.g. another
# GMICn.ofx.bundle, in ../Plugins/OFX/Natron from the directory of the Natron binary with its
# symbolic links resolved (openfx-gmic#298)
natron_settings=(--setting useStdOFXPluginsLocation=False --setting useBundledPlugins=False)
# shellcheck source-path=SCRIPTDIR source=../known_failures.sh
. "$here/../known_failures.sh" && known_failures_load "$here/known_failures" || exit 1

# the tests and Natron's helpers in one directory, which Natron puts on sys.path
scripts=$out/scripts
rm -rf "$scripts" && mkdir -p "$scripts" "$out/empty-natron-path" || exit 1
shopt -s nullglob
cases=("$here"/functional/*.py "$here"/functional/*.gmic "$here"/regression/*.py "$here"/regression/*.gmic)
shopt -u nullglob
cp "$here"/*.py "${cases[@]}" "$scripts/" || exit 1
for f in natrontest.py natronheadless.py; do
  curl -fsSL --retry 3 --retry-delay 10 --retry-all-errors -o "$scripts/$f" \
    "https://raw.githubusercontent.com/NatronGitHub/Natron/${NATRON_COMMIT:-RB-2.6}/Tests/gui/$f" ||
    { echo "FAIL: cannot fetch Tests/gui/$f of Natron ${NATRON_COMMIT:-RB-2.6}"; exit 1; }
done

if [ $# = 0 ]; then
  shopt -s nullglob
  set -- "$here"/functional/headless_*.py "$here"/regression/headless_*.py \
    "$here"/functional/test_*.py "$here"/regression/test_*.py
  shopt -u nullglob
fi
gui_display=1
case "$(uname -s)" in
  Linux) [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] || gui_display=0 ;;
esac
for t in "$@"; do
  [ -f "$t" ] || { echo "FAIL: no test $t (give the path of a test of functional/ or regression/)"; exit 1; }
done
pass=0 fail=0 skip=0 known=0 summary=""
for t in "$@"; do
  name=$(basename "$t" .py)
  dir=$(cd "$(dirname "$t")" && pwd)
  o=$out/$name
  rm -rf "$o" && mkdir -p "$o/home/.config/gmic"
  # no user filter file but the test's own (the user's would change the plug-ins), in G'MIC's folder
  # $XDG_CONFIG_HOME/gmic, on Windows too (where it would otherwise be %APPDATA%\gmic)
  [ -f "$dir/$name.gmic" ] && cp "$dir/$name.gmic" "$o/home/.config/gmic/gmic_ofx.gmic"
  # and the test's G'MIC-Qt faves, if any
  [ -f "$dir/$name.json" ] && cp "$dir/$name.json" "$o/home/.config/gmic/gmic_qt_faves.json"
  # the OpenFX plug-in cache is in the disk cache: shared, except with a user filter file
  cache=$out/cache
  [ -f "$dir/$name.gmic" ] && cache=$o/cache
  start=$(date +%s)
  case "$name" in
    headless_*) cmd=("$renderer" --no-settings "${natron_settings[@]}" -t "$scripts/$name.py") ;;
    *)
      if [ $gui_display = 0 ] || [ ! -x "$natron" ]; then
        cmd=()
      else
        cmd=("$natron" "${natron_settings[@]}" --test "$scripts/$name.py")
      fi ;;
  esac
  if [ ${#cmd[@]} = 0 ]; then
    rc=77; echo "no display or no Natron GUI: skipped" > "$o/log.txt"
  else
    ( cd "$o" && unset XDG_CACHE_HOME XDG_DATA_HOME GMIC_PATH && HOME="$o/home" XDG_CONFIG_HOME="$o/home/.config" \
        OFX_PLUGIN_PATH="$plugin_path" NATRON_PLUGIN_PATH="$out/empty-natron-path" NATRON_DISK_CACHE_PATH="$cache" \
        GMIC_TEST_OUT="$o" NATRON_GUI_TESTS=1 NATRON_TEST_TIMEOUT="$tmo" \
        timeout -s TERM -k 60 $((tmo + 60)) ${wrapper[@]+"${wrapper[@]}"} "${cmd[@]}" < /dev/null > "$o/log.txt" 2>&1 )
    rc=$?
  fi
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
    77) grep -m 3 "SKIP\|skip" "$o/log.txt" | sed 's/^/    /' ;;
    *) tail -n 40 "$o/log.txt" | sed 's/^/    /' ;;
  esac
done
echo "--- $pass passed, $fail failed, $known failed as known, $skip skipped (logs and screenshots in $out)"
printf '%s' "$summary" > "$out/summary.txt"
[ $fail = 0 ] || exit 1
[ $((pass + known)) -gt 0 ] || exit 77
exit 0
