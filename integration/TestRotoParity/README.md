# TestRotoParity

Roto and RotoPaint against the reference compositing host, scene by scene.

- `cases.json`: 105 small scenes (100x100), each a Roto or RotoPaint node, its shapes or paint strokes (from the
  bottom up), the background (`"channels": "alpha"` for an alpha-only one, `"crop": [x1, y1, x2, y2]` for one cropped
  to that box, black outside, `"extent": [x1, y1, x2, y2]` for one larger than the format), mask and frames,
  optionally a Merge that takes the node as its A input over a plate (`merge`), and the reference host's Clip To
  (`clip`: `format` (its default), `none`, `bbox`, `union` or `intersect`, the last two with the format). Natron's
  Roto never clips its output. The comparison covers only the format, where `none`, `format` and `union` give the same
  pixels, so only `format` has a case; `bbox` and `intersect` can't be set up in Natron. There are no open shapes:
  measured with the reference host 17.1v3, its Python API, which makes the references, can't make an open spline
  (`refgen.py` refuses an `open` shape). Bezier points are `x, y, left tangent x, y, right tangent x, y` in absolute
  coordinates (feather points the same); `broken` lists the points whose tangents are broken (not aligned), and
  `falloff_curve` is the feather's fall-off curve (Natron's name: `linear`, `easeIn`, `easeOut`, `smooth`). Stroke
  points are `x, y, pressure`. A Roto with an alpha output has only its alpha compared, unless the case says
  `"compare": "rgba"` (the black colour channels of an alpha-only output).
- `references/<case>_<frame>.png`: the render of the case by the reference host, 16-bit RGBA, linear values (no
  colour conversion), clipped to [0, 1], with no metadata. 16 bits keep the small differences (antialiasing,
  ramps) visible; the alpha is kept. The reference of an alpha-only output has black colour channels (what the
  `"compare": "rgba"` cases check); those of the older alpha-output cases have the alpha in R, G and B too (only
  their alpha is compared).
- `roto_parity.py`: run by `script.sh` with `NatronRenderer -t`; builds each scene in Natron, renders every frame and
  compares it with its reference (the measures: the docstring of the script). The standard tolerance is the
  `tolerance` of `cases.json`, by node: for a Roto, a largest difference over flat regions of 0.01, a mean difference
  of 0.003 and a signed mean of 0.002; for a RotoPaint, 0.01, 0.002 and 0.002; and for the ends of the painted region
  along the rows or columns of a case's `extents`, 0.75 px. No case loosens it: a known difference is a strict failure
  at the standard tolerance, plus its twin (below). It writes one result per case, `TestRotoParity/<case> :
  PASS|FAIL`, as the case ends, and one per twin; runTests.sh adds its own `TestRotoParity : PASS` line when the
  script ran, so its PASS count is one more than the passing cases and twins. A scene that needs a feature Natron
  lacks fails with the reason (the script probes the Python API that would add it). The known differences are in
  `../known_failures/common.txt`, each with its NatronGitHub/Natron issue. A case that differs from the reference host
  also has a twin, `TestRotoParity/<case>_bound`, which must pass: its tolerance (`known.bound` in `cases.json`) is
  set just above the largest difference measured on the CI platforms, so that a difference that grows fails, and
  `known.note` says what differs, by how much, why, and the issue (the rules: `../../parity/README.md`). A case that
  can't be built has nothing to measure, so it has no twin. A failed case leaves its render and its reference in the
  failures folder (`TestRotoParity-<case>_<frame>-output.png`, `-reference.png`).

Run one case by hand: `ROTO_PARITY_DIR=$PWD ROTO_PARITY_CASES=roto_blob ROTO_PARITY_OUT=/tmp/out NatronRenderer -t
roto_parity.py` (with OFX_PLUGIN_PATH and OCIO set): `/tmp/out` gets the renders (PFM) and `measures.json`.

The references of both suites were made with the reference host version 17.1v3 (non-commercial), from `cases.json`,
by the scripts of `../../parity/nuke/roto/` (one reference-host process per case, 32-bit float EXR, converted
to PNG by its `ref2png.py`, run by NatronRenderer: ReadOIIO, no colour conversion). A new or changed case needs its
references made again.

