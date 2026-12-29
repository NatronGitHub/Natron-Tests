#!/usr/bin/env python3
"""Records the reference host's renders of TestSingleChannelParity's scenes.

The scenes (see ../../../integration/TestSingleChannelParity/README.md) read a 16x16 EXR file
whose only channel is A, or Y, at 0.5, and merge it over a constant B = (0.3, 0.3, 0.3, 0.6). For
each file, the reference host's Read gives its channels, and the script samples the R, G, B and A
of the Read and of a Merge "over" (A: the Read, B: a Constant) at every pixel centre. The result,
references.json in the test's folder, is what TestSingleChannelParity compares Natron's renders
with; a channel that the reference's image doesn't have samples as 0.

Usage (standard library, plus refhost.py from the SupportExt submodule), from the root of the
repository:

    REFHOST_RUN=WRAPPER python3 parity/nuke/single_channel/record.py WORKDIR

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
                        "TestSingleChannelParity")
FILES = {"alpha": "alpha_only.exr", "y": "y_only.exr"}
W, H = 16, 16
B = (0.3, 0.3, 0.3, 0.6)
TIMEOUT = 300

# Run by the reference host: for each file, the Read's channels and the RGBA samples of the Read
# and of the Merge at every pixel centre (rows from the bottom), into WORK/references.json; then
# prints DONE (refhost.run_checked() checks it).
NUKE_SCRIPT = r'''
import json
import nuke
work = %(work)r
files = %(files)r
nuke.addFormat("%(w)d %(h)d 1 singlechannel")
nuke.root()["format"].setValue("singlechannel")
b = nuke.nodes.Constant(format="singlechannel")
b["color"].setValue(%(b)r)
chans = ("rgba.red", "rgba.green", "rgba.blue", "rgba.alpha")
out = {"version": nuke.NUKE_VERSION_STRING, "b": %(b)r}
for name, path in files.items():
    read = nuke.nodes.Read(file=path)
    merge = nuke.nodes.Merge2(operation="over", inputs=[b, read])
    out[name] = {"channels": sorted(read.channels())}
    for what, node in (("read", read), ("over", merge)):
        out[name][what] = [[[node.sample(ch, x + .5, y + .5) for ch in chans]
                            for x in range(%(w)d)] for y in range(%(h)d)]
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
    files = {k: os.path.abspath(os.path.join(TEST_DIR, v)) for k, v in FILES.items()}
    script = os.path.join(work, "single_channel_ref.py")
    with open(script, "w") as f:
        f.write(NUKE_SCRIPT % {"work": work, "files": files, "w": W, "h": H, "b": list(B)})
    refhost.run_checked(script, os.path.join(work, "single_channel_ref.log"), TIMEOUT,
                        "record.py", "the single-channel scenes")
    with open(out) as f:
        ref = json.load(f)
    with open(os.path.join(TEST_DIR, "references.json"), "w") as f:
        for name in FILES:  # float32 values: 7 digits keep them
            for what in ("read", "over"):
                ref[name][what] = [[[round(v, 7) for v in px] for px in row]
                                   for row in ref[name][what]]
        json.dump(ref, f, separators=(",", ":"))
        f.write("\n")
    for name in FILES:
        print("%s: channels %s, read %s, over %s" % (
            name, " ".join(ref[name]["channels"]), ref[name]["read"][0][0],
            ref[name]["over"][0][0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
