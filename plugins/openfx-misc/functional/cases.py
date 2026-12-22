"""Functional cases: what Natron can do and hostDemo can't.

- A new node takes Premult and R, G, B, A from its first input, through the
  clip's instanceChanged that connectInput() sends as a user edit
  (https://github.com/NatronGitHub/openfx-misc/issues/462). Fill and
  ColorLookup 2 do not (the colour-corrector rule of
  https://github.com/NatronGitHub/openfx-supportext/issues/414): connecting
  an input never changes their (Un)premult, and their A checkbox is disabled
  while (Un)premult is on.
- ColorLookup, HueCorrect and HueKeyer, which smoketest and rendertest do not
  render (hostDemo has parametric params only with --parametric, #569): the
  R, G, B, A checkboxes of ColorLookup and the R, G, B checkboxes of
  HueCorrect (issue 462), and the curves of the three
  (https://github.com/NatronGitHub/openfx-misc/issues/317).
- Retime 2, Timing set to Input frame: an Input frame that was never set is
  keyed to the identity over the input frame range (the project's for a
  one-frame or disconnected input), and one already set is kept
  (https://github.com/NatronGitHub/openfx-misc/issues/598).
- CopyOFX with the layers of its inputs (hostDemo's multiplane host has only
  the hard-coded layers, and renders the color layer), Inject, and the mask
  channel that Natron's channel selector of the Mask input picks.
- HueShiftOFX: Inject (from the Mask input, from Mask From Input, and
  without a mask), and Mask From Input by a channel of another layer.
- VectorBlur next to a Source offset inside the format (a Crop, with pixels of the
  format left of it and below it), which hostDemo cannot give: its view-size inputs
  start at 0, 0, and its file inputs are their own format.
- DirBlur 2 Linear on a Source smaller than the format, which hostDemo cannot
  give either: it gives every input the project as its format, or a file input
  its own box.
- PIKColor 3, a PyPlug (a node group) that hostDemo cannot run: since openfx-misc
  pull request 677 (the PyPlug kept its version), its erodes are ErodeBlur 5 and
  FilterErodeCImg and Erode keeps the matte at the image's corners; Patch Black
  fills the hole of a subject.

Issue numbers (#NNN) are those of https://github.com/NatronGitHub/openfx-misc/issues.
"""

from natronlib import (CHANNEL_PLUGINS, CONSTANT, DIRBLUR, DIRBLUR_MAJOR, DIRBLUR_MAJOR_PARAM,
                       FILL, LAYER_RENAME, PREMULT_PLUGINS, SHUFFLE, STATISTICS, TOLERANCE, check,
                       check_rgba, connect, constant, create, ExpectedFailure, layer_source,
                       natron_bug_2286, param, per_plugin, pixel_rgba, process_param, region_rgba,
                       require_plugins, rgba_mean, set_curve, set_option, UnexpectedPass)

# the saturation curve (dimension) of HueCorrect's "hue" param (x from 0 to 6)
HUE_CORRECT_SAT = 1


def premult_fresh(app, plugin_id, major):
    """A new node takes Premult from its first input: on for a premultiplied RGBA input (#462).

    The other side of regression premult_restored: the connection must still set it.
    """
    require_plugins(plugin_id, CONSTANT)
    node = create(app, plugin_id, major)
    check(not param(node, "premult").get(), "Premult is on by default")
    connect(node, constant(app, (0.5, 0.25, 0.125, 0.5)))
    check(param(node, "premult").get(),
          "Premult was not set on by a premultiplied RGBA input")


def fill_premult_not_automatic(app):
    """Connecting an input never changes Fill's (Un)premult, whether A is checked or not.

    Unlike premult_fresh: a premultiplied RGBA input leaves (Un)premult off. Python's
    set() of A is not a user edit, so the input is connected again after it.
    """
    require_plugins(FILL, CONSTANT)
    node = create(app, FILL, 1)
    check(not param(node, "premult").get(), "(Un)premult is on by default")
    source = constant(app, (0.5, 0.25, 0.125, 0.5))
    connect(node, source)
    check(not param(node, "premult").get(),
          "(Un)premult was set on by a premultiplied RGBA input, A checked")
    process_param(node, "A").set(False)
    node.disconnectInput(0)
    connect(node, source)
    check(not param(node, "premult").get(),
          "(Un)premult was set on by a premultiplied RGBA input, A unchecked")


def premult_disables_a(app, plugin_id, major):
    """The A checkbox is disabled while (Un)premult is on, and enabled again when it is off.

    The rule of Fill and ColorLookup 2
    (https://github.com/NatronGitHub/openfx-supportext/issues/414): with (Un)premult, alpha
    keeps its input value, so A would have no effect. Python's set() reaches the plug-in's
    instanceChanged as a plug-in edit, which the plug-ins handle like a user edit.

    Args:
        app: the Natron app.
        plugin_id: the plug-in.
        major: its major version.
    """
    require_plugins(plugin_id, CONSTANT)
    node = create(app, plugin_id, major)
    connect(node, constant(app, (0.5, 0.25, 0.125, 0.5)))
    a = process_param(node, "A")
    check(a.getIsEnabled(), "A is disabled with (Un)premult off")
    param(node, "premult").set(True)
    check(not a.getIsEnabled(), "A is enabled with (Un)premult on")
    param(node, "premult").set(False)
    check(a.getIsEnabled(), "A is still disabled after (Un)premult was turned off")


