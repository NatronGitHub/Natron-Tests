#!/bin/bash
# run.sh CASES_JSON OUTDIR [CASE...]: renders the cases of CASES_JSON (all of them if none is named) in the reference
# host, one process per case, through the reference-host wrapper $REFHOST_RUN (its interface: README.md). Writes
# OUTDIR/<case>_<frame>.exr (refgen.py removes the case's old ones) and OUTDIR/<case>.log, and prints one line per
# case: "<case> ok", or "<case> FAILED" with the reason (the wrapper's exit status, no log, no RESULT line or an
# unreadable one, or a RESULT with an error, warnings or no EXR: a reference host that refused an attribute makes a
# wrong reference). Exits with 1 if a case failed. Then convert the EXRs to the PNG references with ref2png.py.
set -u
die() { echo "run.sh: $*" >&2; exit 2; }
[ $# -ge 2 ] || die "usage: run.sh CASES_JSON OUTDIR [CASE...]"
json=$(cd "$(dirname "$1")" && pwd -P)/$(basename "$1") || die "no such file: $1"
[ -f "$json" ] || die "no such file: $1"
out=$2; shift 2
mkdir -p "$out" || die "can't create $out"
out=$(cd "$out" && pwd -P)
run=${REFHOST_RUN:-$HOME/ff9/nuke-run.sh}
[ -x "$run" ] || die "no reference-host wrapper (set REFHOST_RUN): $run"
# the folder of the script and the logs; the default wrapper takes them under /tmp/ff9 only
tmp=${REFHOST_TMP:-/tmp/ff9}
mkdir -p "$tmp" || die "can't create $tmp"
work=$(mktemp -d "$tmp/roto-refgen.XXXXXX") || die "mktemp failed"
trap 'rm -rf "$work"' EXIT
cp "$(dirname "$0")/refgen.py" "$work/refgen.py" || die "no refgen.py next to run.sh"
if [ $# = 0 ]; then
    # shellcheck disable=SC2046  # case names have no spaces
    set -- $(python3 -I -c '
import json
import sys
with open(sys.argv[1]) as f:
    print(" ".join(sorted(json.load(f)["cases"])))' "$json")
fi
status=0
for c in "$@"; do
    CASES_JSON="$json" OUTDIR="$out" CASE="$c" "$run" "$work/refgen.py" "$work/$c.log" > /dev/null 2>&1
    rc=$?
    if [ ! -f "$work/$c.log" ]; then
        echo "$c FAILED: the wrapper exited with $rc and wrote no log"; status=1; continue
    fi
    cp "$work/$c.log" "$out/$c.log"
    # the RESULT line (the reference host may print other text before it on the same line)
    why=$(python3 -I - "$out/$c.log" "$rc" <<'PY'
import json
import sys
with open(sys.argv[1], errors="replace") as f:
    results = [line.split("RESULT ", 1)[1] for line in f if "RESULT " in line]
if sys.argv[2] != "0":
    print("the wrapper exited with %s" % sys.argv[2])
elif not results:
    print("no RESULT line")
else:
    try:
        result = json.loads(results[-1])
    except ValueError:
        print("unreadable RESULT line")
        sys.exit(0)
    error = (result.get("error") or "").strip()
    problems = (["error: " + error.splitlines()[-1]] if error else []) + \
        ["warning: " + w for w in result.get("warnings", [])] + ([] if result.get("written") else ["no EXR written"])
    print("; ".join(problems))
PY
) || why="the RESULT checker failed"
    if [ -n "$why" ]; then
        echo "$c FAILED: $why (log: $out/$c.log)"; status=1
    else
        echo "$c ok"
    fi
done
exit $status
