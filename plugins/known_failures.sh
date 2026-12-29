# shellcheck shell=bash
# Known failures of a plug-in suite, sourced by plugins/<repository>/run_tests.sh.
# known_failures_load DIR reads DIR/common.txt, DIR/<platform>.txt (macos, linux, windows),
# DIR/<arch>.txt (arm64, x86_64) and, on macOS, DIR/macos-<major>.txt (macos-15.txt) if it exists,
# in the format of integration/known_failures/README.md, into KNOWN_FAILURES, one test name per
# line; it fails (status 1, with a message) if one of the first three is missing.
# The architecture is that of the Natron under test: KNOWN_FAILURES_ARCH (arm64 or x86_64), else
# MSYSTEM_CARCH (MSYS2), else uname -m; Git Bash on Windows ARM64 may run emulated as x86_64, so its
# callers set KNOWN_FAILURES_ARCH.
# known_failure NAME: whether NAME is listed.
known_failures_load() {
  local dir=$1 platform arch f names files
  arch=${KNOWN_FAILURES_ARCH:-${MSYSTEM_CARCH:-$(uname -m)}}
  case "$(uname -s)" in
    Darwin) platform=macos ;;
    Linux) platform=linux ;;
    MINGW* | MSYS* | CYGWIN*) platform=windows ;;
    *) echo "FAIL: no known failures list for the platform $(uname -s)"; return 1 ;;
  esac
  case "$arch" in
    arm64 | aarch64) arch=arm64 ;;
    x86_64 | amd64) arch=x86_64 ;;
    *) echo "FAIL: no known failures list for the architecture $arch (set KNOWN_FAILURES_ARCH)"; return 1 ;;
  esac
  files=("$dir/common.txt" "$dir/$platform.txt" "$dir/$arch.txt")
  if [ "$platform" = macos ]; then
    f="$dir/macos-$(sw_vers -productVersion | cut -d. -f1).txt"
    [ ! -f "$f" ] || files+=("$f")
  fi
  KNOWN_FAILURES=
  for f in "${files[@]}"; do
    [ -f "$f" ] || { echo "FAIL: known failures file $f not found"; return 1; }
    names=$(sed -e 's/#.*//' -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' "$f" | grep -v '^$')
    [ -z "$names" ] || KNOWN_FAILURES=$KNOWN_FAILURES$names$'\n'
  done
  return 0
}

known_failure() {
  [ -n "$1" ] && printf '%s' "$KNOWN_FAILURES" | grep -qxF -- "$1"
}
