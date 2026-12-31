"""Roto and RotoPaint against the reference host: run by script.sh as "NatronRenderer -t roto_parity.py".

Each case of cases.json is a small scene (100x100): a Roto or RotoPaint node, its shapes or paint strokes (from the
bottom up), the background they are drawn on, and the frames to render. This script builds it, renders each frame
at full resolution and compares every pixel with references/<case>_<frame>.png, the render of the same scene by the
reference compositing host (see README.md). Three measures, each within the standard tolerance of the suite (the
"roto" one of cases.json for a Roto, the "paint" one for a RotoPaint; a case never loosens it):

- the largest difference over the flat regions of the reference (pixels whose 8 neighbours have the same value: the
  antialiasing of an edge may differ by a few percent between the two hosts);
- the mean absolute difference over the image (a moved edge, a different ramp or a different colour);
- the absolute value of the mean signed difference (Natron minus the reference): the antialiasing differences of an
  edge mostly cancel, an edge moved by one pixel doesn't.

A case may also list lines ("extents": a row or a column, a channel and a level) along which the ends of the painted
region must match within 0.75 px (tolerance key "extent"): a stroke that ends a pixel short, or a brush a pixel wider,
changes the other measures too little to fail them. Natron's hard edges are not antialiased, so they are placed to
+-0.5 px, hence 0.75.

The alpha of a Roto with an alpha output (unless the case says "compare": "rgba"), and R, G, B and A of the other
cases, are compared, clipped to [0, 1]. A case with a "merge" renders a Merge that takes the node as its A input, over
a plate.

A case whose scene uses a feature that Natron lacks fails with the reason; the script probes the Python API that the
feature's issue would add, so that a fix shows as UNEXPECTED PASS. Known failures are listed in ../known_failures/
with their issue, as for every test of this repository. A case that differs from the reference host also has a
passing twin, "<case>_bound", at the looser tolerance of its "known" entry, or on the image without the region where
they differ, where it checks Natron's own value (see bound_line()).

Env:
- ROTO_PARITY_DIR: this folder (default: the current directory);
- ROTO_PARITY_RESULTS (file): a "TestRotoParity/<case> : PASS|FAIL" line is appended to it as each case ends;
- ROTO_PARITY_FAILED (folder, optional): the renders of the failed cases and their references go there, as PNG;
- ROTO_PARITY_CASES=name,name: only those cases;
- ROTO_PARITY_OUT (folder): keep every render and write measures.json;
- ROTO_PARITY_NAME: the prefix of the results (default TestRotoParity; ../TestRotoPaintParity runs this script on
  its cases).
"""
import json
import math
import os
import shutil
import struct
import sys
import tempfile
import traceback
import zlib

import NatronEngine
from NatronEngine import natron

HERE = os.environ.get("ROTO_PARITY_DIR") or os.getcwd()  # NatronRenderer -t defines no __file__
NAME = os.environ.get("ROTO_PARITY_NAME") or "TestRotoParity"  # the prefix of the results
FORMAT = "RotoParity"
PLUGINS = ("net.sf.openfx.RotoPlugin", "net.sf.openfx.MergePlugin", "net.sf.openfx.ConstantPlugin",
           "net.sf.openfx.Rectangle", "net.sf.openfx.CropPlugin", "net.sf.openfx.TransformPlugin",
           "fr.inria.openfx.WriteOIIO")
STROKES = {
    "solid": "eRotoStrokeTypeSolid", "eraser": "eRotoStrokeTypeEraser", "clone": "eRotoStrokeTypeClone",
    "reveal": "eRotoStrokeTypeReveal", "blur": "eRotoStrokeTypeBlur", "sharpen": "eRotoStrokeTypeSharpen",
    "smear": "eRotoStrokeTypeSmear", "dodge": "eRotoStrokeTypeDodge", "burn": "eRotoStrokeTypeBurn",
}


class Unsupported(Exception):
    """The scene needs something that Natron, or its Python API, doesn't have."""


def check(condition, message):
    """Like assert, but not removed by python -O."""
    if not condition:
        raise AssertionError(message)


# Images: (width, height, rows from the bottom, each a list of RGBA tuples)

def read_pfm(path):
    """Returns (width, height, channels, values) of a PFM image, rows from the bottom."""
    with open(path, "rb") as f:
        magic = f.readline().strip()
        check(magic in (b"PF", b"Pf"), "%s is not a PFM file" % path)
        channels = 3 if magic == b"PF" else 1
        width, height = (int(v) for v in f.readline().split())
        endian = "<" if float(f.readline()) < 0 else ">"
        count = width * height * channels
        return width, height, channels, struct.unpack("%s%df" % (endian, count), f.read(count * 4))