def channels_fresh(app, plugin_id, major):
    """A new node takes its channels from its first input: A only for an Alpha input (#462).

    The other side of regression channels_restored: the connection must still set them.
    A strict expected failure on a Natron older than
    https://github.com/NatronGitHub/Natron/pull/2320 (natron_bug_2286): there, the
    action of a first connection saw RGBA, and the plug-in ticked R, G, B and A.
    Only that result is the expected failure: any other is a failure.
    """
    require_plugins(plugin_id, CONSTANT)
    known = natron_bug_2286(app)
    node = create(app, plugin_id, major)
    connect(node, constant(app, (0.5, 0.25, 0.125, 0.5), "Alpha"))
    got = [process_param(node, c).get() for c in "RGBA"]
    expected = [False, False, False, True]
    if known and got == [True, True, True, True]:
        raise ExpectedFailure("%s: R, G, B, A are %s after connecting an Alpha input"
                              % (known, got))
    if known and got == expected:
        raise UnexpectedPass(known)
    check(got == expected,
          "R, G, B, A are %s after connecting an Alpha input, expected %s" % (got, expected))


def color_lookup_channels(app):
    """ColorLookup with one of R, G, B, A checked: only that channel changes (#462).

    smoketest and rendertest do not render ColorLookup (hostDemo has parametric
    params only with --parametric, #569). The master curve maps everything to
    0.5 (alpha too, with Master Curve on Alpha): the checked channel is 0.5, the
    others are the source's.
    """
    require_plugins("net.sf.openfx.ColorLookupPlugin", CONSTANT, STATISTICS)
    source = (0.2, 0.4, 0.6, 1.)
    node = create(app, "net.sf.openfx.ColorLookupPlugin", 2)
    connect(node, constant(app, source))
    set_curve(param(node, "lookupTable"), 0, [(0., 0.5), (1., 0.5)])
    param(node, "masterOnAlpha").set(True)
    for i, channel in enumerate("RGBA"):
        for c in "RGBA":
            process_param(node, c).set(c == channel)
        expected = tuple(0.5 if j == i else v for j, v in enumerate(source))
        check_rgba(rgba_mean(app, node), expected, "ColorLookup, %s only" % channel)


def hue_correct_channels(app):
    """HueCorrect with one of R, G, B checked: only that channel changes (#462).

    hostDemo cannot render HueCorrect either. A saturation curve at 0 gives a
    grey; with one channel checked, that channel is the grey's and the others
    are the source's. HueCorrect never changes alpha, so it has no A checkbox.
    """
    require_plugins("net.sf.openfx.HueCorrect", CONSTANT, STATISTICS)
    source = (0.1, 0.5, 0.9, 1.)
    node = create(app, "net.sf.openfx.HueCorrect", 2)
    connect(node, constant(app, source))
    set_curve(param(node, "hue"), HUE_CORRECT_SAT, [(0., 0.), (6., 0.)])
    grey = rgba_mean(app, node)
    for i, channel in enumerate("RGB"):
        check(abs(grey[i] - source[i]) > 0.01,
              "HueCorrect sat 0 left %s unchanged (%.6g)" % (channel, grey[i]))
    for i, channel in enumerate("RGB"):
        for c in "RGB":
            process_param(node, c).set(c == channel)
        expected = tuple(grey[i] if j == i else v for j, v in enumerate(source))
        check_rgba(rgba_mean(app, node), expected, "HueCorrect, %s only" % channel)


# case name -> (function, extra arguments after app)
CASES = dict(per_plugin([premult_fresh], PREMULT_PLUGINS),
             **per_plugin([channels_fresh], CHANNEL_PLUGINS))
CASES.update(per_plugin([premult_disables_a], [(FILL, 1), ("net.sf.openfx.ColorLookupPlugin", 2)]))
CASES.update((f.__name__, (f, ())) for f in (fill_premult_not_automatic, color_lookup_channels,
                                             hue_correct_channels))


# ---------------------------------------------------------------------------
# The curves (#317): smoketest and rendertest do not render them (hostDemo has
# parametric params only with --parametric, #569), so they were checked by hand.

# the amount and saturation threshold curves of HueKeyer's "hue" param (x from 0 to 6)
HUE_KEYER_AMOUNT, HUE_KEYER_SAT_THRESHOLD = 0, 1


def color_lookup_master(app, major, premult, expected):
    """ColorLookup: a linear master curve from (0, 0) to (1, 0.5) halves R, G and B (#317).

    With Master Curve on Alpha (on by default in version 2), alpha is halved too. The
    colour then depends on (Un)premult: connecting the premultiplied input turns it on in
    version 1, which multiplies the colour by the new alpha, and leaves it off in version 2
    (https://github.com/NatronGitHub/openfx-misc/issues/628), which leaves the colour as it
    is. With the identity channel curves, version 1's Standard mode gives the same colour
    as version 2's Composed.

    Args:
        app: the Natron app.
        major: ColorLookup's major version.
        premult: (Un)premult after the input is connected.
        expected: the output with Master Curve on Alpha.
    """
    require_plugins("net.sf.openfx.ColorLookupPlugin", CONSTANT, STATISTICS)
    node = create(app, "net.sf.openfx.ColorLookupPlugin", major)
    connect(node, constant(app, (0.2, 0.4, 0.6, 1.)))
    set_curve(param(node, "lookupTable"), 0, [(0., 0.), (1., 0.5)])
    param(node, "masterOnAlpha").set(False)
    check_rgba(rgba_mean(app, node), (0.1, 0.2, 0.3, 1.), "ColorLookup master 0.5x")
    check(param(node, "premult").get() == premult,
          "(Un)premult is %s after connecting a premultiplied input, expected %s"
          % (param(node, "premult").get(), premult))
    param(node, "masterOnAlpha").set(True)
    check_rgba(rgba_mean(app, node), expected, "ColorLookup master 0.5x, Master Curve on Alpha")


