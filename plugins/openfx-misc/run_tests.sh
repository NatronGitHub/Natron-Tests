#!/bin/bash
# Runs openfx-misc's tests in Natron (see README.md): one NatronRenderer -t process per case, driven
# by pytest.
# Usage: run_tests.sh [pytest arguments, e.g. -k Clamp]
# Environment:
#   NATRON_BIN_DIR       the directory of the NatronRenderer launcher (required)
#   OFX_PLUGIN_PATH      the plug-in directories (colon-separated, required): exactly one of them
#                        holds openfx-misc's Misc.ofx.bundle, and exactly one its CImg.ofx.bundle,
#                        the plug-ins under test, e.g. the Plugins/OFX/Natron directory of a Natron
#                        package. Natron gets only these (not its bundled plug-ins, the default
#                        OpenFX locations nor the user's Natron settings)
#   NATRON_TEST_WRAPPER  a command to run NatronRenderer with, e.g. a debugger script (optional)
#   OUT                  the work directory (default ./natron-tests): pytest's temporary
#                        directories and Natron's caches, and summary.txt
#   TEST_TIMEOUT         seconds per case (default 60)
#   PYTEST               the pytest command (default: python3 -m pytest)
# A case whose plug-in Natron does not load fails (pytest --no-skip): the plug-ins under test must
# all be there.
# Exit status: pytest's (0 if every case passed or failed as expected, 1 if one failed), or 77 if
# there is no NatronRenderer.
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
# shellcheck disable=SC2206  # a command and its arguments
pytest=(${PYTEST:-python3 -m pytest})
# no __pycache__ in the source tree: Natron imports the case modules from it. The options that
# conftest.py defines go in the --option=value form (extra arguments too): pytest 8 pre-parses the
# arguments before it loads conftest.py, takes the value of "--natron PATH" for the only test path,
# drops the rest, and so looks for conftest.py from the renderer's directory and never loads it
( cd "$here" && PYTHONDONTWRITEBYTECODE=1 NATRON_WRAPPER="${NATRON_TEST_WRAPPER:-}" \
    NATRON_MISC_CASE_TIMEOUT="${TEST_TIMEOUT:-60}" \
    "${pytest[@]}" -c "$here/pytest.ini" --rootdir "$here" -v -rsx --no-skip \
      --basetemp="$out/pytest" --natron="$renderer" --ofx-plugin-path="$plugin_path" \
      "$here" "$@" ) 2>&1 | tee "$out/log.txt"
rc=${PIPESTATUS[0]}
tail -n 1 "$out/log.txt" > "$out/summary.txt"
exit "$rc"