def read_png16(path):
    """Returns (width, height, values) of a 16-bit RGBA PNG (values in [0, 1], RGBA, rows from the bottom)."""
    with open(path, "rb") as f:
        data = f.read()
    check(data[:8] == b"\x89PNG\r\n\x1a\n", "%s is not a PNG file" % path)
    pos, idat, width, height = 8, [], 0, 0
    while pos < len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + length]
        if kind == b"IHDR":
            width, height, depth, color = struct.unpack(">IIBB", body[:10])
            check((depth, color, body[12]) == (16, 6, 0), "%s: not 16-bit RGBA, non-interlaced" % path)
        elif kind == b"IDAT":
            idat.append(body)
        pos += 12 + length
    raw = zlib.decompress(b"".join(idat))
    bpp, stride = 8, width * 8
    rows, prev, i = [], bytearray(stride), 0
    for _ in range(height):
        ftype, line = raw[i], bytearray(raw[i + 1:i + 1 + stride])
        i += 1 + stride
        for x in range(stride):
            a = line[x - bpp] if x >= bpp else 0
            b = prev[x]
            c = prev[x - bpp] if x >= bpp else 0
            if ftype == 1:
                line[x] = (line[x] + a) & 255
            elif ftype == 2:
                line[x] = (line[x] + b) & 255
            elif ftype == 3:
                line[x] = (line[x] + (a + b) // 2) & 255
            elif ftype == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(bytes(line))
        prev = line
    values = []
    for row in reversed(rows):
        values.extend(v / 65535. for v in struct.unpack(">%dH" % (width * 4), row))
    return width, height, values


def write_png16(path, width, height, values):
    """Writes RGBA values (rows from the bottom, clipped to [0, 1]) as a 16-bit PNG, with no other chunk."""
    rows = []
    for y in reversed(range(height)):
        row = values[y * width * 4:(y + 1) * width * 4]
        rows.append(b"\x00" + struct.pack(">%dH" % len(row), *(int(round(min(max(v, 0.), 1.) * 65535)) for v in row)))
    raw = b"".join(rows)

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xffffffff)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 16, 6, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


# Scenes

def set_choice(param, option):
    """Sets a choice parameter to option."""
    options = list(param.getOptions())
    check(option in options, "no option %s in %s" % (option, options))
    param.set(options.index(option))


# the channels that a case compares, by its "compare" (default: its "output"); every other value compares R, G, B and A
COMPARED = {"alpha": (3,), "rgb": (0, 1, 2)}


def make_background(app, bg):
    """A Constant of bg["color"] (alpha-only if bg["channels"] is "alpha", RGB-only if it is "rgb"), of the format
    bg["format"] (w h, from 0 0) if set, else the project's, over bg["extent"] (x1 y1 x2 y2, larger than the format) if
    set, cropped to bg["crop"] (x1 y1 x2 y2, black outside) if set, and moved by bg["translate"] (whole pixels) if set,
    then with an optional rectangle on it (bg["rect"]: box x1 y1 x2 y2, color, keys frame: box), which is neither
    cropped nor moved."""
    constant = app.createNode("net.sf.openfx.ConstantPlugin")
    constant.getParam("color").set(*bg["color"])
    if "format" in bg:  # the Constant's region of definition, and its format (reformat)
        set_choice(constant.getParam("extent"), "size")
        constant.getParam("bottomLeft").set(0., 0.)
        constant.getParam("size").set(*bg["format"])
        constant.getParam("reformat").set(True)
    if bg.get("channels") == "alpha":  # an alpha-only image
        set_choice(constant.getParam("outputComponents"), "Alpha")
    elif bg.get("channels") == "rgb":  # an RGB-only image, opaque in Natron
        set_choice(constant.getParam("outputComponents"), "RGB")
    if "extent" in bg:  # larger than the format: x1 y1 x2 y2
        x1, y1, x2, y2 = bg["extent"]
        set_choice(constant.getParam("extent"), "size")
        constant.getParam("bottomLeft").set(x1, y1)
        constant.getParam("size").set(x2 - x1, y2 - y1)
    if "crop" in bg:
        x1, y1, x2, y2 = bg["crop"]
        crop = app.createNode("net.sf.openfx.CropPlugin")
        crop.connectInput(0, constant)
        crop.getParam("bottomLeft").set(x1, y1)
        crop.getParam("size").set(x2 - x1, y2 - y1)
        # black outside: a transparent border of one pixel, so that the image is black outside the box in the
        # reference host too (it repeats the edge pixels of an image outside its region of definition)
        crop.getParam("blackOutside").set(True)
        constant = crop
    if "translate" in bg:
        constant = translated(app, constant, bg["translate"])
    if "rect" not in bg:
        return constant
    rect = app.createNode("net.sf.openfx.Rectangle")
    rect.connectInput(0, constant)
    boxes = bg["rect"].get("keys", {"": bg["rect"].get("box")})
    for t, (x1, y1, x2, y2) in boxes.items():
        if t:
            rect.getParam("bottomLeft").set(x1, y1, int(t))
            rect.getParam("size").set(x2 - x1, y2 - y1, int(t))
        else:
            rect.getParam("bottomLeft").set(x1, y1)
            rect.getParam("size").set(x2 - x1, y2 - y1)
    rect.getParam("softness").set(0.)
    # the RoD of the Constant: the reference host's Rectangle doesn't add a transparent border to it, which a blur that
    # extends the image beyond its edges would spread; with "expand", the union with the rectangle, which may reach
    # past the format
    rect.getParam("expandRoD").set(bool(bg["rect"].get("expand")))
    rect.getParam("color1").set(*bg["rect"]["color"])
    return rect


