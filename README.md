# Natron-Tests

Test data and scripts for [Natron](https://github.com/NatronGitHub/Natron) and its OpenFX plug-ins, in three suites:

- [`integration/`](integration/README.md): the render tests of Natron. Each test renders a Natron
  project with NatronRenderer and compares the frames with its reference images; `runTests.sh` runs
  them, and `known_failures/` lists the tests that are expected to fail. Natron's package, weekly and
  release workflows run this suite on every package.
- [`parity/`](parity/README.md): the parity tests that run through Natron, Natron's own and the
  OpenFX plug-ins' alike, which render the same scene in Natron and in a reference host, and compare
  the pixels: `parity/nuke/` and `parity/resolve/`, one directory per reference host, and
  `parity/natron/`, the Natron layer of the tools (reading Natron projects, converting Natron's
  built-in nodes, rendering with NatronRenderer). The OpenFX plug-in repositories keep only the
  parity tests that run without Natron (on the reference host, hostDemo or the Python host). The
  Natron-independent tools (the reference-host script writer and the OFX converters, the reference
  side of a node-by-node comparison, tiles for large images, the OCIO copy) are in
  openfx-supportext's `parity/` directory, which this repository has as its `SupportExt` submodule
  (`git submodule update --init SupportExt`; the integration suite doesn't need it): Natron-Tests
  depends on SupportExt, never the reverse. These tests run the reference host, so they run
  locally, not in CI; the parity checks that compare with stored reference-host renders
  (`TestRotoParity`, `TestRotoPaintParity`, `TestSingleChannelParity`,
  `TestExtendEdgesParity`) stay in `integration/`, where CI runs them.
- `plugins/<repository>/`: the tests of an OpenFX plug-in repository's plug-ins that run in
  Natron (NatronRenderer or Natron, Natron's Python API, `.ntp` projects), for what a minimal
  OpenFX host can't test (viewer interacts, undo, dynamic choices, project loads, layers):
  [`plugins/openfx-arena/`](plugins/openfx-arena/README.md) for what openfx-arena's plug-ins need
  from the package (ReadPDF's poppler-data),
  [`plugins/openfx-gmic/`](plugins/openfx-gmic/README.md) for the G'MIC plug-in,
  [`plugins/openfx-io/`](plugins/openfx-io/README.md) for openfx-io's readers and writers, and
  [`plugins/openfx-misc/`](plugins/openfx-misc/README.md) for openfx-misc's plug-ins. The plug-in
  repositories' CI doesn't run them: Natron's package and weekly workflows run every
  `plugins/*/run_tests.sh` after the integration suite, on each package's Natron and the plug-ins
  bundled with it, and a failure or a skipped test fails the package. A plug-in change that needs
  one of these tests is checked locally: its suite runs against a Natron and the plug-in built from
  the change, with and without the fix.

Run the integration suite from its directory:

    cd integration
    ./runTests.sh /absolute/path/to/NatronRenderer

Natron branches older than this layout (Natron 2.5 and earlier, and any branch whose workflows run
`runTests.sh` from the repository root) check out the tag `pre-reorg`, the last commit with the old
layout.

Each `plugins/<repository>/run_tests.sh` takes, from the environment, `NATRON_BIN_DIR` (the
directory of `Natron` and `NatronRenderer`, `Natron.exe` and `NatronRenderer.exe` on Windows),
`OFX_PLUGIN_PATH` (colon-separated directories, which hold the plug-ins under test; Natron loads no
other OpenFX plug-ins), `NATRON_COMMIT` (the Natron commit whose `Tests/gui` helpers it uses),
`NATRON_TESTS_NO_SKIP=1` (a skipped test fails; openfx-misc's suite always fails a skipped test),
`OUT` (its work directory, where it writes `summary.txt`, its results), `TEST_TIMEOUT` (seconds per
test) and `KNOWN_FAILURES_ARCH` (the architecture of the Natron under test, `arm64` or `x86_64`, for
a suite's `known_failures/`, which has the format and the platform, architecture and optional macOS
version lists of `integration/known_failures/`; `plugins/known_failures.sh` reads them). It exits
with status 0 when every test passed or failed as listed, 77 when nothing could run (no Natron in
`NATRON_BIN_DIR`, or every test skipped), and another non-zero status (1, or pytest's) when a test
failed (or skipped, with `NATRON_TESTS_NO_SKIP=1`), a listed test passed, or the plug-in under test
is missing. It may count only on bash, the POSIX tools, `timeout` (with `-s` and `-k`; on macOS, the
one that Natron's scripts provide), `curl` and `tar`, on Linux, macOS and Windows (Git Bash), and on
two Pythons: the one bundled with Natron, which runs the tests (`NatronRenderer -t`, `Natron
--test`), and the one that `PYTEST` names (default `python3 -m pytest`), for a suite that pytest
drives; Natron's workflows provide pytest: in the system `python3` on Linux, and in a virtual
environment that `PYTEST` names on macOS and Windows. The GUI tests get a display (`xvfb-run` on
Linux), but no OpenGL on the Windows runners of Natron's workflows, where they may skip. Natron's
`tools/utils/run_plugin_suites.sh` runs them all on a package.

See each suite's README for its requirements, its options and how to add a test.
