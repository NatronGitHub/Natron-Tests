# TestExtendEdgesParity

Transform and CornerPin with Extend Edges, against the reference compositing host, where the two hosts' rules agree.

With Black Outside off and Extend Edges on, openfx-misc's Transform and CornerPin render over the bounding box of the
transformed image and of the source, and the filters clamp their taps to the source's edge, so that the pixels outside
the transformed image repeat its edge. The reference host's Transform and CornerPin2D, with Black Outside off, repeat
each row's end instead, without end. The two rules give the same pixels in two places, which this test compares: inside
the transformed image, and around an axis-aligned one, for a filter that doesn't ring past the source's values. They
differ by design elsewhere, which it doesn't compare: beyond the corners of a rotated image (Natron repeats the corner
pixel's colour, the reference host the row's end), behind the camera of a perspective (transparent in Natron), and
outside the bounding box of the image and the source (black in Natron).

- `scenes.json`: the scenes, each a Transform (`rotate` in degrees about the source's centre, `scale`, `translate`) or
  a CornerPin (the source's corners to `pins`), with its `filter` (Natron's option name), of a 100 x 100 ramp source
  whose red and green are the source position (x + 0.5, y + 0.5, in source pixels) and whose alpha is 1, put at
  (`offset`, `offset`) of a 600 x 600 format; and what each compares (`check`):
  - `inside`: the pixels whose source point is inside the source, at least the filter's support from its edges (more
    when the transform shrinks the image);
  - `all`: an axis-aligned Transform (the test refuses another), every pixel of Natron's output box, inside and
    outside the transformed image.
  The pixels are sampled at their centres over the `window` (in source coordinates), every `step` pixels.
- `references.json`: the reference host's samples of the scenes (red, green, alpha), recorded by
  `../../parity/nuke/extend_edges/record.py` with the reference host version 17.1v3 (non-commercial).
- `extend_edges_parity.py`: run by `script.sh` with `NatronRenderer -t`; renders each scene in Natron and compares the
  samples. The standard tolerance is 0.01, in source pixels for red and green and in alpha; a NaN fails. It writes one
  result per scene, `TestExtendEdgesParity/<scene> : PASS|FAIL`, one per twin, and, for each `inside` scene,
  `<scene>_exact`: since the source is a ramp, the exact value of a pixel inside the image is its source point, and
  this checks that Natron's red and green stay within the largest error of the scene's filter on a linear ramp (Keys
  is exact, Impulse takes the nearest pixel, at most 0.5 away, Cubic's smoothstep is within 0.0962, Lanczos6 within
  0.020).

The axis-aligned scenes with the impulse and cubic filters agree within 0.01 everywhere (translations, scales up and
down, an anisotropic scale, a flip), and so does Keys rotated by 10 degrees. With Extend Edges off, every axis-aligned
scene fails, as it should: each has pixels outside the transformed image.

The other scenes differ, each a known failure (`../known_failures/common.txt`) whose note in `scenes.json`
(`known.note`) says what differs, by how much and why, and each with a twin, `<scene>_bound`, which allows at most
`known.pixels` pixels past the standard tolerance, none past `known.bound`, set just above the deviation measured
with Natron 2.6 on Linux x86_64 and macOS arm64 (the same on both):

- Inside rotated images, where Extend Edges does nothing, Natron's samples are its filter's at the exact source point,
  and the reference host's are not: Keys is exact in Natron and off by up to 0.013 source pixel in the reference host
  (rotated by 30 degrees; 0.009 at 10 degrees, within the tolerance), Cubic within its own 0.096 in Natron and up to
  0.20 in the reference host, Lanczos6 within 0.020 in Natron and up to 0.040 in the reference host, and the reference
  host's Impulse takes the pixel above or below the one that holds the source point at 2 to 15 % of the pixels. These
  are the reference host's differences, which Natron doesn't copy.
- Inside a shrinking image (Cubic at a scale of 0.4, the CornerPin), the hosts filter differently (Natron supersamples,
  its Downscale Filtering). Natron stays within the Cubic filter's own error; the reference host does at a scale of
  0.4, and is slightly past it on the CornerPin (0.102 against 0.096).
- Outside an image scaled by 1.5 with Lanczos6, the two Extend Edges rules differ, by design: Natron's filters clamp
  their taps to the source's edge, so that Natron repeats the source's edge (the filter over taps clamped to it),
  while the reference host repeats the row's last filtered value, which Lanczos6 rings past it (by up to 0.024).

Run it by hand: `EXTEND_EDGES_DIR=$PWD EXTEND_EDGES_OUT=/tmp/out NatronRenderer -t extend_edges_parity.py` (with
OFX_PLUGIN_PATH set to openfx-io's and openfx-misc's plug-ins): `/tmp/out` gets the renders (PFM) and `measures.json`,
and `result.txt` in the current directory the results.
