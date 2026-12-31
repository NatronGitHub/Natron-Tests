# Spaceship26: reference-host version

`Spaceship26_reference.nk` is the comp of `../Spaceship_Natron_26.ntp` (the Spaceship comp with
every node at the latest version of its plug-in, see `../README.md`; frames 1 to 99, output node
`NoiseCImg3`), rebuilt node by node for the free non-commercial edition of the reference host
(`make_nk.py --non-commercial`), and `Spaceship26_reference.nknc` is the same script saved by that
edition. It is made, opened and compared as the old project's script is: see
`../../Spaceship/reference-host/README.md` and `../../BayMax/reference-host/README.md`, which also
describe the project's known differences; this file lists only what the new plug-in versions
change. Every mapping and every approximation is listed in `MAPPING.md`, one row per node, with
the differences measured on frames 1 to 9.

The project reads its inputs from `../../Spaceship/Sources/` (which `runTests.sh` downloads); the
comparison renders a copy of the project next to a link to that directory:

```sh
export OFX_PLUGIN_PATH=/path/to/Plugins
export OCIO=/path/to/OpenColorIO-Configs/blender/config.ocio  # not needed with an installed Natron
export REFHOST_RUN=/path/to/run-reference-host  # runs SCRIPT.py LOG headless in the reference host
python3 diff_spaceship26.py --natron-renderer /path/to/NatronRenderer \
    --work /tmp/spaceship26-ref --frames 1-9
```

The script is generated as the old one is, from this project:

```sh
python3 ../../../parity/natron/ntpdump.py ../Spaceship_Natron_26.ntp > /tmp/sp26.json
cp ../Spaceship_Natron_26.ntp ../dump.ntp
NATRON_DUMP_JSON=/tmp/sp26_natron.json NatronRenderer -w NoSuchWriter \
    -l ../../../parity/natron/natron_dump.py ../dump.ntp </dev/null
rm -f ../dump.ntp ../dump.ntp.lock
python3 ../../../parity/natron/make_nk.py /tmp/sp26.json /tmp/sp26_natron.json --non-commercial \
    --frame-range 1-99 --nk Spaceship26_reference.nk --roto Spaceship26_reference_roto.json \
    --tiles Spaceship26_reference_tiles.json --mapping /tmp/MAPPING.md --project-dir .. \
    --ntp ../Spaceship_Natron_26.ntp
python3 diff_spaceship26.py --natron-renderer /path/to/NatronRenderer --work /tmp/spaceship26-ref \
    --frames 1 --steps bake
```

## Known differences

Measured with Natron RB-2.6 of 2026-12-31 (8862ca58c5) over frames 1 to 9. The final image
differs by 0.0098 on average (RGB, 0.0089 to 0.0105 over the frames, at most 0.30), against
0.0079 for the old project; before the grain (`Merge50`), by 0.0063 (0.0053 to 0.0072), against
0.0039. Every node is converted (no placeholder). What the new versions change:

- `Merge45` (Merge 3, soft-light): Merge 3's soft-light is the reference's own, so the node is
  the reference's Merge2, with no expression. That soft-light amplifies the differences of its
  inputs, which reach values above 1 here and differ as in the old project (`ColorLookup2` 0.0047
  and `BlurCImg21` 0.0052 on average, the Gaussian blurs): `Merge45` differs by 0.0070 on average,
  against 0.0043 with Merge 1's formula in the old project, and the nodes after it, up to
  `Merge50` (`ColorLookup3`, `Merge15`), by the same ratio (1.6); the final node `NoiseCImg3`
  by less (1.24), since its grain adds the same difference in both projects.
- `Radial11` (Radial 3, falloff Quadratic, which the upgrade keeps): an Expression with the
  plug-in's formula at the pixel centres, exact to float rounding (1e-08).
- `ColorCorrect7` (ColorCorrect 3): exact to float rounding (1e-08).
- The Transforms (Transform 2, Downscale Filtering = Supersampling, kept from version 1): as in
  the old project, `Transform20` (scale 0.75) differs by 2.5e-04 on average and `Transform5`
  (scale 0.5) by 1.3e-05.

## Licence and attribution

As for `../../Spaceship/reference-host/` (CC-BY 4.0, see `../../Spaceship/Please_ReadMe.txt`). The
reference script was made with the reference host's free non-commercial edition: its files can't
be used for commercial work.
