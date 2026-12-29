"""TestSingleChannelParity: one-channel EXR files read and merged, compared with the reference host.

Run by script.sh with `NatronRenderer -t` (see README.md). For each file of FILES, a 16x16 EXR
whose only channel is A, or Y, at 0.5, the script reads it with Natron's Read, merges it "over" a
Constant B = (0.3, 0.3, 0.3, 0.6) (a new Merge), renders the RGB and the alpha of the Read and of
the Merge to PFM files, and compares every pixel with the reference host's samples of the same
scene (references.json, recorded by ../../parity/nuke/single_channel/record.py). It also checks
the components that the Read gives the file (OUTPUT_COMPONENTS).

Each case writes `TestSingleChannelParity/<case> : PASS|FAIL` to $SINGLE_CHANNEL_RESULTS. A case
fails when a channel differs from the reference by more than TOLERANCE, or is NaN. The known
differences (KNOWN) are strict failures, listed in ../known_failures/common.txt; their twins,
`<case>_bound`, compare the case without the channels that differ, and check that Natron's value
there stays within TOLERANCE of what Natron draws.

Environment: SINGLE_CHANNEL_DIR (this folder; default: the current directory), SINGLE_CHANNEL_RESULTS
(the results file; default: result.txt in the current directory), SINGLE_CHANNEL_FAILED (optional: the
failed cases' measures go there) and SINGLE_CHANNEL_OUT (optional: a folder that keeps the renders and
measures.json; by default they go to a temporary folder).
"""

import json
import math
import os
import struct
import sys
import tempfile
import traceback

HERE = os.environ.get("SINGLE_CHANNEL_DIR") or os.getcwd()  # NatronRenderer -t defines no __file__
NAME = "TestSingleChannelParity"
FILES = {"alpha": "alpha_only.exr", "y": "y_only.exr"}
W, H = 16, 16
B = (0.3, 0.3, 0.3, 0.6)
TOLERANCE = 1e-5
# the components that Natron's Read gives each file: the reference host's are its channels
# (rgba.alpha for A, rgba.red, green and blue for Y)
OUTPUT_COMPONENTS = {"alpha": "Alpha", "y": "RGB"}

# The known differences: {case: (the channels that differ, the value that Natron draws there, note)}.
# The case at TOLERANCE is a known failure; its twin compares the other channels with the reference,
# and these channels with the value.
KNOWN = {
    "y_read": ((3,), 1.0,
               "a Y-only file has no alpha: the reference host gives alpha 0, Natron alpha 1, an RGB "
               "image being opaque in OpenFX (decided 2026-12-18); every pixel differs by 1, and "
               "the colour, Y in R, G and B, is the same, NatronGitHub/Natron#2330"),
    "y_over": ((0, 1, 2, 3), None,
               "from y_read's alpha: over B, Natron gives A, (0.5, 0.5, 0.5, 1), the reference host "
               "(0.8, 0.8, 0.8, 0.6): every pixel and channel differs, so it has no twin, "
               "NatronGitHub/Natron#2330"),
}


def read_pfm(path):
    """Reads a W x H PFM file: the rows from the bottom, each pixel a tuple of 3 (PF) or 1 (Pf)."""
    with open(path, "rb") as f:
        data = f.read()
    parts = data.split(b"\n", 3)
    kind, scale = parts[0], float(parts[2])
    w, h = (int(v) for v in parts[1].split())
    if (w, h) != (W, H):
        raise RuntimeError("%s is %dx%d, expected %dx%d" % (path, w, h, W, H))
    n = 3 if kind == b"PF" else 1
    vals = struct.unpack(("<" if scale < 0 else ">") + "%df" % (w * h * n), parts[3][:w * h * n * 4])
    return [[vals[(y * w + x) * n:(y * w + x) * n + n] for x in range(w)] for y in range(h)]


