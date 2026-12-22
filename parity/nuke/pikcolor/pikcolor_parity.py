#!/usr/bin/env python3
"""Compares PIKColor (in Natron) with the reference host's IBKColourV3 on a synthetic plate.

The plate is a 128x96 blue screen (0.1, 0.2, 0.7) with three hard-edged discs of a skin colour
(0.8, 0.55, 0.45): radius 4 at (16, 48), 9 at (40, 48) and 24 at (90, 48). Each pixel is the disc's
colour where its centre is inside a disc, otherwise the screen's (no antialiasing), so that both
hosts get the same pixels: Natron reads it from a PFM file, the reference host computes it with an
Expression node. Both count y up from the bottom row; the plate is also symmetric about y = 48, so
a flip between the two would not show.

Each configuration of CONFIGS is rendered on both sides. For the colour and for the alpha, the
script prints the largest difference outside the discs and inside them, and the number of pixels
past TOLERANCE. A difference past TOLERANCE, or a NaN in any channel, fails, except a known
difference of KNOWN: there the strict check at TOLERANCE must fail (an unexpected pass fails), and
its twin must pass (at most that many pixels past TOLERANCE, none past the bound). The script
exits with status 1 when a check fails, and 2 on a usage error.

Usage (standard library, plus refhost.py from the SupportExt submodule):

    REFHOST_RUN=WRAPPER python3 pikcolor_parity.py NATRON_RENDERER OFX_PLUGIN_PATH WORKDIR

NATRON_RENDERER is a Natron 2.6 NatronRenderer, and OFX_PLUGIN_PATH holds the Misc and CImg
bundles under test plus an IO bundle (for ReadPFM and WritePFM). The reference host runs through
$REFHOST_RUN (see refhost.py: `WRAPPER SCRIPT LOG`, headless, in safe mode, with an empty home, a
timeout and a log). WORKDIR gets the plate, the scripts, the renders and the log; the default
wrapper accepts only a WORKDIR under /tmp/ff9. NATRON_WRAPPER (optional) is a command that runs
NatronRenderer, for example a debugger script.
"""

import json
import math
import os
import shlex
import struct
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir,
                                "natron"))
import supportext  # pylint: disable=wrong-import-position

supportext.add_to_path()  # refhost.py: SupportExt's runner of the reference host
import refhost  # pylint: disable=wrong-import-position

W, H = 128, 96
SCREEN = (0.1, 0.2, 0.7)
SUBJECT = (0.8, 0.55, 0.45)
DISCS = ((16, 48, 4), (40, 48, 9), (90, 48, 24))

# the standard tolerance, for the colour and the alpha
TOLERANCE = 1e-3
# the seconds that each host may take
TIMEOUT = 1800

# The known differences: {config: {"rgb" or "alpha": (pixels, bound, note)}}. The strict check at
# TOLERANCE is expected to fail, and its twin allows at most `pixels` pixels past TOLERANCE, each
# within `bound`.
KNOWN = {
    "erode0.5": {
        "alpha": (175, 0.0021,
                  "ErodeBlur's thresholds at radii up to 1 pixel: ours meets the r > 1 branch at "
                  "r = 1, the reference's jumps there, so the edge of the eroded matte differs by "
                  "up to 0.002 (openfx-misc tests/nuke/cases/ErodeBlur.py, "
                  "https://github.com/NatronGitHub/openfx-misc/issues/543)"),
    },
}

# name: the PIKColor params (the reference gets the same values, see NUKE_SCRIPT's knob names)
CONFIGS = {
    "default": {},
    "erode0.5": {"erode": 0.5},
    "erode2": {"erode": 2.},
    "erode4.5": {"erode": 4.5},
    "patch1": {"multi": 1.},
    "patch1_nofilter": {"multi": 1., "filt": False},
    "patch2.5_erode1.5": {"multi": 2.5, "erode": 1.5},
    "size4_patch3": {"size": 4., "multi": 3.},
}


def inside(x, y):
    """Returns the disc (cx, cy, r) whose interior holds the centre of pixel (x, y), or None."""
    for cx, cy, r in DISCS:
        if (x + .5 - cx) ** 2 + (y + .5 - cy) ** 2 < r * r:
            return (cx, cy, r)
    return None


def plate(x, y):
    """Returns the RGB of the plate at pixel (x, y)."""
    return SUBJECT if inside(x, y) else SCREEN


def write_pfm(path):
    """Writes the plate as an RGB PFM file (little-endian, the bottom row first)."""
    pix = [plate(x, y)[c] for y in range(H) for x in range(W) for c in range(3)]
    with open(path, "wb") as f:
        f.write(b"PF\n%d %d\n-1.0\n" % (W, H) + struct.pack("<%df" % len(pix), *pix))


