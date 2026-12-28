#!/bin/bash
# Runs openfx-misc's tests in Natron (see README.md): the cases of functional/cases.py and
# regression/cases.py, one NatronRenderer -t process per case, driven by pytest; then the GUI tests,
# functional/test_*.py and regression/test_*.py, each with Natron --test.
# Usage: run_tests.sh [pytest arguments, e.g. -k Clamp]
# Environment:
#   NATRON_BIN_DIR       the directory of the NatronRenderer and Natron launchers (required; on
#                        Windows, NatronRenderer.exe and Natron.exe)
#   OFX_PLUGIN_PATH      the plug-in directories (colon-separated, required): exactly one of them
#                        holds openfx-misc's Misc.ofx.bundle, and exactly one its CImg.ofx.bundle,
#                        the plug-ins under test, e.g. the Plugins/OFX/Natron directory of a Natron
#                        package. Natron gets only these (not its bundled plug-ins, the default
#                        OpenFX locations nor the user's Natron settings)
#   NATRON_TEST_WRAPPER  a command to run NatronRenderer and Natron with, e.g. a debugger script
#                        (optional)
#   OUT                  the work directory (default ./natron-tests): pytest's temporary
#                        directories, Natron's caches, the working directories of the cases
#                        (pytest/natron-work) and of the GUI tests (where a Debug build of the
#                        plug-ins writes its ofxPluginLog.txt), each GUI test's
#                        log, and summary.txt
#   TEST_TIMEOUT         seconds per case and per GUI test; when set, the same for both (defaults: 60
#                        per case, 600 per GUI test)
#   PYTEST               the pytest command (default: python3 -m pytest)
#   GUI_TESTS            0: run the pytest cases only (default 1)
#   NATRON_COMMIT        the Natron commit whose Tests/gui helpers the GUI tests use (default RB-2.6)
#   NATRON_TESTS_NO_SKIP 1: a skipped GUI test (exit status 77, e.g. no display) is a failure, as in
#                        Natron's package workflows
# A case whose plug-in Natron does not load fails (pytest --no-skip), and so does a GUI test: the
# plug-ins under test must all be there. On Linux, the GUI tests need a display (xvfb-run).
# Exit status: 1 if a case or a GUI test failed, else pytest's (0 if every case passed or failed as
# expected), or 77 if there is no NatronRenderer.
set -u
here=$(cd "$(dirname "$0")" && pwd)
out=${OUT:-$PWD/natron-tests}
if [ -z "${NATRON_BIN_DIR:-}" ] || [ ! -x "${NATRON_BIN_DIR}/NatronRenderer" ]; then
  echo "SKIP: no NatronRenderer in NATRON_BIN_DIR (${NATRON_BIN_DIR:-unset})"
  exit 77
