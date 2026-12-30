"""Transform's scale handles in Natron's viewer (Natron --test, a GUI test).

https://github.com/NatronGitHub/Natron/issues/1016: in Natron 2.5.0, dragging
the scale handles of the Transform overlay (its circle and the circle's four
points) changed nothing, while the skew bars and the centre point worked. The
drag computed the new scale but no longer kept it in the values that the
interact writes
(https://github.com/NatronGitHub/openfx-supportext/commit/8aff0b0ae59f50fd9a06abb560367ef7534730cf,
the SupportExt of openfx-misc's Natron-2.5.0 tag);
https://github.com/NatronGitHub/openfx-supportext/commit/979982218beb3df64104b83d21946c2949d16319
fixed it, in openfx-misc since
https://github.com/NatronGitHub/openfx-misc/commit/274a734d4.

Dragging the right point of the circle from 30 to 60 screen pixels from the
centre doubles Scale x, the top point Scale y, the circle both. The skew bar
and the centre point are the controls: they worked in 2.5.0 too, so they show
that the drags reach the interact. The circle's radius is 30 screen pixels at
Scale 1 (CIRCLE_RADIUS_BASE in openfx-supportext's ofxsTransformInteract.cpp),
in the canonical units of the pixel scale that Natron gives the interact, which
is one widget pixel (ViewerGL::getPixelScale()); the test converts with
PyViewer.canvasToWidget(), in widget pixels too and not rounded, so it depends
neither on the screen's device pixel ratio (a HiDPI display only scales the
line widths and point sizes of the drawing) nor on the size of the viewer. The
pen events land on whole widget pixels: each drag is long enough, and starts
far enough inside the handle's press area, that this rounding stays well
within the tolerances.
"""
import os

import NatronGuiTest
from natrontest import *

TRANSFORM = "net.sf.openfx.TransformPlugin"
CONSTANT = "net.sf.openfx.ConstantPlugin"
CIRCLE_RADIUS_BASE = 30.0  # screen pixels, at Scale 1
# where the skew bar is pressed, in screen pixels above the centre: on the bar (it reaches 30 + 20 pixels, plus 5 of
# press tolerance), above the top point (caught up to 30 + 3.5 + 5 pixels), and far enough that the rounding of the pen
# to whole pixels changes the skew by less than 0.04
SKEW_BAR_PRESS = 45.0
for plugin in (TRANSFORM, CONSTANT):  # openfx-misc's, the plug-ins under test: missing is a failure
    check(plugin in natron.getPluginIDs(), "plug-in %s not found (OFX_PLUGIN_PATH=%s)"
          % (plugin, os.environ.get("OFX_PLUGIN_PATH", "")))

viewer = viewer_node(app)
source = app.createNode(CONSTANT)
xf = app.createNode(TRANSFORM)
xf.connectInput(0, source)
viewer.connectInput(0, xf)
open_settings_panel(xf)  # the overlay of a node is shown while its settings panel is open
fit_viewer()

scale = xf.getParam("scale")
translate = xf.getParam("translate")
skewx = xf.getParam("skewX")
center = xf.getParam("center")
cx, cy = center.getValue(0), center.getValue(1)
# canonical units per widget pixel, from the unrounded widget coordinates (getWidgetPosition() rounds to the pixel)
pyviewer = app.getViewer("Viewer1")
check(pyviewer is not None and hasattr(pyviewer, "canvasToWidget"), "no PyViewer.canvasToWidget() for Viewer1")
w0 = pyviewer.canvasToWidget(cx, cy)
w1 = pyviewer.canvasToWidget(cx + 1.0, cy + 1.0)
psx, psy = 1.0 / abs(w1[0] - w0[0]), 1.0 / abs(w1[1] - w0[1])
R = CIRCLE_RADIUS_BASE
print("Transform center %r, pixel scale %r" % ((cx, cy), (psx, psy)))


def reset():
    for i in range(2):
        scale.setValue(1.0, i)
        translate.setValue(0.0, i)
    skewx.setValue(0.0)
    wait_idle()


def drag_px(px0, py0, px1, py1):
    """A drag in the viewer between two points given in screen pixels from the centre (y up)."""
    NatronGuiTest.drag("Viewer1", cx + px0 * psx, cy + py0 * psy, cx + px1 * psx, cy + py1 * psy, steps=20)
    wait_idle()
    print("drag %r: scale %r, translate %r, skew x %r" % ((px0, py0, px1, py1), (scale.getValue(0), scale.getValue(1)),
                                                         (translate.getValue(0), translate.getValue(1)),
                                                         skewx.getValue()))


# the right point: Scale x doubles, y is unchanged
reset()
drag_px(R, 0, 2 * R, 0)
check_close(scale.getValue(0), 2.0, 0.1, "scale x after the right point drag")
check_close(scale.getValue(1), 1.0, 1e-6, "scale y after the right point drag")
check_close(translate.getValue(0), 0.0, 1e-6, "translate x after the right point drag")

# the top point: Scale y
reset()
drag_px(0, R, 0, 2 * R)
check_close(scale.getValue(0), 1.0, 1e-6, "scale x after the top point drag")
check_close(scale.getValue(1), 2.0, 0.1, "scale y after the top point drag")

# the circle, at 45 degrees: both
reset()
d = R / 2 ** 0.5
drag_px(d, d, 2 * d, 2 * d)
check_close(scale.getValue(0), 2.0, 0.1, "scale x after the circle drag")
check_close(scale.getValue(1), 2.0, 0.1, "scale y after the circle drag")

# controls: the skew bar (vertical, through the centre), dragged sideways by as much as its height above the centre,
# gives a skew of 1; the centre point moves the image with the pointer, and neither changes the scale
reset()
drag_px(0, SKEW_BAR_PRESS, SKEW_BAR_PRESS, SKEW_BAR_PRESS)
check_close(skewx.getValue(), 1.0, 0.1, "skew x after the skew bar drag")
check_close(scale.getValue(0), 1.0, 1e-6, "scale x after the skew bar drag")
reset()
drag_px(0, 0, 100, 50)
check_close(translate.getValue(0), 100.0 * psx, 10.0 * psx, "translate x after the centre drag")
check_close(translate.getValue(1), 50.0 * psy, 10.0 * psy, "translate y after the centre drag")
check_close(scale.getValue(0), 1.0, 1e-6, "scale x after the centre drag")
