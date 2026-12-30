# BayMax26

The 2.6 version of the BayMax test (`../BayMax`): the same comp, with every node at the latest
version of its plug-in, except the eight nodes that the `LightWrap` PyPlug makes inside it (see
below), and with its parameters set so that it renders what the old project renders, or as
close to it as the new versions allow (see "Adjustments"). BayMax keeps its old projects and references, which test that projects saved by older Natron versions
still render the same; this test has its own references (see "Differences from the old project").
`conf` renders frames 1 to 40 of `SwitchMaster` from
`Natron2_BayMaxProject_26.ntp`, on Natron 2.6 or later (`min-natron-version 2.6`). The project
reads its images from `../BayMax` (`[Project]/../BayMax/Robot/…` and
`[Project]/../BayMax/Attic_By_JtMiller.jpg`), which `runTests.sh` downloads for this test too.

`SwitchMaster` shows the final comp (`Reset_Alpha_to_1`) on frames 1 to 9 and 39 to 40 and an
intermediate node on each of frames 10 to 38 (`Switch1` to `Switch3`), so this one conf covers
every frame that BayMax's four confs render.

## How the project is made

`Natron2_BayMaxProject_26.ntp` is generated from
`../BayMax/Natron2_BayMaxProject_20_fixed_switched.ntp` (the project of BayMax's `conf2`, the only
one with `SwitchMaster`; the other old projects have the same graph) by `../make_26_project.py`,
with the spec `make_26.py`. From the `integration` directory, with the bundled plug-ins of a Natron
package in `OFX_PLUGIN_PATH`, and a Natron RB-2.6 that contains d043c3dfd9 (an older node upgrade
loses values that the project needs) and d67ed48363 (the user-param format that saves the
interpolation of new keyframes):

```sh
NatronRenderer --no-settings --setting useStdOFXPluginsLocation=False \
  -t "$PWD/make_26_project.py" "$PWD/BayMax26/make_26.py" < /dev/null
```

The generator upgrades every node to the latest installed major version of its plug-in with
Natron's node upgrade (`app.upgradeAllNodes()`), and sets the parameters that `make_26.py` lists,
so that the upgraded nodes give the old output. It saves the project here in the format of Natron
2.6, which rebases the input paths so that they read `../BayMax`, and keeps the paths of the files
that the project writes in this directory. `Natron2_BayMaxProject_26-upgrade.md` lists what it did:
each node it upgraded (52 nodes; Merge 1 to 3, BlurCImg 3 to 5, LensDistortion 2 to 5…) with what the
upgrade reported, and each parameter it set afterwards, with the reason. The nodes that keep an
older version are the eight inside the `LightWrap` PyPlug (Keyer 1, Premult 2 twice, BlurCImg 4
three times, Multiply 2 and ColorCorrect 2): the upgrade gives the PyPlug node the installed version
of the PyPlug, and the PyPlug's script makes those nodes with the versions it names.

## Adjustments

The adjustments make the 2.6 project render what the old one rendered, so that its references stay
close to BayMax's. They were found by rendering the output of every node in both projects with
`../diff_projects.py`, and following each difference upstream to the first node that differs.
`make_26.py` gives the reason for each one. Natron's node upgrade keeps the values of the old
nodes, including those at an old default that the new version changed (Shuffle's outputs, Crop's
Black Outside, BlurCImg's Filter…), so the adjustments only deal with what the new versions compute
differently. There are two kinds:

- **New behaviour that parameters undo exactly:**
  - LensDistortion 5 distorts over the format of its Source, here the attic picture's (5180x3452,
    through the merges' B inputs), where version 2 used the Source's region of definition. Its
    default Spherical lens also ignores the node's Asymmetric Distortion, and its new Crop To Format
    crops. Use RoD, an Anamorphic lens and no crop give the old output, with no difference.
  - With (Un)premult on, Grade 3 leaves alpha alone and multiplies the colour back by the input
    alpha. Grade 2 graded alpha too and multiplied the colour back by the graded alpha. The two
    grades with (Un)premult (`RemoveUpperWindow`, `Relight_Badge`) only multiply, by 0 and by a
    Multiply keyed from 1.3 (frame 8) to 0.6 (frame 13), and `Relight_Badge`'s input has an alpha of 4.6 under its mask: Grade 2 thus
    multiplied its colour by the square of Multiply, and its alpha by Multiply. With (Un)premult
    off, and the colour's Multiply set by an expression to the square of the alpha's, Grade 3 gives
    the same.
  - SeNoise 2 samples the noise on another plane than SeNoise 1. Version 1 rotates by
    rotY·rotX (rotY with permuted axes) and samples at (x + 1, y + 1); version 2 rotates by
    Rx(−XRotate)·Ry(−YRotate) and samples at (x, y). The old X Rotate 27 and Y Rotate 27 give the
    same plane normal as X Rotate 117 and Y Rotate −27. The turn that is left, about that normal, is
    a Rotate of 90 degrees about the Center (480, 270). The Translate t = Rᵀ·C − C − (1, 1) =
    (−751, 209), with R that rotation and C the Center, moves the samples back by the pixel that
    version 1 adds. With these values the noise is the same, with no difference.
- **New behaviour that parameters bring close to the old one:**
  - GodRays 2 makes the colours of its 2^Steps images geometric from From Color towards To Color;
    GodRays 1 took a power mean of them in the Gamma space. `GodRays1` (From 3, To (0, 0, 0, 1),
    Gamma 2.07) gets the geometric colours closest to its old ones (least squares over its 32
    images, with the same mean colour): From 3.0058 and To 0.0596 in R, G and B, From 3.1046 and To
    1.1983 in alpha, with Gamma 1. Its output then differs from the old one by at most 0.005 in
    linear light (0.07 before), 0.0007 on average.
  - Radial 3 computes the Softness at the pixel centre; Radial 2 at the pixel corner nearest to the
    centre, half a pixel closer on each axis, which no ellipse reproduces. The closest one found,
    simulated on every pixel, is 0.4 pixel wider on each side and 0.6 pixel taller, with a Softness
    of 0.998: at most 0.00078 from the old output (0.0042 before), 0.00017 on average.

## Differences from the old project

Some upgraded plug-ins compute differently, and no parameter of their new versions gives the old
result. This test's references are therefore the 2.6 project's own renders, made with the Natron
RB-2.6 build and the plug-ins below, next to BayMax's references, which stay unchanged. The
differences, each found by upgrading that node alone in the old project:

- **Merge 3's soft-light** (`Merge_Light`, Mix 0.35) is 2AB + B²(1 − AB), not the W3C formula of
  Merge 1: up to 2.18 in linear light on frame 1. It shows on the final comp and the nodes after it,
  frames 1-10 and 34-40, on 30-36 % of their pixels.
- **Merge 3's screen** (`Merge10`, Mix 0.125) is max(A, B) where an input is outside [0, 1], where
  Merge 1 gave A + B − AB: its A (`ZRemap_Normalize_Z`) goes down to −1.26. It shows on frames 22,
  24, 28 and 31-33 (2-5 % of their pixels), and adds to the soft-light frames.
- **GodRays 2 and Radial 3**, after the adjustments above: below 0.005 in linear light, which JPEG
  blocks amplify. Frame 27 (the rays alone) fails on 14.8 % of its pixels; elsewhere they add 1-3 %
  of the pixels on the frames of the final comp, 24, 28 and 31-40.

Compared with BayMax's references as `runTests.sh` compares them (JPEG, quality 85; the failure
threshold is 0.008 on more than 0.2 % of the pixels, or 0.08 anywhere):

