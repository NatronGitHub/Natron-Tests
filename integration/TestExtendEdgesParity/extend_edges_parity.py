"""TestExtendEdgesParity: Transform and CornerPin with Extend Edges, against the reference host's renders.

Run by script.sh with `NatronRenderer -t` (see README.md). Each scene of scenes.json is a Transform or a CornerPin
(openfx-misc's, the node the menu creates) with Black Outside off and Extend Edges on, of a 100 x 100 ramp source
whose red and green are the source position (x + 0.5, y + 0.5, in source pixels) and whose alpha is 1, at (offset,
offset) of a larger project format. The script renders each scene, samples its red, green and alpha at the pixel
centres of the window, every step pixels, as the reference host's samples in references.json (recorded by
../../parity/nuke/extend_edges/record.py), and compares the pixels where the two hosts' rules agree by construction:

- check "inside": the pixels whose source point is inside the source, at least the filter's support from its edges
  (scaled up by 1 / scale when the transform shrinks the image), where neither host extends anything;
- check "all": every pixel of the window, of an axis-aligned transform (a translation, or scales along the axes),
  where clamping the filter's taps to the source's edge (Natron) and repeating each row's end (the reference host)
  give the same pixels outside the source.

Where the rules differ by design (beyond the corners of a rotated image, where Natron repeats the corner pixel's
colour, and behind the camera of a perspective, transparent in Natron), nothing is compared.

Each scene writes `TestExtendEdgesParity/<scene> : PASS|FAIL` to $EXTEND_EDGES_RESULTS: it fails when a compared
value differs from the reference by more than TOLERANCE (in source pixels for red and green, in alpha), is NaN, or
when a scene compares no pixel. A scene with a known difference ("known" in scenes.json, its note says what differs,
by how much, why, and its issue) is a known failure (../known_failures/common.txt), and its twin,
`<scene>_bound`, allows at most known["pixels"] pixels past TOLERANCE, none past known["bound"]. Each "inside" scene
also writes `<scene>_exact`, which checks Natron's red and green against the exact source point, within the largest
error of its filter on a linear ramp (EXACT): the known differences are the reference host's, not Natron's.

Environment: EXTEND_EDGES_DIR (this folder; default: the current directory), EXTEND_EDGES_RESULTS (the results file;
default: result.txt in the current directory), EXTEND_EDGES_FAILED (optional: the failed scenes' measures go there)
and EXTEND_EDGES_OUT (optional: a folder that keeps the renders and measures.json; by default they go to a temporary
folder).
"""

import json
import math
import os
import struct
import sys
import tempfile
import traceback

HERE = os.environ.get("EXTEND_EDGES_DIR") or os.getcwd()  # NatronRenderer -t defines no __file__
NAME = "TestExtendEdgesParity"
# the standard tolerance: a hundredth of a source pixel for red and green (the source position), and the alpha
TOLERANCE = 0.01
# the half-width of each filter's support, in source pixels
SUPPORT = {"impulse": 0.5, "cubic": 2., "keys": 2., "lanczos6": 3.}
# The largest error of each filter on a linear ramp, in source pixels: what Natron's sample of an "inside" pixel may
# differ from the exact source point by. Impulse takes the nearest source pixel (at most half a pixel away); Keys
# reproduces linear functions (exact, but for the float rounding of values up to 100); Cubic is the separable
# smoothstep 3t^2 - 2t^3, whose largest error against t is 0.0962, at t = (3 - sqrt(3)) / 6; Lanczos6 is within
# 0.020 (measured, with its supersampling when the image shrinks).
EXACT = {"impulse": 0.5001, "keys": 1e-3, "cubic": 0.0963, "lanczos6": 0.021}
PLUGINS = {"Transform": "net.sf.openfx.TransformPlugin", "CornerPin": "net.sf.openfx.CornerPinPlugin"}


def write_ramp(path, w, h):
    """Writes the source: an RGB PFM file whose red and green are x + 0.5 and y + 0.5 (the bottom row first)."""
    pix = [v for y in range(h) for x in range(w) for v in (x + .5, y + .5, 0.)]
    with open(path, "wb") as f:
        f.write(b"PF\n%d %d\n-1.0\n" % (w, h) + struct.pack("<%df" % len(pix), *pix))


def read_pfm(path):
    """Reads a PFM file: (width, height, channels, values), the rows from the bottom."""
    with open(path, "rb") as f:
        data = f.read()
    parts = data.split(b"\n", 3)
    n = 3 if parts[0] == b"PF" else 1
    w, h = (int(v) for v in parts[1].split())
    vals = struct.unpack(("<" if float(parts[2]) < 0 else ">") + "%df" % (w * h * n), parts[3][:w * h * n * 4])
    return w, h, n, vals