# ColorLookup's major -> (Premult after connecting the premultiplied input, the output with
# Master Curve on Alpha)
COLOR_LOOKUP_MASTER = {1: (True, (0.05, 0.1, 0.15, 0.5)), 2: (False, (0.1, 0.2, 0.3, 0.5))}


def hue_correct_saturation(app):
    """HueCorrect: a saturation curve at 0 for every hue gives a grey, R = G = B (#317)."""
    require_plugins("net.sf.openfx.HueCorrect", CONSTANT, STATISTICS)
    node = create(app, "net.sf.openfx.HueCorrect", 2)
    connect(node, constant(app, (0.2, 0.4, 0.6, 1.)))
    set_curve(param(node, "hue"), HUE_CORRECT_SAT, [(0., 0.), (6., 0.)])
    r, g, b, a = rgba_mean(app, node)
    check(abs(r - g) <= TOLERANCE and abs(g - b) <= TOLERANCE and 0.2 < g < 0.6,
          "HueCorrect sat 0: %.6g, %.6g, %.6g, expected a grey between 0.2 and 0.6" % (r, g, b))
    check(abs(a - 1.) <= TOLERANCE, "HueCorrect changed alpha: %.6g" % a)


def hue_keyer_amount(app):
    """HueKeyer: the output alpha is 1 - the amount curve at the input's hue (#317).

    With the saturation threshold curve at 0, every saturated colour gets the
    whole amount: 1 keys it out (alpha 0), 0 keeps it (alpha 1).
    """
    require_plugins("net.sf.openfx.HueKeyer", CONSTANT, STATISTICS)
    node = create(app, "net.sf.openfx.HueKeyer", 2)
    connect(node, constant(app, (0.2, 0.4, 0.6, 1.)))
    hue = param(node, "hue")
    set_curve(hue, HUE_KEYER_SAT_THRESHOLD, [(0., 0.), (6., 0.)])
    set_curve(hue, HUE_KEYER_AMOUNT, [(0., 1.), (6., 1.)])
    check_rgba(rgba_mean(app, node), (0.2, 0.4, 0.6, 0.), "HueKeyer amount 1")
    set_curve(hue, HUE_KEYER_AMOUNT, [(0., 0.), (6., 0.)])
    check_rgba(rgba_mean(app, node), (0.2, 0.4, 0.6, 1.), "HueKeyer amount 0")


CASES.update(("color_lookup_master/v%d" % major, (color_lookup_master, (major,) + args))
             for major, args in COLOR_LOOKUP_MASTER.items())
CASES.update((f.__name__, (f, ())) for f in (hue_correct_saturation, hue_keyer_amount))


# CopyOFX on a host with the multiplane suites and dynamic choices (Natron): the
# layers of the inputs, which hostDemo cannot give.
COPY = "net.sf.openfx.CopyPlugin"
# the option of the red channel of the color layer
COLOR_R = "uk.co.thefoundry.OfxImagePlaneColour.R"
# the inputs of CopyOFX (in the order of their definition: B, A, then the mask)
COPY_B, COPY_A, COPY_MASK = 0, 1, 2
COPY_B_RGBA = (0.5, 0.6, 0.7, 0.8)


def _depth_source(app):
    """An image whose color is 1 and whose "depth" layer is 0.25, 0.5, 0.75, 1."""
    return layer_source(app, "depth", (0.25, 0.5, 0.75, 1.))


def _copy_sources(app, depth=True):
    """CopyOFX on B (COPY_B_RGBA) and A: _depth_source(), or a Constant of 0.1, 0.2, 0.3, 0.4."""
    require_plugins(COPY, SHUFFLE, LAYER_RENAME, CONSTANT, STATISTICS)
    source = _depth_source(app) if depth else constant(app, (0.1, 0.2, 0.3, 0.4))
    node = create(app, COPY, 1)
    check(node.connectInput(COPY_B, constant(app, COPY_B_RGBA)), "cannot connect B")
    check(node.connectInput(COPY_A, source), "cannot connect A")
    return node


def _layer_mean(app, node, channel):
    """The mean of a channel of node's output ("layer.channel", the option name), by a Shuffle into R."""
    shuffle = create(app, SHUFFLE, 4)
    check(shuffle.connectInput(0, node), "cannot connect the Shuffle")
    set_option(shuffle, "outputR", "B." + channel)
    return rgba_mean(app, shuffle)[0]


def copy_layer_into_alpha(app):
    """CopyOFX: a channel of another layer of A (depth.R) into the alpha."""
    node = _copy_sources(app)
    set_option(node, "from0", "depth.R")
    check_rgba(rgba_mean(app, node), COPY_B_RGBA[:3] + (0.25,), "depth.R into alpha")


def copy_layer_copy_layer(app):
    """CopyOFX: Layer Copy Layer copies a whole layer of A (depth) into the output."""
    node = _copy_sources(app)
    set_option(node, "to0", "0")
    set_option(node, "layerCopyLayer", "depth")
    check_rgba(rgba_mean(app, node), COPY_B_RGBA, "the color layer")
    got = _layer_mean(app, node, "depth.R")
    check(abs(got - 0.25) <= TOLERANCE, "depth.R is %.6g, expected 0.25" % got)


def copy_into_layer(app):
    """CopyOFX: A's red into a channel of another layer of B (depth.R)."""
    first = _copy_sources(app)
    set_option(first, "to0", "0")
    set_option(first, "layerCopyLayer", "depth")
    node = create(app, COPY, 1)
    check(node.connectInput(COPY_B, first), "cannot connect B")
    check(node.connectInput(COPY_A, constant(app, (0.9, 0.1, 0.1, 1.))), "cannot connect A")
    set_option(node, "from0", COLOR_R)
    set_option(node, "to0", "depth.R")
    check_rgba(rgba_mean(app, node), COPY_B_RGBA, "the color layer")
    got = _layer_mean(app, node, "depth.R")
    check(abs(got - 0.9) <= TOLERANCE, "depth.R is %.6g, expected 0.9" % got)


