"""Regression cases: one past bug each.

Params restored from a project, then the Source clip connected: some hosts
connect the clips after restoring a project's params, and report the connection
as a user edit. Quantize, PLogLin, Log2Lin, Clamp and ClipTest then overwrote
the restored Premult or R, G, B, A
(https://github.com/NatronGitHub/openfx-misc/issues/460). premult_restored also
runs on the later plug-ins of PREMULT_PLUGINS (Crosstalk, Toe, Histogram), which
never had that bug: they keep a restored Premult through the same premultChanged
code, which the case guards for every plug-in that has it. hostDemo cannot
reproduce that order. In Natron, Python param.set() changes a value as a project
load restores it (not as a user edit), and connectInput() then sends the clip's
instanceChanged as a user edit.

Retime 2's output frame range (its time domain) counts the input as whole
frames: it ends at the last output frame that starts inside the input. It was
one frame short below speed 1, e.g. 1-19 instead of 1-20 at speed 0.5 for
input frames 1-10 (https://github.com/NatronGitHub/openfx-misc/issues/524).
rendertest does not pass hostDemo --parametric yet (#569), so there Retime
uses its Duration param instead of the speed (see openfx-misc's
.github/tools/rendertest.sh).

STMap and IDistort read a UV channel of a layer other than the color layer
(e.g. a renderer's UV pass) as the constant 1: they asked the host for the
layer by its name instead of its OFX plane string
(https://github.com/NatronGitHub/openfx-misc/issues/603). hostDemo's
multiplane host has only the hard-coded layers.

DirBlur 2 Linear, on a Source that reaches past the format, outside of the format:
its region of interest covered only the samples, which there are the format's
nearest pixels, and not the Source under the pixel, so that the Source was
black in the mix with Mix below 1, and in the channels that are not blurred
(a version of DirBlur 2 before its release, in
https://github.com/NatronGitHub/openfx-misc/pull/544). hostDemo gives every
input the project as its format, or a file input its own box, so it cannot
build that Source.

Dissolve 2, Which past the last connected input: Natron gives Dissolve 64
inputs, and a Which between the last connected input and the next one faded
that input to black (Dissolve 1 still does; Dissolve 2 clamps Which to the last
connected input, https://github.com/NatronGitHub/openfx-misc/pull/578). With
only input 0 connected, a Which between 0 and 1 fades it to black, and a Which
of 1 or more renders black. hostDemo cannot run these cases: Dissolve 2 has 64
inputs only in Natron.

Shuffle 3 and 4 with only input A connected (B, their default input, unconnected),
their output channels read from A: since Natron 2.6 selects a menu's default option
when the selected one is missing (https://github.com/NatronGitHub/Natron/pull/3161),
the output layer was "none", the only option that the disconnected B gave, and the
render failed (black): "The output layer has no channels". Natron 2.5.0 rendered A's
channels. The output layer now keeps the color plane
(https://github.com/NatronGitHub/openfx-misc/pull/839, with SupportExt b52f30a).
Shuffle 2, whose default input is A, is tested too, and Shuffle 2 and 3 also in a
project saved by Natron 2.5.0, which had no Shuffle 4 (shuffle_a_only_2.5.0.ntp, made
by make_shuffle_a_only_project.py). hostDemo cannot load a project.

Issue numbers (#NNN) are those of https://github.com/NatronGitHub/openfx-misc/issues.
"""

import os

from natronlib import (CHANNEL_PLUGINS, CONSTANT, DIRBLUR, DIRBLUR_MAJOR, DIRBLUR_MAJOR_PARAM,
                       LAYER_RENAME, PREMULT_PLUGINS, SHUFFLE, STATISTICS, check, check_rgba,
                       connect, constant, create, layer_source, param, per_plugin, pixel_rgba,
                       process_param, require_plugins, rgba_mean, set_curve, set_option)


def premult_restored(app, plugin_id, major):
    """A restored Premult (off, edited by the user) stays off when Source is connected (#460).

    The premultiplied Constant would set it on (functional premult_fresh).
    """
    require_plugins(plugin_id, CONSTANT)
    node = create(app, plugin_id, major)
    # the values of a saved project: the user unticked Premult
    param(node, "premult").set(False)
    param(node, "premultChanged").set(True)
    connect(node, constant(app, (0.5, 0.25, 0.125, 0.5)))
    check(not param(node, "premult").get(),
          "Premult was set by the connection, although premultChanged is on")