def read_pfm(path):
    """Reads a PFM file of W x H pixels.

    Returns:
        The rows of pixels, the bottom row first (PFM's order, and the reference host's y), each
        pixel a tuple of 3 values (PF) or 1 (Pf).

    Raises:
        SystemExit: the image is not W x H.
    """
    with open(path, "rb") as f:
        data = f.read()
    parts = data.split(b"\n", 3)
    kind, scale = parts[0], float(parts[2])
    w, h = (int(v) for v in parts[1].split())
    if (w, h) != (W, H):
        sys.exit("pikcolor_parity.py: %s is %dx%d, expected %dx%d" % (path, w, h, W, H))
    n = 3 if kind == b"PF" else 1
    vals = struct.unpack(("<" if scale < 0 else ">") + "%df" % (w * h * n),
                         parts[3][:w * h * n * 4])
    return [[vals[(y * w + x) * n:(y * w + x) * n + n] for x in range(w)] for y in range(h)]


# Run by NatronRenderer -t: renders each configuration's RGB, and its alpha copied into RGB
# (WritePFM writes no alpha), into WORK/natron_<config>.pfm and natron_<config>.alpha.pfm.
NATRON_SCRIPT = r'''
work = %(work)r
configs = %(configs)r
read = app.createReader(work + "/plate.pfm")
for name, params in configs.items():
    pik = app.createNode("fr.inria.PIKColor", 3)
    pik.connectInput(0, read)
    for k, v in params.items():
        pik.getParam(k).set(v)
    alpha = app.createNode("net.sf.openfx.ShufflePlugin", 4)
    alpha.connectInput(0, pik)
    for c in ("R", "G", "B"):
        alpha.getParam("output" + c).set("B.uk.co.thefoundry.OfxImagePlaneColour.A")
    for src, suffix in ((pik, ""), (alpha, ".alpha")):
        w = app.createWriter(work + "/natron_%%s%%s.pfm" %% (name, suffix))
        w.connectInput(0, src)
        w.getParam("outputComponents").set("RGB")
        app.render(w, 1, 1)
'''

# Run by the reference host: samples each configuration's RGBA at every pixel centre into
# WORK/nuke.json, then prints DONE (refhost.run_checked() checks it).
NUKE_SCRIPT = r'''
import json
import nuke
work = %(work)r
configs = %(configs)r
nuke.addFormat("%(w)d %(h)d 1 pikparity")
nuke.root()["format"].setValue("pikparity")
c = nuke.nodes.Constant(format="pikparity", color=0)
e = nuke.nodes.Expression(inputs=[c])
cond = %(cond)r
for i, (s, b) in enumerate(zip(%(subject)r, %(screen)r)):
    e["expr%%d" %% i].setValue("%%s ? %%r : %%r" %% (cond, s, b))
e["expr3"].setValue("1")
ibk = nuke.createNode("IBKColourV3", inpanel=False)
ibk.setInput(0, e)
ibk["screen_type"].setValue("blue")
knob = {"size": "Size"}  # the IBKColourV3 knob names, where they differ from PIKColor's
defaults = {k: ibk[k].toScript() for k in ("Size", "erode", "multi", "filt")}
out = {}
for name, knobs in configs.items():
    for k, v in defaults.items():
        ibk[k].fromScript(v)
    for k, v in knobs.items():
        ibk[knob.get(k, k)].setValue(v)
    chans = ("rgba.red", "rgba.green", "rgba.blue", "rgba.alpha")
    out[name] = [[[ibk.sample(ch, x + .5, y + .5) for ch in chans] for x in range(%(w)d)]
                 for y in range(%(h)d)]
with open(work + "/nuke.json", "w") as f:
    json.dump(out, f)
print("DONE")
'''


def outputs(work):
    """Returns the paths of the files that a run writes into work, which a new run removes."""
    names = ["nuke.json", "nuke_side.log"]
    for name in CONFIGS:
        names += ["natron_%s.pfm" % name, "natron_%s.alpha.pfm" % name]
    return [os.path.join(work, n) for n in names]


