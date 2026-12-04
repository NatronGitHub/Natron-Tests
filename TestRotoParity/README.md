# TestRotoParity

Roto and RotoPaint against the reference compositing host, scene by scene (NatronGitHub/Natron#2330).

- `cases.json`: 74 small scenes (100x100), each a Roto or RotoPaint node, its shapes or paint strokes (from the
  bottom up), the background, mask and frames. Bezier points are `x, y, left tangent x, y, right tangent x, y` in
  absolute coordinates (feather points the same); stroke points are `x, y, pressure`.
- `references/<case>_<frame>.png`: the render of the case by the reference host, 16-bit RGBA, linear values (no
  colour conversion), clipped to [0, 1], with no metadata. 16 bits keep the small differences (antialiasing,
  ramps) visible; the alpha is kept.
- `roto_parity.py`: run by `script.sh` with `NatronRenderer -t`; builds each scene in Natron, renders every frame and
  compares it with its reference (measures and tolerances: the docstring of the script). It writes one result per
  case, `TestRotoParity/<case> : PASS|FAIL`, as the case ends; runTests.sh adds its own `TestRotoParity : PASS`
  line when the script ran, so its PASS count is one more than the passing cases. A scene that needs a feature
  Natron lacks fails with the reason (the script probes the Python API that would add it). The known differences
  are in `../known_failures/common.txt`, each with its NatronGitHub/Natron issue. A failed case leaves its render
  and its reference in the failures folder (`TestRotoParity-<case>_<frame>-output.png`, `-reference.png`).

Run one case by hand: `ROTO_PARITY_DIR=$PWD ROTO_PARITY_CASES=roto_blob ROTO_PARITY_OUT=/tmp/out NatronRenderer -t
roto_parity.py` (with OFX_PLUGIN_PATH and OCIO set): `/tmp/out` gets the renders (PFM) and `measures.json`.

The references are made from `cases.json` by a script kept outside this repository (one reference-host process per
case, 32-bit float EXR), converted to PNG by NatronRenderer (ReadOIIO, no colour conversion). A new or changed case
needs its references made again.