def channels_restored(app, plugin_id, major):
    """Restored channels (R off, edited by the user) stay when Source is connected (#460).

    An RGBA input would tick R, G, B and A (functional channels_fresh).
    """
    require_plugins(plugin_id, CONSTANT)
    node = create(app, plugin_id, major)
    process_param(node, "R").set(False)
    param(node, "processChanged").set(True)
    restored = [process_param(node, c).get() for c in "RGBA"]
    connect(node, constant(app, (0.5, 0.25, 0.125, 1.)))
    got = [process_param(node, c).get() for c in "RGBA"]
    check(got == restored,
          "R, G, B, A are %s after the connection, expected the restored %s" % (got, restored))


# case name -> (function, extra arguments after app)
CASES = dict(per_plugin([premult_restored], PREMULT_PLUGINS),
             **per_plugin([channels_restored], CHANNEL_PLUGINS))


RETIME = "net.sf.openfx.Retime"


def retime_frame_range(app, major, speed, keys, reverse, last_input, expected):
    """The output frame range of Retime on a Constant with frames 1 to last_input (#524).

    Args:
        app: the Natron app.
        major: the major version of Retime.
        speed: the Speed param, if keys is empty.
        keys: the (time, value, interpolation) keys of Speed, or () for a constant speed. The
            interpolation ("Linear" or "Smooth") is set explicitly, not left to the host's
            default.
        reverse: the Reverse input param.
        last_input: the last frame of the input (the first is 1).
        expected: the expected (first, last) output frames.
    """
    from NatronEngine import Natron  # pylint: disable=import-error,import-outside-toplevel
    require_plugins(RETIME, CONSTANT)
    source = constant(app, (0.5, 0.25, 0.125, 1.))
    param(source, "frameRange").set(1, last_input)
    node = create(app, RETIME, major)
    connect(node, source)
    speed_param = param(node, "speed")
    if keys:
        kinds = {"Linear": Natron.KeyframeTypeEnum.eKeyframeTypeLinear,
                 "Smooth": Natron.KeyframeTypeEnum.eKeyframeTypeSmooth}
        for time, value, _ in keys:
            speed_param.setValueAtTime(value, time)
        for time, _, interpolation in keys:
            ok = speed_param.setInterpolationAtTime(time, kinds[interpolation])
            check(ok, "cannot set the Speed key at %g to %s" % (time, interpolation))
    else:
        speed_param.set(speed)
    param(node, "reverseInput").set(reverse)
    got = tuple(node.getFrameRange())
    check(got == expected, "frame range %s, expected %s" % (got, expected))


# Retime cases: name -> (major, speed, speed keys, reverse, last input frame, expected range).
# Version 2 unless the name says v1; the input is frames 1-10 (or 1-1, "one_frame").
RETIME_FRAME_RANGES = {
    "speed_0.5": (2, 0.5, (), False, 10, (1., 20.)),
    "speed_1": (2, 1., (), False, 10, (1., 10.)),
    "speed_2": (2, 2., (), False, 10, (1., 5.)),
    "speed_3": (2, 3., (), False, 10, (1., 4.)),
    # 10 / (1/49) is 490.00000000000006 in doubles: 490 output frames, not 491 (the tolerance of
    # the plug-in absorbs the rounding error)
    "speed_one_49th": (2, 1. / 49, (), False, 10, (1., 490.)),
    # the 31st output frame starts at 9.99999, inside the last input frame
    "speed_0.333333": (2, 0.333333, (), False, 10, (1., 31.)),
    "speed_0.5_reverse": (2, 0.5, (), True, 10, (1., 20.)),
    "speed_0.5_one_frame": (2, 0.5, (), False, 1, (1., 2.)),
    # the host default (the input range): a speed of 0 or below, or too slow (more than 1000
    # times the input)
    "speed_0": (2, 0., (), False, 10, (1., 10.)),
    "speed_1e-5": (2, 1e-5, (), False, 10, (1., 10.)),
    # animated speeds (the bisection), linear keys: a ramp from 0 to 1 over frames 1-11, then 1
    # (the integral is 5 at d = 10, then 5 + (d - 10): below 10 up to d = 14), and -1 up to
    # frame 5, then 1 from frame 6 (the integral is -4 at d = 4 and 5, then d - 9: below 10 up
    # to d = 18)
    "ramp": (2, None, ((1, 0., "Linear"), (11, 1., "Linear")), False, 10, (1., 15.)),
    "sign_change": (2, None, ((1, -1., "Linear"), (5, -1., "Linear"), (6, 1., "Linear")),
                    False, 10, (1., 19.)),
    # the same keys, smooth: the curve between the keys is not linear, and the integral is below
    # 10 up to d = 19, as a brute-force integration of the curve gives (before #524: 1-19, one
    # frame short)
    "sign_change_smooth": (2, None, ((1, -1., "Smooth"), (5, -1., "Smooth"), (6, 1., "Smooth")),
                           False, 10, (1., 20.)),
    # version 1 keeps the input range
    "v1_speed_0.5": (1, 0.5, (), False, 10, (1., 10.)),
}
CASES.update(("retime_frame_range/" + name, (retime_frame_range, args))
             for name, args in RETIME_FRAME_RANGES.items())