def translated(app, node, offset):
    """node moved by offset (whole pixels: no filtering)."""
    transform = app.createNode("net.sf.openfx.TransformPlugin")
    check(transform is not None, "createNode(Transform) failed")
    transform.connectInput(0, node)
    transform.getParam("translate").set(*offset)
    set_choice(transform.getParam("filter"), "impulse")
    return transform


def set_transform(item, tr, frame=None):
    """The transform of a shape or stroke: translate, rotate (degrees), scale, center."""
    args = () if frame is None else (frame,)
    item.getParam("center").set(tr.get("center", [0., 0.])[0], tr.get("center", [0., 0.])[1], *args)
    item.getParam("translate").set(tr["translate"][0], tr["translate"][1], *args)
    item.getParam("rotate").set(tr.get("rotate", 0.), *args)
    item.getParam("uniform").set(False)
    item.getParam("scale").set(tr.get("scale", [1., 1.])[0], tr.get("scale", [1., 1.])[1], *args)


def set_points(bezier, frame, points, feather_points):
    """Points (x, y, left tangent, right tangent, absolute) and feather points (the points if None) at frame."""
    for i, p in enumerate(points):
        bezier.setPointAtIndex(i, frame, *p)
        bezier.setFeatherPointAtIndex(i, frame, *(feather_points[i] if feather_points else p))


def set_motion_blur(bezier, item):
    """Turns on the motion blur of bezier, with the samples item["motionblur"], the shutter item["shutter"] and the
    shutter offset item["shutter_offset_type"] (unset: the shape's default, Centered, which roto_motionblur_default
    checks), custom item["shutter_offset"] frames from the frame."""
    on = bezier.getParam("motionBlurOn")
    if on is None:
        raise Unsupported("shapes have no motion blur (NatronGitHub/Natron#2400)")
    on.set(True)
    bezier.getParam("motionBlur").set(item["motionblur"])
    bezier.getParam("motionBlurShutter").set(item["shutter"])
    # the options of Shutter Offset, in their order (that of the OpenFX plug-ins' Shutter Offset)
    offsets = ["centered", "start", "end", "custom"]
    if "shutter_offset_type" in item:
        bezier.getParam("motionBlurShutterOffset").set(offsets.index(item["shutter_offset_type"]))
    bezier.getParam("motionBlurCustomShutterOffset").set(item.get("shutter_offset", 0.))


def set_global_motion_blur(node, mb):
    """The Global mode of the motion blur of node: the whole node blurred with the samples mb["samples"], the shutter
    mb["shutter"] and the shutter offset mb["shutter_offset_type"], custom mb["shutter_offset"] frames from the frame
    (an unset one keeps the node's default, which roto_globalmb_default checks); the shapes' own motion blur is
    ignored."""
    mode = node.getParam("motionBlurMode")
    if mode is None:
        raise Unsupported("the node has no Global motion blur (NatronGitHub/Natron#2400)")
    mode.set(1)  # the options: Per-Shape, Global
    if "samples" in mb:
        node.getParam("globalMotionBlur").set(mb["samples"])
    if "shutter" in mb:
        node.getParam("globalMotionBlurShutter").set(mb["shutter"])
    offsets = ["centered", "start", "end", "custom"]
    if "shutter_offset_type" in mb:
        node.getParam("globalMotionBlurShutterOffset").set(offsets.index(mb["shutter_offset_type"]))
    if "shutter_offset" in mb:
        node.getParam("globalMotionBlurCustomShutterOffset").set(mb["shutter_offset"])


