# BayMax: reference-host version

`BayMax_reference.nk` is the comp of `Natron2_BayMaxProject_20_fixed.ntp` (frames 1 to 9, output
node `Reset_Alpha_to_1`), rebuilt node by node for the free non-commercial edition of the
reference host. It uses the same nodes (one reference node or group per Natron node, with the
same name; the nodes of the `LightWrap` group are the reference's own LightWrap), the same
connections in the same order, and the parameter values that give the same result. Every mapping
and every approximation is listed in `MAPPING.md`, one row per node, with the differences
measured on frames 1 to 9.

The comparison renders every node of the graph in both hosts, frame by frame, and reports where
the first difference appears in the graph:

```sh
export OFX_PLUGIN_PATH=/path/to/Plugins OCIO=/path/to/OpenColorIO-Configs/blender/config.ocio
export NATRON_PLUGIN_PATH=/path/to/Natron/Gui/Resources/PyPlugs   # the LightWrap PyPlug
python3 diff_baymax.py --natron-renderer /path/to/NatronRenderer \
    --work /tmp/ff9/baymax-ref --frames 1-9
```

It writes the per-node, per-frame differences (`compare.json`, `summary.txt`), the mapping table
with the measured differences (`MAPPING.md`) and idiff results for the last nodes (`idiff.txt`)
in the work directory. The input images (`Robot/`) are not in this repository: `runTests.sh`
downloads them.

## How the reference script is loaded

See `../../Spaceship/reference-host/README.md`: the `.nk` file is plain text, pasted into an
empty session by a loader script that the comparison script writes, with one Crop and one Write
per node, the Roto shapes added through the Python roto API, and only built-in nodes. Here also:

- `Attic_By_JtMiller.jpg` (5180x3452) is cut into 12 tiles of at most 1727x863
  (`BayMax_reference_tiles.json`), which the `Read3` group puts back together;
- the multi-layer OpenEXR files give the reference layers named after the Blender passes
  (`RenderLayer.DiffDir.R` is channel `red` of layer `RenderLayer_DiffDir`); the script declares
  these layers before its nodes;
- a Natron node that reads or writes another plane than the colour plane is a group: an
  Expression copies the plane into `rgba`, the node works on `rgba`, and a Copy puts the result
  back into the layer, the other channels passing through, as Natron does;
- a node with a mask input is a group with a Keymix, since the reference ignores mask inputs in
  this edition.

## Known differences

Measured with a Natron build from before 2026-12-04 (see the first item); the per-node values are
in `MAPPING.md`. The first nodes match to float rounding (the passes, `HSVTool1`, `Radial`,
`ZRemap_Normalize_Z`); the final image differs by 0.068 on average (RGB), mostly from the dust
noise and the lens distortion.

- A one-channel plane (the depth `Z`) used as an RGBA image is copied into the four channels in
  the reference script, as Natron did before 2026-12-04. Since then Natron gives black colour
  channels and the depth in alpha only, so the depth fog (`ZRemap_Normalize_Z` and everything
  after it) differs completely with a current Natron build.
- `SeNoise1` (the dust) is a different noise function in each host, with the same parameters
  (0.125 on average): the dust nodes below it differ by as much.
- Natron's masks are not clamped: `Merge_AddEye` gets a mask of up to 4 and adds four times the
  eye glow, the reference's Keymix clamps the mask to 1.
- Merge screen differs when a value is above 1: Natron computes A+B-AB when A or B is at most 1,
  the reference takes max(A, B) as soon as one of them is above 1. `Merge10` screens the depth
  (alpha -1e10 in the background): its alpha, and the alpha of every node after it until
  `Reset_Alpha_to_1`, is huge in Natron and about 1 in the reference.
- Natron makes an RGB image opaque outside its region of definition when it is read as RGBA
  (`Blur2`'s alpha on the edge of the attic picture).
- `GodRays1` samples differently (alpha 0.26 on average).
- `LensDistortion` uses each host's lens model with the same coefficients; the results differ
  (from 0.036 to 0.067 on average, up to 8 on the highlights).

## Licence and attribution

The BayMax project is by François "Coyhot" Grassard (animation, rendering and compositing), under
the Creative Commons Attribution-NonCommercial licence (CC-BY-NC); the Baymax model is by
"DoodleNotes" (CC-BY-NC, http://www.blendswap.com/blends/view/76636) and the attic picture by
Jt Miller (CC-BY, https://www.flickr.com/photos/jtmillphoto/7513341126). See
`../Credits_and_Licence.txt`. The reference script and its mapping are derived from that project
and distributed under the same licence.

The reference script was made with the reference host's free non-commercial edition: its files
can't be used for commercial work.
