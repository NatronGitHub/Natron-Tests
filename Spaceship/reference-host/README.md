# Spaceship: reference-host version

`Spaceship_reference.nk` is the comp of `Spaceship_Natron_20_fixed.ntp`, rebuilt node by node
for the free non-commercial edition of the reference host. It uses the same nodes (one
reference node or group per Natron node, with the same name), the same connections in the same
order, and the parameter values that give the same result. Every mapping and every
approximation is listed in `MAPPING.md`, one row per node.

The comparison renders every node of the graph in both hosts, frame by frame, and reports where
the first difference appears in the graph:

```sh
export OFX_PLUGIN_PATH=/path/to/Plugins
export OCIO=/path/to/OpenColorIO-Configs/blender/config.ocio  # not needed with an installed Natron
export REFHOST_RUN=/path/to/run-reference-host  # runs SCRIPT.py LOG headless in the reference host
export NATRON_WRAPPER=/path/to/wrapper   # optional: runs NatronRenderer under it (a debugger, ...)
python3 diff_spaceship.py --natron-renderer /path/to/NatronRenderer \
    --work /tmp/spaceship-ref --frames 1-9
```

It writes the per-node, per-frame differences (`compare.json`, `summary.txt`), the mapping table
with the measured differences (`MAPPING.md`) and idiff results for the last nodes (`idiff.txt`)
in the work directory. `REFHOST_RUN` is called as `$REFHOST_RUN SCRIPT.py LOG`, with the timeout
in seconds in `$REFHOST_TIMEOUT` (see `../../reference-host/node_diff.py`).

## How the reference script is loaded

The non-commercial edition runs scripts only from its own encrypted format, gives Python access
to 10 nodes per session, refuses third-party OpenFX plug-ins and every image larger than
1920x1080. The script is made for it (`make_nk.py --non-commercial`, see
`../../BayMax/reference-host/README.md`), and `diff_spaceship.py` passes the same option to the
comparison. So:

- the `.nk` file is plain text, pasted into an empty session by a loader script that the
  comparison script writes (it sets the root format, frame range and OCIO config, then adds one
  Crop and one Write per node, and the Roto shapes from `Spaceship_reference_roto.json` through
  the Python roto API);
- only built-in nodes are used (the `TiledRead` gizmo is a group of built-in nodes);
- `Sources/Sky.png` (1920x1238) is cut into two strips (`Spaceship_reference_tiles.json`) in the
  work directory at run time (`../../reference-host/make_tiles.py`), which `Sky`, a `TiledRead`
  gizmo (`../../reference-host/TiledRead.gizmo`, which the loader puts on the plug-in path), puts
  back together exactly;
- every image written is cropped to the project format (960x540).

The OCIO config is the `blender` config that Natron uses: `$OCIO`, else the one installed with
the Natron of `--natron-renderer`. The comparison script gives the reference host a copy without
its `active_displays` and `active_views` lines, which OCIO 2 rejects (they name a display that
does not exist), written into the work directory by `../../reference-host/ref_ocio.py`, which
also writes it by hand (`--out FILE`, default `ocio/config.ocio`). No colour space or look
changes.

## Images larger than 1920x1080

`../../reference-host/TiledRead.gizmo` reads an image or an image sequence larger than the
non-commercial edition accepts from tiles that are exact copies of it, in a grid of at most 4x4
tiles of at most 1920x1080. `../../reference-host/make_tiles.py` cuts the tiles and prints a
`TiledRead` node with the knob values (the tile file pattern, the grid, the tile size, the
image height, the frame range and the output format, which is the size of the last tile):

```sh
python3 ../../reference-host/make_tiles.py INPUT [--frames A-B] [--max 1920x1080] \
    [--out DIR] [--name NAME] [--json FILE] [--oiiotool PATH]
```

`INPUT` is a file or a sequence pattern (`%04d` or `####`; without `--frames`, the range of the
files that exist). The tiles of frame `f` are `NAME_tile<row>_<column>.<f>.png` in `DIR`
(default `tiles/`), the rows counted from the top; a single image has no frame number. They are
PNG files with the bit depth of the input (8 or 16 bits), or OpenEXR files for floating-point
inputs. `--json` also writes the knob values as JSON. The input colourspace is left to set on
the node, and `reference-host/` must be on the reference host's plug-in path.

`make_tiles.py` cuts with `oiiotool` (`--oiiotool`, else `$OIIOTOOL`, else the `PATH`), which
copies the pixels exactly, as Natron decodes them. Without it, Pillow cuts the images it reads
exactly (8-bit images, 16-bit grey PNG and TIFF files; a JPEG as Pillow decodes it, which for
the BayMax attic picture gives the same pixels); the others (OpenEXR, floating-point TIFF,
16-bit colour images) need `oiiotool`, and the tool says so. `make_nk.py` and the comparison
scripts use its functions.

## Licence and attribution

The Spaceship project is by François "CoyHot" Grassard, for the Natron demo, under the
Creative Commons Attribution licence (CC-BY 4.0, https://creativecommons.org/licenses/by/4.0/);
the spaceship model is by "KuhnIndustries" (http://www.blendswap.com/blends/view/64506) and its
textures by "yazjack" (http://www.blendswap.com/blends/view/64610). See `../Please_ReadMe.txt`.
The reference script and its mapping are derived from that project and distributed under the
same licence.

The reference script was made with the reference host's free non-commercial edition: its files
can't be used for commercial work.

The input images (`Sources/`) are not in this repository: `runTests.sh` downloads them.
