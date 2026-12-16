# openfx-gmic #176/#223: the point() parameters of a G'MIC filter have handles in their own colours,
# drawn by the plug-in (SupportExt's OFX::PointsInteract), and no Natron native handle as well.
# Local Color Correction has six points without colour arguments: they take G'MIC-Qt's colormap
# (white, red, green, (64,64,255), cyan, magenta). Anchors 3 to 6 are removable and start removed:
# their Enabled checkboxes are turned on first. Screenshot: $GMIC_TEST_OUT/gmic_point_colours.png.
# A handle is drawn as G'MIC-Qt's keypoints (#341): a disk of radius 9 screen pixels in the point's
# colour (overlays are not affected by the viewer's display LUT), with a black halo fading out up to
# 16 pixels from its centre.
# A Natron native handle is a point with the parameter's name below it, drawn in the node's overlay
# colour (0.8 grey when the node has none) over a black shadow (Natron's Gui/HostOverlay.cpp,
# PositionInteract::draw). Two checks look for it: NatronGuiTest.getOverlayInfo(), which lists the
# handles that Natron drew, and the pixels below each point, where its name would be: at most LABEL
# of them may be bright grey, and every other one must be dark (at most DARK).
# The geometry is fixed in screen pixels, whatever the size of the window: the viewer is made at least
# SQUARE x SQUARE screen pixels (the main window maximized where a window manager allows it, then the
# viewer's pane given the height of the panes under it if needed), set to zoom 1 and centred on the
# project's format (again before each pixel check: the viewer resizes when a panel closes or opens),
# and the six points are placed in that square, far enough apart that no handle, halo or label window
# meets another. The image is black there: every anchor has Brightness -100, which Local Color
# Correction adds to the lightness (weighted by the distance to the anchors, with weights that sum to
# 1), so the lightness is 0 everywhere, whatever the Source.
# A control then draws a real native handle (a Group's point parameter with a point interact) where
# the green handle was, and the same pixel check must find its label: screenshot
# gmic_point_colours_control.png.
from gmictest import *

PLUGIN = "eu.gmic.LocalColorCorrection"
SQUARE = 256  # screen pixels: the side of the square that holds the points
CENTRE = (FORMAT[1] / 2.0, FORMAT[2] / 2.0)  # the square's centre, in canvas units
# (name, colour, offset from CENTRE in screen pixels, which are canvas units at zoom 1): 80 pixels
# apart horizontally (a label window, 42 pixels wide, and a halo, HALO, fit between two points) and
# 120 vertically (a label window, 26 pixels below its point, and a halo)
POINTS = [("Position", (255, 255, 255), (-80, 60)), ("Position_2", (255, 0, 0), (0, 60)),
          ("Position_3", (0, 255, 0), (80, 60)), ("Position_4", (64, 64, 255), (-80, -60)),
          ("Position_5", (0, 255, 255), (0, -60)), ("Position_6", (255, 0, 255), (80, -60))]
TOL = 12  # 8-bit levels
HALO = 18  # screen pixels from a handle's centre that its disk and halo cover (radius 9 + 7), plus a 2-pixel margin
DARK = 48  # the highest level of the black image where a label would be
BRIGHT = 64  # the lowest level counted as a pixel of a native label (204 at most, much less where antialiased)
GREY = 32  # the largest difference between the channels of a pixel of a native label
LABEL = 3  # more such pixels than this where a label would be: a label (a real one has dozens)

QtCore, _, QtWidgets = qt_modules()


def enlarge_viewer(size):
    """Makes the viewer at least size x size screen pixels; fails if the screen is too small.

    Maximizes the main window, then, if the viewer is still too low, gives its pane the height of the
    panes under it (the node graph's).

    Args:
        size: the smallest width and height, in screen pixels.
    """
    w = viewer_widget()
    check(w is not None, "no viewer widget")
    if w.width() < size or w.height() < size:
        w.window().showMaximized()
        wait_idle()
    if w.height() < size:
        child, parent = w, w.parentWidget()
        while parent is not None and not (isinstance(parent, QtWidgets.QSplitter)
                                          and parent.orientation() == QtCore.Qt.Vertical):
            child, parent = parent, parent.parentWidget()
        if parent is not None:
            sizes = parent.sizes()
            i = parent.indexOf(child)
            parent.setSizes([sum(sizes) if k == i else 0 for k in range(len(sizes))])
            wait_idle()
    print("viewer %dx%d screen pixels" % (w.width(), w.height()))
    check(w.width() >= size and w.height() >= size,
          "the viewer is %dx%d screen pixels, less than %dx%d" % (w.width(), w.height(), size, size))


def label_pixels(shown, x, y):
    """Looks at the pixels where a native handle's name would be, below the point (x, y).

    Those are the screen pixels from 8 to 25 below the point and from 0 to 41 right of it, farther than
    HALO screen pixels from it (outside a G'MIC handle and its halo).

    Args:
        shown: what the viewer displays (displayed_pixels()), at zoom 1.
        x: the point's x, in canvas units.
        y: the point's y, in canvas units.

    Returns:
        The number of bright grey pixels there, and the highest level of the others.
    """
    found = 0
    highest = 0
    for sy in range(8, 26):
        for sx in range(0, 42):
            if sx * sx + sy * sy <= HALO * HALO:
                continue
            c = shown(x + sx, y - sy)
            if min(c) >= BRIGHT and max(c) - min(c) <= GREY:
                found += 1
            else:
                highest = max(highest, max(c))
    return found, highest


