# The references of TestExtendEdgesParity

`record.py` makes `integration/TestExtendEdgesParity/references.json` from that test's `scenes.json`: the reference
host's Transform or CornerPin2D of each scene, with Black Outside off, of the same 100 x 100 ramp source, sampled at
the pixel centres of the scenes' window (red, green and alpha). The comparison with Natron is in the test (see its
README), which runs in CI without the reference host.

From the root of the repository, with the SupportExt submodule checked out:

    REFHOST_RUN=~/ff9/nuke-run.sh python3 parity/nuke/extend_edges/record.py WORKDIR

The reference host runs through `$REFHOST_RUN`, with the interface of SupportExt's `parity/refhost.py` (see
`../pikcolor/README.md`); WORKDIR gets the script and the log, and the default wrapper accepts only a WORKDIR under
`/tmp/ff9`. Recorded with the reference host version 17.1v3 (non-commercial), in one process (the scenes share their
nodes). A new or changed scene needs its references recorded again.