def render(node, work, name):
    """Renders node's RGB and alpha to PFM files; returns its RGBA pixels, the rows from the bottom."""
    planes = {}
    for components in ("RGB", "Alpha"):
        path = os.path.join(work, "%s_%s.pfm" % (name, components))
        if os.path.exists(path):
            os.remove(path)
        writer = app.createWriter(path)
        if writer is None:
            raise RuntimeError("createWriter(%s) failed" % path)
        writer.connectInput(0, node)
        writer.getParam("outputComponents").set(components)
        writer.getParam("formatType").set("project")
        app.render(writer, 1, 1)
        if not os.path.exists(path):
            raise RuntimeError("%s was not rendered" % path)
        planes[components] = read_pfm(path)
    return [[planes["RGB"][y][x] + planes["Alpha"][y][x] for x in range(W)] for y in range(H)]


def measure(got, ref, channels, value=None):
    """The largest difference over the channels, and the NaN count.

    With value, the channels are compared with value instead of the reference.
    """
    worst, nans = 0.0, 0
    for y in range(H):
        for x in range(W):
            for c in channels:
                d = abs(got[y][x][c] - (ref[y][x][c] if value is None else value))
                if math.isnan(d):
                    nans += 1
                else:
                    worst = max(worst, d)
    return worst, nans


def main(work):
    """Renders and compares the scenes of FILES, and writes the results."""
    results = os.environ.get("SINGLE_CHANNEL_RESULTS") or os.path.join(os.getcwd(), "result.txt")
    failed_dir = os.environ.get("SINGLE_CHANNEL_FAILED", "")
    with open(os.path.join(HERE, "references.json")) as f:
        ref = json.load(f)
    app.addFormat("singleChannel 16x16 1")
    app.getProjectParam("outputFormat").set("singleChannel")
    b = app.createNode("net.sf.openfx.ConstantPlugin")
    b.getParam("extent").set("project")
    b.getParam("color").set(*B)
    outcomes = []
    measures = {}
    for name, filename in FILES.items():
        read = app.createReader(os.path.join(HERE, filename))
        if read is None:
            raise RuntimeError("createReader(%s) failed" % filename)
        comps = read.getParam("outputComponents")
        option = comps.getOption(comps.get())
        merge = app.createNode("net.sf.openfx.MergePlugin")
        merge.connectInput(0, b)  # B
        merge.connectInput(1, read)  # A
        got = {"read": render(read, work, name + "_read"), "over": render(merge, work, name + "_over")}
        case = name + "_components"
        outcomes.append((case, option == OUTPUT_COMPONENTS[name]))
        measures[case] = {"got": option, "expected": OUTPUT_COMPONENTS[name],
                          "reference_channels": ref[name]["channels"]}
        for what in ("read", "over"):
            case = "%s_%s" % (name, what)
            worst, nans = measure(got[what], ref[name][what], range(4))
            measures[case] = {"largest": worst, "nans": nans, "natron": got[what][0][0],
                              "reference": ref[name][what][0][0]}
            outcomes.append((case, nans == 0 and worst <= TOLERANCE))
            if case in KNOWN:
                differ, value, _ = KNOWN[case]
                if value is None:
                    continue
                others = [c for c in range(4) if c not in differ]
                w1, n1 = measure(got[what], ref[name][what], others)
                w2, n2 = measure(got[what], None, differ, value)
                measures[case + "_bound"] = {"largest": w1, "largest_differing": w2,
                                             "nans": n1 + n2}
                outcomes.append((case + "_bound", n1 + n2 == 0 and max(w1, w2) <= TOLERANCE))
    with open(os.path.join(work, "measures.json"), "w") as f:
        json.dump(measures, f, indent=1)
    with open(results, "a") as f:
        for case, ok in outcomes:
            line = "%s/%s : %s" % (NAME, case, "PASS" if ok else "FAIL")
            print(line, measures[case])
            f.write(line + "\n")
            if not ok and failed_dir:
                with open(os.path.join(failed_dir, "%s-%s-measures.json" % (NAME, case)), "w") as m:
                    json.dump(measures[case], m, indent=1)


try:
    if os.environ.get("SINGLE_CHANNEL_OUT"):
        os.makedirs(os.environ["SINGLE_CHANNEL_OUT"], exist_ok=True)
        main(os.environ["SINGLE_CHANNEL_OUT"])
    else:
        with tempfile.TemporaryDirectory() as tmp:
            main(tmp)
except Exception:  # a scene that can't be built: no result, so script.sh fails the test
    traceback.print_exc()
    sys.exit(1)
