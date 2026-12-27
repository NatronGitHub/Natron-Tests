# TestRotoPaintParity

RotoPaint paint strokes against the reference compositing host, scene by scene, with the
script, the measures and the standard tolerances of `../TestRotoParity` (see its README: they are the
`tolerance` of this folder's `cases.json`).

- `cases.json`: small scenes (100x100), each a RotoPaint node with its paint strokes (and Bezier shapes), from the
  bottom up, its backgrounds, mask and frames. They add to the paint cases of `TestRotoParity`: brush spacing and
  where a stroke ends, pressure on the hardness and on size and opacity together, build-up, closed and sparse
  strokes, strokes and shapes in both orders (in one layer and in two), the blending modes of strokes, alpha
  output, a background with alpha, animated opacity, size, hardness, colour and translation, the lifetimes of
  strokes and of a shape, write-on, the sources of clone and reveal (foreground, Bg2, Bg3), the Clone tool's default
  source over a shape, a clone through an upstream Transform, a masked reveal, effect strength, soft, sparse and
  diagonal smears, sharpen strokes (also over an edge of the alpha), blur and sharpen strokes with a large effect, and
  proxy rendering.
- Keys, in addition to those of `TestRotoParity`:
  - strokes: `spacing`, `pressure_hardness`, `buildup`, `operator` (blending mode), `source` (Natron's names:
    `foreground`, `background`, `background 2`, ...), `write_on` (visible portion, start and end), `keys` (frame:
    `opacity`, `size`, `hardness`, `color`), `transform_keys` (frame: translation);
  - strokes and shapes: `lifetime` (`single`, `from_start` or `to_end` with `frame`, or `range` with the first and
    last frames), `layer` (a number: the item goes into that layer of the base layer, the lower numbers below;
    when one item of a scene has a layer, all have one);
  - scenes: `bg3` (the Bg3 input), `bg_transform` (`translate`: a Transform node between the background and the
    node), `extents` (rows or columns along which the ends of the painted region must
    match, see `../TestRotoParity/roto_parity.py`).
- `references/<case>_<frame>.png`: the render of the case by the reference host, as in `TestRotoParity`.
- `script.sh`: runs `../TestRotoParity/script.sh` on this folder; the results are
  `TestRotoPaintParity/<case> : PASS|FAIL`, and the known differences are in `../known_failures/common.txt`, each
  with its issue.

Run one case by hand: `ROTO_PARITY_DIR=$PWD ROTO_PARITY_NAME=TestRotoPaintParity ROTO_PARITY_CASES=rp_spacing_1
ROTO_PARITY_OUT=/tmp/out NatronRenderer -t ../TestRotoParity/roto_parity.py` (with OFX_PLUGIN_PATH and OCIO set).

`rp_eraser_over_shape` is a regression test, not a parity check: the reference host's eraser can't be set from its
Python API, so its reference is a stroke that paints the background, which is what Natron's eraser does. What the
reference host's own eraser does over a shape is not compared. `rp_eraser_premult` is the same scene over a
background of alpha 0.5 with Premultiply on; its stroke is built with the settings of the reference host's Eraser tool
(a paint brush whose source is the background), not drawn in its viewer.
