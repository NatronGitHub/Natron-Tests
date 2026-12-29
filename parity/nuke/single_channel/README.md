# The references of TestSingleChannelParity

`record.py` makes `integration/TestSingleChannelParity/references.json`, the reference host's renders of that test's
scenes: for the test's EXR files, one with only an `A` channel and one with only a `Y` channel, the channels of the
reference host's Read, and the RGBA of the Read and of a Merge "over" a Constant B = (0.3, 0.3, 0.3, 0.6), sampled
at every pixel centre. The comparison with Natron is in the test (see its README), which runs in CI without the
reference host.

From the root of the repository, with the SupportExt submodule checked out:

    REFHOST_RUN=~/ff9/nuke-run.sh python3 parity/nuke/single_channel/record.py WORKDIR

The reference host runs through `$REFHOST_RUN`, with the interface of SupportExt's `parity/refhost.py` (see
`../pikcolor/README.md`); WORKDIR gets the script and the log, and the default wrapper accepts only a WORKDIR under
`/tmp/ff9`. Recorded with the reference host version 17.1v3 (non-commercial). A new or changed scene needs its
references recorded again.