def run_natron(cmd, env):
    """Runs NatronRenderer, and stops it with SIGTERM after TIMEOUT seconds.

    Raises:
        SystemExit: it failed, timed out, or ignored SIGTERM.
    """
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, env=env)
    try:
        status = proc.wait(timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        proc.terminate()  # SIGTERM, so that a wrapper can stop NatronRenderer
        try:
            proc.wait(timeout=60)
        except subprocess.TimeoutExpired:
            sys.exit("pikcolor_parity.py: %s (pid %d) ignored SIGTERM; stop it by hand"
                     % (cmd[0], proc.pid))
        status = 124
    if status != 0:
        sys.exit("pikcolor_parity.py: the Natron render failed (exit %d)" % status)


def render(natron, plugin_path, work):
    """Writes the plate and both scripts into work, and renders them in Natron and the reference.

    Raises:
        SystemExit: a render failed.
    """
    for path in outputs(work):
        if os.path.exists(path):
            os.remove(path)
    write_pfm(os.path.join(work, "plate.pfm"))
    cond = " || ".join("((x+0.5-%d)*(x+0.5-%d)+(y+0.5-%d)*(y+0.5-%d) < %d)"
                       % (cx, cx, cy, cy, r * r) for cx, cy, r in DISCS)
    natron_side = os.path.join(work, "natron_side.py")
    nuke_side = os.path.join(work, "nuke_side.py")
    with open(natron_side, "w") as f:
        f.write(NATRON_SCRIPT % {"work": work, "configs": CONFIGS})
    with open(nuke_side, "w") as f:
        f.write(NUKE_SCRIPT % {"work": work, "w": W, "h": H, "cond": cond, "configs": CONFIGS,
                               "subject": SUBJECT, "screen": SCREEN})
    env = dict(os.environ, OFX_PLUGIN_PATH=plugin_path)
    wrapper = shlex.split(os.environ.get("NATRON_WRAPPER", ""))
    run_natron(wrapper + [natron, "--no-settings", "--setting", "useStdOFXPluginsLocation=False",
                          "--setting", "useBundledPlugins=False", "-t", natron_side], env)
    refhost.run_checked(nuke_side, os.path.join(work, "nuke_side.log"), TIMEOUT,
                        "pikcolor_parity.py", "IBKColourV3")


def compare(name, ref, work):
    """Compares the renders of a configuration.

    Returns:
        {"rgb" or "alpha": {"out" or "in": [largest difference, (x, y) of it, pixels past
        TOLERANCE]}}, and the number of pixels with a NaN difference in any channel.
    """
    rgb = read_pfm(os.path.join(work, "natron_%s.pfm" % name))
    alpha = read_pfm(os.path.join(work, "natron_%s.alpha.pfm" % name))
    worst = {k: {"out": [0., None, 0], "in": [0., None, 0]} for k in ("rgb", "alpha")}
    nans = 0
    for y in range(H):
        for x in range(W):
            n = ref[name][y][x]
            diffs = {"rgb": [abs(rgb[y][x][c] - n[c]) for c in range(3)],
                     "alpha": [abs(alpha[y][x][0] - n[3])]}
            if any(math.isnan(v) for d in diffs.values() for v in d):
                nans += 1
                continue
            where = "in" if inside(x, y) else "out"
            for k, d in diffs.items():
                w = worst[k][where]
                m = max(d)
                if m > w[0]:
                    w[0], w[1] = m, (x, y)
                if m > TOLERANCE:
                    w[2] += 1
    return worst, nans


def judge(name, worst, nans):
    """Prints the results of a configuration, and returns the list of its failures."""
    print("%-18s %s%s" % (name, ";  ".join(
        "%s %s: %.3g (at %s), %d px past" % (k, where, w[0], w[1], w[2])
        for k in ("rgb", "alpha") for where, w in worst[k].items()),
        ", %d NaN" % nans if nans else ""))
    failures = ["%s: %d NaN" % (name, nans)] if nans else []
    for k in ("rgb", "alpha"):
        past = sum(w[2] for w in worst[k].values())
        largest = max(w[0] for w in worst[k].values())
        known = KNOWN.get(name, {}).get(k)
        if known is None:
            if past:
                failures.append("%s %s: %d px past %g, up to %.3g"
                                % (name, k, past, TOLERANCE, largest))
            continue
        pixels, bound, note = known
        if not past:
            failures.append("%s %s: XPASS, the known difference is gone (%s)" % (name, k, note))
        elif past > pixels or largest > bound:
            failures.append("%s %s: %d px past %g, up to %.3g; its twin allows %d px within %g"
                            % (name, k, past, TOLERANCE, largest, pixels, bound))
        else:
            print("  XFAIL %s %s: %d px past %g, up to %.3g (twin: %d px within %g): %s"
                  % (name, k, past, TOLERANCE, largest, pixels, bound, note))
    return failures


def main(argv):
    """Renders and compares every configuration, and returns the exit status."""
    if len(argv) != 4:
        print("usage: REFHOST_RUN=WRAPPER %s NATRON_RENDERER OFX_PLUGIN_PATH WORKDIR" % argv[0],
              file=sys.stderr)
        return 2
    natron, plugin_path, work = argv[1:]
    work = os.path.abspath(work)
    os.makedirs(work, exist_ok=True)
    render(natron, plugin_path, work)
    with open(os.path.join(work, "nuke.json")) as f:
        ref = json.load(f)
    failures = []
    for name in CONFIGS:
        failures += judge(name, *compare(name, ref, work))
    for f in failures:
        print("FAIL", f)
    print("FAIL" if failures else "PASS")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