| Frames | Against BayMax's references | Cause |
|---|---|---|
| 1-10, 34-40 | FAIL, 29.6-36.3 % of the pixels, max 0.11-0.18 | `Merge_Light` (soft-light), with `Merge10`, `GodRays1`, `Radial` |
| 22 | FAIL, 5.2 %, max 0.15 | `Merge10` (screen) |
| 24, 28, 31-33 | FAIL, 4.0-7.0 %, max 0.09 | `Merge10` (screen), `GodRays1`, `Radial` |
| 27 | FAIL, 14.8 %, max 0.035 | `GodRays1` |
| 13, 14 | WARN (13 also warns in BayMax) | rounding |
| 11-12, 15-21, 23, 25-26, 29-30 | PASS | |

Without Merge 3's soft-light and screen (both replaced by Merge 1's formula, a test that this
project doesn't keep), the frames of the final comp and 22-33 fail only on 1.2-4.3 % of their pixels
(27: 14.8 %), by at most 0.051, and frame 22 only warns. Before the adjustments above (the first
version of this test), 27 of the 40 frames failed, on up to 42 % of their pixels and by up to 0.31.

## Benchmark

`../benchmark_projects.py` rendered frames 1 to 40 of `SwitchMaster` from the old project and from
the 2.6 project, five runs each, alternating, each in a fresh NatronRenderer with an empty disk
cache, as `runTests.sh` writes them (JPEG, quality 85). The machine was an Apple M5 Pro (18 cores,
macOS 27.3) with a 1-minute load average of about 12 to 20 from other jobs. The render time runs from
NatronRenderer's "Rendering started" line to its last frame; NatronRenderer renders several frames
at once, so the time per frame is that of the whole render divided by 40.

| Project | Runs | Wall time (s), median [min-max] | Render time per frame (s), median [min-max] |
|---|---|---|---|
| `../BayMax/Natron2_BayMaxProject_20_fixed_switched.ntp` | 5 | 9.5 [9.3-10.4] | 0.146 [0.140-0.155] |
| `Natron2_BayMaxProject_26.ntp` | 5 | 9.3 [9.2-10.2] | 0.139 [0.138-0.155] |

The two projects render at the same speed: the difference is within the spread of the runs. Most of
the wall time is start-up (loading the plug-ins) and the project load, about 4 s.

## Versions

The references: Natron RB-2.6 at 9d8f402a7f (RelWithDebInfo); the plug-ins of the Natron RB-2.6
weekly package for macOS arm64 of 2026-12-28 (openfx-misc 78138f8c, openfx-io 9ca46fc1, openfx-arena
2093e3bf, openfx-gmic 8d63a9bb); the blender OCIO configuration of OpenColorIO-Configs 3256de9d.

The project was generated with Natron RB-2.6 at e35ebd2d54 merged with d67ed48363, the head of the
branch that adds the interpolation of new keyframes to the user-param format (`-O2 -g` with
assertions), and openfx-misc 85ed30b7 and openfx-io 2eec29be built on the same machine; with those
versions too, its renders are byte-identical to the references.
