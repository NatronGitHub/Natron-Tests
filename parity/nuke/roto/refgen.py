"""Builds one case of a cases.json in the reference host and writes <OUTDIR>/<case>_<frame>.exr (RGBA, 32-bit float).

Run by run.sh, one reference-host process per case (see README.md). Env: CASES_JSON, CASE, OUTDIR. Prints one
"RESULT {json}" line: the files written, the warnings (an attribute that the reference host refused, which makes the
reference wrong) and the error, if any.
"""
import json
import os
import re
import traceback

import nuke
import nuke.rotopaint as rp

A = rp.AnimAttributes
# the reference host's values of the blending modes, brush tools (brush type, paint source, blending mode; the source of
# each tool is the default of the reference host's tool, from the "toolbox" knob of a new RotoPaint node: clone
# foreground, eraser background, reveal the second background), sources (Natron's names), fall-off curves (Natron's
# names) and lifetimes
BLEND = {"over": 0, "max": 1, "multiply": 2, "color-burn": 3, "min": 4, "screen": 5, "color-dodge": 6, "plus": 7,
         "overlay": 8, "soft-light": 9, "hard-light": 10, "from": 11, "minus": 12, "difference": 13, "exclusion": 14}
TOOLS = {"solid": (0, 0, None), "smear": (1, 2, None), "blur": (2, 1, None), "sharpen": (3, 1, None),
         "clone": (0, 1, None), "reveal": (0, 3, None), "eraser": (0, 2, None), "dodge": (0, 2, "color-dodge"),
         "burn": (0, 2, "color-burn")}
SOURCES = {"foreground": 1, "background": 2, "background 2": 3, "background 3": 4}
FALLOFF_CURVES = {"linear": 0, "easeIn": 1, "easeOut": 2, "smooth": 3}
# measured: N is the start frame (single, frame to end, range), M the end frame (start to frame, range)
LIFETIMES = {"single": 2, "from_start": 1, "to_end": 3, "range": 4}
RGB = ("kRedAttribute", "kGreenAttribute", "kBlueAttribute")


