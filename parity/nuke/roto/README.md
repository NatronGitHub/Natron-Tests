# Roto and RotoPaint references

The scripts that make the references of `integration/TestRotoParity` and `integration/TestRotoPaintParity` (their
`references/*.png`) from their `cases.json`. CI doesn't need them: the suites compare Natron with the PNGs they store.
They need the reference host, so they run locally, when a case is added or changed.

- `refgen.py`: builds one case in the reference host (its Roto or RotoPaint node, the shapes and strokes, the
  backgrounds, the Merge of a `merge` case) and writes each frame as a 32-bit float RGBA EXR. It prints one `RESULT`
  line (JSON): the EXRs written, the attributes that the reference host refused (`warnings`) and the error, if any.
- `run.sh CASES_JSON OUTDIR [CASE...]`: runs `refgen.py` for each case (every case if none is named), one
  reference-host process per case, since a non-commercial session allows only 10 nodes. Each case's log goes next
  to its EXRs, which replace those of an earlier run. It prints `<case> ok` or `<case> FAILED: <reason>`, and exits
  with 1 if a case failed (the wrapper failed or wrote no log; the log has no `RESULT` line, or one that can't be
  read; the `RESULT` has an error, a warning, which would make the reference wrong, or no EXR), with 2 on a usage
  error.
- Open splines: the reference host's Python API can't make one (17.1v3: it takes the open flag, but the shape then
  renders as a closed fill, or not at all), so `refgen.py` writes its curves script as the host writes an open spline
  (`open_spline_script()`): learnt from one drawn with the Open Spline tool in the host's GUI and saved, by
  `gui_openspline.py` (run with the wrapper's GUI mode, which needs the maintainer's OK or an idle Mac: check
  `/tmp/ff9/gui-ok.sh` first; `NUKE_GUI=1 OUT=/tmp/ff9/openspline ~/ff9/nuke-run.sh
  gui_openspline.py`; only the saved script is read). Its width is half the case's `size` (Natron's brush size):
  measured, the host's width goes from the curve to the edge.
- `ref2png.py`: run by `NatronRenderer -t`, converts the EXRs of `$CONV_DIR` into the 16-bit PNGs of `$CONV_OUT`
  (ReadOIIO, no colour conversion, no metadata), at the format of `$CASES_JSON` times the case's `render_scale`.

The reference-host wrapper is `$REFHOST_RUN` (default `~/ff9/nuke-run.sh`). Any wrapper with this interface works:
`WRAPPER SCRIPT LOG` runs the reference host's Python mode (`-t`) on `SCRIPT`, headless, in safe mode (no user
plug-ins or startup scripts), with an empty home directory, `/dev/null` as its input and a timeout; it passes the
environment through (`CASES_JSON`, `CASE`, `OUTDIR`), writes the host's output to `LOG`, and exits with the host's
status. `run.sh` puts `SCRIPT` and `LOG` in a new folder under `$REFHOST_TMP` (default `/tmp/ff9`, the only place
where the default wrapper accepts them).

To make the references of new cases, from the root of the repository:

    parity/nuke/roto/run.sh integration/TestRotoParity/cases.json /tmp/ff9/ref case1 case2
    CASES_JSON=$PWD/integration/TestRotoParity/cases.json CONV_DIR=/tmp/ff9/ref \
      CONV_OUT=$PWD/integration/TestRotoParity/references OCIO=... OFX_PLUGIN_PATH=... \
      NatronRenderer --no-settings -t parity/nuke/roto/ref2png.py < /dev/null

Measured with the reference host version 17.1v3 (non-commercial). The standard tolerances are the `tolerance` of
each `cases.json`, and 0.75 px for the `extents` (both given in `integration/TestRotoParity/README.md`); the rule
for a known difference (a strict expected failure and its passing `_bound` twin) is in `../../README.md`.