def copy_inject(app):
    """CopyOFX: Inject writes the mask, as it is, into mask.a (with Invert Mask too)."""
    node = _copy_sources(app, depth=False)
    check(node.connectInput(COPY_MASK, constant(app, (0.3, 0.3, 0.3, 0.3))), "cannot connect the mask")
    param(node, "inject").set(True)
    param(node, "maskInvert").set(True)
    got = _layer_mean(app, node, "mask.a")
    check(abs(got - 0.3) <= TOLERANCE, "mask.a is %.6g, expected 0.3" % got)


def copy_mask_channel(app):
    """CopyOFX: the host's channel selector of the Mask input picks the mask channel.

    The mask's alpha is 0 and its red 1: with the alpha (the default), the output is B;
    with the red, A's alpha is copied.
    """
    node = _copy_sources(app, depth=False)
    check(node.connectInput(COPY_MASK, constant(app, (1., 0., 0., 0.))), "cannot connect the mask")
    check_rgba(rgba_mean(app, node), COPY_B_RGBA, "the mask's alpha")
    selector = [p.getScriptName() for p in node.getParams() if p.getScriptName().startswith("maskChannel_")]
    check(selector, "no mask channel selector in %s" % [p.getScriptName() for p in node.getParams()])
    options = [str(o) for o in param(node, selector[0]).getOptions()]
    red = [o for o in options if o.endswith(".R")]
    check(red, "no red channel in the mask channel options %s" % options)
    set_option(node, selector[0], red[0])
    # Before https://github.com/NatronGitHub/Natron/pull/2293 (ca9fb5013e, 2026-12-02, Natron
    # issue 2285), the first choice in the mask channel menu of a connected mask input went
    # back to the alpha: the selector then reads alpha again, and the output is B.
    chosen = options[param(node, selector[0]).get()]
    rgba = rgba_mean(app, node)
    if chosen != red[0]:
        check_rgba(rgba, COPY_B_RGBA, "the mask's alpha, the choice of %s lost" % red[0])
        raise ExpectedFailure("this Natron loses the first choice in the mask channel menu (%s, not %s; "
                              "fixed by https://github.com/NatronGitHub/Natron/pull/2293)" % (chosen, red[0]))
    check_rgba(rgba, COPY_B_RGBA[:3] + (0.4,), "the mask's red")


def copy_defaults_a_later(app):
    """CopyOFX: with A disconnected the output is B; A connected later gets its alpha copied.

    The Copy menus are rebuilt from A's layers when it connects: the default (A's alpha
    into the output alpha) must stay.
    """
    require_plugins(COPY, CONSTANT, STATISTICS)
    node = create(app, COPY, 1)
    check(node.connectInput(COPY_B, constant(app, COPY_B_RGBA)), "cannot connect B")
    check_rgba(rgba_mean(app, node), COPY_B_RGBA, "A disconnected")
    check(node.connectInput(COPY_A, constant(app, (0.1, 0.2, 0.3, 0.4))), "cannot connect A")
    check_rgba(rgba_mean(app, node), COPY_B_RGBA[:3] + (0.4,), "A connected")


def copy_unpremult_layer(app):
    """CopyOFX: (Un)premult by a channel of another layer of B (depth.R, 0.25)."""
    require_plugins(COPY, SHUFFLE, LAYER_RENAME, CONSTANT, STATISTICS)
    node = create(app, COPY, 1)
    check(node.connectInput(COPY_B, _depth_source(app)), "cannot connect B")
    check(node.connectInput(COPY_A, constant(app, (0.1, 0.2, 0.3, 0.4))), "cannot connect A")
    set_option(node, "to0", "0")
    set_option(node, "layerCopy", "rgb")
    set_option(node, "unpremult", "depth.R")
    check_rgba(rgba_mean(app, node), (0.025, 0.05, 0.075, 1.), "RGB unpremultiplied by depth.R")


def copy_mask_from_b_layer(app):
    """CopyOFX: Mask From B by a channel of another layer of B (depth.R, 0.25)."""
    require_plugins(COPY, SHUFFLE, LAYER_RENAME, CONSTANT, STATISTICS)
    node = create(app, COPY, 1)
    check(node.connectInput(COPY_B, _depth_source(app)), "cannot connect B")
    check(node.connectInput(COPY_A, constant(app, (0.2, 0.2, 0.2, 0.2))), "cannot connect A")
    set_option(node, "to0", "0")
    set_option(node, "layerCopy", "rgba")
    set_option(node, "maskChannelInput", "depth.R")
    # 0.25 of A (0.2) and 0.75 of B (1)
    check_rgba(rgba_mean(app, node), (0.8, 0.8, 0.8, 0.8), "the mask depth.R")


def copy_layer_missing_in_a(app):
    """CopyOFX: a Copy channel of a layer that A no longer has fails the render.

    The output is then black (the render fails with "Missing input channel"), not B with
    A's alpha.
    """
    node = _copy_sources(app)
    set_option(node, "from0", "depth.R")
    check_rgba(rgba_mean(app, node), COPY_B_RGBA[:3] + (0.25,), "depth.R into alpha")
    node.disconnectInput(COPY_A)
    check(node.connectInput(COPY_A, constant(app, (0.1, 0.2, 0.3, 0.4))), "cannot reconnect A")
    check_rgba(rgba_mean(app, node), (0., 0., 0., 0.), "A without depth")


