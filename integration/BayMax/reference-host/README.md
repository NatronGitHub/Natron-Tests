# BayMax: reference-host version

`BayMax_reference.nk` is the comp of `Natron2_BayMaxProject_20_fixed.ntp` (frames 1 to 50, output
node `Reset_Alpha_to_1`), rebuilt node by node for the free non-commercial edition of the
reference host (`make_nk.py --non-commercial`). It uses the same nodes (one reference node or
group per Natron node, with the same name; Natron's `LightWrap` PyPlug is the reference's own
LightWrap node), the same connections in the same order, and the parameter values that give
the same result. Every mapping and every approximation is listed in `MAPPING.md`, one row per
node, with the differences measured on frames 1 to 9.

The comparison renders every node of the graph in both hosts, frame by frame, and reports where
the first difference appears in the graph. Its Natron tools are in `../../../parity/natron/`, and
the Natron-independent ones in the `SupportExt` submodule (`git submodule update --init
SupportExt` once, see `../../../parity/README.md`):

```sh
export OFX_PLUGIN_PATH=/path/to/Plugins
export OCIO=/path/to/OpenColorIO-Configs/blender/config.ocio  # not needed with an installed Natron
export NATRON_PLUGIN_PATH=/path/to/Natron/Gui/Resources/PyPlugs   # the LightWrap PyPlug
export REFHOST_RUN=/path/to/run-reference-host  # runs SCRIPT.py LOG headless in the reference host
export NATRON_WRAPPER=/path/to/wrapper   # optional: runs NatronRenderer under it (a debugger, ...)
python3 diff_baymax.py --natron-renderer /path/to/NatronRenderer \
    --work /tmp/baymax-ref --frames 1-9
```

It writes the per-node, per-frame differences (`compare.json`, `summary.txt`), the mapping table
with the measured differences (`MAPPING.md`) and idiff results for the last nodes (`idiff.txt`)
in the work directory. The input images (`Robot/`) are not in this repository: `runTests.sh`
downloads them. The comparison cuts the tiles of the attic picture (below) and writes the
reference host's copy of the OCIO configuration (below) into its work directory, and points
`Read3` and the root at them.

## Opening the script

`BayMax_reference.nk` opens directly in the reference host, and `BayMax_reference.nknc` is the
same script saved by the non-commercial edition, which only opens its own format: open the
`.nknc` there, the `.nk` in the other editions. Both use the `TiledRead` gizmo
(`../../../SupportExt/parity/TiledRead.gizmo`): add the `SupportExt/parity/` directory of
this repository to the reference host's plug-in path before opening them (the directory of the
script is not searched). Before opening them, cut the tiles of the attic picture into `tiles/`
next to the script, and write the copy of Natron's OCIO configuration into `ocio/` next to it
(from `$OCIO`, or from the Natron of `--natron-renderer`):

```sh
python3 ../../../SupportExt/parity/make_tiles.py ../Attic_By_JtMiller.jpg --name Read3 --out tiles
python3 ../../../parity/natron/natron_ocio.py --natron-renderer /path/to/NatronRenderer
```

`make_tiles.py` (see `../../Spaceship/reference-host/README.md`) uses `oiiotool`, else Pillow.

Both hold the whole comp:

- the root: the 960x540 project format, frames 1 to 50, and the OCIO configuration
  `ocio/config.ocio`: the blender configuration of OpenColorIO-Configs, the one Natron renders
  the project with, as `natron_ocio.py` copies it for the reference host (without its
  `active_displays` and `active_views` lines, which the reference host's OCIO 2 rejects; the
  same colour spaces and LUTs);
- the Reads, with paths relative to the script
  (`[file dirname [value root.name]]/../Robot/Robot__%04d.exr`);
- `Attic_By_JtMiller.jpg` (5180x3452), larger than the edition accepts, read as 12 PNG tiles
  of at most 1727x863 (`tiles/`, listed in `BayMax_reference_tiles.json`: the pixels as Natron
  decodes the file), which `Read3`, a `TiledRead` gizmo, puts back together exactly; its format
  is that of the last tile (1726x863), since the edition refuses a larger one, and every node
  below it has that format, where Natron has the file's; `LensDistortion` is the only node that
  depends on it, and its group starts with a Reformat to the project format (below);
