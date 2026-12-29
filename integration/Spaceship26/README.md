# Spaceship26

The 2.6 version of the Spaceship comp (`../Spaceship`, see its `Please_ReadMe.txt`). Every node has
the latest version of its plug-in (the comp has no PyPlug), and its parameters are set so that it
renders what the old project renders, or as close to it as the new versions allow (see
"Adjustments"). The old projects and references in `../Spaceship` stay as they
are, so that they keep testing that projects saved by older Natron versions still render the same.
This test checks the current plug-ins instead, with its own references.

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

The adjustments make the upgraded nodes render what the old nodes rendered, or as close to it as their
parameters allow. Each one was found by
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

- **New behaviour that parameters undo or bring close to the old one** (tagged "Legacy parity" in
  `make_26.py`):
  - `Merge40`, `Merge401` (plus, with Alpha masking) and `Merge45` (soft-light) have an opaque B.
    Merge 3's Alpha masking gives the alpha max(a, b) where A's alpha is above 1 (up to 1.96 here),
    and its soft-light gives 2ab + b²(1 − ab), 2 for two opaque inputs; Merge 1 gave a + b − ab and
    the W3C soft-light, both 1 there. With their output alpha unchecked, their alpha is B's, 1, as
    before, and their colours are unchanged (those of `Merge45` still differ, see below).
  - `ColorLookup3`'s Range is 0 to 3 (it was 0 to 1), for speed: Merge 3's soft-light gives it
    colours up to about 1.9, and ColorLookup looks the values in its Range up in a table, but
    evaluates its curves through the host, value by value, outside it. Its float output changes by
    at most 1.8e-6 on frames 1 to 31; in the JPEG renders, 8 frames warn, by up to 5 levels on at
    most 0.008 % of the pixels (frame 4), and none fails.
  - Radial 3 computes the Softness at the pixel centre, Radial 2 at the pixel corner nearest to the
    centre, which no ellipse reproduces. `Radial11`'s closest ellipse, simulated on every pixel, is
    0.7 pixel wider on each side and 0.78 pixel taller, with a Softness of 0.2997: at most 1e-4 from
    the old output (0.0084 before).

The comments of `make_26.py` tag with `upgrade-bug:` the adjustments that only work around the node
upgrade, so that they can be removed once it carries those values over.

## Differences from the old project

Some upgraded plug-ins compute differently, and no parameter of their new versions gives the old
result. This test's references are therefore the 2.6 project's own renders, made with the build and
the plug-ins listed under "Benchmark" (frames 16 and 17 with a newer CImg, see below), next to
`../Spaceship`'s, which stay unchanged. Compared with `../Spaceship`'s references as `runTests.sh`
compares them (JPEG, quality 85; the failure threshold is 0.008 on more than 0.2 % of the pixels,
or 0.08 anywhere):

| Frames | Against Spaceship's references | Cause |
|---|---|---|
| 1-10, 26-27, 29-33 | FAIL, 93-99 % of the pixels, max 0.16-0.22 | `Merge45`: Merge 3's soft-light, 2AB + B²(1 − AB) instead of the W3C formula of Merge 1, which drives the final comp (up to 1.44 in linear light) and the nodes after it |
| 12 | FAIL, 0.225 %, max 0.035 | `ColorCorrect7`: ColorCorrect 3's rounding, a drift of about 1e-5 that JPEG quantization turns into blocks of up to 9 levels |
| 13, 18-25 | WARN | Merge 3's overlay above 1 (`Merge12`, `Merge25`: up to 0.028 in linear light on a few pixels), rounding |
| 11, 14-17, 28 | PASS | frames 16 and 17 with the CImg plug-ins of openfx-misc ad5653382f or later, see below |

Frame 33 would fail anyway: `../Spaceship`'s reference of it is a render of another project (`conf5`,
`Spaceship_Natron_23_fixed.ntp`), which the old project of `conf2` misses as much (5.5 % of the
pixels). Without Merge 3's soft-light (with Merge 1's formula in its place, which this project
doesn't keep), the other frames of the final comp and 26-32 would only warn, with at most 0.09 % of
their pixels past the threshold. Before the adjustments above (the first version of this test), the
same frames failed.