def solve(a, b):
    """Solves the linear system a x = b (Gaussian elimination with partial pivoting)."""
    n = len(b)
    m = [list(row) + [v] for row, v in zip(a, b)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        m[c], m[p] = m[p], m[c]
        for r in range(c + 1, n):
            f = m[r][c] / m[c][c]
            for k in range(c, n + 1):
                m[r][k] -= f * m[c][k]
    x = [0.] * n
    for r in reversed(range(n)):
        x[r] = (m[r][n] - sum(m[r][k] * x[k] for k in range(r + 1, n))) / m[r][r]
    return x


def homography(src, dst):
    """The 3x3 homography (a list of 9) that maps the four points src to dst."""
    a, b = [], []
    for (x, y), (u, v) in zip(src, dst):
        a.append([x, y, 1., 0., 0., 0., -u * x, -u * y])
        b.append(u)
        a.append([0., 0., 0., x, y, 1., -v * x, -v * y])
        b.append(v)
    return solve(a, b) + [1.]


def source_point(scene, w, h):
    """The function that maps an output point to its source point, in source coordinates."""
    if scene["node"] == "CornerPin":
        m = homography([tuple(p) for p in scene["pins"]], [(0., 0.), (w, 0.), (w, h), (0., h)])

        def inverse(x, y):
            d = m[6] * x + m[7] * y + m[8]
            return ((m[0] * x + m[1] * y + m[2]) / d, (m[3] * x + m[4] * y + m[5]) / d) if d > 0 else None
        return inverse
    cx, cy = w / 2., h / 2.
    a = math.radians(scene["rotate"])
    sx, sy = scene["scale"]
    tx, ty = scene["translate"]

    def inverse(x, y):  # the transform is: scale, then rotate, about the center, then translate
        px, py = x - tx - cx, y - ty - cy
        rx, ry = math.cos(a) * px + math.sin(a) * py, -math.sin(a) * px + math.cos(a) * py
        return (cx + rx / sx, cy + ry / sy)
    return inverse


def scale_of(scene):
    """The smallest scale of the transform (that of the CornerPin's corners: their smallest side over 100)."""
    if scene["node"] == "CornerPin":
        p = scene["pins"]
        return min(math.dist(p[i], p[(i + 1) % 4]) for i in range(4)) / 100.
    return min(abs(s) for s in scene["scale"])


def compared(spec, scene):
    """The (x, y) window indices of the compared pixels of a scene."""
    w, h = spec["source"]
    coords = list(range(spec["window"][0], spec["window"][1], spec["step"]))
    if scene["check"] == "all":
        if scene["node"] != "Transform" or scene["rotate"] % 180:
            raise ValueError("%s: an \"all\" scene must be an axis-aligned Transform" % scene)
        # Natron's output covers the bounding box of the transformed image and the source; the reference host's
        # extends without end
        cx, cy = w / 2., h / 2.
        sx, sy = scene["scale"]
        tx, ty = scene["translate"]
        xs = [cx + sx * (x - cx) + tx for x in (0., w)] + [0., w]
        ys = [cy + sy * (y - cy) + ty for y in (0., h)] + [0., h]
        return [(i, j) for j, y in enumerate(coords) for i, x in enumerate(coords)
                if min(xs) < x + .5 < max(xs) and min(ys) < y + .5 < max(ys)]
    margin = SUPPORT[scene["filter"]] / min(1., scale_of(scene))
    inverse = source_point(scene, w, h)
    out = []
    for j, y in enumerate(coords):
        for i, x in enumerate(coords):
            p = inverse(x + .5, y + .5)
            if p is not None and margin <= p[0] <= w - margin and margin <= p[1] <= h - margin:
                out.append((i, j))
    return out


def render(app, source, spec, name, scene, work):
    """Renders a scene; returns its samples [[r, g, a] for each pixel of the window], the rows from the bottom."""
    o = spec["offset"]
    w, h = spec["source"]
    node = app.createNode(PLUGINS[scene["node"]])
    node.connectInput(0, source)
    node.getParam("black_outside").set(False)
    node.getParam("extendEdges").set(True)
    f = node.getParam("filter")
    f.set([f.getOption(i) for i in range(f.getNumOptions())].index(scene["filter"]))
    if scene["node"] == "CornerPin":
        corners = ((0., 0.), (w, 0.), (w, h), (0., h))
        for i in range(4):
            node.getParam("from%d" % (i + 1)).set(o + corners[i][0], o + corners[i][1])
            node.getParam("to%d" % (i + 1)).set(o + scene["pins"][i][0], o + scene["pins"][i][1])
    else:
        node.getParam("center").set(o + w / 2., o + h / 2.)
        node.getParam("rotate").set(scene["rotate"])
        node.getParam("scale").set(*scene["scale"])
        node.getParam("translate").set(*scene["translate"])
    planes = {}
    for components in ("RGB", "Alpha"):
        path = os.path.join(work, "%s_%s.pfm" % (name, components))
        if os.path.exists(path):
            os.remove(path)
        writer = app.createWriter(path)
        writer.connectInput(0, node)
        writer.getParam("outputComponents").set(components)
        writer.getParam("formatType").set("project")
        app.render(writer, 1, 1)
        writer.destroy()
        planes[components] = read_pfm(path)
    node.destroy()
    fw, _, _, rgb = planes["RGB"]
    _, _, _, alpha = planes["Alpha"]
    coords = range(spec["window"][0], spec["window"][1], spec["step"])
    return [[[rgb[((o + y) * fw + o + x) * 3], rgb[((o + y) * fw + o + x) * 3 + 1], alpha[(o + y) * fw + o + x]]
             for x in coords] for y in coords]


def measure(got, ref, pixels):
    """The largest difference over the compared pixels, where it is, the pixels past TOLERANCE and the NaN count."""
    worst, where, past, nans = 0., None, 0, 0
    for i, j in pixels:
        diffs = [abs(got[j][i][c] - ref[j][i][c]) for c in range(3)]
        if any(math.isnan(d) for d in diffs):
            nans += 1
            continue
        past += max(diffs) > TOLERANCE
        for c, d in enumerate(diffs):
            if d > worst:
                worst, where = d, (i, j, c)
    return worst, where, past, nans


def exact_error(got, spec, scene, pixels):
    """The largest difference between Natron's red and green and the exact source point, over the pixels."""
    inverse = source_point(scene, *spec["source"])
    coords = list(range(spec["window"][0], spec["window"][1], spec["step"]))
    worst = 0.
    for i, j in pixels:
        sx, sy = inverse(coords[i] + .5, coords[j] + .5)
        d = max(abs(got[j][i][0] - sx), abs(got[j][i][1] - sy))
        worst = d if math.isnan(d) or d > worst else worst
    return worst


def main(work):
    """Renders and compares every scene of scenes.json, and writes the results."""
    results = os.environ.get("EXTEND_EDGES_RESULTS") or os.path.join(os.getcwd(), "result.txt")
    failed_dir = os.environ.get("EXTEND_EDGES_FAILED", "")
    with open(os.path.join(HERE, "scenes.json")) as f:
        spec = json.load(f)
    with open(os.path.join(HERE, "references.json")) as f:
        ref = json.load(f)
    fw, fh = spec["format"]
    ramp = os.path.join(work, "ramp.pfm")
    write_ramp(ramp, *spec["source"])
    read = app.createReader(ramp)
    # after the Read, which sets the project's format to its image's in a new project
    app.addFormat("extendEdges %dx%d 1" % (fw, fh))
    app.getProjectParam("outputFormat").set("extendEdges")
    source = app.createNode("net.sf.openfx.Position")
    source.connectInput(0, read)
    source.getParam("translate").set(float(spec["offset"]), float(spec["offset"]))
    coords = list(range(spec["window"][0], spec["window"][1], spec["step"]))
    measures = {}
    for name, scene in sorted(spec["scenes"].items()):
        got = render(app, source, spec, name, scene, work)
        pixels = compared(spec, scene)
        worst, where, past, nans = measure(got, ref[name], pixels)
        m = {"pixels": len(pixels), "largest": worst, "past": past, "nans": nans}
        if where:
            i, j, c = where
            m["at"] = {"x": coords[i], "y": coords[j], "channel": "rga"[c], "natron": got[j][i][c],
                       "reference": ref[name][j][i][c]}
        measures[name] = m
        outcomes = [(name, bool(pixels) and nans == 0 and worst <= TOLERANCE)]
        if scene["check"] == "inside":  # Natron against the exact ramp, within its filter's own error
            m["exact"] = exact_error(got, spec, scene, pixels)
            outcomes.append((name + "_exact", bool(pixels) and m["exact"] <= EXACT[scene["filter"]]))
        known = scene.get("known")
        if known:  # its twin: at most known["pixels"] pixels past TOLERANCE, none past known["bound"]
            outcomes.append((name + "_bound", bool(pixels) and nans == 0 and worst <= known["bound"]
                             and past <= known["pixels"]))
        for case, ok in outcomes:
            line = "%s/%s : %s" % (NAME, case, "PASS" if ok else "FAIL")
            print(line, json.dumps(m))
            with open(results, "a") as f:
                f.write(line + "\n")
            if not ok and failed_dir:
                with open(os.path.join(failed_dir, "%s-%s-measures.json" % (NAME, case)), "w") as f:
                    json.dump(m, f, indent=1)
    with open(os.path.join(work, "measures.json"), "w") as f:
        json.dump(measures, f, indent=1)


try:
    if os.environ.get("EXTEND_EDGES_OUT"):
        os.makedirs(os.environ["EXTEND_EDGES_OUT"], exist_ok=True)
        main(os.environ["EXTEND_EDGES_OUT"])
    else:
        with tempfile.TemporaryDirectory() as tmp:
            main(tmp)
except Exception:  # a scene that can't be built: no result, so script.sh fails the test
    traceback.print_exc()
    sys.exit(1)
