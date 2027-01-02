# openfx-misc tests in Natron

**TL;DR:** these tests check, in Natron, what openfx-misc's plug-ins
([openfx-misc](https://github.com/NatronGitHub/openfx-misc)) do that a minimal OpenFX host can't
show: a clip connected after the params of a project are restored, parametric params (curves),
layers other than the color layer, an input whose box is not the project format (offset inside
it, smaller than it, or reaching past it), several renders of a node at once, and overlays driven in
Natron's viewer. Run them with `plugins/openfx-misc/run_tests.sh`, given a Natron and the plug-ins
under test, e.g. those bundled with it.

openfx-misc tests its plug-ins with openfx's small host (hostDemo), which renders and describes them
but restores no projects, has parametric params only on request, has only hard-coded layers, and
gives inputs that start at the origin, with the project as their format (a file input, its own box).
The tests here drive a real Natron, headless (`NatronRenderer -t`), one process per case, and read
the pixel values with ImageStatistics (Analyze Frame), so that they need no writer plug-in and no
OpenColorIO configuration. Only the `shadertoy_feedback` cases, which render ranges of frames to
disk, need a writer: openfx-io's WritePFM, with Natron's own OpenColorIO configuration or that of
`OCIO` (it writes linear values, unchanged). The GUI tests (`test_*.py`) run in Natron's GUI
(`Natron --test`), one process per test, and drive an overlay with the mouse events of Natron's GUI
test module, with the helpers of Natron's `Tests/gui/natrontest.py`. They run on the plug-ins that a
Natron package bundles: they need no openfx-misc build.

This document lists the tests, then says how to run them and what they need, and when a plug-in
change should run them. Issue numbers (#NNN) in the code are those of
[openfx-misc's issues](https://github.com/NatronGitHub/openfx-misc/issues).

## The tests

The cases of a contract are in `functional/cases.py`, those of one past bug in
`regression/cases.py`; the GUI tests are `functional/test_*.py` and `regression/test_*.py`, one
past bug or contract each.

- `regression/test_transform_scale_handles.py` (GUI): dragging the scale handles of the Transform
  overlay (the circle and its four points) in the viewer changes Scale, as its skew bar and centre
  point change Skew and Translate (Natron 2.5.0's Transform changed nothing).

- `regression/cases.py`:
  - a restored Premult, and the restored R, G, B, A of Clamp and ClipTest, are kept when Source is
    connected later (some hosts connect the clips after restoring a project's params, and report
    the connection as a user edit);
  - the output frame range of Retime 2 at constant and animated speeds, with Reverse input and for
    a one-frame input, and of Retime 1;
  - ColorLookup 1 with A unchecked premultiplies the colour by the source's alpha; ColorLookup 2
    leaves the alpha unprocessed while (Un)premult is on, even with A checked;
  - HistEQCImg's Mode Input Range equalizes over the range of the finite values, with a NaN or
    infinite value in the image (hostDemo's inputs are finite);
  - STMap and IDistort read U and V from a layer other than the color layer;
  - DirBlur 2 Linear, outside of the format, keeps the Source under the pixel: mixed in at Mix 0.5,
    and in its alpha (not blurred) at Mix 1;
  - Dissolve 2, with 1, 2 or 3 of its 64 inputs connected: a Which past the last connected input
    renders that input (it used to fade to black); with one input, a Which between 0 and 1 fades it
    to black, and a Which of 1 or more renders black;
  - Shuffle 2, 3 and 4 with only input A connected (B, the default input of Shuffle 3 and 4,
    unconnected), in a new project, and Shuffle 2 and 3 also in a project saved by Natron 2.5.0
    (`regression/shuffle_a_only_2.5.0.ntp`, made by `regression/make_shuffle_a_only_project.py`):
    the output layer is the color plane and the output is the channels of A that the menus select
    (the output layer of Shuffle 3 and 4 was "none" and the render failed).
- `functional/cases.py`:
  - a new node still takes Premult and R, G, B, A from its first input, and Crosstalk, Toe and
    Histogram (whose A is unchecked by default or missing) take Premult from it; connecting an
    input never changes the (Un)premult of Fill, Clamp 3, Invert 3, ColorMatrix 3, ColorLookup 2,
    Dither and RolloffContrast; their A checkbox, and that of Toe and Histogram, is disabled while
    (Un)premult is on;
  - each of the R, G, B, A checkboxes of ColorLookup, and of the R, G, B checkboxes of HueCorrect,
    changes only its channel;
  - the curves of ColorLookup, HueCorrect and HueKeyer;
  - Retime 2, Timing set to Input frame: Input frame, if never set, is keyed to the identity over
    the input frame range (the project's for a one-frame or disconnected input), and one already
    set is kept;
  - CopyOFX with layers: a channel of another layer of A into the alpha, Layer Copy Layer, a
    channel of A into another layer of B, Inject into mask.a, and the mask channel picked by
    Natron's channel selector of the Mask input;
  - HueShiftOFX: Inject into mask.a (from the Mask input, from Mask From Input, and without a
    mask), and Mask From Input by a channel of another layer of the input;
  - NoiseOFX: Mask Channel R, G or B of an RGB mask, whose channels differ, multiplies the noise
    by that channel, and None leaves it unmasked; Mask Channel A (its default) of an RGB mask,
    which has no alpha, fails the render (black, where a mask read as 0 would leave the Source);
  - a layer that an input loses. The plug-in keeps the option of that layer in its menus, as
    Natron 2.5 did, instead of the menu's default. A channel read from that layer fails the
    render (black). A CopyOFX To channel or Layer Copy Layer of it copies nothing. When the layer
    comes back, the option is used again. The cases cover CopyOFX's Copy, To, Mask From B and
    Layer Copy Layer menus, Shuffle 2 to 4, STMap and IDistort 2 and 3, Premult and Unpremult 2
    and 3, and VectorBlur. The latest versions are also tested with Natron's Backward
    motion-vector layer, which SupportExt has in its list of known layers. A CopyOFX To channel of
    that layer is never missing, since Natron adds the project's default layers to every node's
    output;
  - VectorBlur next to a Source offset inside the format (a Crop, with pixels of the format left of
    it and below it): the still black pixels of the format left of the Source and below it, and
    the cut of the segments at the format's edges;
  - DirBlur 2 Linear reads black outside of a Source smaller than the format;
  - PIKColor 3 (a PyPlug, which hostDemo cannot run), as changed in openfx-misc without a new
    PyPlug version: its Erode1 is ErodeBlur 5 and its FilterErode1 and FilterErode2 are
    FilterErodeCImg; on a blue screen, Erode 2 keeps the screen and its full matte in the image's
    corners (ErodeBlur 4 eroded the matte from the image's borders); Patch Black 1 fills the black
    hole that a subject leaves in the clean plate, as far as its centre;
  - PIKColor 3: the clean plate has the screen colour (mixed with a little of the subject's) up to
    the black centre of a disc's hole, also at its diagonal edge, where the blurred matte falls
    to a few 1e-8 before it reaches 0 (its Unpremult 3 divides there; Unpremult 2 left the colour
    undivided where the matte is at most FLT_EPSILON, 1.19e-7, a nearly black ring);
  - Shadertoy, a buffer that reads its image of the previous frame, rendered on the CPU: a counter
    over 20 frames, where each frame must have counted each frame before it once
    (`shadertoy_feedback`). `in_order`: one writer, for which Natron renders the frames in order.
    `writers_at_once`: four writers of the same node, each with a quarter of the frames, in one
    `App.render()`. `frames_at_once`: the buffer also reads an input, and Natron renders several
    frames of one writer at once. openfx-misc's own tests render one frame at a time. How many
    frames Natron renders at once depends on the computer, and the cases don't check it (up to 4
    and 10 on a Mac with many cores).

A case that a known Natron bug breaks is a strict expected failure on a Natron that has the bug,
found by a probe of the behaviour, and a plain test otherwise: `functional/channels_fresh` before
Natron's fix of 2026-12-03 (https://github.com/NatronGitHub/Natron/pull/2320).

The driver:

- `run_tests.sh`: checks the plug-in directories and runs the pytest suite.
- `natronlib.py`: the helpers of the cases, and the list of all the cases.
- `natronrun.py`: the `-t` script; it runs the case named by `$NATRON_MISC_CASE` and exits with 0
  (pass), 77 (skip), 78 (an expected failure) or 1 (fail).
- `test_natron.py`, `conftest.py`, `pytest.ini`: the pytest suite, one NatronRenderer process per
  case (pytest collects only `test_natron.py`: the GUI tests import Natron's GUI test module).
- `run_tests.sh` then runs each GUI test with `Natron --test`, after it fetches `natrontest.py` and
  `natronheadless.py` from Natron's `Tests/gui` at `NATRON_COMMIT` (default `RB-2.6`), as
  openfx-gmic's suite does.

## Running

```sh
NATRON_BIN_DIR=/path/to/natron OFX_PLUGIN_PATH=/path/to/natron/Plugins/OFX/Natron \
  plugins/openfx-misc/run_tests.sh [-k Clamp]
```

- `NATRON_BIN_DIR`: the directory of the `NatronRenderer` and `Natron` launchers of a Natron
  RB-2.6 (2.6 or later), e.g. the extracted `Natron-RB-2.6-Linux-x86_64.tar.xz` of Natron's
  `natron_testing` pre-release, `Natron.app/Contents/MacOS` on macOS, or a Natron build.
- `OFX_PLUGIN_PATH`: the plug-in directories (colon-separated). Exactly one of them holds a
  `Misc.ofx.bundle` and exactly one a `CImg.ofx.bundle`, the plug-ins under test; the script fails
  if there is none or more than one. For the plug-ins bundled with Natron, give its
  `Plugins/OFX/Natron` directory (`Natron.app/Contents/Plugins/OFX/Natron` on macOS); for an
  openfx-misc build, its install's `OFX/Plugins` (`cmake --install build --prefix PREFIX`). Natron
  gets only these directories: it runs with its default settings (not yours), with its "Enable
  default OpenFX plugins location" and "Use bundled plug-ins" preferences off
  (`--setting useStdOFXPluginsLocation=False --setting useBundledPlugins=False`), so that no other
  copy of the plug-ins is loaded. The `shadertoy_feedback` cases also need openfx-io's
  `IO.ofx.bundle` in one of these directories, and a `Shadertoy.ofx.bundle` built with OSMesa:
  Natron's packages have both; for an openfx-misc build, configure it with `-DUSE_OSMESA=ON`, and
  add a directory that holds only an `IO.ofx.bundle`.
- `NATRON_TEST_WRAPPER`: a command to run NatronRenderer and Natron with, e.g. a debugger script
  that prints a backtrace on a crash: an absolute or relative path, or a name on `PATH`.
- `OUT` (default `./natron-tests`): pytest's temporary directories, Natron's caches, the log
  (`log.txt`), the last line of pytest's report followed by a `<test>: PASS|FAIL|SKIP, <n> s` line
  per GUI test (`summary.txt`), and a directory per GUI test with its log. The cases run in
  `pytest/natron-work` (with pytest-xdist, one per worker under `pytest/popen-gw<N>/`), and each
  GUI test in its directory: a Debug build of the plug-ins writes its OFX log (`ofxPluginLog.txt`,
  appended to by each case) there, never into the source tree. Release builds write none.
- `TEST_TIMEOUT`: seconds per case (a case takes 2 to 4 s) and per GUI test (about 20 s); when set,
  the same for both (defaults: 60 per case, 600 per GUI test). One that takes longer is stopped with
  SIGTERM.
- `PYTEST` (default `python3 -m pytest`): the pytest command. Arguments go to pytest, and select
  cases only: the GUI tests all run, unless `GUI_TESTS=0`.
- `GUI_TESTS=0`: no GUI tests. They need a display (on Linux, run the script under `xvfb-run`);
  without one, or without `Natron`, a GUI test is skipped, and with `NATRON_TESTS_NO_SKIP=1` (as in
  Natron's package workflows) the skip is a failure.
- `NATRON_COMMIT` (default `RB-2.6`): the Natron commit whose `Tests/gui` helpers the GUI tests use.

A case whose plug-in Natron does not load fails, because `run_tests.sh` passes `--no-skip`. The
`shadertoy_feedback` cases also fail on a Shadertoy built without OSMesa, or older than
https://github.com/NatronGitHub/openfx-misc/pull/900. When pytest runs without `--no-skip`, all of
these are skipped. Without
`NatronRenderer`, the script exits with status 77 (skipped). Test ids are the case names, e.g.
`regression/premult_restored/net.sf.openfx.Quantize`.

pytest can also run the suite directly, `pytest plugins/openfx-misc --natron=NATRONRENDERER
--ofx-plugin-path=DIRS [--no-skip]` (the `=` form, since pytest 8 reads a spaced value as a test
path; `--natron` defaults to `$NATRON_RENDERER`, and `--ofx-plugin-path` to `$OFX_PLUGIN_PATH`;
without them, every test is skipped), and so can one case by hand:

    NATRON_MISC_CASE=functional/hue_keyer_amount OFX_PLUGIN_PATH=DIRS \
      NatronRenderer --no-settings --setting useStdOFXPluginsLocation=False \
      --setting useBundledPlugins=False -t plugins/openfx-misc/natronrun.py < /dev/null

## When to run them

Natron's package and weekly workflows run these tests after the `integration/` suite, on each
package's Natron and the plug-ins bundled with it (Natron's `tools/utils/run_plugin_suites.sh` runs
every `plugins/*/run_tests.sh`), and a failing case fails the package. Natron's packages build
openfx-misc's `master`, so each package tests the openfx-misc fixes merged before it was built.

openfx-misc's own CI doesn't run these tests. A plug-in fix that needs a test in Natron gets its
case here in a Natron-Tests pull request of its own, linked from the fix's pull request. The case
lands only after the fix is on openfx-misc's `master`, so that the next package passes it; it is
never marked as an expected failure because its fix is not packaged yet. Before the fix is pushed,
the case is run locally against the fix's build, once without the fix (it fails) and once with it
(it passes), and both results go in the fix's final review. With an openfx-misc build installed by
`cmake --install build --prefix PREFIX` (its `PREFIX/OFX/Plugins` holds the one `Misc.ofx.bundle`
and the one `CImg.ofx.bundle` that the script needs):

```sh
NATRON_BIN_DIR=/path/to/natron OFX_PLUGIN_PATH=PREFIX/OFX/Plugins \
  plugins/openfx-misc/run_tests.sh -k <case or plug-in>
```

Natron loads no other copy of the plug-ins (its bundled ones and the default OpenFX locations are
off), so a Natron package whose bundled openfx-misc is older still tests the build given.
