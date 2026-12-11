# Parity tests

Parity tests render the same scene in Natron, or with an OpenFX plug-in in a plug-in host, and in a
reference host, and compare the pixels. The tests here run the reference host, so they run locally,
not in CI.

Parity checks that compare with renders stored from the reference host need no reference host, and
stay in `integration/` with the other render tests, where CI runs them: `TestRotoParity` and
`TestRotoPaintParity`.

## Layout

- `common/`: the tools that every parity suite shares.
  - `ntpdump.py`, `natron_dump.py`: dump a Natron project (from the `.ntp` file, and as Natron
    loads it) to JSON.
  - `make_nk.py`: converts the dump into a reference-host script, node by node, with its mapping
    table; `test_make_nk.py` tests it.
  - `node_diff.py`: renders a project in Natron and its reference-host version node by node, and
    compares each node's output.
  - `make_tiles.py`, `TiledRead.gizmo`: cut an image larger than the reference host's
    non-commercial limit into tiles, and read them back in place.
  - `ref_ocio.py`: writes the copy of Natron's OCIO configuration that the reference host reads.
  - `noise_quantiles.py`: measures the histograms of SeNoise and of the reference host's Noise,
    for the `SENOISE_QUANTILES` table of `make_nk.py`.
- `nuke/<repository>/`: the parity tests of one repository (`Natron`, `openfx-misc`, `openfx-io`,
  ...) against Nuke.
- `resolve/<repository>/`: the parity tests of one repository against DaVinci Resolve.

The reference-host versions of the integration projects (`integration/BayMax/reference-host/`,
`integration/Spaceship/reference-host/`) stay with their projects and use the tools of `common/`.

## Rules

- **The node the menu creates.** On the side under test (Natron, or the plug-in host), each case
  uses the node that the node menu creates for the plug-in (its current version, with its default
  parameters), not an older version kept for old projects, so that the test checks what users get.
  On the reference host's side, it uses the node of the same name that its own menu creates.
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

Each suite's README says how to run it, which reference-host version it was measured with, and its
standard tolerance.
