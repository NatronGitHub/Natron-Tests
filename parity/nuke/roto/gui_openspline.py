"""In the reference host's GUI: draws an open spline with its Open Spline tool (clicks in the Viewer), prints its curves
script and saves the script as $OUT.nk (and a grab of the Viewer as $OUT.png): how the host writes an open spline,
which refgen.py's open_spline_script() writes in turn, since the host's Python API can't make one.

Run in the GUI, e.g. NUKE_GUI=1 OUT=/tmp/ff9/openspline ~/ff9/nuke-run.sh gui_openspline.py (the wrapper of README.md,
whose GUI mode gives nuke.nuke_run_quit()). Only the saved script is read: the host is used as a black box.
"""
import os
import sys

import nuke
try:
    from PySide6 import QtWidgets, QtCore, QtTest
except ImportError:
    from PySide2 import QtWidgets, QtCore, QtTest

OUT = os.environ.get("OUT", "/tmp/ff9/gui_openspline")
nuke.root()["format"].setValue(nuke.addFormat("100 100 1 parity"))
roto = nuke.createNode("Roto")
viewer = nuke.createNode("Viewer")
viewer.setInput(0, roto)
nuke.show(roto)  # its panel: the Viewer shows its tools
roto.setSelected(True)
sys.stdout = sys.stderr  # the wrapper logs stderr as it comes
roto["toolbox"].fromScript(roto["toolbox"].toScript().replace("createBezier {", "createOpenSpline {", 1))
app = QtWidgets.QApplication.instance()
state = {"step": 0}


def gl_widget():
    """The Viewer's image widget: the largest visible widget whose Qt class name has "GL" or "Viewer", else None.
    (To PySide, the host's large widgets are all plain QWidget: no public Qt type tells the Viewer apart.)"""
    best = None
    for w in app.allWidgets():
        name = w.metaObject().className()
        if w.isVisible() and ("GL" in name or "Viewer" in name) and w.width() > 200 and w.height() > 200:
            if best is None or w.width() * w.height() > best.width() * best.height():
                best = w
    return best


def step():
    """One step every 1.5 s: find the Viewer, click four points, press Return, then save and quit."""
    s = state["step"]
    state["step"] += 1
    w = gl_widget()
    if w is None:  # no Viewer: quit at once rather than wait for the wrapper's timeout
        print("ERROR: no Viewer widget found", flush=True)
        nuke.nuke_run_quit()
        return
    if s == 0:
        print("VIEWER", w.size(), flush=True)
    elif s in (1, 2, 3, 4):
        cx, cy = w.width() // 2, w.height() // 2
        pts = [(-60, 30), (0, -40), (60, 30), (100, 0)]  # widget pixels from the centre
        x, y = pts[s - 1]
        pos = QtCore.QPoint(cx + x, cy + y)
        QtTest.QTest.mouseMove(w, pos)
        QtTest.QTest.mouseClick(w, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, pos)
    elif s == 5:
        QtTest.QTest.keyClick(w, QtCore.Qt.Key_Return)
    elif s == 6:
        print("CURVES", repr(roto["curves"].toScript()), flush=True)
        nuke.scriptSaveAs(OUT + ".nk", overwrite=1)
        w.grab().save(OUT + ".png")
        nuke.nuke_run_quit()
        return
    QtCore.QTimer.singleShot(1500, step)


QtCore.QTimer.singleShot(4000, step)
