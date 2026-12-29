# Spaceship26

The 2.6 version of the Spaceship comp (`../Spaceship`, see its `Please_ReadMe.txt`). Every node has
the latest version of its plug-in (the comp has no PyPlug). The old projects in `../Spaceship` stay
as they are, so that they keep testing that projects saved by older Natron versions still render the
same. This test checks the current plug-ins instead.

| Conf | Project | Frames | Node | Natron |
|---|---|---|---|---|
| `conf` | `Spaceship_Natron_26.ntp` | 1-33 | `Switch1` | 2.6 or later |

`Switch1` shows the final comp (`NoiseCImg3`) on frames 1 to 10 and 31 to 33, and the output of one
intermediate node on each of frames 11 to 30, the same nodes as in `../Spaceship`'s `conf2`. The
project reads its input images from `../Spaceship/Sources`, which `runTests.sh` downloads and
unzips there, so this directory holds no input data.

## The 2.6 project

`Spaceship_Natron_26.ntp` is generated from `../Spaceship/Spaceship_Natron_20_fixed_switched.ntp`
(the project of `../Spaceship/conf2`) by `../make_26_project.py`, with the spec `make_26.py`:

```sh
NatronRenderer --no-settings --setting useStdOFXPluginsLocation=False \
  -t "$PWD/../make_26_project.py" "$PWD/make_26.py" < /dev/null
```

Run it with the plug-ins that the tests use (the bundled plug-ins of a Natron package), with
`OFX_PLUGIN_PATH` pointing at them. The generator does four things, in this order:
- it rewrites the input paths so that they read the images of `../Spaceship/Sources`;
- it upgrades every node with Natron's node upgrade (`app.upgradeAllNodes()`);
- it sets the parameters that `make_26.py` lists, and runs its `adjust()`;
- it saves the project in the format of Natron 2.6.

`Spaceship_Natron_26-upgrade.md` lists what it did: each node it upgraded, and each parameter it set
afterwards, with the reason.

### Adjustments

The adjustments make the upgraded nodes render what the old nodes rendered. Each one was found by
rendering every node of the old and the new project at the same frame, and comparing them within
the project format, to find the first node that differs.
- **Defaults that changed with a new major version.** The old project relied on these defaults,
  and the 2.6 project sets them back:
  - Crop 2 has Black Outside on;
  - Transform and CornerPin 2 downscale with the exact filter, not by supersampling;
  - ColorCorrect 3 doesn't clamp black;
  - Blur 5 processes alpha, and uses the FIR Gaussian instead of the IIR Gaussian;
  - ColorLookup 2's master curve is composed and applied to alpha;
  - Premult 3 clamps alpha;
  - Radial 3's falloff is smooth instead of quadratic;
  - Shuffle 4 takes R, G and B from B;
  - Dilate 3's size is fractional, and the integer size of version 2 is not carried over.
- **Values that the upgrade loses.** `adjust()` reads these back from the source project's file:
  - Transform's center and translate, and CornerPin's from and to points, which the
    first-connection handlers of those nodes reset when the upgrade reconnects them. Their
    animation curves are restored with their saved derivatives.
  - The (Un)premult checkbox of Grade and ColorLookup, which their source clip handler sets from
    the input's premultiplication.
  - Shuffle 2's alpha output "B.a", which becomes A.A.

The comments of `make_26.py` tag with `upgrade-bug:` the adjustments that only work around the node
upgrade, so that they can be removed once it carries those values over.

## Differences from the old project

The 2.6 project can't render exactly what the old one rendered. Its references are therefore
renders of the 2.6 project, made with the build and the plug-ins listed under "Benchmark", and not
the old references. The differences below come from the new plug-in versions, and no parameter of
these nodes gives the old result. Each row is measured in two ways:
- in linear float at frame 1, within the 960x540 project format, with every node upgraded: the
  maximum absolute difference, and the mean over the format;
- with only that node upgraded in the old project, frames 1 to 33 compared as `runTests.sh` compares
  them (8-bit JPEG at quality 85, its tolerance): the frames that fail or warn, with the largest
  error on a 0 to 1 scale and the share of the pixels past the failure threshold (0.008).