def copy_inject_no_mask(app):
    """CopyOFX: without a mask, Inject writes nothing.

    B has a mask.a of 0.3 (a first CopyOFX that injects a mask). With Inject on and no
    Mask input, mask.a passes through, and a To of mask.a gets A's red (0.9).
    """
    first = _copy_sources(app, depth=False)
    check(first.connectInput(COPY_MASK, constant(app, (0.3, 0.3, 0.3, 0.3))), "cannot connect the mask")
    param(first, "inject").set(True)
    node = create(app, COPY, 1)
    check(node.connectInput(COPY_B, first), "cannot connect B")
    check(node.connectInput(COPY_A, constant(app, (0.9, 0.1, 0.1, 1.))), "cannot connect A")
    param(node, "inject").set(True)
    got = _layer_mean(app, node, "mask.a")
    check(abs(got - 0.3) <= TOLERANCE, "mask.a is %.6g, expected B's 0.3" % got)
    set_option(node, "from0", COLOR_R)
    set_option(node, "to0", "mask.a")
    got = _layer_mean(app, node, "mask.a")
    check(abs(got - 0.9) <= TOLERANCE, "mask.a is %.6g, expected A's red 0.9" % got)


def copy_to_layer_missing_in_b(app):
    """CopyOFX: a To channel of a layer that B no longer has copies nothing.

    The output is then B, with no new layer, rather than a one-channel layer. Passing B
    through is a host limit: Natron can't yet create a layer from a plug-in's To menu.
    """
    require_plugins(COPY, SHUFFLE, LAYER_RENAME, CONSTANT, STATISTICS)
    node = create(app, COPY, 1)
    check(node.connectInput(COPY_B, _depth_source(app)), "cannot connect B")
    check(node.connectInput(COPY_A, constant(app, (0.1, 0.2, 0.3, 0.4))), "cannot connect A")
    set_option(node, "from0", COLOR_R)
    set_option(node, "to0", "depth.R")
    got = _layer_mean(app, node, "depth.R")
    check(abs(got - 0.1) <= TOLERANCE, "depth.R is %.6g, expected A's red 0.1" % got)
    node.disconnectInput(COPY_B)
    check(node.connectInput(COPY_B, constant(app, COPY_B_RGBA)), "cannot reconnect B")
    check_rgba(rgba_mean(app, node), COPY_B_RGBA, "B without depth")
    shuffle = create(app, SHUFFLE, 4)
    check(shuffle.connectInput(0, node), "cannot connect the Shuffle")
    options = [str(o) for o in param(shuffle, "outputR").getOptions()]
    check(not [o for o in options if "depth" in o], "the output has a depth layer: %s" % options)


CASES.update((f.__name__, (f, ())) for f in (copy_defaults_a_later, copy_layer_into_alpha,
                                             copy_layer_copy_layer, copy_into_layer, copy_inject,
                                             copy_mask_channel, copy_unpremult_layer,
                                             copy_mask_from_b_layer, copy_layer_missing_in_a,
                                             copy_inject_no_mask, copy_to_layer_missing_in_b))


HUE_SHIFT = "net.sf.openfx.HueShift"
# the inputs of HueShiftOFX: the source, then the mask
HUE_SHIFT_SOURCE, HUE_SHIFT_MASK = 0, 1


def _hue_shift(app, rgba=(0.5, 0.25, 0.125, 1.)):
    """HueShiftOFX on a Constant source."""
    require_plugins(HUE_SHIFT, SHUFFLE, CONSTANT, STATISTICS)
    node = create(app, HUE_SHIFT, 1)
    check(node.connectInput(HUE_SHIFT_SOURCE, constant(app, rgba)), "cannot connect the source")
    return node


def hue_shift_inject(app):
    """HueShiftOFX: Inject writes the mask of the Mask input, as it is, into mask.a (with Invert Mask too)."""
    node = _hue_shift(app)
    check(node.connectInput(HUE_SHIFT_MASK, constant(app, (0.3, 0.3, 0.3, 0.3))), "cannot connect the mask")
    param(node, "inject").set(True)
    param(node, "maskInvert").set(True)
    got = _layer_mean(app, node, "mask.a")
    check(abs(got - 0.3) <= TOLERANCE, "mask.a is %.6g, expected 0.3" % got)


def hue_shift_inject_from_input(app):
    """HueShiftOFX: Inject writes the Mask From Input channel, unclamped, into mask.a."""
    node = _hue_shift(app, (1.5, 0.25, 0.125, 1.))
    set_option(node, "maskChannelInput", COLOR_R)
    param(node, "inject").set(True)
    got = _layer_mean(app, node, "mask.a")
    check(abs(got - 1.5) <= TOLERANCE, "mask.a is %.6g, expected the source's red 1.5" % got)


def hue_shift_inject_no_mask(app):
    """HueShiftOFX: without a mask, Inject writes nothing: the source's mask.a passes through."""
    first = _hue_shift(app)
    check(first.connectInput(HUE_SHIFT_MASK, constant(app, (0.3, 0.3, 0.3, 0.3))), "cannot connect the mask")
    param(first, "inject").set(True)
    node = create(app, HUE_SHIFT, 1)
    check(node.connectInput(HUE_SHIFT_SOURCE, first), "cannot connect the source")
    param(node, "inject").set(True)
    got = _layer_mean(app, node, "mask.a")
    check(abs(got - 0.3) <= TOLERANCE, "mask.a is %.6g, expected the source's 0.3" % got)


