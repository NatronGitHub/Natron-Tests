# openfx-io tests in Natron

**TL;DR:** these tests check, in Natron, what openfx-io's reader and writer plug-ins
([openfx-io](https://github.com/NatronGitHub/openfx-io)) do in a real render to disk or a project
load that a minimal OpenFX host can't show. The first one renders an image sequence and a movie
with `NatronRenderer --render-scale` and checks which files each render writes, and what; the
second loads a project whose Reads were set while their files were missing, and checks what the
readers guess once the files are there. Run them with `plugins/openfx-io/run_tests.sh`, given a
Natron and the plug-in under test.

openfx-io's own CI tests its plug-ins with openfx's small host (hostDemo), which renders single
frames but has no project, no command line and no render to disk of a Write node. The tests here
run a real NatronRenderer: each test is a headless script (`headless_*.py`, run with
`NatronRenderer -t`) that builds a project, saves it, and may start other NatronRenderer processes
on it, as a user does from the command line. openfx-io's CI doesn't run them: Natron's package and
weekly workflows do, on each package's bundled IO.ofx.bundle, with `OFX_PLUGIN_PATH` set to its
`Plugins/OFX/Natron` directory. A change to the plug-in that needs one of these tests runs them
locally, on the plug-in built from the change, with and without the fix.

This document lists the tests, then says how to run them and what they need, then gives a few
notes for writing new ones.

## The tests

The tests of a contract are in `functional/`, those of one past bug in `regression/`.

- `functional/headless_io_render_scale.py`: the writers at a render scale. A project has an image
  sequence writer (WritePFM) and a movie writer (WriteFFmpeg), both fed by a 200x120 horizontal
  ramp that ReadPFM reads, and each writer has a File and a Proxy File, for its Proxy Scale 0.5.
  The test renders frames 1 to 3 of the project with `NatronRenderer -w` four times, and `-w`
  replaces the project's Files, which are never written:
  - without `--render-scale`: the Files given with `-w` are 200x120, and no Proxy File is
    written;
  - with `--render-scale 0.5` and `--proxy-file`: the Proxy Files given on the command line are
    100x60, and neither the Files nor the project's Proxy Files are written;
  - with `--render-scale 0.5` alone: the project's Proxy Files are 100x60, and the Files are not
    written;
  - with `--render-scale 0.25`: Natron never sets a writer's Proxy Scale, so the writers refuse a
    scale other than 0.5. The render fails, with exit status 1 and the writers' message, and
    writes nothing.

  The test reads back the size of every frame of the sequence, and the first and last columns of
  its ramp, which tell a downscaled image from a crop. For the movie, it reads the region of
  definition that ReadFFmpeg gives its frame 1, and its frame range, 1 to 3.

- `regression/headless_io_read_late_colorspace.py`: a Read whose file is missing when its File is
  set, as in a project saved before its footage is downloaded. The reader can't guess the File
  Colorspace, the premultiplication or the components then, and keeps its defaults (the
  scene_linear role for ReadOIIO). The test saves a project with such Reads, writes the files and
  loads the project:
  - a Read of a JPEG file gets the File Colorspace and the Output Components of a Read created on
    that file;
  - a Read whose File Colorspace the user picked while the file was missing keeps it;
  - a Read of a JPEG sequence (`seq.####.jpg`, frames 1001 to 1003), whose frame range was 1..1,
    gets the frame range of a Read created on the sequence, the Starting Time at its first frame,
    and the guessed File Colorspace.

The tests use Natron's `Tests/gui/natronheadless.py` (see Natron's
`Documentation/source/devel/guitesting.rst`), which `run_tests.sh` fetches at the Natron commit
under test, `NATRON_COMMIT`.

## Running

```sh
NATRON_BIN_DIR=/path/to/natron OFX_PLUGIN_PATH=/path/to/openfx-io/Plugins \
  OCIO=/path/to/config.ocio NATRON_COMMIT=<Natron commit> plugins/openfx-io/run_tests.sh [test.py ...]
```

- `NATRON_BIN_DIR`: the directory of the `NatronRenderer` launcher, e.g. the `bin` directory of an
  extracted Natron package.
- `OFX_PLUGIN_PATH`: colon-separated directories, exactly one of which holds an `IO.ofx.bundle`,
  the plug-in under test. Natron loads no other OpenFX plug-ins: not its bundled ones, nor those
  of the default OpenFX locations, nor the user's settings.
- `OCIO`: an OpenColorIO configuration, which openfx-io's writers need. A test whose render fails
  without one is skipped, with that reason.
- The other variables (`NATRON_COMMIT`, `NATRON_TEST_WRAPPER`, `OUT`, `TEST_TIMEOUT`,
  `NATRON_TESTS_NO_SKIP`, `KNOWN_FAILURES_ARCH`) are those of the other suites: see the comment at
  the top of `plugins/run_headless_suite.sh`, the runner that this suite's `run_tests.sh` and
  the openfx-arena suite's share, and Natron-Tests' `README.md`.

A test whose plug-ins are not in `OFX_PLUGIN_PATH` is skipped, and says which ones are missing;
with `NATRON_TESTS_NO_SKIP=1`, as in Natron's workflows, a skipped test fails. Each test's log,
the files it rendered and its project are in `$OUT/<test>/`, and the results in `$OUT/summary.txt`.
The tests listed in `known_failures/` (see its `README.md`) are expected to fail.

## Writing a test

A test is a `headless_<name>.py` script that defines `main(app)` and ends with
`natronheadless.run(main)`: it passes if `main` returns, is skipped if it raises
`natronheadless.Skipped` (a plug-in it needs is missing, say which), and fails otherwise. It works
in the directory that `IO_TEST_OUT` names, and starts NatronRenderer, when it needs a render from
the command line, from `NATRON_RENDERER`, with the same `--no-settings` and `--setting` options as
`run_tests.sh`, so that the child process loads the same plug-ins, and under `NATRON_TEST_WRAPPER`
if it is set, as the test itself runs.
