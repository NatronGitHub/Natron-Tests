# Spaceship: reference-host version

`Spaceship_reference.nk` is the comp of `Spaceship_Natron_20_fixed.ntp`, rebuilt node by node
for the free non-commercial edition of the reference host. It uses the same nodes (one
reference node or group per Natron node, with the same name), the same connections in the same
order, and the parameter values that give the same result. Every mapping and every
approximation is listed in `MAPPING.md`, one row per node.

The comparison renders every node of the graph in both hosts, frame by frame, and reports where
the first difference appears in the graph:

```sh
export OFX_PLUGIN_PATH=/path/to/Plugins OCIO=/path/to/OpenColorIO-Configs/blender/config.ocio
python3 diff_spaceship.py --natron-renderer /path/to/NatronRenderer \
    --work /tmp/ff9/spaceship-ref --frames 1-9
```

It writes the per-node, per-frame differences (`compare.json`, `summary.txt`), the mapping table
with the measured differences (`MAPPING.md`) and idiff results for the last nodes (`idiff.txt`)
in the work directory.

## How the reference script is loaded

The non-commercial edition runs scripts only from its own encrypted format, gives Python access
to 10 nodes per session, refuses third-party OpenFX plug-ins and every image larger than
1920x1080. So:

- the `.nk` file is plain text, pasted into an empty session by a loader script that the
  comparison script writes (it sets the root format, frame range and OCIO config, then adds one
  Crop and one Write per node, and the Roto shapes from `Spaceship_reference_roto.json` through
  the Python roto API);
- only built-in nodes are used (the `TiledRead` gizmo is a group of built-in nodes);
- `Sources/Sky.png` (1920x1238) is cut into two strips (`Spaceship_reference_tiles.json`) that
  `Sky`, a `TiledRead` gizmo (`../../reference-host/TiledRead.gizmo`, which the loader puts on the
  plug-in path), puts back together exactly;
- every image written is cropped to the project format (960x540).

The OCIO config is the `blender` config that Natron uses; the comparison script gives the
reference host a copy without its `active_displays` and `active_views` lines, which OCIO 2
rejects (they name a display that does not exist). No colour space or look changes.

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