def add_open_bezier(roto, item, frame):
    """An open Bezier along item["points"], drawn as the reference host's open spline: a ribbon of width
    item["size"] / 2 on each side of the curve, with the ends of item["caps"] (rounded unless "square")."""
    points = item["points"]
    bezier = roto.createOpenBezier(points[0][0], points[0][1], frame)
    check(bezier is not None, "createOpenBezier() failed")
    for p in points[1:]:
        bezier.addControlPoint(p[0], p[1])
    for i, p in enumerate(points):
        bezier.setPointAtIndex(i, frame, *p)
    for i in item.get("broken", []):
        bezier.setPointBroken(i, True)
    bezier.getParam("openSplineWidth").set(item["size"] / 2.)
    # the width factors and feathers of the points (1 and 0 by default)
    for i, w in enumerate(item.get("widths", [])):
        bezier.setPointOpenSplineWidth(i, w)
    for i, f in enumerate(item.get("feathers", [])):
        bezier.setPointOpenSplineFeather(i, f)
    for name, cap in zip(("openSplineStartType", "openSplineEndType"), item.get("caps", ("round", "round"))):
        set_choice(bezier.getParam(name), {"round": "rounded", "square": "square"}[cap])
    bezier.setOpacity(item["opacity"], frame)
    bezier.setColor(frame, *item["color"])
    set_choice(bezier.getCompositingOperatorParam(), item["operator"])
    if "lifetime" in item:
        set_lifetime(bezier, item["lifetime"])
    return bezier


def add_bezier(roto, item, frame):
    """A closed Bezier (or a shape of the ellipse or rectangle tool), with its keyframes."""
    keys = item.get("keys", {})
    first = min([int(t) for t in keys] or [frame])
    tool = item.get("tool")
    if tool and tool[0] == "ellipse":
        bezier = roto.createEllipse(tool[1], tool[2], tool[3], tool[4], first)
    elif tool and tool[0] == "rectangle":
        bezier = roto.createRectangle(tool[1], tool[2], tool[3], first)
    else:
        points = item["points"]
        bezier = roto.createBezier(points[0][0], points[0][1], first)
        for p in points[1:]:
            bezier.addControlPoint(p[0], p[1])
        bezier.setCurveFinished(True)
        if any("points" in k or "feather_points" in k for k in keys.values()):
            for t, k in sorted(keys.items()):
                set_points(bezier, int(t), k.get("points", points), k.get("feather_points", item.get("feather_points")))
        else:
            set_points(bezier, first, points, item.get("feather_points"))
        for i in item.get("broken", []):  # points whose tangents aren't aligned (else they are realigned)
            bezier.setPointBroken(i, True)
            bezier.setFeatherPointBroken(i, True)
    bezier.setFeatherDistance(item["feather"], first)
    bezier.setFeatherFallOff(item["falloff"], first)
    bezier.setOpacity(item["opacity"], first)
    bezier.setColor(first, *item["color"])
    for t, k in sorted(keys.items()):
        if "feather" in k:
            bezier.setFeatherDistance(k["feather"], int(t))
        if "opacity" in k:
            bezier.setOpacity(k["opacity"], int(t))
        if "color" in k:
            bezier.setColor(int(t), *k["color"])
    set_choice(bezier.getCompositingOperatorParam(), item["operator"])
    if "falloff_curve" in item:
        set_choice(bezier.getParam("featherFallOffCurve"), item["falloff_curve"])
    if "transform" in item:
        set_transform(bezier, item["transform"])
    for t, (tx, ty) in sorted(item.get("transform_keys", {}).items()):
        bezier.getParam("translate").set(tx, ty, int(t))
    if "animate_dx" in item:
        t0, dx0, t1, dx1 = item["animate_dx"]
        bezier.getParam("translate").set(dx0, 0., int(t0))
        bezier.getParam("translate").set(dx1, 0., int(t1))
    # features that Natron lacks: the parameters that their issue would add
    if item.get("inverted"):
        param = bezier.getParam("inverted")
        if param is None:
            raise Unsupported("shapes have no inverted parameter (NatronGitHub/Natron#2657)")
        param.set(True)
    if "motionblur" in item:
        set_motion_blur(bezier, item)
    if "lifetime" in item:
        set_lifetime(bezier, item["lifetime"])
    return bezier


