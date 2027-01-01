# openfx-arena's Text 7, headless (NatronRenderer -t): its params are on three pages, which are the tabs of the node's
# panel: Controls, Font and Transform, in this order, and a saved project loads with them and its values. Text 6, for
# old projects, keeps all of its params on Controls. It doesn't show the tabs or the handles in the Viewer, which need
# the GUI; openfx-arena's own transform_overlay tests check when the plug-in draws the handles. run_tests.sh gives a
# work directory in ARENA_TEST_OUT. Skipped if Text is missing from OFX_PLUGIN_PATH.
import os

from NatronEngine import PageParam

from natronheadless import check, require_plugins, run

TEXT = "net.fxarena.openfx.Text"
TRANSFORM = ("center", "rotate", "scale", "skewX", "skewY", "transform", "centerInteract", "positionRelative")


def check_pages(node, when):
    """Checks the pages of a Text 7 node, and some of the params on each."""
    pages = [p for p in node.getParams() if isinstance(p, PageParam)]
    labels = [p.getLabel() for p in pages if p.getScriptName() in ("Controls", "fontPage", "transformPage")]
    check(labels == ["Controls", "Font", "Transform"], "%s: the pages are %s" % (when, labels))
    parents = {p.getScriptName(): p.getParent().getScriptName() for p in node.getParams() if p.getParent()}
    for page, names in (("Controls", ("autoSize", "text", "alignmentGroup")), ("fontPage", ("name", "size")),
                        ("transformPage", TRANSFORM)):
        for name in names:
            check(parents.get(name) == page, "%s: %s is on %s, not %s" % (when, name, parents.get(name), page))


def main(app):
    """Checks the pages of Text 7 and 6, then saves and loads the project."""
    require_plugins(TEXT)
    project = os.path.join(os.environ.get("ARENA_TEST_OUT", os.getcwd()), "text_pages.ntp")
    for major in (7, 6):
        node = app.createNode(TEXT, major)
        check(node is not None, "createNode(%s, %d) failed" % (TEXT, major))
        node.setScriptName("Text%d" % major)
        node.getParam("rotate").set(30.)
    check_pages(app.getNode("Text7"), "created")
    check(app.saveProjectAs(project), "could not save %s" % project)
    loaded = app.loadProject(project)
    check(loaded is not None, "loadProject(%s) failed" % project)
    check_pages(loaded.getNode("Text7"), "loaded")
    for major in (7, 6):
        check(loaded.getNode("Text%d" % major).getParam("rotate").get() == 30., "Text%d: the rotation is lost" % major)
    check(loaded.getNode("Text6").getParam("transformPage") is None, "Text 6 has a Transform page")


run(main)
