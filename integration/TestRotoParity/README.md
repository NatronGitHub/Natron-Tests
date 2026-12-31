# TestRotoParity

Roto and RotoPaint against the reference compositing host, scene by scene.

- `cases.json`: 162 small scenes (100x100), each a Roto or RotoPaint node, its shapes or paint strokes (from the bottom
  up), the background (`"channels": "alpha"` for an alpha-only one, `"rgb"` for an RGB-only one, `"crop": [x1, y1,
  x2, y2]` for one cropped to that box, black outside, `"extent": [x1, y1, x2, y2]` for one larger than the format),
  mask and frames, optionally a Merge that takes the node as its A input over a plate (`merge`), and the reference
  host's Clip To (`clip`: `format` (its default, and Natron's), `none`, `bbox`, `union` or `intersect`, the last two
  with the format), which sets Natron's Clip To to the same option. The format of the
  background is the project's, or `"format": [w, h]` (from 0, 0): `clip_format` uses a smaller one, so that Clip To
  format clips to it; `"translate": [x, y]` moves the background by whole pixels. `"shift": [x, y]` moves the output
  by whole pixels before it is compared, so that a case can compare what lies past the format. `"expand": true` lets
  the rectangle of a background, or the mask, reach past the format (the reference host's Rectangle is clipped to the
  format unless it is set to No Clip; Natron's Rectangle then expands its region of definition). With a Mask that is 1
  past the format and Clip To format, the output's region of definition covers the background's, and past the format
  the reference host repeats the last column of the format out to its end, over the shapes and the background there:
  a defect that Natron doesn't copy (it is black there). `clip_mask_island_past`, whose column 99 is black, passes;
  `clip_mask_edge_repeat`, whose column 99 is not, is a known failure, and its twin leaves out the repeated columns.
  With No Clip and no Mask, a file that the reference host writes from the node directly repeats, past the format,
  the edge pixels of a shape that crosses the format edge; through a Transform after the node
  (`clip_wedge_none_past`, a shape from x -20 to 150), the whole shape is there, as in Natron: that repetition comes
  from the writing, not from the node.
  Open shapes (`"open": true`) are drawn, in Natron and in the reference host, as open splines: a ribbon of width
  `size / 2` on each side of the curve (Natron's Width, the reference host's width), with rounded ends unless `caps`
  says `square` (Start Type and End Type), and optionally the width factor (`widths`) and the feather in pixels
  (`feathers`) of each point. Its Python API can't make an open spline: `refgen.py` writes its curves script
  (see `../../parity/nuke/roto/README.md`). Bezier points are `x, y, left tangent x, y, right tangent x, y` in
  absolute coordinates (feather points the same); `broken` lists the points whose tangents are broken (not aligned), and
  `falloff_curve` is the feather's fall-off curve (Natron's name: `linear`, `easeIn`, `easeOut`, `smooth`). Stroke
  points are `x, y, pressure`. A shape with `motionblur` is motion blurred, with that many samples (the reference
  host's motion blur, Natron's Samples), a `shutter` in frames and a `shutter_offset_type` (`centered`, the default,
  `start`, `end` or `custom`, with `shutter_offset` frames from the frame); `transform_keys` are keys of its
  translation (frame: x, y), on one line for a constant speed. A case with `global_motionblur` sets the node's Global
  motion blur (Natron's Mode Global, the reference host's global mode), with its optional `samples`, `shutter`,
  `shutter_offset_type` and `shutter_offset`, as for a shape: the whole node is blurred, the shapes' own settings
  ignored, and the background and the paint strokes held at the frame (not blurred; a Clone stroke shows its source at
  the frame plus its time offset; a stroke whose source is the shapes below it sees them blurred), the lifetimes judged
  at the frame. `bg_transform` puts a Transform between the background and the node, with a `translate`, or
  `translate_keys` (frame: x, y) for a moving background. The node draws its `output` channels: `alpha`, `rgba`,
  or `rgb` (its alpha passes through). A Roto with an alpha output has only its alpha compared, unless the case says
  `"compare": "rgba"` (the black colour channels of an alpha-only output); `"compare": "rgb"` compares only the colour. Over an RGB-only
  background, a Roto that draws its alpha has alpha 0 outside its shapes in both hosts; one that draws only R, G and
  B has no alpha in the reference host, which merges it as transparent, and alpha 1 in Natron, where an RGB image is
  opaque: `out_rgb_bg_rgb` compares its colour, and `out_rgb_bg_rgb_merge`, over a plate, is a known difference.
- `references/<case>_<frame>.png`: the render of the case by the reference host, 16-bit RGBA, linear values (no
  colour conversion), clipped to [0, 1], with no metadata. 16 bits keep the small differences (antialiasing,
  ramps) visible; the alpha is kept. The reference of an alpha-only output has black colour channels (what the
  `"compare": "rgba"` cases check); those of the older alpha-output cases have the alpha in R, G and B too (only
  their alpha is compared). The reference of an output without alpha (`out_rgb_bg_rgb`) has alpha 1, as the
  conversion reads it as an RGB image; it isn't compared.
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
  set just above the largest difference measured on the CI platforms, so that a difference that grows fails, or it
  compares the image without the box where the images differ (`known.exclude`, x1 y1 x2 y2 in pixels of the compared
  image, rows from the bottom) and checks that Natron's render in the box stays within 0.01 of `known.exclude_value`,
  what Natron draws there (a NaN fails), and
  `known.note` says what differs, by how much, why, and the issue (the rules: `../../parity/README.md`). A case that
  can't be built has nothing to measure, so it has no twin. A failed case leaves its render and its reference in the
  failures folder (`TestRotoParity-<case>_<frame>-output.png`, `-reference.png`).

Run one case by hand: `ROTO_PARITY_DIR=$PWD ROTO_PARITY_CASES=roto_blob ROTO_PARITY_OUT=/tmp/out NatronRenderer -t
roto_parity.py` (with OFX_PLUGIN_PATH and OCIO set): `/tmp/out` gets the renders (PFM) and `measures.json`.

The references of both suites were made with the reference host version 17.1v3 (non-commercial), from `cases.json`,
by the scripts of `../../parity/nuke/roto/` (one reference-host process per case, 32-bit float EXR, converted
to PNG by its `ref2png.py`, run by NatronRenderer: ReadOIIO, no colour conversion). A new or changed case needs its
references made again.