class Scene:
    """The nodes and the curves of one case, and its RESULT log."""

    def __init__(self, name, case):
        self.name = name
        self.case = case
        self.log = {"case": name, "warnings": []}
        self.node = None
        self.curves = None
        self.layer = None  # the layer the items go into: the base layer, or the case's transformed layer
        self.layers = {}  # the items' own layers, by name

    def attr(self, item, key, value, time=None):
        """Sets an attribute of a shape or stroke (at a time: a key); a refused attribute is a warning."""
        attributes = item.getAttributes()
        k = getattr(A, key, key)
        try:
            if time is None:
                attributes.set(k, value)
            else:
                attributes.set(time, k, value)
        except Exception as e:  # pylint: disable=broad-except
            self.log["warnings"].append("set %s=%r: %s" % (key, value, e))

    def add_on_top(self, element, item):
        """Puts element on top of the case's layer, or of the item's own layer (layers in the order they first appear,
        the first at the bottom), as Natron's harness does."""
        target = self.layer
        if "layer" in item:
            if item["layer"] not in self.layers:
                self.layers[item["layer"]] = rp.Layer(self.curves)
                self.layer.insert(0, self.layers[item["layer"]])
            target = self.layers[item["layer"]]
        target.insert(0, element)

    def set_lifetime(self, element, item):
        """The frames where a shape or stroke is drawn (see LIFETIMES)."""
        if "lifetime" not in item:
            return
        lifetime = item["lifetime"]
        self.attr(element, "kLifeTimeTypeAttribute", LIFETIMES[lifetime["type"]])
        first, last = lifetime.get("range", [lifetime.get("frame", 1), lifetime.get("frame", 1)])
        self.attr(element, "kLifeTimeNAttribute", first)
        self.attr(element, "kLifeTimeMAttribute", last)

    def add_shape(self, item):
        """A Bezier shape, its points, feather, attributes, keys and transform."""
        shape = rp.Shape(self.curves)
        for p in item["points"]:
            shape.append([p[0], p[1]])
        keys = item.get("keys", {})
        if any("points" in k or "feather_points" in k for k in keys.values()):
            for t, k in sorted(keys.items()):
                set_points(shape, k.get("points", item["points"]), k.get("feather_points", item.get("feather_points")),
                           int(t))
        else:
            set_points(shape, item["points"], item.get("feather_points"))
        for i in item.get("broken", []):  # the points whose tangents aren't aligned
            for point in (shape[i].center, shape[i].leftTangent, shape[i].rightTangent, shape[i].featherCenter):
                point.setFlag(rp.FlagType.eBreakFlag, True)
        if item.get("open"):
            # measured with 17.1v3: the open flag is accepted, but the shape still renders as a closed, filled one,
            # and the Python API has no other way to make an open spline: refuse (no EXR is written), rather than make
            # a wrong reference
            raise ValueError("no open spline through the Python API (the open flag renders a closed fill)")
        self.add_on_top(shape, item)
        self.attr(shape, "kOpacityAttribute", item["opacity"])
        for key, value in zip(RGB, item["color"]):
            self.attr(shape, key, value)
        self.attr(shape, "kBlendingModeAttribute", BLEND[item["operator"]])
        self.attr(shape, "kFeatherOnAttribute", 1)
        self.attr(shape, "kFeatherXAttribute", item["feather"])
        self.attr(shape, "kFeatherYAttribute", item["feather"])
        self.attr(shape, "kFeatherFallOffAttribute", item["falloff"])
        self.attr(shape, "kFeatherTypeAttribute", FALLOFF_CURVES[item.get("falloff_curve", "linear")])
        self.attr(shape, "kLifeTimeTypeAttribute", 0)
        self.set_lifetime(shape, item)
        for t, k in sorted(keys.items()):
            if "feather" in k:
                self.attr(shape, "kFeatherXAttribute", k["feather"], int(t))
                self.attr(shape, "kFeatherYAttribute", k["feather"], int(t))
            if "opacity" in k:
                self.attr(shape, "kOpacityAttribute", k["opacity"], int(t))
            for key, value in zip(RGB, k.get("color", ())):
                self.attr(shape, key, value, int(t))
        if item.get("inverted"):
            self.attr(shape, "kInvertedAttribute", 1)
        if "transform" in item:
            transform_keys(shape.getTransform(), item["transform"])
        for t, (tx, ty) in sorted(item.get("transform_keys", {}).items()):
            shape.getTransform().addTranslationKey(int(t), tx, ty, 0)
        if "animate_dx" in item:
            t0, dx0, t1, dx1 = item["animate_dx"]
            shape.getTransform().addTranslationKey(t0, dx0, 0, 0)
            shape.getTransform().addTranslationKey(t1, dx1, 0, 0)
        if item.get("motionblur"):
            self.attr(shape, "kMotionBlurOnAttribute", 1)
            self.attr(shape, "kMotionBlurAttribute", item["motionblur"])
            self.attr(shape, "kMotionBlurShutterAttribute", item["shutter"])
            self.attr(shape, "kMotionBlurShutterOffsetTypeAttribute", 0)
        return shape

    def add_stroke(self, item):
        """A paint stroke, its brush, source, attributes, keys and transform."""
        stroke = rp.Stroke(self.curves)
        for x, y, pressure in item["points"]:
            stroke.append([x, y, pressure])
        self.add_on_top(stroke, item)
        brush_type, source, blending = TOOLS[item["brush"]]
        self.attr(stroke, "kBrushTypeAttribute", brush_type)
        self.attr(stroke, "kSourceAttribute", source)
        if blending:
            self.attr(stroke, "kBlendingModeAttribute", BLEND[blending])
        self.attr(stroke, "kBrushSizeAttribute", item["size"])
        self.attr(stroke, "kHardnessAttribute", item["hardness"])
        self.attr(stroke, "kOpacityAttribute", item["opacity"])
        self.attr(stroke, "kBrushSpacingAttribute", item.get("spacing", 0.1))
        self.attr(stroke, "kBuildUpAttribute", 1)
        for key, value in zip(RGB, item["color"]):
            self.attr(stroke, key, value)
        self.attr(stroke, "kDynamicSizeAttribute", int(item["pressure_size"]))
        self.attr(stroke, "kDynamicTransparencyAttribute", int(item["pressure_opacity"]))
        self.attr(stroke, "kLifeTimeTypeAttribute", 0)
        if "clone_offset" in item:
            self.attr(stroke, "kSourceTranslateXAttribute", item["clone_offset"][0])
            self.attr(stroke, "kSourceTranslateYAttribute", item["clone_offset"][1])
        if "clone_rotate" in item:
            self.attr(stroke, "kSourceRotateAttribute", item["clone_rotate"])
        if "clone_scale" in item:
            self.attr(stroke, "kSourceScaleXAttribute", item["clone_scale"][0])
            self.attr(stroke, "kSourceScaleYAttribute", item["clone_scale"][1])
        if "clone_center" in item:
            self.attr(stroke, "kSourcePivotPointXAttribute", item["clone_center"][0])
            self.attr(stroke, "kSourcePivotPointYAttribute", item["clone_center"][1])
        if "time_offset" in item:
            self.attr(stroke, "kSourceTimeOffsetAttribute", item["time_offset"])
            self.attr(stroke, "kSourceTimeOffsetTypeAttribute", 0)
        if "effect" in item:
            self.attr(stroke, "kEffectParameter1Attribute", item["effect"])
        if "transform" in item:
            transform_keys(stroke.getTransform(), item["transform"])
        for t, (tx, ty) in sorted(item.get("transform_keys", {}).items()):
            stroke.getTransform().addTranslationKey(int(t), tx, ty, 0)
        if "pressure_hardness" in item:
            self.attr(stroke, "kDynamicHardnessAttribute", int(item["pressure_hardness"]))
        if "buildup" in item:
            self.attr(stroke, "kBuildUpAttribute", int(item["buildup"]))
        if "operator" in item:
            self.attr(stroke, "kBlendingModeAttribute", BLEND[item["operator"]])
        if "source" in item:
            self.attr(stroke, "kSourceAttribute", SOURCES[item["source"]])
        if "write_on" in item:
            self.attr(stroke, "kWriteOnStartAttribute", item["write_on"][0])
            self.attr(stroke, "kWriteOnEndAttribute", item["write_on"][1])
        self.set_lifetime(stroke, item)
        for t, k in sorted(item.get("keys", {}).items()):
            for key, attribute in (("opacity", "kOpacityAttribute"), ("size", "kBrushSizeAttribute"),
                                   ("hardness", "kHardnessAttribute")):
                if key in k:
                    self.attr(stroke, attribute, k[key], int(t))
            for key, value in zip(RGB, k.get("color", ())):
                self.attr(stroke, key, value, int(t))
        return stroke

    def build(self):
        """Makes the node, its inputs and its items; returns the node to write (the Merge of a "merge" case)."""
        case = self.case
        self.node = getattr(nuke.nodes, case["node"])()
        node = self.node
        node["format"].setValue("parity")
        node["output"].setValue(case["output"])
        if case.get("premultiply"):
            node["premultiply"].setValue("rgb")
        if case.get("clip"):  # Clip To; "union" and "intersect" are with the format
            full = {"union": "union bbox+format", "intersect": "intersect bbox+format"}
            wanted = full.get(case["clip"], case["clip"])
            node["cliptype"].setValue(wanted)
            if node["cliptype"].value() != wanted:  # a value the reference host didn't take: a wrong reference
                self.log["warnings"].append("cliptype %r: the reference host has %r"
                                            % (wanted, node["cliptype"].value()))
        if case.get("bg"):
            bg = background(case["bg"])
            if case.get("bg_transform"):  # a Transform node between the background and the node
                transform = nuke.nodes.Transform()
                transform.setInput(0, bg)
                transform["translate"].setValue(case["bg_transform"]["translate"])
                bg = transform
            node.setInput(0, bg)
        if case.get("bg2"):
            node.setInput(case.get("bg2_input", 2), background(case["bg2"]))
        if case.get("bg3"):
            node.setInput(3, background(case["bg3"]))  # input 3: background 2 (Natron's Bg3)
        if case.get("mask"):
            mask = nuke.nodes.Rectangle()
            mask["area"].setValue(case["mask"]["box"])
            mask["color"].setValue([1, 1, 1, 1])
            mask["softness"].setValue(0)
            node.setInput(1, mask)  # the mask input (measured: input 1 masks, with maskChannelMask)
            node["maskChannelMask"].setValue("rgba.alpha")
        self.curves = node["curves"]
        self.layer = self.curves.rootLayer
        if case.get("layer_transform"):
            self.layer = rp.Layer(self.curves)
            self.curves.rootLayer.append(self.layer)
            transform_keys(self.layer.getTransform(), case["layer_transform"])
        for item in case["items"]:
            element = self.add_shape(item) if item["type"] == "bezier" else self.add_stroke(item)
            for key, value in item.get("ref_attrs", {}).items():
                self.attr(element, key, value)
        self.curves.changed()
        if not case.get("merge"):
            return node
        merge = nuke.nodes.Merge2(operation=case["merge"]["operator"])
        merge.setInput(0, background(case["merge"]["plate"]))  # B
        merge.setInput(1, node)  # A
        return merge


