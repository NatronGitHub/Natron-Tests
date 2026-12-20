# openfx-gmic tests in Natron

**TL;DR:** these tests check, in Natron, what the G'MIC OpenFX plug-in
([openfx-gmic](https://github.com/NatronGitHub/openfx-gmic)) does that a minimal OpenFX host can't
show: its point handles in the viewer, the parameters that a filter's status shows or hides, the
G'MIC-Qt faves, the Output Layer "Frame" result cache, and the projects that use renamed filters.
Run them with `plugins/openfx-gmic/run_tests.sh`, given a Natron and the plug-in under test.

The G'MIC plug-in turns each G'MIC filter into an OpenFX effect. Its own repository tests it with
openfx's small host (hostDemo), which renders and describes the plug-ins but has no viewer, no
undo and no dynamic choices. The tests here drive a real Natron: the GUI tests (`test_*.py`) run
`Natron --test`, which sends synthetic pen and key events to the viewer and reads its pixels; the
headless tests (`headless_*.py`) run `NatronRenderer -t`. openfx-gmic's CI doesn't run them:
Natron's package and weekly workflows do, on each package's bundled G'MIC plug-in, with
`OFX_PLUGIN_PATH` set to its `Plugins/OFX/Natron` directory. A change to the plug-in that needs one
of these tests runs them locally, on the plug-in built from the change, with and without the fix.

This document lists the tests, then says how to run them and what they need, then gives a few
notes for writing new ones.

## The tests

The tests of a contract are in `functional/`, those of one past bug in `regression/`. A test's user
filter file (`.gmic`) and G'MIC-Qt faves file (`.json`) sit next to it, and `run_tests.sh` gives
them to the plug-in as `gmic_ofx.gmic` and `gmic_qt_faves.json`.

- `functional/test_gmic_point_*.py`: the point handles of the viewer, which stand for a filter's
  `point()` parameters: their colours, a drag (rendered during it), undo, a drop on the default
  value, a press off the handle's centre and a click without a drag (the centre goes under the pen,
  as G'MIC-Qt's keypoints do), removable points, and a sequence generator's points at its Input
  Frame (on the user filter file `test_gmic_point_input_frame.gmic`).
- `functional/headless_gmic_status_visibility.py`: the parameter visibilities and values that a
  preview command's status sets after an edit, on the filter of
  `headless_gmic_status_visibility.gmic`.
- `functional/headless_gmic_faves.py`: G'MIC-Qt's faves in the Fave choice: the options that each
  new node reads again (Natron's dynamic choices), a pick's values and its reset, and the
  visibilities of the status run after it, with `headless_gmic_faves.gmic` and
  `headless_gmic_faves.json`.
- `regression/headless_gmic_frame_cache.py`: with Output Layer "Frame", the results of the layer
  inputs stay at their place: a layer moved between two frames, its pixels the same, makes the
  filter run again; on the filter of `headless_gmic_frame_cache.gmic`, rendered through a DiskCache
  node.
- `regression/headless_gmic_renamed_ids.py`: a project saved with the identifier that an earlier
  G'MIC release gave a renamed filter (Flip & Rotate Blocs, as Natron 2.5 saved it, version 1.0)
  loads, with a node of that identifier and its saved value: the plug-in registers the old
  identifiers as hidden plug-ins of the renamed filters. The test saves the project with the new
  identifier, then writes the old one and the old version into it.

`gmictest.py` holds the helpers of the GUI tests. They also use Natron's `Tests/gui/natrontest.py`
and `natronheadless.py` (see Natron's `Documentation/source/devel/guitesting.rst`), which
`run_tests.sh` fetches at the Natron commit under test, `NATRON_COMMIT`.

## Running

```sh
NATRON_BIN_DIR=/path/to/natron OFX_PLUGIN_PATH=/path/to/gmic/OFX/Plugins:/path/to/openfx-misc \
  NATRON_COMMIT=<Natron commit> plugins/openfx-gmic/run_tests.sh [test.py ...]
```

- `NATRON_BIN_DIR`: the directory of the `Natron` and `NatronRenderer` launchers, e.g. the extracted
  `Natron-RB-2.6-Linux-x86_64.tar.xz` of Natron's `natron_testing` pre-release, or a Natron build
  with symbolic links to them; on Windows, `Natron.exe` and `NatronRenderer.exe` (the `bin`
  folder of the portable zip), with the script run by Git Bash and `OFX_PLUGIN_PATH` given as
  POSIX paths (`/c/...`).
- `OFX_PLUGIN_PATH`: the plug-in directories (colon-separated). Exactly one of them holds a
  `GMICn.ofx.bundle`, the plug-in under test; the script fails if there is none or more than one.
  One of them must also hold a generator for the tests' source, openfx-misc's Constant (preferred)
  or Natron's test generator (`Tests/OfxTestPlugin`); without one, the tests are skipped. A Natron
  package's `Plugins/OFX/Natron` holds both the G'MIC plug-in and openfx-misc. Natron gets only
  these directories. It runs with its default settings (not yours), `--setting
  useStdOFXPluginsLocation=False` (its "Enable default OpenFX plugins location" preference off), so
  that it skips the plug-ins of the default OpenFX locations (`/usr/OFX/Plugins`,
  `/Library/OFX/Plugins`, `Common Files\OFX\Plugins`, and `/usr/OFX/Natron`, `/usr/OFX/Nuke` and
  their equivalents), and `--setting useBundledPlugins=False` (its "Use bundled plug-ins" preference
  off), so that it skips the plug-ins bundled with it (its `Plugins/OFX/Natron`, with the G'MIC
  plug-in of a Natron release): an openfx-misc installed or bundled there is not used, give its
  directory here.
- `NATRON_TEST_WRAPPER`: a command to run Natron and NatronRenderer with (e.g. a debugger script).
- `NATRON_TESTS_NO_SKIP=1`: a skipped test is a failure (CI sets it).
- `KNOWN_FAILURES_ARCH` (`arm64` or `x86_64`): the architecture of the Natron under test, which
  picks a list of `known_failures/`, if the shell's isn't the same (an x86_64 Natron under Rosetta,
  or Git Bash on Windows ARM64).
- `OUT` (default `./natron-tests`): one directory per test, with its log (`log.txt`), screenshots and
  user filter file; Natron's caches go there too.

Each test prints PASS, FAIL or SKIP; a test listed in `known_failures/` (see its README) prints
KNOWN FAIL instead of FAIL, which doesn't fail the run, and UNEXPECTED PASS instead of PASS, which
does. The GUI tests need a display with OpenGL: on Linux, run
`run_tests.sh` under `xvfb-run -a -s "-screen 0 1920x1200x24"` (Mesa llvmpipe works). Without
`NatronRenderer`, the script exits with status 77 (skipped); without a display, the GUI tests are
skipped. A missing G'MIC plug-in fails the tests.

Natron's package workflows (`linux_packages.yml`, `macos_dmg_tests.yml`, `build_installer.yml`)
run them on every weekly run, release and manual dispatch, after the integration suite, through
Natron's `tools/utils/run_plugin_suites.sh`: on each package's Natron, with only its bundled
plug-ins (`Plugins/OFX/Natron`, which has openfx-misc's Constant too) in `OFX_PLUGIN_PATH`, under
`xvfb-run` on Linux, and with `NATRON_TESTS_NO_SKIP=1`, except on Windows: its runners have no
OpenGL that Natron's viewer can use (not even with the zip's `bin/mesa/opengl32.dll`), so there the
GUI tests skip, and skips are allowed.

## Writing tests

- `gmictest.make_source()` sets a 960x540 project format by default (`gmictest.FORMAT`): G'MIC's
  renders, and the plug-in's measure of a result's size (which gives up after 10 s and keeps Source's
  size), stay quick on a CI runner. Offsets in the tests are in its canvas units. A test whose filter
  is slow on a larger Source (an upscaled one), or whose result size the plug-in measures at each new
  parameter value, passes a smaller format, `make_source(app, fmt)`, where `fmt` is a
  `(name, width, height)` tuple like `FORMAT` (with even sizes if the 50 % point must fall on a
  canvas pixel), and uses as few pen motions as it needs, as `test_gmic_point_drop_on_default.py`
  does.
- The pen events have integer widget coordinates: for an exact pen motion, press and release on
  widget pixels (`gmictest.nearest_widget_pixel`), as `test_gmic_point_click.py` does; for a
  drop exactly on a given value, also set the viewer's zoom to 1 and centre it on the target
  (`setCenter`), as `test_gmic_point_drop_on_default.py` does.
- `Double2DParam.getDefaultValue()` returns normalised values for the point parameters: compare with
  canvas coordinates computed from the project's format.
- To write an image, select WritePFM (`fr.inria.openfx.WritePFM`) rather than a Write node: for
  `.pfm`, Write picks WriteOIIO, which rotates the rows of PFM images over about 64 MiB
  (https://github.com/NatronGitHub/openfx-io/issues/476). Or keep the outputs small.