# the alpha curve (dimension) of ColorLookup's "lookupTable" param
COLOR_LOOKUP_ALPHA = 4


def color_lookup_alpha_unchecked(app, major, premult_a_checked):
    """ColorLookup with A unchecked multiplies the colour back by the source's alpha (#271).

    The output alpha is then the source's, so the colour must match it. Before #271, the
    colour was premultiplied by the alpha curve's value instead: with the alpha curve at
    0, R, G and B were 0. The source is premultiplied (Premult on) and the colour curves
    are the identity, so with A unchecked the expected output is the source. That bug can
    only come back in version 1: version 2 leaves the alpha unprocessed while (Un)premult
    is on, even with A checked
    (https://github.com/NatronGitHub/openfx-misc/issues/628), so with Premult on it gives
    the source whether A is checked or not. With Premult on and A checked, version 1
    processes the alpha and multiplies the colour by it: black. With Premult off and A
    checked, both give an alpha of 0 and keep the colour, which shows the curve is
    applied.

    Args:
        app: the Natron app.
        major: ColorLookup's major version.
        premult_a_checked: the output with Premult on and A checked.
    """
    require_plugins("net.sf.openfx.ColorLookupPlugin", CONSTANT, STATISTICS)
    source = (0.5, 0.25, 0.125, 0.5)
    node = create(app, "net.sf.openfx.ColorLookupPlugin", major)
    connect(node, constant(app, source))
    param(node, "premult").set(True)
    set_curve(param(node, "lookupTable"), COLOR_LOOKUP_ALPHA, [(0., 0.), (1., 0.)])
    process_param(node, "A").set(True)
    check_rgba(rgba_mean(app, node), premult_a_checked,
               "ColorLookup, alpha curve 0, A checked, Premult on")
    process_param(node, "A").set(False)
    check_rgba(rgba_mean(app, node), source, "ColorLookup, alpha curve 0, A unchecked")
    param(node, "premult").set(False)
    process_param(node, "A").set(True)
    check_rgba(rgba_mean(app, node), (0.5, 0.25, 0.125, 0.),
               "ColorLookup, alpha curve 0, A checked, Premult off")


# ColorLookup's major -> the output with Premult on, A checked and the alpha curve at 0
COLOR_LOOKUP_ALPHA_UNCHECKED = {1: (0., 0., 0., 0.), 2: (0.5, 0.25, 0.125, 0.5)}
CASES.update(("color_lookup_alpha_unchecked/v%d" % major,
              (color_lookup_alpha_unchecked, (major, expected)))
             for major, expected in COLOR_LOOKUP_ALPHA_UNCHECKED.items())


HISTEQ = "net.sf.cimg.CImgHistEQ"
EXPRESSION = "net.sf.cimg.CImgExpression"