def add_stroke(roto, item):
    """A paint stroke: points (x, y, pressure), 10 ms apart."""
    try:
        stroke = roto.createStroke(getattr(NatronEngine.Natron.RotoStrokeType, STROKES[item["brush"]]))
    except NotImplementedError as e:
        raise Unsupported("%s (NatronGitHub/Natron#1909)" % e)
    check(stroke is not None, "createStroke(%s) failed" % item["brush"])
    check(stroke.addStroke([(x, y, p, 0.01 * i) for i, (x, y, p) in enumerate(item["points"])]), "addStroke failed")
    set_choice(stroke.getParam("lifeTime"), "All")  # a stroke is drawn on one frame by default
    stroke.getParam("brushSize").set(item["size"])
    stroke.getParam("brushHardness").set(item["hardness"])
    stroke.getParam("opacity").set(item["opacity"])
    stroke.getParam("color").set(item["color"][0], item["color"][1], item["color"][2], 1.)
    stroke.getParam("pressureOpacity").set(item["pressure_opacity"])
    stroke.getParam("pressureSize").set(item["pressure_size"])
    if "clone_offset" in item:
        stroke.getParam("cloneTranslate").set(*item["clone_offset"])
    if "clone_rotate" in item:
        stroke.getParam("cloneRotate").set(item["clone_rotate"])
    if "clone_scale" in item:
        stroke.getParam("cloneUniform").set(False)
        stroke.getParam("cloneScale").set(*item["clone_scale"])
    if "clone_center" in item:
        stroke.getParam("cloneCenter").set(*item["clone_center"])
    if "time_offset" in item:
        stroke.getParam("timeOffset").set(item["time_offset"])
        set_choice(stroke.getParam("timeOffsetMode"), "Relative")
    if "effect" in item:
        stroke.getParam("brushEffect").set(item["effect"])
    if item["brush"] == "reveal":
        set_choice(stroke.getParam("sourceType"), "background 2")
    if "source" in item:
        set_choice(stroke.getParam("sourceType"), item["source"])
    # the spacing of the reference renders (refgen.py): 0.1 unless the case gives one, also for a Smear stroke, whose
    # new strokes get 0.05
    stroke.getParam("brushSpacing").set(item.get("spacing", 0.1))
    if "pressure_hardness" in item:
        stroke.getParam("pressureHardness").set(item["pressure_hardness"])
    if "buildup" in item:
        stroke.getParam("buildUp").set(item["buildup"])
    if "operator" in item:
        set_choice(stroke.getParam("operator"), item["operator"])
    if "write_on" in item:
        stroke.getParam("strokeVisiblePortion").set(*item["write_on"])
    if "transform" in item:
        set_transform(stroke, item["transform"])
    for t, (tx, ty) in sorted(item.get("transform_keys", {}).items(), key=lambda kv: int(kv[0])):
        stroke.getParam("translate").set(tx, ty, int(t))
    for t, k in sorted(item.get("keys", {}).items(), key=lambda kv: int(kv[0])):
        for key, param in (("opacity", "opacity"), ("size", "brushSize"), ("hardness", "brushHardness")):
            if key in k:
                stroke.getParam(param).set(k[key], int(t))
        if "color" in k:
            stroke.getParam("color").set(k["color"][0], k["color"][1], k["color"][2], 1., int(t))
    if "lifetime" in item:
        set_lifetime(stroke, item["lifetime"])
    return stroke


LIFETIMES = {"single": "Single", "from_start": "From start", "to_end": "To end"}


def set_lifetime(item, lifetime):
    """The frames where a stroke or shape is drawn: single, from_start or to_end (frame), range (first, last)."""
    if lifetime["type"] == "range":
        # no range mode: Custom, with the Activated parameter keyed (a boolean keeps its value up to the next key)
        first, last = lifetime["range"]
        set_choice(item.getParam("lifeTime"), "Custom")
        activated = item.getParam("activated")
        activated.set(False, first - 1)
        activated.set(True, first)
        activated.set(False, last + 1)
        return
    check(lifetime["type"] in LIFETIMES, "unknown lifetime %r" % lifetime["type"])
    set_choice(item.getParam("lifeTime"), LIFETIMES[lifetime["type"]])
    item.getParam("lifeTimeFrame").set(lifetime["frame"])


