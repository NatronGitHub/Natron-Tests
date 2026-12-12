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
  (`TestRotoParity`, `TestRotoPaintParity`) stay in `integration/`, where CI runs them.
- `plugins/<repository>/`: tests of a plug-in repository's plug-ins in Natron, for what a minimal
  OpenFX host can't test (viewer interacts, undo, dynamic choices, project loads, layers). Each has
  its own `run_tests.sh`, given a Natron and the plug-ins under test:
  [`plugins/openfx-gmic/`](plugins/openfx-gmic/README.md) for the G'MIC plug-in, which
  openfx-gmic's CI runs on the plug-in it has just built, and
  [`plugins/openfx-misc/`](plugins/openfx-misc/README.md) for openfx-misc's plug-ins, which run on
  the plug-ins bundled with Natron.

Run the integration suite from its directory:

    cd integration
    ./runTests.sh /absolute/path/to/NatronRenderer

Natron branches older than this layout (Natron 2.5 and earlier, and any branch whose workflows run
`runTests.sh` from the repository root) check out the tag `pre-reorg`, the last commit with the old
layout.

See each suite's README for its requirements, its options and how to add a test.