def hue_shift_mask_from_input_layer(app):
    """HueShiftOFX: Mask From Input by a channel of another layer of the input (depth.R, 0.25).

    The color is 1 and Brightness 0.5: the output is 0.25 of 0.5 and 0.75 of 1.
    """
    require_plugins(HUE_SHIFT, SHUFFLE, LAYER_RENAME, CONSTANT, STATISTICS)
    node = create(app, HUE_SHIFT, 1)
    check(node.connectInput(HUE_SHIFT_SOURCE, _depth_source(app)), "cannot connect the source")
    param(node, "brightness").set(0.5)
    set_option(node, "maskChannelInput", "depth.R")
    check_rgba(rgba_mean(app, node), (0.875, 0.875, 0.875, 1.), "the mask depth.R")


CASES.update((f.__name__, (f, ())) for f in (hue_shift_inject, hue_shift_inject_from_input,
                                             hue_shift_inject_no_mask, hue_shift_mask_from_input_layer))


RETIME = "net.sf.openfx.Retime"


def _key_times(p):
    """The key times of the first dimension of the animated param p."""
    times = []
    for i in range(p.getNumKeys(0)):
        got = p.getKeyTime(i, 0)  # (found, time)
        check(got[0], "no key %d" % i)
        times.append(got[1])
    return times


def retime_input_frame_keys(app, input_range):
    """Retime 2: setting Timing to Input frame keys Input frame to the identity (#598).

    As the node of the reference's menu does, the keys are at the first and last frames of the
    input, or of the project if the input has a single frame or is disconnected.

    Args:
        app: the Natron app.
        input_range: the frame range of the Constant input, or None for no input.
    """
    require_plugins(RETIME, CONSTANT)
    node = create(app, RETIME, 2)
    if input_range is not None:
        source = constant(app, (0.5, 0.25, 0.125, 1.))
        param(source, "frameRange").set(*input_range)
        connect(node, source)
    if input_range is not None and input_range[1] > input_range[0]:
        first, last = input_range
    else:
        project = app.getProjectParam("frameRange")
        first, last = project.getValue(0), project.getValue(1)
    lookup = param(node, "lookup")
    check(lookup.getNumKeys(0) == 0, "Input frame has keys before Timing is set")
    set_option(node, "timing", "frame")  # Input frame
    times = _key_times(lookup)
    check(times == [first, last], "Input frame keys at %s, expected %s" % (times, [first, last]))
    # a quarter of the way too: an ease-in/ease-out curve also gives the middle
    for t in (first, first + (last - first) / 4., (first + last) / 2., last):
        got = lookup.getValueAtTime(t, 0)
        check(abs(got - t) <= TOLERANCE, "Input frame at %g is %g, expected %g" % (t, got, t))


def retime_input_frame_kept(app):
    """Retime 2: an Input frame already set (7) is kept when Timing is set to Input frame (#598)."""
    require_plugins(RETIME, CONSTANT)
    node = create(app, RETIME, 2)
    source = constant(app, (0.5, 0.25, 0.125, 1.))
    param(source, "frameRange").set(5, 15)
    connect(node, source)
    lookup = param(node, "lookup")
    lookup.set(7.)
    set_option(node, "timing", "frame")  # Input frame
    check(lookup.getNumKeys(0) == 0, "Input frame got keys at %s" % _key_times(lookup))
    got = lookup.getValue(0)
    check(got == 7., "Input frame is %g, expected 7" % got)


CASES.update(("retime_input_frame_keys/" + name, (retime_input_frame_keys, (input_range,)))
             for name, input_range in (("input_5_15", (5, 15)), ("one_frame", (7, 7)),
                                       ("no_input", None)))
CASES["retime_input_frame_kept"] = (retime_input_frame_kept, ())


# ---------------------------------------------------------------------------
# VectorBlur with a Source offset inside the format (format pixels left of it and below it),
# which hostDemo cannot give: its view-size inputs start at 0, 0, and its file inputs are their
# own format.

VECTOR_BLUR = "net.sf.openfx.VectorBlur"
CROP = "net.sf.openfx.CropPlugin"


def vector_blur_source_inside_format(app):
    """VectorBlur (uniform) next to a Source offset inside the format.

    A Constant 1 cropped to x = 20..76, y = 100..140 (Crop 2, Reformat off, Black Outside on: the
    Crop's output is black at x = 19 and y = 99, and 1 from x = 20), moved by 12 pixels along x
    (UV Offset): the pixels of the format left of the Source are still black pixels of weight 1,
    the black column x = 19 of the Source moves like the others, and the segments are cut at the
    format's edges, not at the Source's, so x = 14 to 18 fade from 1/27 to 9/35; x = 19 and 20,
    in the Source, have no still weight (11/13 and 13/15). With the still pixels left out, x = 14
    to 18 would be 1; with the cut at the Source's edges, x = 14 to 16 would receive nothing.

    The same below the Source, moved by 12 pixels along y: y = 94 to 99 of column 48 get the
    same values, since the plug-in treats both axes alike (not measured on the reference host).
    """
    require_plugins(VECTOR_BLUR, CROP, CONSTANT, STATISTICS)
    crop = create(app, CROP, 2)
    connect(crop, constant(app, (1., 1., 1., 1.)))
    param(crop, "bottomLeft").set(20., 100.)
    param(crop, "size").set(56., 40.)
    param(crop, "reformat").set(False)
    param(crop, "blackOutside").set(True)
    stats = create(app, STATISTICS, 1)
    connect(stats, crop)
    for x, y, value in ((19, 120, 0.), (20, 120, 1.), (48, 99, 0.), (48, 100, 1.)):
        check_rgba(pixel_rgba(stats, x, y), (value,) * 4, "Crop at (%d, %d)" % (x, y))
    node = create(app, VECTOR_BLUR, 1)
    connect(node, crop)
    param(node, "motionAmount").set(1., 1.)
    set_option(node, "blurType", "uniform")
    stats = create(app, STATISTICS, 1)
    connect(stats, node)
    expected = (1. / 27, 3. / 29, 5. / 31, 7. / 33, 9. / 35, 11. / 13, 13. / 15)
    for offset, pixels in (((12., 0.), [(x, 120) for x in range(14, 21)]),
                           ((0., 12.), [(48, y) for y in range(94, 101)])):
        param(node, "uvOffset").set(*offset)
        for (x, y), value in zip(pixels, expected):
            check_rgba(pixel_rgba(stats, x, y), (value,) * 4,
                       "VectorBlur %s at (%d, %d)" % (offset, x, y))


