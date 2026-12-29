#!/usr/bin/env python3
"""Records the reference host's renders of TestExtendEdgesParity's scenes.

The scenes are in ../../../integration/TestExtendEdgesParity/scenes.json (see its README): a
Transform or a CornerPin, Black Outside off, of a 100 x 100 ramp source whose red and green are
the source position (x + 0.5, y + 0.5, in source pixels) and whose alpha is 1. The source is at
(offset, offset) of the format, so that the output has room around it on every side. For each
scene, the script samples the red, green and alpha of the reference host's output at the pixel
centres of the window (from window[0] to window[1] in source coordinates, every step pixels), and
writes them to references.json in the test's folder, as {scene: [[r, g, a] for each pixel, the
rows from the bottom]}, with the reference host's version ("version").

Usage (standard library, plus refhost.py from the SupportExt submodule), from the root of the
repository:

    REFHOST_RUN=WRAPPER python3 parity/nuke/extend_edges/record.py WORKDIR

The reference host runs through $REFHOST_RUN (see refhost.py: `WRAPPER SCRIPT LOG`, headless, in
safe mode, with an empty home, a timeout and a log). WORKDIR gets the script and the log; the
default wrapper accepts only a WORKDIR under /tmp/ff9. The script exits with status 2 on a usage
error, and stops with a message when the reference render fails.
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir, os.pardir, "natron"))
import supportext  # pylint: disable=wrong-import-position

supportext.add_to_path()  # refhost.py: SupportExt's runner of the reference host
import refhost  # pylint: disable=wrong-import-position

TEST_DIR = os.path.join(HERE, os.pardir, os.pardir, os.pardir, "integration",
                        "TestExtendEdgesParity")
TIMEOUT = 1800
# Natron's filter options, and the reference host's names of the same filters
FILTERS = {"impulse": "impulse", "cubic": "cubic", "keys": "Keys", "lanczos6": "Lanczos6"}

# Run by the reference host: renders each scene and samples it into WORK/references.json, then
# prints DONE (refhost.run_checked() checks it). The scenes share their nodes, as the
# non-commercial edition allows only a few.
NUKE_SCRIPT = r'''
import json
import nuke
work = %(work)r
spec = %(spec)r
filters = %(filters)r
o = spec["offset"]
w, h = spec["source"]
nuke.addFormat("%%d %%d 0 0 %%d %%d 1 extendparity" %% (tuple(spec["format"]) * 2))
nuke.root()["format"].setValue("extendparity")
constant = nuke.nodes.Constant(format="extendparity")
ramp = nuke.nodes.Expression()
ramp.setInput(0, constant)
for i, e in enumerate(("x+0.5-%%d" %% o, "y+0.5-%%d" %% o, "0", "1")):
    ramp["expr%%d" %% i].setValue(e)
source = nuke.nodes.Crop()
source.setInput(0, ramp)
source["box"].setValue([o, o, o + w, o + h])
source["crop"].setValue(False)
source["reformat"].setValue(False)
nodes = {}
coords = range(spec["window"][0], spec["window"][1], spec["step"])
out = {"version": nuke.NUKE_VERSION_STRING}
for name, s in sorted(spec["scenes"].items()):
    kind = {"Transform": "Transform", "CornerPin": "CornerPin2D"}[s["node"]]
    if kind not in nodes:
        nodes[kind] = getattr(nuke.nodes, kind)()
        nodes[kind].setInput(0, source)
    t = nodes[kind]
    t["black_outside"].setValue(False)
    t["filter"].setValue(filters[s["filter"]])
    assert t["filter"].value() == filters[s["filter"]], (s["filter"], t["filter"].value())
    if kind == "CornerPin2D":
        for i in range(4):
            t["from%%d" %% (i + 1)].setValue([o + (0., w, w, 0.)[i], o + (0., 0., h, h)[i]])
            t["to%%d" %% (i + 1)].setValue([o + s["pins"][i][0], o + s["pins"][i][1]])
    else:
        t["center"].setValue([o + w / 2., o + h / 2.])
        t["rotate"].setValue(s["rotate"])
        t["scale"].setValue(s["scale"])
        t["translate"].setValue(s["translate"])
    out[name] = [[[round(t.sample(ch, o + x + .5, o + y + .5), 4)
                   for ch in ("rgba.red", "rgba.green", "rgba.alpha")] for x in coords] for y in coords]
    print("SCENE", name)
with open(work + "/references.json", "w") as f:
    json.dump(out, f)
print("DONE")
'''


def main(argv):
    """Records the references, and returns the exit status."""
    if len(argv) != 2:
        print("usage: REFHOST_RUN=WRAPPER %s WORKDIR" % argv[0], file=sys.stderr)
        return 2
    work = os.path.abspath(argv[1])
    os.makedirs(work, exist_ok=True)
    out = os.path.join(work, "references.json")
    if os.path.exists(out):
        os.remove(out)
    with open(os.path.join(TEST_DIR, "scenes.json")) as f:
        spec = json.load(f)
    script = os.path.join(work, "extend_edges_ref.py")
    with open(script, "w") as f:
        f.write(NUKE_SCRIPT % {"work": work, "spec": spec, "filters": FILTERS})
    refhost.run_checked(script, os.path.join(work, "extend_edges_ref.log"), TIMEOUT,
                        "record.py", "the Extend Edges scenes")
    with open(out) as f:
        ref = json.load(f)
    with open(os.path.join(TEST_DIR, "references.json"), "w") as f:
        json.dump(ref, f, separators=(",", ":"), sort_keys=True)
        f.write("\n")
    print("recorded %d scenes" % (len(ref) - 1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
