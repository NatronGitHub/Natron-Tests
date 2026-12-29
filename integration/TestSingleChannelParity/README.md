# TestSingleChannelParity

How Natron reads an image that has a single channel, and merges it, against the reference compositing host.

- `alpha_only.exr`, `y_only.exr`: 16x16 float EXR files whose only channel is `A`, or `Y`, at 0.5 everywhere, made
  with OpenImageIO's oiiotool: `oiiotool --nosoftwareattrib --create 16x16 1 --chnames A --fill:color=0.5 0,0,16,16
  -d float --compression none -o alpha_only.exr` (and `--chnames Y` for `y_only.exr`).
- `references.json`: the reference host's renders of the scenes, recorded by
  `../../parity/nuke/single_channel/record.py` with the reference host version 17.1v3 (non-commercial): for each file,
  the channels of its Read, and the R, G, B and A of the Read and of a Merge "over" (A: the Read, B: a Constant (0.3,
  0.3, 0.3, 0.6)) at every pixel centre, rows from the bottom. A channel that the reference's image doesn't have
  samples as 0.
- `single_channel_parity.py`: run by `script.sh` with `NatronRenderer -t`; builds the same scenes in Natron (its Read,
  a new Merge over a Constant), renders the RGB and the alpha of the Read and of the Merge, and compares every pixel
  with the reference. The standard tolerance is 1e-5 for each channel; a NaN fails. It writes one result per case,
  `TestSingleChannelParity/<case> : PASS|FAIL`:
  - `<file>_components`: the components that Natron's Read gives the file, which match the reference's channels:
    Alpha for the `A` file (the reference's `rgba.alpha`), RGB for the `Y` file (`rgba.red`, `green`, `blue`, with Y
    in each);
  - `<file>_read`, `<file>_over`: the Read, and the Merge over B, against the reference.

The alpha-only file reads as (0, 0, 0, 0.5) in both hosts, and over B gives (0.15, 0.15, 0.15, 0.8): an alpha-only image
has black colour channels. A project with the Natron 2.5 Alpha to Color setting on gives (0.5, 0.5, 0.5, 0.5) instead,
by design, which this test doesn't cover: it uses a new project.

One difference is known, and decided: an RGB image is opaque in OpenFX, so the `Y` file has alpha 1 in Natron, and
alpha 0 in the reference host, which has no alpha channel for it. Its colour is the same, Y in R, G and B.

- `y_read` differs by 1 in the alpha of every pixel. It is a known failure (`../known_failures/common.txt`), and its
  twin, `y_read_bound`, compares the colour with the reference and checks that Natron's alpha is 1, so that the colour
  or the alpha changing fails.
- `y_over` follows from it: over B, Natron gives A, (0.5, 0.5, 0.5, 1), and the reference host (0.8, 0.8, 0.8, 0.6).
  Every pixel and channel differs (by 0.3 in the colour, 0.4 in the alpha), so it is a known failure with no twin.

Run it by hand: `SINGLE_CHANNEL_DIR=$PWD SINGLE_CHANNEL_OUT=/tmp/out NatronRenderer -t single_channel_parity.py`
(with OFX_PLUGIN_PATH set to openfx-io's and openfx-misc's plug-ins): `/tmp/out` gets the renders (PFM) and
`measures.json`, and `result.txt` in the current directory the results.
