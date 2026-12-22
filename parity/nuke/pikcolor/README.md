# PIKColor against IBKColourV3

`pikcolor_parity.py` compares openfx-misc's PIKColor, rendered by NatronRenderer, with Nuke's
IBKColourV3 on the same synthetic plate: a 128x96 blue screen (0.1, 0.2, 0.7) with three
hard-edged discs (radii 4, 9 and 24 pixels) of a skin colour (0.8, 0.55, 0.45). It runs eight
configurations: the defaults; Erode 0.5, 2 and 4.5; Patch Black 1, with and without Filter; Patch
Black 2.5 with Erode 1.5; and Size 4 with Patch Black 3. For each one, it prints the largest colour
and alpha differences inside and outside the discs, and the number of pixels past the tolerance.

From the root of the repository, with the SupportExt submodule checked out:

    REFHOST_RUN=~/ff9/nuke-run.sh python3 parity/nuke/pikcolor/pikcolor_parity.py \
      NATRON_RENDERER OFX_PLUGIN_PATH WORKDIR

OFX_PLUGIN_PATH holds the openfx-misc Misc and CImg bundles under test, plus an IO bundle (for
ReadPFM and WritePFM). The reference host runs through `$REFHOST_RUN`, with the interface of
SupportExt's `parity/refhost.py` (the same as `../roto/README.md`'s wrapper): `WRAPPER SCRIPT LOG`
runs the reference host's Python mode on `SCRIPT`, headless, in safe mode, with an empty home
directory, `/dev/null` as its input and a timeout, and writes its output to `LOG`; the script
prints `DONE` at its end, which `refhost.run_checked()` checks. The script and the log are in
WORKDIR, which the default wrapper accepts only under `/tmp/ff9`. NATRON_WRAPPER, if set, is a
command that runs NatronRenderer (for example a debugger script). A new run removes the renders
and the log of an earlier run in the same WORKDIR.

Measured with Nuke 17.1v3 NC and Natron 2.6. The standard tolerance is 1e-3, for the colour and
the alpha, and a NaN in any channel fails. The script exits with status 1 when a check fails, and
2 on a usage error.

One difference is known. With Erode 0.5, the alpha at the edge of the eroded matte differs by up
to 0.00197, over 172 pixels outside the discs: ErodeBlur's thresholds at radii up to 1 pixel,
documented in openfx-misc's `tests/nuke/cases/ErodeBlur.py` and tracked by
https://github.com/NatronGitHub/openfx-misc/issues/543. Its strict check at 1e-3 is an expected
failure, which fails the run once it passes, and its twin allows 175 pixels past 1e-3, each within
0.0021.

With PIKColor 3 and Unpremult 3 (https://github.com/NatronGitHub/openfx-misc/issues/678), the
colour agrees within 6e-7 in every configuration, inside and outside the discs, and the alpha
within 6e-6 apart from that known difference. Before that change, Unpremult 2 left a ring of
nearly black pixels at the edge of the largest disc's hole, where the blurred matte is at most
FLT_EPSILON, and the script fails in seven of the eight configurations:

- without Patch Black, the ring differs by 0.7 (the screen's blue), over 16 to 68 pixels;
- with Patch Black, the blur of the patch spreads the ring into the patched inside of the disc:
  0.034 over 316 pixels with Patch Black 1, 0.083 over 156 pixels with Filter off, and 0.022 over
  1044 pixels with Patch Black 2.5 and Erode 1.5;
- Size 4 with Patch Black 3 agrees even before that change.