def build(app, case):
    """Builds the scene of case; returns the node to render (the Merge of case["merge"], or the Roto node)."""
    plugin = "fr.inria.built-in.Roto" if case["node"] == "Roto" else "fr.inria.built-in.RotoPaint"
    node = app.createNode(plugin)
    check(node is not None, "createNode(%s) failed" % plugin)
    if case.get("bg"):
        bg = make_background(app, case["bg"])
        if case.get("bg_transform"):  # a Transform node between the background and the node
            transform = app.createNode("net.sf.openfx.TransformPlugin")
            check(transform is not None, "createNode(Transform) failed")
            transform.connectInput(0, bg)
            tr = case["bg_transform"]
            if "translate" in tr:
                transform.getParam("translate").set(*tr["translate"])
            for t, (tx, ty) in sorted(tr.get("translate_keys", {}).items(), key=lambda kv: int(kv[0])):
                transform.getParam("translate").set(tx, ty, int(t))  # an animated background
            bg = transform
        node.connectInput(0, bg)
    if case.get("bg2"):
        node.connectInput(1, make_background(app, case["bg2"]))
    if case.get("bg3"):
        node.connectInput(2, make_background(app, case["bg3"]))
    if case.get("mask"):
        mask = make_background(app, {"color": [0., 0., 0., 0.],
                                     "rect": {"box": case["mask"]["box"], "color": [1., 1., 1., 1.],
                                              "expand": case["mask"].get("expand", False)}})
        inputs = [node.getInputLabel(i) for i in range(node.getMaxInputCount())]
        node.connectInput(inputs.index("Mask"), mask)
        node.getParam("enableMask_Mask").set(True)
    # the channels the node draws: "alpha", "rgba", or "rgb" (its alpha passes through)
    for c in "RGB":
        node.getParam("NatronOfxParamProcess" + c).set(case["output"] in ("rgba", "rgb"))
    node.getParam("NatronOfxParamProcessA").set(case["output"] != "rgb")
    if case.get("premultiply"):
        node.getParam("premultiply").set(True)
    if "clip" in case:  # Clip To (by default Format, the reference host's default too)
        param = node.getParam("clipType")
        if param is None:
            raise Unsupported("the Roto node has no Clip To parameter, clip to %s (NatronGitHub/Natron#2330)"
                              % case["clip"])
        set_choice(param, case["clip"])
    if "global_motionblur" in case:
        set_global_motion_blur(node, case["global_motionblur"])
    out = node
    if case.get("merge"):  # the node as the A input of a Merge over a plate
        out = app.createNode("net.sf.openfx.MergePlugin")
        check(out is not None, "createNode(Merge) failed")
        set_choice(out.getParam("operation"), case["merge"]["operator"])
        out.connectInput(0, make_background(app, case["merge"]["plate"]))  # B
        out.connectInput(1, node)  # A
    if case.get("shift"):  # the output moved by shift, to compare what lies past the format
        out = translated(app, out, case["shift"])
    roto = node.getRotoContext()
    if case.get("layer_transform"):
        layer = roto.createLayer()  # selected: the items go into it
        if layer.getParam("translate") is None:
            raise Unsupported("layers have no transform parameters (NatronGitHub/Natron#2657)")
        set_transform(layer, case["layer_transform"])
    frame = case.get("frames", [1])[0]
    layers = {}
    for item in case["items"]:
        if item["type"] != "bezier":
            made = add_stroke(roto, item)
        elif item.get("open"):
            made = add_open_bezier(roto, item, frame)
        else:
            made = add_bezier(roto, item, frame)
        if "layer" in item:
            # its own layer in the base layer, the layers in the order they first appear (the first at the bottom);
            # the item goes on top of its layer, as items do in the base layer
            if item["layer"] not in layers:
                layers[item["layer"]] = roto.createLayer()
                roto.getBaseLayer().insertItem(0, layers[item["layer"]])
            layers[item["layer"]].insertItem(0, made)
    return out


def render(app, node, outdir, stem, frame, scale=None):
    """Renders node at frame in the project format (at a render scale if scale is set, to the writer's Proxy File);
    returns (width, height, RGBA values, rows from the bottom)."""
    planes = []
    for comps, suffix in (("RGB", "rgb"), ("Alpha", "a")):
        full_path = os.path.join(outdir, "%s_%s.pfm" % (stem, suffix))
        writer = app.createWriter(full_path)
        check(writer is not None, "createWriter(%s) failed" % full_path)
        writer.connectInput(0, node)
        writer.getParam("outputComponents").set(comps)
        writer.getParam("formatType").set("project")
        if scale is None:
            path = full_path
            app.render(writer, frame, frame)
        else:
            # a render at a reduced scale writes to the Proxy File, never to the File
            proxy = writer.getParam("proxy")
            if proxy is None:
                writer.destroy()
                raise Unsupported("the writer has no Proxy File: openfx-io's writers render at a render scale, to "
                                  "their Proxy File, only in builds with NatronGitHub/openfx-io#830")
            path = os.path.join(outdir, "%s_%s_proxy.pfm" % (stem, suffix))
            proxy.set(path)
            # the render scale that the Proxy File is for: the writer refuses another one
            proxy_scale = writer.getParam("proxyScale")
            check(proxy_scale is not None, "the writer has a Proxy File but no Proxy Scale (proxyScale)")
            proxy_scale.set(scale)
            app.render(writer, frame, frame, 1, scale)
            check(not os.path.isfile(full_path), "the render at the scale %g wrote the File %s" % (scale, full_path))
        check(os.path.isfile(path), "nothing was rendered to %s (is OCIO set?)" % path)
        planes.append(read_pfm(path))
        writer.destroy()
    (w, h, _, rgb), (_, _, _, a) = planes
    values = []
    for i in range(w * h):
        values.extend((rgb[3 * i], rgb[3 * i + 1], rgb[3 * i + 2], a[i]))
    return w, h, values