- the Roto shapes;
- the graph as Natron lays it out: each node where it is in the Natron project (the tile
  centres at the node centres, scaled by the ratio of the default node widths), the groups'
  nodes too, the nodes that the conversion adds stacked inside their group, and the Natron
  backdrops as BackdropNodes (position, size, colour, label);
- `Viewer1`, connected as in Natron (input 1 `Reset_Alpha_to_1`, the active input).

The `Robot/` images are not in this repository: `runTests.sh` downloads them next to it. The
tiles are not in it either: `make_tiles.py` makes them from `../Attic_By_JtMiller.jpg`.

The script is generated, then completed in the reference host. `../../../parity/natron/make_nk.py`
writes `BayMax_reference.nk`, the Roto and tile lists and the `MAPPING.md` template from the
project dumps of `ntpdump.py` (the graph, with the node positions) and `natron_dump.py` (the
parameter values, loaded by NatronRenderer); then:

```sh
python3 ../../../parity/natron/ntpdump.py ../Natron2_BayMaxProject_20_fixed.ntp > /tmp/bm.json
# NatronRenderer saves the project it loads: dump a copy, next to the original; the project has
# no writer, so NatronRenderer stops (exit status 1) after the dump
cp ../Natron2_BayMaxProject_20_fixed.ntp ../dump.ntp
NATRON_DUMP_JSON=/tmp/bm_natron.json NatronRenderer -l ../../../parity/natron/natron_dump.py \
    ../dump.ntp </dev/null
rm -f ../dump.ntp ../dump.ntp.lock
python3 ../../../parity/natron/make_nk.py /tmp/bm.json /tmp/bm_natron.json --non-commercial \
    --frame-range 1-50 --nk BayMax_reference.nk --roto BayMax_reference_roto.json \
    --tiles BayMax_reference_tiles.json --mapping /tmp/MAPPING.md --project-dir .. \
    --ntp ../Natron2_BayMaxProject_20_fixed.ntp
python3 diff_baymax.py --natron-renderer /path/to/NatronRenderer --work /tmp/baymax-ref \
    --frames 1 --steps bake
```

