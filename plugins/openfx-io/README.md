# openfx-io tests in Natron

**TL;DR:** these tests check, in Natron, what openfx-io's reader and writer plug-ins
([openfx-io](https://github.com/NatronGitHub/openfx-io)) do in a real render to disk that a
minimal OpenFX host can't show. The first one renders an image sequence and a movie with
`NatronRenderer --render-scale` and checks the size of the files written. Run them with
`plugins/openfx-io/run_tests.sh`, given a Natron and the plug-in under test.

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

- `functional/headless_io_render_scale.py`: the writers at a render scale. A project with an image
  sequence writer (WritePNG, else WriteOIIO) and a movie writer (WriteFFmpeg), both fed by a
  200x120 image read by ReadPFM, is rendered for frames 1 to 3 by `NatronRenderer -w`, once
  without `--render-scale` and once with `--render-scale 0.5`. Without it, every file is 200x120;
  at 1/2, every frame of the sequence and the movie are 100x60. The test reads the sizes back from
  the PNG headers, and from the region of definition that ReadFFmpeg gives the movie.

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
  the top of `run_tests.sh` and Natron-Tests' `README.md`.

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