def histeq_finite_range(app, major, bad):
    """HistEQCImg Mode Input Range equalizes over the range of the finite values.

    hostDemo inputs must be finite, so ExpressionCImg makes the bad column here.
    The source is 64x48: a grey 0.25 at x < 32, 0.75 at x >= 32, and the bad value
    (NaN, +inf or -inf) at x = 0. Over the other 63 columns, 0.25 becomes
    0.25 + 0.5 * 31 / 63 (the share of the pixels at its level), 0.75 stays. The
    range was that of CImg's min_max(), which starts from the first value: NaN
    there gave a NaN range, which left the image unchanged, and an infinite value
    an infinite range, which made every pixel infinite or NaN.
    """
    require_plugins(HISTEQ, EXPRESSION, CONSTANT, STATISTICS)
    source = constant(app, (0.25, 0.25, 0.25, 1.))
    set_option(source, "extent", "size")
    param(source, "bottomLeft").set(0., 0.)
    param(source, "size").set(64., 48.)
    expression = create(app, EXPRESSION, 2)
    connect(expression, source)
    param(expression, "expression").set("c==3?1:x==0?%s:x<32?0.25:0.75" % bad)
    node = create(app, HISTEQ, major)
    if major >= 3:
        # version 2 has no Mode (it always equalizes over the input range); 3 defaults to Fraction
        set_option(node, "mode", "inputRange")
    connect(node, expression)
    # Premult off: unpremultiplying (by alpha 1) would clamp an infinite value to the largest
    # finite float, which is then equalized as such
    param(node, "premult").set(False)
    stats = create(app, STATISTICS, 1)
    connect(stats, node)
    param(stats, "restrictToRectangle").set(True)
    param(stats, "bottomLeft").set(1., 0.)
    param(stats, "size").set(63., 48.)
    param(stats, "analyzeFrame").trigger()
    mean = param(stats, "statMean")
    got = tuple(mean.getValue(i) for i in range(4))
    grey = (31 * (0.25 + 0.5 * 31 / 63) + 32 * 0.75) / 63
    check_rgba(got, (grey, grey, grey, 1.),
               "HistEQCImg %d, Input Range, %s at x = 0" % (major, bad))


for _major in (2, 3):
    for _name, _bad in (("nan", "0/0"), ("inf", "1/0"), ("minus_inf", "-1/0")):
        CASES["histeq_finite_range/%s/%d" % (_name, _major)] = (histeq_finite_range,
                                                                (_major, _bad))


RAMP = "net.sf.openfx.Ramp"
# the UV layer of the uv_layer cases: U is 0.3 and V is 0.6 (the color layer is 1). Not 0.25:
# STMap 2 at U = V = 1 (the bug) gives 0.25 on both ramps (its filter half outside, at the corner).
UV_LAYER = "uvpass"
UV_LAYER_UV = (0.3, 0.6)
UV_PLUGINS = [
    ("net.sf.openfx.STMap", 3),
    ("net.sf.openfx.STMap", 2),
    ("net.sf.openfx.IDistort", 3),
    ("net.sf.openfx.IDistort", 2),
]


def _ramp(app, rod, axis):
    """A Ramp from 0 to 1 across the frame rod, along axis (0: x, 1: y)."""
    node = create(app, RAMP, 3)
    param(node, "point0").set(rod.x1, rod.y1)
    if axis == 0:
        param(node, "point1").set(rod.x2, rod.y1)
    else:
        param(node, "point1").set(rod.x1, rod.y2)
    return node


def uv_layer(app, plugin_id, major):
    """STMap, IDistort: U and V taken from a layer other than the color layer (#603).

    The UV input's uvpass layer has U 0.3 and V 0.6; before #603 they read as 1.
    STMap samples the source at (0.3, 0.6) of the frame: on a ramp along x, the output
    is 0.3, and on a ramp along y, 0.6. IDistort subtracts a UV Offset of (0.3, 0.6),
    so that it samples the source where it is, and multiplies by a UV Scale of 200 (a
    shift of 140 and 80 pixels with the U and V of 1): the output is its ramp source.
    """
    require_plugins(plugin_id, RAMP, CONSTANT, LAYER_RENAME, SHUFFLE, STATISTICS)
    uv = layer_source(app, UV_LAYER, UV_LAYER_UV + (0., 1.))
    rod = uv.getRegionOfDefinition(1, 0)
    check(rod.x2 - rod.x1 >= 100 and rod.y2 - rod.y1 >= 100,
          "the frame is %gx%g" % (rod.x2 - rod.x1, rod.y2 - rod.y1))
    stmap = plugin_id.endswith("STMap")
    for axis in (0, 1):
        source = _ramp(app, rod, axis)
        node = create(app, plugin_id, major)
        # the inputs in the order of their definition: STMap has UV first, IDistort Source
        uv_input = 0 if stmap else 1
        check(node.connectInput(1 - uv_input, source), "cannot connect Source")
        check(node.connectInput(uv_input, uv), "cannot connect UV")
        set_option(node, "channelU", UV_LAYER + ".R")
        set_option(node, "channelV", UV_LAYER + ".G")
        if stmap:
            # half a pixel of the smallest frame allowed above (100 pixels)
            expected, tolerance = UV_LAYER_UV[axis], 0.005
        else:
            param(node, "uvOffset").set(*UV_LAYER_UV)
            param(node, "uvScale").set(200., 200.)
            expected, tolerance = rgba_mean(app, source)[0], 1e-3
        got = rgba_mean(app, node)[0]
        check(abs(got - expected) <= tolerance,
              "%s along %s: the mean red is %.6g, expected %.6g"
              % ("a ramp" if stmap else "a shift", "xy"[axis], got, expected))


