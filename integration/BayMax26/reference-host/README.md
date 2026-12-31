# BayMax26: reference-host version

`BayMax26_reference.nk` is the comp of `../Natron2_BayMaxProject_26.ntp` (the BayMax comp with
its nodes at the latest versions of their plug-ins, see `../README.md`; frames 1 to 50, output node
`Reset_Alpha_to_1`), rebuilt node by node for the free non-commercial edition of the reference host
(`make_nk.py --non-commercial`), and `BayMax26_reference.nknc` is the same script saved by that
edition. It is made, opened and compared as the old project's script is: see
`../../BayMax/reference-host/README.md`, which also describes the project's known differences;
this file lists only what the new plug-in versions change. Every mapping and every approximation
is listed in `MAPPING.md`, one row per node, with the differences measured on frames 1 to 9.

The project reads its inputs from `../../BayMax` (`Robot/`, which `runTests.sh` downloads, and
`Attic_By_JtMiller.jpg`); the comparison renders a copy of the project next to a link to that
directory:

```sh
export OFX_PLUGIN_PATH=/path/to/Plugins
export OCIO=/path/to/OpenColorIO-Configs/blender/config.ocio  # not needed with an installed Natron
export NATRON_PLUGIN_PATH=/path/to/Natron/Gui/Resources/PyPlugs   # the LightWrap PyPlug
export REFHOST_RUN=/path/to/run-reference-host  # runs SCRIPT.py LOG headless in the reference host
python3 diff_baymax26.py --natron-renderer /path/to/NatronRenderer \
    --work /tmp/baymax26-ref --frames 1-9
```

The script is generated as the old one is, from this project:

```sh
python3 ../../../parity/natron/ntpdump.py ../Natron2_BayMaxProject_26.ntp > /tmp/bm26.json
cp ../Natron2_BayMaxProject_26.ntp ../dump.ntp
NATRON_DUMP_JSON=/tmp/bm26_natron.json NatronRenderer -w NoSuchWriter \
    -l ../../../parity/natron/natron_dump.py ../dump.ntp </dev/null
rm -f ../dump.ntp ../dump.ntp.lock
python3 ../../../parity/natron/make_nk.py /tmp/bm26.json /tmp/bm26_natron.json --non-commercial \
    --frame-range 1-50 --nk BayMax26_reference.nk --roto BayMax26_reference_roto.json \
    --tiles BayMax26_reference_tiles.json --mapping /tmp/MAPPING.md --project-dir .. \
    --ntp ../Natron2_BayMaxProject_26.ntp
python3 diff_baymax26.py --natron-renderer /path/to/NatronRenderer --work /tmp/baymax26-ref \
    --frames 1 --steps bake
```

## Known differences

Measured with Natron RB-2.6 of 2026-12-31 (8862ca58c5) over frames 1 to 9. The final image
differs by 0.0053 on average (RGB, 0.0039 to 0.0064 over the frames, at most 1.7), against 0.0081
for the old project; before the rays (`Merge11`), by 0.0033, and before the dust in the light
(`Merge_FG_BG`), by 0.0050, as in the old project. The gain is the rays' (`GodRays1`, below): once
they are added (`AddGodRays`), the comp differs by 0.0034, against 0.0072 in the old project. Every
node is converted (no placeholder). What the new versions change:

- `Radial` (Radial 3, falloff Quadratic, which the upgrade keeps): an Expression with the
  plug-in's formula at the pixel centres, exact to float rounding (2e-08).
- `Merge_Light` (soft-light) and `Merge10` (screen), Merge 3: Merge 3's operators are the
  reference's own, so they are the reference's Merge2, with no expression. Merge 3's screen also
  keeps the alpha in range: after `Merge10`, where the old project's alpha is about 1e8 in both
  hosts (and 1e16 and more after `Merge_Light`), it is about 1.1 here, and differs by 0.015 on
  average (0.40 after `Merge_Light`).
- `GodRays1` (GodRays 2, Black Outside off, kept from version 1): converted as version 1, with
  the same approximation at the frame edges. GodRays 2 makes the colours of its images geometric
  from From Color towards To Color, as the reference does, where GodRays 1 took the power mean of
  the two in the Gamma space, its own formula; the project sets the geometric colours closest to
  version 1's (From 3.0058 and To 0.0596 in RGB, 3.1046 and 1.1983 in alpha, Gamma 1, see
  `../README.md`). So the node differs by 2.0e-04 on average, where version 1 in the old project
  differs by 4.1e-03 (power mean against geometric colours).
- `LensDistortion` (LensDistortion 5, Use Source RoD on): the reference's LensDistortion2 with the
  same Reformat to the project format before it as in the old project.
- `SeNoise1` (SeNoise 2): its X/Y Rotate (117, -27) turns the noise about the same normal as
  version 1's (27, 27), so the converter uses the histogram measured for version 1.
- `Transform1` (Transform 2, Downscale Filtering = Supersampling, kept from version 1, scale
  0.458): as in the old project, 4.9e-04 on average.

## Licence and attribution

As for `../../BayMax/reference-host/` (CC-BY-NC, see `../../BayMax/Credits_and_Licence.txt`). The
reference script was made with the reference host's free non-commercial edition: its files can't
be used for commercial work.