CASES[vector_blur_source_inside_format.__name__] = (vector_blur_source_inside_format, ())


# ---------------------------------------------------------------------------
# DirBlur 2 Linear on a Source smaller than the format, which hostDemo cannot give: it gives every
# input the project as its format, or a file input its own box.

def dirblur_linear_outside_source(app):
    """DirBlur 2 Linear: outside the Source but inside the format, the samples are black.

    Only outside the format do they read its nearest pixel. A white Constant is cropped to
    x < 960 (Reformat off: the format stays the project's, 1920 wide; Black Outside off: no black
    pixel at x = 960, so the black is DirBlur's); Linear, Length 100, Angle 270, takes 100
    samples from each pixel to the right: at x = 950, 10 inside the Source. With the Source's
    edge pixels read beyond it, the pixel would be 1. Alpha is not blurred: it is the Source's, 1.
    """
    require_plugins(DIRBLUR, CROP, CONSTANT, STATISTICS)
    crop = create(app, CROP, 2)
    connect(crop, constant(app, (1., 1., 1., 1.)))
    set_option(crop, "extent", "size")
    param(crop, "bottomLeft").set(0., 0.)
    param(crop, "size").set(960., 1080.)
    param(crop, "reformat").set(False)
    param(crop, "blackOutside").set(False)
    node = create(app, DIRBLUR, DIRBLUR_MAJOR, major_param=DIRBLUR_MAJOR_PARAM)
    connect(node, crop)
    set_option(node, "type", "linear")
    param(node, "length").set(100.)
    param(node, "angle").set(270.)
    stats = create(app, STATISTICS, 1)
    connect(stats, node)
    check_rgba(pixel_rgba(stats, 950, 500), (0.1, 0.1, 0.1, 1.),
               "DirBlur 2 Linear at x = 950, 10 of its 100 samples on the Source")


CASES[dirblur_linear_outside_source.__name__] = (dirblur_linear_outside_source, ())


# ---------------------------------------------------------------------------
# PIKColor 3, a PyPlug (a node group) that hostDemo cannot run: its erodes, changed by
# https://github.com/NatronGitHub/openfx-misc/pull/677 without a new PyPlug version (PIKColor 3 was
# not released yet). Erode erodes the screen matte with ErodeBlur 5, which repeats the edge pixels
# outside the image (ErodeBlur 4 took them as black, and so eroded the matte from every border of
# the image), and Patch Black grows the mask of the black holes with FilterErodeCImg (Gaussian,
# alpha only) instead of the obsolete ErodeSmooth.

PIKCOLOR = "fr.inria.PIKColor"
ERODE_BLUR = "eu.cimg.ErodeBlur"
FILTER_ERODE = "net.sf.cimg.CImgFilterErode"
MERGE = "net.sf.openfx.MergePlugin"
RECTANGLE = "net.sf.openfx.Rectangle"
RADIAL = "net.sf.openfx.Radial"
# a blue screen
SCREEN = (0.1, 0.2, 0.7, 1.)


def _pikcolor(app, source):
    """A PIKColor 3 node (Screen Type Blue, the default) whose Source is source."""
    node = create(app, PIKCOLOR, 3)
    connect(node, source)
    return node


def pikcolor_erodes_nodes(app):
    """PIKColor 3: Erode1 is ErodeBlur 5, FilterErode1 and FilterErode2 are FilterErodeCImg.

    Natron's Python API does not give a node's plug-in version: ErodeBlur 5 is told from
    version 4 by its own params, a Size with two dimensions and a Quality.
    """
    require_plugins(PIKCOLOR, ERODE_BLUR, FILTER_ERODE)
    node = create(app, PIKCOLOR, 3)
    erode = node.getNode("Erode1")
    check(erode is not None and erode.getPluginID() == ERODE_BLUR,
          "PIKColor's Erode1 is not %s" % ERODE_BLUR)
    check(param(erode, "size").getNumDimensions() == 2 and erode.getParam("quality") is not None,
          "PIKColor's Erode1 is not ErodeBlur 5 (no two-dimensional Size and Quality)")
    for name in ("FilterErode1", "FilterErode2"):
        child = node.getNode(name)
        check(child is not None and child.getPluginID() == FILTER_ERODE,
              "PIKColor's %s is not %s" % (name, FILTER_ERODE))


def pikcolor_erodes_border(app):
    """PIKColor 3 on a full-frame blue screen, Erode 2: the image's corners keep the screen.

    The clean plate of a pure screen is the screen, with a full matte. ErodeBlur 4 eroded the
    matte from every border of the image too: the mean alpha of the bottom-left 8x8 corner was
    0.54. The bottom-left and top-right corners (of the 1920x1080 project format) are where
    ErodeBlur 5's lines start and end.
    """
    require_plugins(PIKCOLOR, CONSTANT, STATISTICS)
    node = _pikcolor(app, constant(app, SCREEN))
    param(node, "erode").set(2.)
    stats = create(app, STATISTICS, 1)
    connect(stats, node)
    for x, y in ((0, 0), (1912, 1072)):
        check_rgba(region_rgba(stats, x, y, 8, 8), SCREEN,
                   "PIKColor Erode 2, the 8x8 corner at (%d, %d)" % (x, y))