CASES.update(("uv_layer/%s/%d" % (plugin_id, major), (uv_layer, (plugin_id, major)))
             for plugin_id, major in UV_PLUGINS)


TRANSFORM = "net.sf.openfx.TransformPlugin"


def dirblur_linear_outside_format(app, mix):
    """DirBlur 2 Linear outside of the format: the Source under the pixel is in the output.

    A white Constant moved 200 pixels right (its box ends at x = 2120, the format at 1920);
    Linear, Length 10, Angle 90: the samples of x = 2000 read the format's nearest pixel, white.
    At Mix 0.5, the Source there, white, is mixed in: R, G, B are 1 (0.5 with the Source left
    out). Alpha is not blurred: it is the Source's, 1, at any Mix (0 with the Source left out).
    """
    require_plugins(DIRBLUR, TRANSFORM, CONSTANT, STATISTICS)
    move = create(app, TRANSFORM, 1)
    connect(move, constant(app, (1., 1., 1., 1.)))
    param(move, "translate").set(200., 0.)
    node = create(app, DIRBLUR, DIRBLUR_MAJOR, major_param=DIRBLUR_MAJOR_PARAM)
    connect(node, move)
    set_option(node, "type", "linear")
    param(node, "length").set(10.)
    param(node, "angle").set(90.)
    param(node, "mix").set(mix)
    stats = create(app, STATISTICS, 1)
    connect(stats, node)
    check_rgba(pixel_rgba(stats, 2000, 500), (1., 1., 1., 1.),
               "DirBlur 2 Linear, Mix %g, at x = 2000, outside the format" % mix)


CASES["dirblur_linear_outside_format/mix_0.5"] = (dirblur_linear_outside_format, (0.5,))
CASES["dirblur_linear_outside_format/mix_1"] = (dirblur_linear_outside_format, (1.,))


DISSOLVE = "net.sf.openfx.DissolvePlugin"
# the colours of Dissolve's inputs 0, 1 and 2
DISSOLVE_INPUTS = [(1., 0., 0., 1.), (0., 1., 0., 1.), (0., 0., 1., 1.)]


def dissolve_which(app, connected, which, expected):
    """Checks Dissolve 2's output with inputs 0 to connected - 1 connected.

    https://github.com/NatronGitHub/openfx-misc/pull/578. The inputs are
    Constants, connected by their labels "0", "1", "2" (in Natron, the Mask
    input comes before input 2).
    """
    require_plugins(DISSOLVE, CONSTANT, STATISTICS)
    node = create(app, DISSOLVE, 2)
    labels = [node.getInputLabel(i) for i in range(node.getMaxInputCount())]
    for i, rgba in enumerate(DISSOLVE_INPUTS[:connected]):
        check(str(i) in labels, "Dissolve has no input %d: %s" % (i, labels))
        source = constant(app, rgba)
        check(node.connectInput(labels.index(str(i)), source),
              "cannot connect input %d of Dissolve" % i)
    param(node, "which").set(which)
    check_rgba(rgba_mean(app, node), expected,
               "Dissolve 2, %d inputs connected, Which %g" % (connected, which))