def compare(case, mine, ref, exclude=None):
    """(largest difference over the flat regions of the reference, mean absolute difference, absolute value of the
    mean signed difference) of the compared channels, leaving out the pixels in the box exclude (x1, y1, x2, y2, in
    pixels of the compared image, rows from the bottom) if set."""
    w, h, a = mine
    rw, rh, b = ref
    check((w, h) == (rw, rh), "sizes %dx%d and %dx%d" % (w, h, rw, rh))
    channels = COMPARED.get(case.get("compare", case["output"]), (0, 1, 2, 3))
    flat_max, total, signed, count = 0., 0., 0., 0
    for y in range(h):
        for x in range(w):
            if exclude and exclude[0] <= x < exclude[2] and exclude[1] <= y < exclude[3]:
                continue
            count += len(channels)
            for k in channels:
                j = (y * w + x) * 4 + k
                delta = min(max(a[j], 0.), 1.) - b[j]
                signed += delta
                d = abs(delta)
                total += d
                if d <= flat_max or not 0 < x < w - 1 or not 0 < y < h - 1:
                    continue
                v = b[j]
                if all(abs(b[((y + dy) * w + x + dx) * 4 + k] - v) < 1e-6 for dy in (-1, 0, 1) for dx in (-1, 0, 1)):
                    flat_max = d
    check(count > 0, "the box %s leaves out the whole image" % (exclude,))
    return flat_max, total / count, abs(signed) / count


def excluded_deviation(case, mine, box, value):
    """The largest difference between the compared channels of mine and value over the pixels in the box (x1, y1, x2,
    y2, in pixels of the compared image, rows from the bottom), not clipped; infinite if one of them is NaN."""
    w, h, a = mine
    channels = COMPARED.get(case.get("compare", case["output"]), (0, 1, 2, 3))
    worst = 0.
    for y in range(max(box[1], 0), min(box[3], h)):
        for x in range(max(box[0], 0), min(box[2], w)):
            for k in channels:
                v = a[(y * w + x) * 4 + k]
                if math.isnan(v):
                    return float("inf")
                worst = max(worst, abs(v - value))
    return worst


def crossings(image, line, channel, level):
    """The first and last positions along a row ({"row": y}) or a column ({"col": x}) where a channel (r, g, b or a)
    crosses level, interpolated linearly between pixel centres (x + 0.5); None if it never goes above level."""
    w, h, values = image
    k = "rgba".index(channel)
    if "row" in line:
        samples = [values[(line["row"] * w + x) * 4 + k] for x in range(w)]
    else:
        samples = [values[(y * w + line["col"]) * 4 + k] for y in range(h)]
    above = [i for i, v in enumerate(samples) if v > level]
    if not above:
        return None

    def edge(inside, outside):
        if not 0 <= outside < len(samples):
            return inside + 0.5
        a, b = samples[outside], samples[inside]
        return outside + 0.5 + (inside - outside) * (level - a) / (b - a)
    return edge(above[0], above[0] - 1), edge(above[-1], above[-1] + 1)


def extent_difference(case, mine, ref):
    """The largest difference, in pixels, between the ends of the painted extents of Natron and of the reference along
    the lines of case["extents"] (each {"row" or "col", "channel", "level"}): a stroke end or a brush width that
    differs by a pixel, which the other measures can't see along an antialiased edge."""
    worst = 0.
    for line in case["extents"]:
        a = crossings(mine, line, line["channel"], line["level"])
        b = crossings(ref, line, line["channel"], line["level"])
        if a is None or b is None:
            worst = max(worst, 0. if a == b else float(max(mine[0], mine[1])))
            continue
        worst = max(worst, abs(a[0] - b[0]), abs(a[1] - b[1]))
    return worst


def within(measures, tol):
    """Whether the measures of a frame are within the tolerance tol."""
    return (measures["max"] <= tol["max"] and measures["mean"] <= tol["mean"] and measures["signed"] <= tol["signed"]
            and measures.get("extent", 0.) <= tol.get("extent", 0.75))