`--non-commercial` makes a script for the free non-commercial edition, the one these scripts are
made with: it reads the inputs larger than 1920x1080 through the `TiledRead` gizmo, makes every
masked node a group with a Keymix (below), and the `bake` step saves the `.nknc`. The comparison
scripts pass the same option to `node_diff.py`, and the reference-host loader (written by
SupportExt's `refhost_diff.py`) then pastes the script and its probe nodes as text, since this
edition gives Python only 10 nodes per session. Without the option, the converter writes plain
Reads and connects the mask inputs, and the comparison opens the baked `.nk` (before the bake, it
pastes it and adds the Roto shapes).
A Natron node that the converter does not know, or one with a value that its converter refuses,
becomes a NoOp of the same name, labelled `PLACEHOLDER` (with the converter's reason, for a
refused value) and listed by `make_nk.py` and in `MAPPING.md`; the conversion goes on.
OFX gives 2D positions and sizes in canonical coordinates, the reference host in pixels: x is
divided by the pixel aspect ratio of the format of the `--ntp` project (1 here) and always
written; a project with another ratio and a Roto node is refused, since the Roto shapes are not
scaled (`python3 -I ../../../parity/natron/test_make_nk.py` checks a PAL case).

The `bake` step makes the Roto shapes through the reference's Python roto API from the Natron
shapes (`BayMax_reference_roto.json`) and writes their curves into the `.nk`, saves the `.nknc`
from it, then opens the `.nknc` as a user would and checks it (no Read error and a sample of
each Read on frame 1, the root, the viewer's inputs; in as many sessions as the non-commercial
edition's 10-node Python limit needs), and fails when a Read is missing or in error. The
comparison renders the `.nknc` when there is one, the `.nk` otherwise, with one Crop and one
Write per node added by the loader script it writes
(see `../../Spaceship/reference-host/README.md`). Also:

- the multi-layer OpenEXR files give the reference layers named after the Blender passes
  (`RenderLayer.DiffDir.R` is channel `red` of layer `RenderLayer_DiffDir`); the script declares
  these layers before its nodes;
- a Natron node that reads or writes another plane than the colour plane is a group: an
  Expression copies the plane into `rgba`, the node works on `rgba`, and a Copy puts the result
  back into the layer, the other channels passing through, as Natron does;
- a node with a mask input is a group with a Keymix, since the non-commercial edition ignores
  mask inputs in terminal mode (`--non-commercial`; without it, only the nodes that the converter
  already makes a group get a Keymix).

## Known differences

Measured with Natron RB-2.6 of 2026-12-31 (8862ca58c5) over frames 1 to 9, the frames of the
per-node values of `MAPPING.md` (the worst over these frames); the dust statistics below were
measured over the whole range, frames 1 to 50, with Natron RB-2.6 of 2026-12-07 (neither noise
has changed since). The first nodes match to float rounding (the passes, `HSVTool1`, `Radial`,
the background with its dust layer `Add_BKG_Dust` apart from the dust itself).

- Against the test's own expected images (`../reference1.jpg` to `../reference9.jpg`), the
  reference's final image, encoded to sRGB, differs by 0.010 to 0.011 on average over frames 1, 5
  and 9, and Natron's by 0.0043 to 0.0044: the colours, the framing and the animation are the
  same.
- Against Natron, the final image differs by 0.0081 on average (RGB, 0.0071 to 0.0089 over the
  frames); the images of `LensDistortion` and of the final node are in place to the pixel in
  both hosts. About half of it comes from `GodRays1` (below): the comp differs by 0.0033 before
  the rays (`Merge11`), and by 0.0072 once they are added (`AddGodRays`). The 2.6 project
  (`../../BayMax26/`), whose GodRays 2 has the geometric colours, differs by 0.0053.

- A one-channel plane (the depth `Z`) used as an RGBA image is copied into the four channels in
  both hosts, which the project's depth fog (`ZRemap_Normalize_Z` and everything after it)
  relies on: `ZRemap_Normalize_Z` matches to 3e-08.
- `SeNoise1` (the dust) is a different noise function in each host. The reference's Noise has the
  same size, octaves, lacunarity, gain, z and transform, and a ColorLookup after it maps each value
  onto SeNoise's value at the same rank: 26 ranks, from 4 standard deviations below the mean to 4
  above, measured on both noises for these octaves, gain, lacunarity and X/Y Rotate (27 degrees,
  the only rotation the reference was measured at; another value keeps a Grade that matches the
  mean and the standard deviation only) with `../../../SupportExt/parity/noise_quantiles.py`; the
  size, z and translation do not change them. So the histograms are the same (mean 0.500 in
  both, standard deviation 0.100), the pattern is not.
  Neither moves (no shift from frame to frame); both change with z at nearly the same rate, the
  reference slightly slower: the correlation between frame 1 and frame 1 + k is 0.955 and 0.959 for
  k = 5, 0.546 and 0.577 for k = 20, 0.281 and 0.316 for k = 30, 0.031 and 0.058 for k = 49, in
  Natron and in the reference.
- The dust is then as dense as Natron's. Measured on the dust layer itself (`Grade1`, which keeps
  the values above 0.72, the top 1 % of the noise, times 3, before it is added to the image), over
  frames 1 to 50: it covers 1.02 % of the pixels against 1.00 % (1.00 to 1.05 % and 0.90 to 1.09 %
  over the frames), its mean is 1.05 times Natron's (0.88 to 1.22 times), and the bright specks,
  where the layer is above 1, cover 1.2 times Natron's area (0.010 % against 0.0085 %, 0.7 to 1.8
  times over the frames: a few hundred pixels per frame); the dust in the light (what
  `Add_Dust_in_Light` adds, frames 1 to 9) is 1.03 times Natron's.
- `LightWrap`: the reference's LightWrap node with the parameters measured to match (below);
  the difference left is Natron's luma key, the image borders and the inputs, which already
  differ.
- Natron's masks are not clamped: `Merge_AddEye` gets a mask of up to 4 and adds four times the
  eye glow; the reference's Keymix clamps the mask to 1. (`Add_Dust_in_Light` is masked by the
  red of `CropGodRays`, below 0.71, so the clamp changes nothing there.)
- `Merge10` screens the depth (alpha -1e10 in the background): its alpha, and the alpha of every
  node after it until `Reset_Alpha_to_1`, is huge in both hosts (about 1e8 after `Merge10`, 1e16
  and more after `Merge_Light`), so the alpha differences in `MAPPING.md` are huge too. The final
  alpha is 1 in both.
