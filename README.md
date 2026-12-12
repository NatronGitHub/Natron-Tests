# Natron-Tests

Test data and scripts for [Natron](https://github.com/NatronGitHub/Natron) and its OpenFX plug-ins, in three suites:

- [`integration/`](integration/README.md): the render tests of Natron. Each test renders a Natron
  project with NatronRenderer and compares the frames with its reference images; `runTests.sh` runs
  them, and `known_failures/` lists the tests that are expected to fail. Natron's package, weekly and
  release workflows run this suite on every package.
- [`parity/`](parity/README.md): parity tests, which render the same scene in Natron (or in a
  plug-in host) and in a reference host, and compare the pixels. `parity/common/` has the tools that
  every parity suite shares (converting a Natron project into a reference-host script, comparing node
  by node, cutting large images into tiles); `parity/nuke/<repository>/` and
  `parity/resolve/<repository>/` hold the tests of each repository against each reference host.
  These tests run the reference host, so they run locally, not in CI; the parity checks that
  compare with stored reference-host renders (`TestRotoParity`, `TestRotoPaintParity`) stay in
  `integration/`, where CI runs them.
- `plugins/<repository>/`: tests of a plug-in repository's plug-ins in Natron, for what a minimal
  OpenFX host can't test (viewer interacts, undo, dynamic choices). Each has its own `run_tests.sh`,
  run by the plug-in repository's CI on the plug-in it has just built:
  [`plugins/openfx-gmic/`](plugins/openfx-gmic/README.md) for the G'MIC plug-in.

Run the integration suite from its directory:

    cd integration
    ./runTests.sh /absolute/path/to/NatronRenderer

Natron branches older than this layout (Natron 2.5 and earlier, and any branch whose workflows run
`runTests.sh` from the repository root) check out the tag `pre-reorg`, the last commit with the old
layout.

See each suite's README for its requirements, its options and how to add a test.