for _connected, _which, _expected in (
        # one input: it fades to black towards input 1, which is not connected
        (1, 0.5, (0.5, 0., 0., 0.5)),
        (1, 1.5, (0., 0., 0., 0.)),
        # Which past the last connected input renders that input (it used to fade to black)
        (2, 0.5, (0.5, 0.5, 0., 1.)),
        (2, 1.5, (0., 1., 0., 1.)),
        (2, 2., (0., 1., 0., 1.)),
        (3, 1.5, (0., 0.5, 0.5, 1.)),
        (3, 2., (0., 0., 1., 1.)),
        (3, 2.5, (0., 0., 1., 1.))):
    CASES["dissolve_which/inputs_%d/which_%g" % (_connected, _which)] = (
        dissolve_which, (_connected, _which, _expected))


# The Natron 2.5.0 project of shuffle_a_only (make_shuffle_a_only_project.py makes it): a Constant
# "Src" of SHUFFLE_A_ONLY_SOURCE into input A only of "Shuffle2" and "Shuffle3", with the output
# channels of SHUFFLE_A_ONLY_CHANNELS
SHUFFLE_A_ONLY_PROJECT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                      "shuffle_a_only_2.5.0.ntp")
SHUFFLE_A_ONLY_SOURCE = (0.1, 0.2, 0.3, 0.4)
# output channel -> A's channel: R from blue, G from green, B from red, A from alpha
SHUFFLE_A_ONLY_CHANNELS = (("outputR", "B"), ("outputG", "G"), ("outputB", "R"), ("outputA", "A"))
COLOR_PLANE = "uk.co.thefoundry.OfxImagePlaneColour"


def shuffle_a_only(app, major, saved):
    """Shuffle with only input A connected renders the channels of A that it selects.

    The default input of Shuffle 3 and 4 is B; Shuffle 2's is A. The output layer is the color plane, and
    the output is A's blue, green, red and alpha, (0.3, 0.2, 0.1, 0.4), not black. saved: the
    Shuffle of the Natron 2.5.0 project SHUFFLE_A_ONLY_PROJECT, whose menus must load as saved;
    else a new one.
    """
    require_plugins(SHUFFLE, CONSTANT, STATISTICS)
    channels = dict((name, "A.%s.%s" % (COLOR_PLANE, c)) for name, c in SHUFFLE_A_ONLY_CHANNELS)
    if saved:
        loaded = app.loadProject(SHUFFLE_A_ONLY_PROJECT)
        check(loaded is not None, "cannot load %s" % SHUFFLE_A_ONLY_PROJECT)
        node = loaded.getNode("Shuffle%d" % major)
        check(node is not None, "the project has no Shuffle%d" % major)
        for name, option in channels.items():
            got = str(param(node, name).getValueID())
            check(got == option, "%s is %s after the load, expected %s" % (name, got, option))
        app = loaded
    else:
        node = create(app, SHUFFLE, major)
        labels = [str(node.getInputLabel(i)) for i in range(node.getMaxInputCount())]
        check("A" in labels, "Shuffle %d has no input A: %s" % (major, labels))
        check(node.connectInput(labels.index("A"), constant(app, SHUFFLE_A_ONLY_SOURCE)),
              "cannot connect A")
        for name, option in channels.items():
            set_option(node, name, option)
    labels = [str(node.getInputLabel(i)) for i in range(node.getMaxInputCount())]
    check(node.getInput(labels.index("B")) is None, "B is connected")
    output_layer = str(param(node, "outputLayer").getValueID())
    check(output_layer == COLOR_PLANE, "the output layer is %r, expected the color plane (options %s)"
          % (output_layer, [str(o) for o in param(node, "outputLayer").getOptions()]))
    r, g, b, a = SHUFFLE_A_ONLY_SOURCE
    check_rgba(rgba_mean(app, node), (b, g, r, a),
               "Shuffle %d, only A connected%s" % (major, ", Natron 2.5.0 project" if saved else ""))


for _major in (2, 3, 4):
    CASES["shuffle_a_only/new/%d" % _major] = (shuffle_a_only, (_major, False))
# Natron 2.5.0 had no Shuffle 4
for _major in (2, 3):
    CASES["shuffle_a_only/natron_2.5.0/%d" % _major] = (shuffle_a_only, (_major, True))
