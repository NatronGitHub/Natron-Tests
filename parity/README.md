# Parity tests

Parity tests render the same scene in Natron and in a reference host (Nuke, DaVinci Resolve), and
compare the pixels. This directory holds every parity test that runs through Natron (it renders
with NatronRenderer or reads a `.ntp` project), Natron's own and the OpenFX plug-ins' alike, and the
Natron tools that they use. The plug-in repositories (openfx-misc, openfx-io, openfx-arena,
openfx-gmic, ...) keep only the parity tests that run without Natron, on the reference host itself
or on the small OpenFX hosts (hostDemo, the Python host), so that a plug-in change and the update
of those tests land in one pull request, and plug-in code never depends on Natron or on this
repository. The tests here run the reference host, so they run locally, not in CI.

Parity checks that compare with renders stored from the reference host need no reference host, and
stay in `integration/` with the other render tests, where CI runs them: `TestRotoParity`,
`TestRotoPaintParity`, `TestSingleChannelParity` and `TestExtendEdgesParity`.

## Layout

- `natron/`: the Natron layer of the parity tools, the code that reads Natron projects or runs
  Natron.
  - `ntpdump.py`, `natron_dump.py`: dump a Natron project (from the `.ntp` file, and as Natron
    loads it, inside NatronRenderer) to JSON.
  - `make_nk.py`: converts the dump into a reference-host script, node by node, with its mapping
    table. It reads the dumps, converts Natron's built-in nodes (Read, Roto, Group, Dot, ...), and
    gives SupportExt's `nk.py`, which writes the script and converts the OFX plug-ins, the
    context that `nk.py` reads the parameters through. `test_make_nk.py` tests the Natron side
    (`python3 -I parity/natron/test_make_nk.py`).
  - `node_diff.py`: renders a project in Natron node by node, and has SupportExt's
    `refhost_diff.py` render its reference-host version and compare each node's output.
    `test_node_diff.py` tests the copy of the project that it renders
    (`python3 -I parity/natron/test_node_diff.py`).
  - `natron_ocio.py`: finds Natron's OCIO configuration (`--config`, `$OCIO`, or the one bundled
    with the Natron of `--natron-renderer`) and writes the copy that the reference host reads.
  - `supportext.py`: finds the Natron-independent tools in the `SupportExt` submodule.
- `nuke/`: the parity tests against Nuke that run through Natron.
- `resolve/`: the parity tests against DaVinci Resolve that run through Natron.

The reference-host versions of the integration projects (`integration/BayMax/reference-host/`,
`integration/Spaceship/reference-host/`, and those of their Natron 2.6 versions,
`integration/BayMax26/reference-host/` and `integration/Spaceship26/reference-host/`) stay with
their projects and use the tools of `natron/`.

Each reference host has one directory, with no `Natron/` level below it: every test here runs
through Natron, so the reference host is the only thing that varies.

## The Natron-independent tools: the SupportExt submodule

The tools that don't need Natron are in
[openfx-supportext](https://github.com/NatronGitHub/openfx-supportext), in its `parity/` directory,
where the plug-in repositories use them too: the reference-host script writer and the converters
of the OFX plug-ins (`nk.py`, tested by `test_nk.py` in SupportExt's CI), the reference-host side
of a node-by-node comparison (`refhost_diff.py`), cutting images larger than the non-commercial
reference host's limit into tiles (`make_tiles.py`, `TiledRead.gizmo`), the reference host's copy
of an OCIO configuration (`ref_ocio.py`), and the histograms of SeNoise and of the reference
host's Noise (`noise_quantiles.py`). Its `parity/README.md` describes each tool and what it
needs.

The dependency goes one way: Natron-Tests depends on SupportExt, and SupportExt never depends on
Natron-Tests or on Natron. Code that reads `.ntp` projects, uses Natron's Python API or runs
NatronRenderer stays in `natron/`, and imports the SupportExt tools it needs.

This repository has SupportExt as a submodule, `SupportExt/`, pinned to the commit that its
reference-host scripts and mapping tables were made with, as each plug-in repository pins its own
SupportExt submodule. Check it out once before running a parity test:

    git submodule update --init SupportExt

A change to a SupportExt tool that changes a generated script or a measured difference bumps the
submodule in the same pull request as the regenerated files. The integration suite and CI don't
use the submodule, so a checkout without it (the default) runs `integration/runTests.sh` as before.

## Rules

- **The node the menu creates.** On Natron's side, each case uses the node that the node menu
  creates for the plug-in (its current version, with its default parameters), not an older version
  kept for old projects, so that the test checks what users get. On the reference host's side, it
  uses the node of the same name that its own menu creates.
- **A known difference is a strict expected failure, plus a passing twin.** A case that differs from
  the reference host, a defect of the reference host included, is a strict expected failure (xfail)
  at the standard tolerance of its suite, so that it fails as soon as it starts to match. It has a
  twin that passes, with a looser threshold, a count of the pixels allowed past the standard
  tolerance, or both, each set just above the largest deviation measured on the CI platforms, so
  that a difference that grows still fails; or the twin is a case on a region that leaves out the
  deviation. Only a case whose compared pixels all fail is a strict expected failure alone, and its
  note says that every pixel fails. A case that Natron can't set up, because it lacks the feature,
  has no twin either.
- **The latest major version only.** Parity tests cover the latest major version of each plug-in,
  not the obsolete ones.
- **A self-contained note per documented entry.** Each known difference has a note, next to its
  case, that says what differs, by how much (the measured deviation), why, and the issue that tracks
  it, without needing another file to be understood.
- **The reference host's features, not its bugs.** A plug-in never reproduces a reference-host
  defect, and parity tests compare with a tolerance that allows for rounding, never bit for bit.

The plug-in repositories' parity tests follow the same rules. Each suite's README says how to run
it, which reference-host version it was measured with, and its standard tolerance.