def background(bg):
    """A Constant of bg["color"] (alpha-only if bg["channels"] is "alpha"), over bg["extent"] if set (larger than the
    format), cropped to bg["crop"] if set, with an optional Rectangle on it."""
    constant = nuke.nodes.Constant(format="parity")
    if bg.get("channels") == "alpha":  # an alpha-only image: its colour knob then has one value, the alpha
        constant["channels"].setValue("alpha")
        constant["color"].setValue(bg["color"][3])
    else:
        constant["color"].setValue(bg["color"])
    if "extent" in bg:  # a background larger than the format (x1 y1 x2 y2): a Crop that enlarges its box, not black
        # outside, so that the image repeats the Constant's edge pixels there
        extent = nuke.nodes.Crop()
        extent.setInput(0, constant)
        extent["box"].setValue(bg["extent"])
        extent["crop"].setValue(False)
        constant = extent
    if "crop" in bg:  # the region of definition of the background, black outside (a transparent border of 1 pixel)
        crop = nuke.nodes.Crop()
        crop.setInput(0, constant)
        crop["box"].setValue(bg["crop"])
        crop["crop"].setValue(True)
        constant = crop
    if "rect" not in bg:
        return constant
    rect = nuke.nodes.Rectangle()
    rect.setInput(0, constant)
    if "keys" in bg["rect"]:
        rect["area"].setAnimated()
        for t, box in bg["rect"]["keys"].items():
            for i, v in enumerate(box):
                rect["area"].setValueAt(v, int(t), i)
    else:
        rect["area"].setValue(bg["rect"]["box"])
    rect["color"].setValue(bg["rect"]["color"])
    rect["softness"].setValue(0)
    return rect