- Natron makes an RGB image opaque outside its region of definition when it is read as RGBA
  (`Blur2`'s alpha on the edge of the attic picture).
- `GodRays1` (GodRays 1): its 2^Steps images take the power mean of From Color and To Color in
  the Gamma space, which is version 1's own formula; the reference, like GodRays 2, makes their
  colours geometric from From Color towards To Color. With From 3, To (0, 0, 0, 1) and Gamma 2.07,
  the mean colour of the 32 images is 2.03 in version 1 and 1.85 in the reference, so the node
  differs by 0.0041 on average in RGB and 0.17 in alpha. It also samples the images differently.
- `LensDistortion` (version 2 of the Natron plug-in) normalises the distortion over the region
  of definition of its input, the reference's over its input format, which is `Read3`'s (the
  last tile's): the converter puts a Reformat to the project format before it, so that both use
  the same radius and centre. Then each host's lens model with the same coefficients gives the
  same image to 0.0005 on average (from 0.0073 to 0.0078); without the Reformat, the
  reference's image was shifted by 3 to 10 pixels and differed by 0.038.
- The Gaussian blurs: Natron's is an IIR approximation, the reference's a FIR filter
  (`BlurWholeImage`, the largest, differs most).
- The cubic filter of the Transforms differs slightly. Both hosts use the same kernel (B = 0,
  C = 0, with the same weights), but the reference reads it from a table of 64 entries per pixel
  along the output rows, where the plug-in evaluates it at the exact positions. The project's
  Transforms (version 1) load with Downscale Filtering = Supersampling, which, when scaling down
  (`Transform1`, scale 0.458), averages a grid of samples over each pixel's footprint that the
  reference doesn't: `Transform1` differs by 4.9e-04 on average and 0.034 at most. Natron's
  Downscale Filtering = Rows samples the filter as the reference does and matches it to about
  1e-08.

## LightWrap parameters

The same synthetic inputs (an antialiased disk or a half-plane as the foreground, constant,
ramp or spot backgrounds) went through Natron's LightWrap PyPlug and the reference's LightWrap
node, one control at a time from the BayMax values:

- the diffuse size: the same size convention (the best reference size is the Natron size, for
  5, 15 and 30);
- the FG blur: the same size from 2 up (3 and 8 match); at 1, the reference's edge is about 8%
  weaker on an antialiased edge and 30% weaker on a pixel-aligned step, and below 0.7 it does no
  blur; the size is kept;
- the BG blur, the intensity (linear in both), the saturation, the highlight merge operation and
  the only wrap, glow and constant options: the same result with the same values;
- the luma key: for a background of key K = clamp((L - tolerance) / (1 - tolerance)), L its
  luminance, the reference wraps with weight K and Natron with weight 1 - K (Natron's dark
  areas wrap, and its bright areas, white included, don't). The reference's key can't be
  inverted, so the converter disables it (weight 1): that is Natron's weight where the background
  is dark, and closer to it than K wherever K < 1/3. With its luma key disabled, Natron also
  wraps with weight 1, and both skip their BG blur;
- the image borders: with its FG blur border set to black (the default), Natron also wraps along
  the image borders where the foreground touches them (BayMax's robot touches three of them);
  the reference has no such control and doesn't.

On BayMax, with Natron's own `Shuffle_CopyAlpha` and `Blur2` images as the inputs of both nodes
(frames 1, 5 and 9), the luma key off brings the mean RGB difference of the node from 3.7e-03,
4.8e-03 and 5.0e-03 down to 2.8e-03, 4.1e-03 and 4.6e-03 (the maximum, 0.67 to 1.46, barely
changes). The rest is the key: with Natron's key off as well, the node differs by 1.1e-03 on
average and 0.09 at most, and by 4.9e-04 when Natron's FG blur border is also set to nearest.

## Licence and attribution

The BayMax project is by François "Coyhot" Grassard (animation, rendering and compositing), under
the Creative Commons Attribution-NonCommercial licence (CC-BY-NC); the Baymax model is by
"DoodleNotes" (CC-BY-NC, http://www.blendswap.com/blends/view/76636) and the attic picture by
Jt Miller (CC-BY, https://www.flickr.com/photos/jtmillphoto/7513341126). See
`../Credits_and_Licence.txt`. The reference script and its mapping are derived from that project
and distributed under the same licence.

The reference script was made with the reference host's free non-commercial edition: its files
can't be used for commercial work.