| Node | Change | Max (linear) | Mean (linear) | Frames that fail | Frames that warn | Max (JPEG) | Pixels |
|---|---|---|---|---|---|---|---|
| `Merge45` | Merge 3's soft-light formula, which drives the final comp (`NoiseCImg3`: max 1.44, mean 0.31) | 1.55 | 0.33 | 1-10, 26-27, 29-33 | | 0.15-0.24 | 93-99 % |
| `Merge401`, `Merge40` | Merge 3's alpha masking takes max(a, b) when an alpha is outside [0, 1] (alpha 1.96 here) | 0.24 (alpha) | 6e-5 | 1-10, 26-27, 29-33 | 25 | 0.05-0.13 | 0.2-0.7 % |
| `Radial11` | Radial 3's softness at pixel centres | 0.0084 | 4.5e-4 | 1-4, 6-10, 33 | 5, 30-32 | 0.02-0.05 | 0.08-0.28 % |
| `ColorCorrect7` | ColorCorrect 3, rounding (see below) | 2.4e-5 | 3e-6 | 12 | 2-3, 5-10, 13, 18-21, 27, 30-33 | 0.01-0.04 | up to 0.23 % |
| `Merge12`, `Merge25` | Merge 3's overlay above 1 | 0.028 | 1.4e-6 | | 4-8, 10, 22, 24-27, 29-33 | 0.01-0.02 | up to 0.05 % |
| `DilateCImg1` | Dilate 3 outside its source (see below) | | | 16-17 | | 0.08-0.31 | 4.7-6.9 % |
| `BlurCImg8` | Blur 5's Quasi-Gaussian, rounding | 0.0024 | 7e-7 | | | | |

With every node upgraded, compared with `../Spaceship`'s references as `runTests.sh` compares them,
frames 1-10, 12, 16-17, 26-27 and 29-33 fail, frames 13 and 18-25 warn, and frames 11, 14-15 and 28
pass. Frame 12 shows `ColorCorrect7`: JPEG quantization turns its drift of about 1e-5 into blocks
that differ by up to 9 levels, on 0.23 % of the pixels, while the tolerance allows 0.2 %. Frames 26,
27, 29 and 30 show intermediate nodes downstream of `Merge45` and `Merge401`.

### Frames 16 and 17

`DilateCImg1` processes only alpha. Outside its source, Dilate 3 fills the unprocessed R, G and B
channels with the source's edge pixels, where Dilate 2 left them black. `BlurAlpha`, downstream,
then blurs those pixels into the 10 pixels at the edge of the format, where frame 16
differs from the old render by up to 0.31 and frame 17 by up to 0.08, on the JPEG scale. This is a
bug in the CImg filters, not a change of behaviour. The references of frames 16 and 17 are, like the
others, renders of the 2.6 project with the current plug-ins, so that a regression on these frames
still fails. The fix of the CImg filters will change these two frames back to the old renders,
together with these two references.

## Benchmark

`../benchmark_projects.py` rendered frames 1 to 33 of `Switch1` from the old project and from the
2.6 project, five runs each, alternating, each in a fresh NatronRenderer with an empty disk cache,
as `runTests.sh` writes them (JPEG, quality 85). The render time runs from NatronRenderer's
"Rendering started" line to its last frame; NatronRenderer renders several frames at once, so the
time per frame is that of the whole render divided by 33. The setup:
- Natron RB-2.6 at 9d8f402a7f, RelWithDebInfo;
- the plug-ins of the Natron RB-2.6 weekly package for macOS arm64 of 2026-12-28 (openfx-misc
  78138f8c, openfx-io 9ca46fc1, openfx-arena 2093e3bf, openfx-gmic 8d63a9bb);
- an Apple M5 Pro (18 cores), macOS 27.3, a shared machine with a 1-minute load average of about 12
  during the runs.

| Project | Runs | Wall time (s), median [min-max] | Render time per frame (s), median [min-max] |
|---|---|---|---|
| `../Spaceship/Spaceship_Natron_20_fixed_switched.ntp` | 5 | 10.1 [9.8-10.4] | 0.182 [0.176-0.189] |
| `Spaceship_Natron_26.ntp` | 5 | 12.7 [12.1-13.8] | 0.264 [0.238-0.299] |

The 2.6 project renders about 45 % slower. Timing the old project with the nodes of one plug-in
upgraded at a time (three runs each) puts all of it on the Merge nodes. Upgrading the other plug-ins
changes nothing beyond the spread of the runs (0.172-0.176 s, against 0.171 s). Upgrading only the
26 Merges gives 0.250 s, and `Merge45` alone gives 0.230 s; the other 25 Merges add less than
0.012 s each. `Merge45` itself renders as fast as before. The time goes to `ColorLookup3`, the node
downstream of it, which takes 0.12 s more per frame of the final comp. Merge 3's soft-light gives
values above 1 there (an alpha of 2 where both inputs are opaque, see the table above). ColorLookup
looks values in its range ([0, 1] here) up in a table, and evaluates its curves through the host,
one value at a time, outside that range (openfx-misc `ColorLookup.cpp`, `interpolate()`, "slow
version"). The cost therefore comes with Merge 3's soft-light result, not from a slower Merge.
