# openfx-arena's ReadSVG 4 in the Read node, headless (NatronRenderer -t): its transform is on a page of its own,
# "Transform", a tab of the node's panel, and not in a group of the Controls page. Natron runs ReadSVG inside its Read
# node, which creates the reader's pages and params on itself, and keeps the pages when another file changes the
# reader. So the test reads an SVG, then a PNG (the page must be left without params, which gives it no tab), then the
# SVG again (the params must be back on it, and the center follow the SVG's canvas), and saves and loads the project.
# It doesn't show the tab or the handles in the Viewer, which need the GUI; openfx-arena's own transform_overlay tests
# check when the plug-in draws the handles. run_tests.sh gives a work directory in ARENA_TEST_OUT. Skipped if ReadSVG,
# or openfx-io's ReadPNG, is missing from OFX_PLUGIN_PATH.
import os
import struct
import zlib

from natronheadless import check, require_plugins, run

READSVG = "net.fxarena.openfx.ReadSVG"
READPNG = "fr.inria.openfx.ReadPNG"
PAGE = "transformPage"
ON_PAGE = ("transformTranslate", "transformRotate", "transformScale", "transformCenter", "transformResetCenter")
SVG = ('<svg xmlns="http://www.w3.org/2000/svg" width="64" height="48" viewBox="0 0 64 48">'
       '<rect x="8" y="8" width="20" height="10" fill="#e0c020"/></svg>\n')


def write_png(path):
    """Writes an 8x8 grey PNG."""
    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data) & 0xffffffff)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 8, 8, 8, 0, 0, 0, 0)) +
                chunk(b"IDAT", zlib.compress((b"\0" + b"\x80" * 8) * 8)) + chunk(b"IEND", b""))


def children(node, page):
    """The script names of the params whose parent is page."""
    return [p.getScriptName() for p in node.getParams() if p.getParent() and p.getParent().getScriptName() == page]


def check_svg(node, when):
    """Checks that node reads an SVG, with its transform on the Transform page."""
    check(node.getParam("decodingPluginID").get() == READSVG, "%s: the reader is not ReadSVG" % when)
    check(node.getParam("transformGroup") is None, "%s: the transform is in a group" % when)
    check(node.getParam(PAGE) is not None, "%s: no Transform page" % when)
    check(node.getParam(PAGE).getLabel() == "Transform", "%s: the page is not labelled Transform" % when)
    on_page = children(node, PAGE)
    for name in ON_PAGE:
        check(name in on_page, "%s: %s is not on the Transform page (%s)" % (when, name, on_page))
    check("dpi" in children(node, "Controls"), "%s: dpi is not on the Controls page" % when)
    center = node.getParam("transformCenter").get()
    check((center.x, center.y) == (32., 24.), "%s: the center is at (%g, %g)" % (when, center.x, center.y))


def main(app):
    """Reads an SVG, a PNG and the SVG again in a Read node, then saves and loads the project."""
    require_plugins(READSVG, READPNG)
    out = os.environ.get("ARENA_TEST_OUT", os.getcwd())
    svg, png, project = (os.path.join(out, "transform_page." + ext) for ext in ("svg", "png", "ntp"))
    with open(svg, "w") as f:
        f.write(SVG)
    write_png(png)

    node = app.createReader(svg)
    check(node is not None, "createReader(%s) failed" % svg)
    node.setScriptName("Svg")
    check_svg(node, "SVG")

    node.getParam("filename").set(png)
    check(node.getParam("decodingPluginID").get() != READSVG, "PNG: the reader is still ReadSVG")
    check(children(node, PAGE) == [], "PNG: params are left on the Transform page: %s" % children(node, PAGE))

    node.getParam("filename").set(svg)
    check_svg(node, "SVG again")

    node.getParam("transformRotate").set(30.)
    check(app.saveProjectAs(project), "could not save %s" % project)
    loaded = app.loadProject(project)
    check(loaded is not None, "loadProject(%s) failed" % project)
    node = loaded.getNode("Svg")
    check(node is not None, "no Read node in the loaded project")
    check_svg(node, "loaded")
    check(node.getParam("transformRotate").get() == 30., "loaded: the rotation is lost")


run(main)