def run_case(app, name, case, spec, outdir, failed_dir):
    """Renders and compares every frame of a case; returns (passed, measures), and with measures["bound"] whether the
    frames are within case["known"]["bound"] (a known difference: see bound_line())."""
    # the standard tolerance; a known difference is a strict failure at it, plus a twin at its "known" bound
    tol = dict(spec["tolerance"]["paint" if case["node"] == "RotoPaint" else "roto"])
    measures = {"tolerance": tol}
    try:
        node = build(app, case)
    except Unsupported as e:
        measures["unsupported"] = str(e)
        return False, measures
    passed = True
    for frame in case.get("frames", [1]):
        stem = "%s_%d" % (name, frame)
        try:
            mine = render(app, node, outdir, stem, frame, case.get("render_scale"))
        except Unsupported as e:
            measures["unsupported"] = str(e)
            return False, measures
        reference = os.path.join(HERE, "references", stem + ".png")
        reference_image = read_png16(reference)
        flat_max, mean, signed = compare(case, mine, reference_image)
        measures[str(frame)] = {"max": flat_max, "mean": mean, "signed": signed}
        if case.get("extents"):  # optional: off unless the case lists its lines
            measures[str(frame)]["extent"] = extent_difference(case, mine, reference_image)
        failed = not within(measures[str(frame)], tol)
        if "known" in case:
            bound = dict(tol)
            bound.update(case["known"].get("bound", {}))
            twin = measures[str(frame)]
            inside = True
            if "exclude" in case["known"]:  # the twin leaves out the region of the difference, and bounds it
                box = case["known"]["exclude"]
                check("exclude_value" in case["known"], "an excluded box needs its exclude_value")
                twin = dict(twin)
                twin["max"], twin["mean"], twin["signed"] = compare(case, mine, reference_image, box)
                twin["excluded"] = excluded_deviation(case, mine, box, case["known"]["exclude_value"])
                inside = twin["excluded"] <= tol["max"]
                measures[str(frame)]["twin"] = twin
            measures["bound"] = measures.get("bound", True) and within(twin, bound) and inside
        if failed:
            passed = False
            if failed_dir:
                write_png16(os.path.join(failed_dir, "%s-%s-output.png" % (NAME, stem)), *mine)
                shutil.copy(reference, os.path.join(failed_dir, "%s-%s-reference.png" % (NAME, stem)))
    return passed, measures


def bound_line(name, case, measures):
    """The result of the passing twin of a known difference, or None.

    A case that differs from the reference host is a strict expected failure (listed in ../known_failures/) at the
    standard tolerance, and has a twin, "<case>_bound", which must pass: case["known"]["bound"] is a looser tolerance
    (max, mean, signed, extent), set just above the measured difference, so that a difference that grows fails; or
    case["known"]["exclude"] is the box (x1, y1, x2, y2, in pixels of the compared image, rows from the bottom) where
    the images differ, which the twin leaves out (at the standard tolerance, unless "bound" loosens it), and bounds:
    there, every compared channel of Natron's render must be within the standard largest difference (0.01) of
    case["known"]["exclude_value"], what Natron draws there, and a NaN fails.
    case["known"]["note"] says what differs, by how much, why, and its issue. A case that can't be built
    ("unsupported") has no "known" entry, hence no twin: it has nothing to measure. A case with a "known" entry that
    raises has no measures, so its twin fails.
    """
    if "known" not in case:
        return None
    return "%s/%s_bound : %s" % (NAME, name, "PASS" if measures.get("bound") else "FAIL")


def main(app):
    """Runs the cases, appends their results to ROTO_PARITY_RESULTS; returns the exit status (1 if a case raised)."""
    ids = natron.getPluginIDs()
    missing = [p for p in PLUGINS if p not in ids]
    if missing:
        print("%s: plug-ins %s not found" % (NAME, ", ".join(missing)))
        return 1
    with open(os.path.join(HERE, "cases.json")) as f:
        spec = json.load(f)
    app.addFormat("%s %dx%d 1" % (FORMAT, spec["format"][0], spec["format"][1]))
    app.getProjectParam("outputFormat").set(FORMAT)
    wanted = [n for n in os.environ.get("ROTO_PARITY_CASES", "").split(",") if n]
    keep = os.environ.get("ROTO_PARITY_OUT")
    failed_dir = os.environ.get("ROTO_PARITY_FAILED")
    results_file = os.environ.get("ROTO_PARITY_RESULTS")
    measures, status = {}, 0
    with tempfile.TemporaryDirectory() as tmp:
        for name in sorted(spec["cases"]):
            if wanted and name not in wanted:
                continue
            case = spec["cases"][name]
            print("%s/%s: start" % (NAME, name))
            sys.stdout.flush()
            for node in app.getChildren():  # the nodes of the previous case
                node.destroy()
            try:
                passed, measures[name] = run_case(app, name, case, spec, keep or tmp, failed_dir)
            except Exception:  # pylint: disable=broad-except
                traceback.print_exc()
                passed, measures[name] = False, {"error": traceback.format_exc()}
                status = 1  # a case that raised fails the run, not only its line
            lines = ["%s/%s : %s" % (NAME, name, "PASS" if passed else "FAIL")]
            twin = bound_line(name, case, measures[name])
            if twin:
                lines.append(twin)
            print("%s %s" % (lines[0], json.dumps(measures[name])))
            if twin:
                print(twin)
            sys.stdout.flush()
            if results_file:  # as each case ends: a crash in a later case keeps the earlier results
                # LF, as the lines that runTests.sh writes (text mode would write CRLF on Windows)
                with open(results_file, "a", newline="\n") as f:
                    f.write("".join(line + "\n" for line in lines))
    if keep:
        with open(os.path.join(keep, "measures.json"), "w") as f:
            json.dump(measures, f, indent=1, sort_keys=True)
    return status


status = 1
try:
    status = main(natron.getInstance(0))
finally:
    sys.stdout.flush()
    natron.quit(status)