### Frames 16 and 17

`DilateCImg1` processes only alpha. Up to openfx-misc 14f2ad43, Dilate 3 filled the unprocessed
R, G and B channels outside its source with the source's edge pixels, where Dilate 2 left them
black, and `BlurAlpha`, downstream, blurred those pixels into the 10 pixels at the edge of the
format: frames 16 and 17 then differ from the old renders by up to 0.31 and 0.08 (6.9 % and 4.7 %
of the pixels). openfx-misc ad5653382f fixed this bug of the CImg filters: with it, frames 16 and
17 differ from `../Spaceship`'s references by one JPEG level on fewer than 0.04 % of the pixels.
Their references are renders with the CImg plug-in of ad5653382f (the build of "Benchmark" with
only that bundle replaced), and this test fails these two frames with an older CImg plug-in.

## Benchmark

`../benchmark_projects.py` rendered frames 1 to 33 of `Switch1` from the old project and from the
2.6 project, five runs each, alternating, each in a fresh NatronRenderer with an empty disk cache,
as `runTests.sh` writes them (JPEG, quality 85). The render time runs from NatronRenderer's
"Rendering started" line to its last frame; NatronRenderer renders several frames at once, so the
time per frame is that of the whole render divided by 33. The setup:
- Natron RB-2.6 at 9d8f402a7f, RelWithDebInfo;
- the plug-ins of the Natron RB-2.6 weekly package for macOS arm64 of 2026-12-28 (openfx-misc
  78138f8c, openfx-io 9ca46fc1, openfx-arena 2093e3bf, openfx-gmic 8d63a9bb);
- an Apple M5 Pro (18 cores), macOS 27.3, a shared machine with a 1-minute load average of about 12 to 18
  during the runs.

| Project | Runs | Wall time (s), median [min-max] | Render time per frame (s), median [min-max] |
|---|---|---|---|
| `../Spaceship/Spaceship_Natron_20_fixed_switched.ntp` | 5 | 10.5 [9.9-10.9] | 0.188 [0.177-0.197] |
| `Spaceship_Natron_26.ntp` | 5 | 10.4 [10.3-10.7] | 0.191 [0.188-0.197] |

The two projects render at the same speed, within the spread of the runs (an earlier series gave
0.187 and 0.196 s per frame). Without the adjustments of `Merge45`'s alpha and
`ColorLookup3`'s Range, the 2.6 project rendered about 40 % slower (0.265 s per frame in the same
series of runs), and timing the old project with the nodes of one plug-in upgraded at a time put
all of it on the Merge nodes, two thirds on `Merge45` alone. The time went to `ColorLookup3`, the
node downstream of `Merge45`: Merge 3's soft-light gives values above 1 there (an alpha of 2 where
both inputs are opaque, and colours up to about 1.9), and ColorLookup looks the values in its Range
([0, 1] by default) up in a table, but evaluates its curves through the host, one value at a time,
outside it (openfx-misc `ColorLookup.cpp`, `interpolate()`, "slow version"). With `Merge45`'s output
alpha unchecked, the project renders in 0.200 s per frame, and with `ColorLookup3`'s Range set to
0 to 3 too, in 0.191 s, as fast as the old one. The rest of the difference is `ColorLookup2`, with
the same cause: `Merge42` (Merge 3's screen, Mix 0.21) gives an alpha of max(a, b) where A's alpha
is above 1 (up to 1.97), where Merge 1 gave a + b − ab, and `ColorLookup2` gets alphas up to 1.04
(3 % of its values) outside its Range. Its render statistics (`NatronRenderer -s`) give it about
15 ms per frame instead of 3. A Range of 0 to 1.25 (0.184 s per frame in the same series) is within
the spread, so the project keeps the default.