def pikcolor_erodes_patch_black(app):
    """PIKColor 3, Patch Black 1: the hole of a 60x60 subject on a blue screen is filled.

    Without Patch Black, the colour of the clean plate is black where the subject is (the hole);
    Patch Black 1 fills the hole with the screen colour around it, as far as its centre, 30
    pixels from its edge. The alpha of the hole stays 0 (the subject's matte), so only R, G and
    B are compared. ErodeSmooth, before FilterErodeCImg, filled it too: this case checks Patch
    Black, and pikcolor_erodes_nodes the switch of plug-ins.
    """
    require_plugins(PIKCOLOR, CONSTANT, RECTANGLE, MERGE, STATISTICS)
    subject = create(app, RECTANGLE, 3)
    param(subject, "bottomLeft").set(930., 510.)
    param(subject, "size").set(60., 60.)
    param(subject, "color1").set(0.8, 0.55, 0.45, 1.)  # a skin colour
    merge = create(app, MERGE, 3)
    check(merge.connectInput(0, constant(app, SCREEN)), "cannot connect Merge's B")
    check(merge.connectInput(1, subject), "cannot connect Merge's A")
    node = _pikcolor(app, merge)
    stats = create(app, STATISTICS, 1)
    connect(stats, node)
    check_rgba(pixel_rgba(stats, 960, 540)[:3], (0., 0., 0.),
               "PIKColor without Patch Black, the RGB of the subject's centre")
    param(node, "multi").set(1.)  # Patch Black
    check_rgba(pixel_rgba(stats, 960, 540)[:3], SCREEN[:3],
               "PIKColor Patch Black 1, the RGB of the subject's centre")


CASES.update(("pikcolor_erodes/" + name, (f, ()))
             for name, f in (("nodes", pikcolor_erodes_nodes),
                             ("border", pikcolor_erodes_border),
                             ("patch_black", pikcolor_erodes_patch_black)))


def pikcolor_unpremult_ring(app):
    """PIKColor 3: no black ring at the edge of the hole that a subject leaves in the clean plate.

    The clean plate blurs the screen and its matte, then unpremultiplies (Unpremult 3, since
    https://github.com/NatronGitHub/openfx-misc/issues/678). Inside the hole of a disc of radius 24,
    the blurred matte falls to a few 1e-8 before it reaches 0 where the hole's edge is diagonal.
    Unpremult 2 left the colour of the pixels whose matte is at most FLT_EPSILON (1.19e-7)
    undivided: a one-pixel ring of nearly black pixels (blue 2e-8) around the black centre of the
    hole, which the diagonal through the disc's centre crosses at (957, 537). Unpremult 3 divides
    them, and gets the screen's colour. Along that diagonal, each pixel's RGB must therefore be
    either exactly black, where the blurred matte is 0, or a weighted average of the plate's
    colours: the screen's, mixed with a little of the subject's from the disc's antialiased edge
    (up to 8 % near the hole). Such an average lies on the segment from the screen colour to the
    subject's, which the case checks within TOLERANCE, at most 15 % of the way to the subject; a
    colour left undivided, or divided by too much or too little, is a multiple of it and lies off
    the segment. The blurred matte is exactly 0 only at the last 3 pixels, (958, 538) to
    (960, 540), beyond the blur's support, so exactly 3 pixels are black; the ring pixel
    (957, 537), whose matte is 3.4e-8, must have the screen colour, not be black.
    """
    require_plugins(PIKCOLOR, CONSTANT, RADIAL, MERGE, STATISTICS)
    skin = (0.8, 0.55, 0.45)
    subject = create(app, RADIAL, 3)
    param(subject, "bottomLeft").set(936., 516.)
    param(subject, "size").set(48., 48.)
    param(subject, "softness").set(0.)
    param(subject, "color1").set(*(skin + (1.,)))
    merge = create(app, MERGE, 3)
    check(merge.connectInput(0, constant(app, SCREEN)), "cannot connect Merge's B")
    check(merge.connectInput(1, subject), "cannot connect Merge's A")
    node = _pikcolor(app, merge)
    stats = create(app, STATISTICS, 1)
    connect(stats, node)
    screen = SCREEN[:3]
    axis = [k - c for k, c in zip(skin, screen)]
    ring = []
    screens = blacks = 0
    for x in range(944, 961):
        y = x - 420  # the diagonal through the disc's centre (960, 540)
        rgb = pixel_rgba(stats, x, y)[:3]
        if rgb == (0., 0., 0.):
            blacks += 1
            continue
        # the nearest point of the segment from the screen colour to the subject's
        t = sum((v - c) * a for v, c, a in zip(rgb, screen, axis)) / sum(a * a for a in axis)
        # at most 15 % of the subject (up to 8 % measured near the hole)
        t = min(max(t, 0.), 1.)
        if t <= 0.15 and all(abs(v - c - t * a) <= TOLERANCE for v, c, a in zip(rgb, screen, axis)):
            screens += 1
        else:
            ring.append("(%d, %d): %s" % (x, y, ", ".join("%.6g" % v for v in rgb)))
    check(not ring, "PIKColor, the diagonal through the disc's centre, neither black nor a mix of "
          "the screen colour and the subject's: " + "; ".join(ring))
    # the blurred matte is exactly 0 only at 958..960, beyond the blur's support: a ring of black
    # pixels, (957, 537) among them, would add to them
    check(blacks == 3 and screens == 14,
          "PIKColor, the diagonal through the disc's centre: %d black and %d screen pixels, "
          "expected 3 and 14" % (blacks, screens))


CASES["pikcolor_unpremult_ring"] = (pikcolor_unpremult_ring, ())