def view_square():
    """Sets the viewer to zoom 1, centred on CENTRE, and checks that it is there."""
    v = viewer_with_coordinates(app)
    v.setZoom(1.0)
    v.setCenter(CENTRE[0], CENTRE[1])
    wait_idle(120.0)
    z = zoom(app)
    print("zoom %r, viewer %dx%d screen pixels" % (z, viewer_widget().width(), viewer_widget().height()))
    check(abs(z - 1.0) < 1e-9, "the viewer's zoom is %r, not 1" % z)


node, _ = open_gmic(app, PLUGIN)
for name, _, _ in POINTS[2:]:
    node.getParam(name + "_Enabled").setValue(True)
for i in range(1, len(POINTS) + 1):
    node.getParam("Brightness_" if i == 1 else "Brightness__%d" % i).setValue(-100.0)
enlarge_viewer(SQUARE)
view_square()
for name, _, (dx, dy) in POINTS:
    node.getParam(name).set(CENTRE[0] + dx, CENTRE[1] + dy)
wait_idle(120.0)
rod = node.getRegionOfDefinition(1, 0)
half = SQUARE / 2.0
check(rod.left() <= CENTRE[0] - half and CENTRE[0] + half <= rod.right()
      and rod.bottom() <= CENTRE[1] - half and CENTRE[1] + half <= rod.top(),
      "the square is not inside the image %r" % ((rod.left(), rod.bottom(), rod.right(), rod.top()),))
# the pen in a corner of the square, far from the handles: none is hovered (drawn green)
NatronGuiTest.penEvent(VIEWER, "move", CENTRE[0] - half + 8, CENTRE[1] - half + 8, "none")
wait_idle()
save_viewer("gmic_point_colours")

shown = displayed_pixels(app)
failures = []
for name, expected, _ in POINTS:
    x, y = point(node, name)
    centre = shown(x, y)
    around = [shown(x + dx, y + dy) for dx, dy in ((10, 0), (-10, 0), (0, 10), (0, -10))]
    print("%s at (%g, %g): centre %r, expected %r; 10 px around %r" % (name, x, y, centre, expected, around))
    if not colour_close(centre, expected, TOL):
        failures.append("%s: centre %r, expected %r" % (name, centre, expected))
    if any(colour_close(a, expected, TOL) for a in around):
        failures.append("%s: the handle colour %r 10 px from its centre: %r" % (name, expected, around))
    found, highest = label_pixels(shown, x, y)
    print("%s: %d bright grey pixels where Natron's label would be, the others up to level %d"
          % (name, found, highest))
    if found > LABEL:
        failures.append("%s: %d pixels of what looks like Natron's native handle label" % (name, found))
    if highest > DARK:
        failures.append("%s: the image is not black where Natron's label would be (level %d)" % (name, highest))
drawn = NatronGuiTest.getOverlayInfo(VIEWER)
print("overlays drawn: %r" % drawn)
if not any(o["node"] == node.getScriptName() and o["kind"] == "ofx" for o in drawn):
    failures.append("no overlay of %s drawn: %r" % (node.getScriptName(), drawn))
native = [o["param"] for o in drawn if o["node"] == node.getScriptName() and o["kind"] == "host"]
if native:
    failures.append("Natron drew native handles for %r" % native)
check(not failures, "; ".join(failures))

# The control: a native handle where the green handle was, with the G'MIC node's panel closed (its
# handles hidden). The Group, between the G'MIC node and the viewer (only the overlays of the nodes on
# the viewer's render path are drawn), passes its input through.
x, y = point(node, POINTS[2][0])
close_settings_panel(node)
control = app.createNode("fr.inria.built-in.Group")
check(control is not None, "createNode(Group) failed")
native_point = control.createDouble2DParam("nativePoint", "Native point")
native_point.setUsePointInteract(True)
native_point.set(x, y)
control.refreshUserParamsGUI()
check(control.connectInput(0, node), "could not connect the Group")
viewer_node(app).disconnectInput(0)
check(viewer_node(app).connectInput(0, control), "could not connect the viewer to the Group")
open_settings_panel(control)
click_page(control, "User")  # only the parameters of the current page have handles
wait_idle(120.0)
view_square()
app.getViewer(VIEWER).redraw()
wait_idle()
save_viewer("gmic_point_colours_control")
found, highest = label_pixels(displayed_pixels(app), x, y)
print("control: %d bright grey pixels where its label is, the others up to level %d" % (found, highest))
drawn = NatronGuiTest.getOverlayInfo(VIEWER)
check([o["param"] for o in drawn if o["node"] == control.getScriptName() and o["kind"] == "host"] == ["nativePoint"],
      "the native handle of the control was not drawn: %r" % drawn)
check(found > LABEL, "the label of the native handle at (%g, %g): %d bright grey pixels, not more than %d"
      % (x, y, found, LABEL))