fi
renderer=$(cd "$NATRON_BIN_DIR" && pwd)/NatronRenderer
# Windows (Git Bash, MSYS2): NatronRenderer.exe. Git Bash's tests also accept the name without .exe,
# but the Python that runs pytest needs the real file name
[ ! -f "$renderer.exe" ] || renderer=$renderer.exe
# the plug-ins under test: exactly one Misc.ofx.bundle and one CImg.ofx.bundle in the plug-in
# directories, so that no other copy is loaded instead (Natron skips its bundled plug-ins and the
# default OpenFX locations, see conftest.py's NATRON_SETTINGS)
IFS=: read -r -a dirs <<< "${OFX_PLUGIN_PATH:-}"
for bundle in Misc CImg; do
  found=()
  for d in ${dirs[@]+"${dirs[@]}"}; do
    [ -n "$d" ] && [ -d "$d/$bundle.ofx.bundle" ] && found+=("$d/$bundle.ofx.bundle")
  done
  if [ ${#found[@]} != 1 ]; then
    echo "FAIL: not one $bundle.ofx.bundle in OFX_PLUGIN_PATH (${OFX_PLUGIN_PATH-unset}): ${found[*]:-none}"
    exit 1
  fi
done
# absolute paths: pytest runs in this directory
plugin_path=
for d in "${dirs[@]}"; do
  [ -n "$d" ] || continue
  [ -d "$d" ] || { echo "FAIL: $d (in OFX_PLUGIN_PATH) is not a directory"; exit 1; }
  plugin_path=$plugin_path${plugin_path:+:}$(cd "$d" && pwd)
done
mkdir -p "$out" || exit 1
# absolute paths for OUT and the wrapper: the cases and the GUI tests run in other directories
out=$(cd "$out" && pwd) || exit 1
# shellcheck disable=SC2206  # a command and its arguments
wrapper=(${NATRON_TEST_WRAPPER:-})
if [ ${#wrapper[@]} != 0 ] && [[ ${wrapper[0]} == */* ]]; then
  d=$(cd "$(dirname "${wrapper[0]}")" && pwd) ||
    { echo "FAIL: the directory of NATRON_TEST_WRAPPER's ${wrapper[0]} does not exist"; exit 1; }
  wrapper[0]=$d/$(basename "${wrapper[0]}")
fi
# shellcheck disable=SC2206  # a command and its arguments
pytest=(${PYTEST:-python3 -m pytest})
# no __pycache__ in the source tree: Natron imports the case modules from it. The options that
# conftest.py defines go in the --option=value form (extra arguments too): pytest 8 pre-parses the
# arguments before it loads conftest.py, takes the value of "--natron PATH" for the only test path,
# drops the rest, and so looks for conftest.py from the renderer's directory and never loads it
( cd "$here" && PYTHONDONTWRITEBYTECODE=1 NATRON_WRAPPER="${wrapper[*]+${wrapper[*]}}" \
    NATRON_MISC_CASE_TIMEOUT="${TEST_TIMEOUT:-60}" \
    "${pytest[@]}" -c "$here/pytest.ini" --rootdir "$here" -v -rsx --no-skip \
      --basetemp="$out/pytest" --natron="$renderer" --ofx-plugin-path="$plugin_path" \
      "$here" "$@" ) 2>&1 | tee "$out/log.txt"
rc=${PIPESTATUS[0]}
tail -n 1 "$out/log.txt" > "$out/summary.txt"
[ "${GUI_TESTS:-1}" != 0 ] || exit "$rc"

# The GUI tests, as openfx-gmic's run_tests.sh runs them: the tests and Natron's helpers in one
# directory, which Natron puts on sys.path
natron=$(cd "$NATRON_BIN_DIR" && pwd)/Natron
# (Natron.exe on Windows, as NatronRenderer.exe above)
[ ! -f "$natron.exe" ] || natron=$natron.exe
shopt -s nullglob
gui=("$here"/functional/test_*.py "$here"/regression/test_*.py)
shopt -u nullglob
[ ${#gui[@]} != 0 ] || exit "$rc"
scripts=$out/gui-scripts
rm -rf "$scripts" && mkdir -p "$scripts" "$out/empty-natron-path" || exit 1
cp "${gui[@]}" "$scripts/" || exit 1
for f in natrontest.py natronheadless.py; do
  curl -fsSL --retry 3 --retry-delay 10 --retry-all-errors -o "$scripts/$f" \
    "https://raw.githubusercontent.com/NatronGitHub/Natron/${NATRON_COMMIT:-RB-2.6}/Tests/gui/$f" ||
    { echo "FAIL: cannot fetch Tests/gui/$f of Natron ${NATRON_COMMIT:-RB-2.6}"; exit 1; }
done
# as conftest.py's NATRON_SETTINGS: no plug-ins from the default OpenFX locations nor Natron's bundled
# ones, only those of OFX_PLUGIN_PATH (--test implies --no-settings)
natron_settings=(--setting useStdOFXPluginsLocation=False --setting useBundledPlugins=False)
gui_tmo=${TEST_TIMEOUT:-600}
gui_display=1
case "$(uname -s)" in
  Linux) [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] || gui_display=0 ;;
esac
gui_fail=0
for t in "${gui[@]}"; do
  name=$(basename "$t" .py)
  o=$out/$name
  rm -rf "$o" && mkdir -p "$o/home" || exit 1
  start=$(date +%s)
  if [ $gui_display = 0 ] || [ ! -x "$natron" ]; then
    r=77; echo "no display or no Natron GUI: skipped" > "$o/log.txt"
  else
    ( cd "$o" && HOME="$o/home" XDG_CONFIG_HOME="$o/home/.config" OFX_PLUGIN_PATH="$plugin_path" \
        NATRON_PLUGIN_PATH="$out/empty-natron-path" NATRON_DISK_CACHE_PATH="$out/cache" NATRON_GUI_TESTS=1 \
        NATRON_TEST_TIMEOUT="$gui_tmo" timeout -s TERM -k 60 $((gui_tmo + 60)) ${wrapper[@]+"${wrapper[@]}"} \
        "$natron" "${natron_settings[@]}" --test "$scripts/$name.py" < /dev/null > "$o/log.txt" 2>&1 )
    r=$?
  fi
  case $r in
    0) res=PASS ;;
    77) if [ "${NATRON_TESTS_NO_SKIP:-0}" = 1 ]; then res="FAIL (skipped, NATRON_TESTS_NO_SKIP=1)"; gui_fail=1
        else res=SKIP; fi ;;
    *) res="FAIL (exit status $r)"; gui_fail=1 ;;
  esac
  line="$name: $res, $(($(date +%s) - start)) s"
  echo "$line" | tee -a "$out/summary.txt"
  case $r in
    0) ;;
    77) grep -m 3 "SKIP\|skip" "$o/log.txt" | sed 's/^/    /' ;;
    *) tail -n 40 "$o/log.txt" | sed 's/^/    /' ;;
  esac
done
[ $gui_fail = 0 ] || exit 1
exit "$rc"