def transform_keys(transform, tr, time=1):
    """Keys the pivot, translation, rotation and scale of a transform at time."""
    cx, cy = tr.get("center", [0., 0.])
    transform.addPivotPointKey(time, cx, cy, 0)
    transform.addTranslationKey(time, tr["translate"][0], tr["translate"][1], 0)
    transform.addRotationKey(time, 0, 0, tr.get("rotate", 0.))
    transform.addScaleKey(time, tr["scale"][0], tr["scale"][1], 1)


def set_points(shape, points, feather_points, time=None):
    """Sets the points of a shape (x, y, left tangent, right tangent, absolute) and their feather points (the points
    if None), at a time: a key."""
    for i, p in enumerate(points):
        f = feather_points[i] if feather_points else p
        cp = shape[i]
        values = ((cp.center, (p[0], p[1])), (cp.leftTangent, (p[2] - p[0], p[3] - p[1])),
                  (cp.rightTangent, (p[4] - p[0], p[5] - p[1])), (cp.featherCenter, (f[0] - p[0], f[1] - p[1])),
                  (cp.featherLeftTangent, (f[2] - f[0], f[3] - f[1])),
                  (cp.featherRightTangent, (f[4] - f[0], f[5] - f[1])))
        for point, (x, y) in values:
            if time is None:
                point.setPosition(rp.CVec2(x, y))
            else:
                point.addPositionKey(time, rp.CVec2(x, y))


def main():
    """Builds the case named by $CASE and writes its frames; prints the RESULT line."""
    with open(os.environ["CASES_JSON"]) as f:
        spec = json.load(f)
    name = os.environ["CASE"]
    outdir = os.environ["OUTDIR"]
    case = spec["cases"][name]
    width, height = spec["format"]
    nuke.root()["format"].setValue(nuke.addFormat("%d %d 1 parity" % (width, height)))
    frames = case.get("frames", [case.get("frame", 1)])
    nuke.root()["first_frame"].setValue(1)
    nuke.root()["last_frame"].setValue(max(10, max(frames)))
    scene = Scene(name, case)
    mine = re.compile(re.escape(name) + r"_\d{4}\.exr$")  # not those of a case whose name starts with this one
    try:
        for stale in [x for x in os.listdir(outdir) if mine.match(x)]:  # an earlier run's, which would count as written
            os.remove(os.path.join(outdir, stale))
        out = scene.build()
        path = os.path.join(outdir, name + "_####.exr")
        writer = nuke.nodes.Write(file=path, file_type="exr")
        writer["channels"].setValue("rgba")
        writer["datatype"].setValue("32 bit float")
        writer.setInput(0, out)
        if case.get("render_scale"):
            nuke.root()["proxy_type"].setValue("scale")
            nuke.root()["proxy_scale"].setValue(case["render_scale"])
            nuke.root()["proxy"].setValue(True)
            writer["proxy"].setValue(path)
        for frame in frames:
            nuke.execute(writer, frame, frame)
        scene.log["written"] = sorted(x for x in os.listdir(outdir) if mine.match(x))
        scene.log["channels"] = scene.node.channels()
    except Exception:  # pylint: disable=broad-except
        scene.log["error"] = traceback.format_exc()
    print("RESULT " + json.dumps(scene.log))


if __name__ == "__main__":
    main()
