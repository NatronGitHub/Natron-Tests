# BayMax26

The 2.6 version of the BayMax test (`../BayMax`): the same comp, with every node at the latest
version of its plug-in, except the eight nodes that the `LightWrap` PyPlug makes inside it (see
below). `conf` renders frames 1 to 40 of `SwitchMaster` from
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
package in `OFX_PLUGIN_PATH`:

```sh
NatronRenderer --no-settings --setting useStdOFXPluginsLocation=False \
  -t "$PWD/make_26_project.py" "$PWD/BayMax26/make_26.py" < /dev/null
```

The generator first rewrites the input paths so that they read `../BayMax`. It then upgrades every
node to the latest installed major version of its plug-in with Natron's node upgrade
(`app.upgradeAllNodes()`), and sets the parameters that `make_26.py` lists, so that the upgraded
nodes give the old output. It saves the project in the format of Natron 2.6, with project-relative
paths. `Natron2_BayMaxProject_26-upgrade.md` lists what it did: the input paths it rewrote, each
node it upgraded (52 nodes; Merge 1 to 3, BlurCImg 3 to 5, LensDistortion 2 to 5…) with what the
upgrade reported, and each parameter it set afterwards, with the reason. The nodes that keep an
older version are the eight inside the `LightWrap` PyPlug (Keyer 1, Premult 2 twice, BlurCImg 4
three times, Multiply 2 and ColorCorrect 2): the upgrade gives the PyPlug node the installed version
of the PyPlug, and the PyPlug's script makes those nodes with the versions it names.

## Adjustments

The adjustments were found by rendering the output of every node in both projects with
`../diff_projects.py`, and following each difference upstream to the first node that differs.
`make_26.py` gives the reason for each one. There are two kinds:

- **Values that the upgrade should carry over** (tagged `upgrade-bug:` in `make_26.py`): the old
  node had its version's default, and the new version has another default, which the upgrade put
  in its place. These are the Shuffle outputs (Shuffle 4 takes them from B, Shuffle 2 from A),
  Transform's Downscale Filtering, Crop's and GodRays' Black Outside, Radial's Falloff, BlurCImg's
  Filter, HSVTool's Clamp Black, LensDistortion's Direction and Multiply's alpha. These entries go
  once Natron's upgrade carries such values over.
- **New behaviour that a parameter undoes:**
  - LensDistortion 5 distorts over the format of its Source, here the attic picture's (5180x3452,
    through the merges' B inputs), where version 2 used the Source's region of definition. Its
    default Spherical lens also ignores the node's Asymmetric Distortion, and its new Crop To Format
    crops. Use RoD, an Anamorphic lens and no crop give the old output, with no difference.
  - With (Un)premult on, Grade 3 leaves alpha alone, where Grade 2 graded it too. The two grades
    with (Un)premult (`RemoveUpperWindow`, `Relight_Badge`) multiply the colour by a constant,
    which commutes with (un)premultiplying, so (Un)premult off gives the old output, alpha
    included, wherever alpha is at most 1 (see below).
  - SeNoise 2 samples the noise on another plane than SeNoise 1. Version 1 rotates by
    rotY·rotX (rotY with permuted axes) and samples at (x + 1, y + 1); version 2 rotates by
    Rx(−XRotate)·Ry(−YRotate) and samples at (x, y). The old X Rotate 27 and Y Rotate 27 give the
    same plane normal as X Rotate 117 and Y Rotate −27. The turn that is left, about that normal, is
    a Rotate of 90 degrees about the Center (480, 270). The Translate t = Rᵀ·C − C − (1, 1) =
    (−751, 209), with R that rotation and C the Center, moves the samples back by the pixel that
    version 1 adds. With these values the noise is the same, with no difference.

## Differences from the old project

Five upgraded plug-ins compute differently, and no parameter brings back the old result. They are
accepted: the references of this test are the 2.6 project's own renders, made with the Natron
RB-2.6 build and the plug-ins below. Each row is measured by upgrading that node alone in the old
project and comparing frames 1 to 40 as `runTests.sh` does (JPEG, quality 85, its tolerance). "Max"
is the largest error on a frame, on a 0 to 1 scale. "Pixels" is the share of pixels past the
failure threshold (0.008) on the frames that fail.

| Node | Change | Frames that fail | Max (JPEG) | Pixels | In linear light |
|---|---|---|---|---|---|
| `GodRays1` | GodRays 2: geometric colour interpolation, recursive passes, box weights | 22 (1-10, 27-28, 31-40) | 0.067-0.114 | 16-44 % | `CropGodRays` max 0.21 |
| `Radial` | Radial 3 computes the softness at the pixel centre | 22, and a warning on 23 (1-10, 24, 28, 31-40) | 0.039-0.075 | 4.2-5.8 % | max 0.0042, 79 % of the pixels |
| `Merge_Light` | Merge 3's soft-light is 2AB + B²(1 − AB), not the W3C formula | 17 (1-10, 34-40) | 0.10-0.18 | 27-33 % | up to 2.18 on frame 1 |
| `Merge10` | Merge 3's screen: the alpha is max(a, b), where Merge 1 gave values up to 2·10⁸ from an alpha of −10¹⁰ | 23 (1-10, 22, 24, 28, 31-40) | 0.039-0.149 | 1.7-5.2 % | not measured alone |
| `Relight_Badge` | Grade 3 with (Un)premult off: where the input alpha is above 1 (up to 4.6), Grade 2 premultiplied by the graded alpha | 24, and warnings on 9-10 (1-8, 14-15, 21-22, 24, 28, 31-40) | 0.03-0.28 | 0.03-0.5 % | 513 pixels (0.1 %), max 0.126 |

SeNoise 2 and LensDistortion 5 give the old output exactly with the adjustments above. With all
five changes, frames 11-13, 16-20, 25-26 and 29-30 are identical to BayMax's references (13 is
within the warning threshold, as in BayMax). Frames 1-10, 14-15, 21-22, 24, 27-28 and 31-40 fail
against them (max 0.07-0.31, 0.14-42 % of the pixels), and frame 23 is a warning.

## Benchmark

`../benchmark_projects.py` rendered frames 1 to 40 of `SwitchMaster` from the old project and from
the 2.6 project, five runs each, alternating, each in a fresh NatronRenderer with an empty disk
cache, as `runTests.sh` writes them (JPEG, quality 85). The machine was an Apple M5 Pro (18 cores,
macOS 27.3) with a 1-minute load average of 12 to 18 from other jobs. The render time runs from
NatronRenderer's "Rendering started" line to its last frame; NatronRenderer renders several frames
at once, so the time per frame is that of the whole render divided by 40.

| Project | Runs | Wall time (s), median [min-max] | Render time per frame (s), median [min-max] |
|---|---|---|---|
| `../BayMax/Natron2_BayMaxProject_20_fixed_switched.ntp` | 5 | 9.8 [9.4-10.1] | 0.149 [0.141-0.157] |
| `Natron2_BayMaxProject_26.ntp` | 5 | 9.6 [9.2-9.7] | 0.143 [0.138-0.145] |

The two projects render at the same speed: the difference is within the spread of the runs. Most
of the wall time is start-up (loading the plug-ins) and the project load, about 4 s.

## Versions

Natron RB-2.6 at 9d8f402a7f (RelWithDebInfo); the plug-ins of the Natron RB-2.6 weekly package for
macOS arm64 of 2026-12-28 (openfx-misc 78138f8c, openfx-io 9ca46fc1, openfx-arena 2093e3bf,
openfx-gmic 8d63a9bb); the blender OCIO configuration of OpenColorIO-Configs 3256de9d.
