# openfx-arena's ReadPDF with a PDF whose Japanese text uses a font that is not embedded, headless (NatronRenderer -t).
# The PDF, written by the test, has one page with a line of text in a Type0 font, KozMinPr6N-Regular, a CIDFontType0
# of the Adobe-Japan1 character collection, encoded with the CMap UniJIS-UCS2-H, and no font file. poppler can map
# its character codes only with the CMaps and the collection's tables of poppler-data, which ReadPDF gives poppler
# from <the directory of the host executable>/../Resources/poppler (Natron's packages copy poppler-data there).
# Without them, poppler reports "Missing language pack for 'Adobe-Japan1' mapping" (or "Unknown CMap"), and draws no
# text. poppler-glib passes poppler's errors on as GLib messages of the domain Poppler at the level INFO, which GLib
# prints only for the domains that G_MESSAGES_DEBUG names. The test saves a project in which ReadPDF reads the PDF and
# WriteOIIO writes its page (TIFF), renders it with "NatronRenderer -w Writer <file> <project> 1-1" and
# G_MESSAGES_DEBUG=Poppler, and fails if the render fails, writes no image, or prints one of poppler's messages about
# missing poppler-data. It needs no CJK font on the machine: poppler reports those before it looks for a font. So that
# the test can't pass when poppler's messages don't reach the render's output (another GLib log handler, a change of
# poppler-glib), the page also has an operator that PDF doesn't have, NatronTestCanary, which poppler reports
# ("Unknown operator 'NatronTestCanary'", the same kind of error as the missing poppler-data) and skips: the test
# fails if that message is not in the output.
# run_tests.sh gives the NatronRenderer to run in NATRON_RENDERER and a work directory in ARENA_TEST_OUT; the
# NatronRenderer process runs under NATRON_TEST_WRAPPER, if set, as this one does, with half of NATRON_TEST_TIMEOUT.
# Skipped if a plug-in is missing from OFX_PLUGIN_PATH.
import os
import subprocess

from natronheadless import Skipped, check, require_plugins, run

READER = "fr.inria.openfx.ReadPDF"
WRITER = "fr.inria.openfx.WriteOIIO"
# poppler's messages when poppler-data (its CMaps, or a character collection's tables) is missing: "Missing language
# pack for '<collection>' mapping", "Unknown CMap '<cmap>' for character collection '<collection>'" and "Couldn't find
# '<cmap>' CMap file for '<collection>' collection"
MISSING_DATA = ("Missing language pack", "Unknown CMap", "Couldn't find '")
# the operator that the page has and PDF doesn't, and poppler's message about it
CANARY = "NatronTestCanary"
CANARY_MESSAGE = "Unknown operator '%s'" % CANARY
# what run_headless_suite.sh gives NatronRenderer: no settings, no default OpenFX locations, no bundled plug-ins
SETTINGS = ["--no-settings", "--setting", "useStdOFXPluginsLocation=False",
            "--setting", "useBundledPlugins=False"]
# the text of the page, "日本語のテキスト" ("Japanese text"), which write_pdf writes in UCS-2 (UniJIS-UCS2-H)
TEXT = "日本語のテキスト"


def write_pdf(path):
    """A one-page PDF (300x80 points) with TEXT in KozMinPr6N-Regular, a font that it doesn't embed, and CANARY."""
    text = TEXT.encode("utf-16-be").hex().upper().encode("ascii")
    content = CANARY.encode("ascii") + b" BT /F1 32 Tf 10 30 Td <" + text + b"> Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 80] /Resources << /Font << /F1 4 0 R >> >> "
        b"/Contents 7 0 R >>",
        b"<< /Type /Font /Subtype /Type0 /BaseFont /KozMinPr6N-Regular /Encoding /UniJIS-UCS2-H "
        b"/DescendantFonts [5 0 R] >>",
        b"<< /Type /Font /Subtype /CIDFontType0 /BaseFont /KozMinPr6N-Regular "
        b"/CIDSystemInfo << /Registry (Adobe) /Ordering (Japan1) /Supplement 6 >> /FontDescriptor 6 0 R /DW 1000 >>",
        # (no FontFile, FontFile2 or FontFile3: the font is not embedded)
        b"<< /Type /FontDescriptor /FontName /KozMinPr6N-Regular /Flags 6 /FontBBox [-437 -340 1147 1317] "
        b"/ItalicAngle 0 /Ascent 1317 /Descent -349 /CapHeight 742 /StemV 80 >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(content), content),
    ]
    data = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(data))
        data += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    xref = len(data)
    data += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    data += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    data += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    with open(path, "wb") as f:
        f.write(data)


def main(app):
    require_plugins(READER, WRITER)
    out = os.environ.get("ARENA_TEST_OUT") or os.getcwd()
    pdf = os.path.join(out, "cjk-not-embedded.pdf")
    write_pdf(pdf)
    reader = app.createNode(READER)
    check(reader is not None, "createNode(%s) failed" % READER)
    reader.getParam("filename").set(pdf)
    writer = app.createNode(WRITER)
    check(writer is not None, "createNode(%s) failed" % WRITER)
    writer.setScriptName("Writer")
    writer.connectInput(0, reader)
    writer.getParam("filename").set(os.path.join(out, "project.tif"))
    project = os.path.join(out, "readpdf_cjk.ntp")
    check(app.saveProjectAs(project), "could not save %s" % project)

    renderer = os.environ.get("NATRON_RENDERER", "")
    check(os.path.isfile(renderer), "NATRON_RENDERER (%r) is not a file: run the test with run_tests.sh" % renderer)
    image = os.path.join(out, "page.tif")
    cmd = os.environ.get("NATRON_TEST_WRAPPER", "").split() + [renderer] + SETTINGS
    cmd += ["--cache-dir", os.path.join(out, "render-cache"), "-w", "Writer", image, project, "1-1"]
    print("running: %s" % " ".join(cmd))
    # (poppler's errors, as GLib INFO messages)
    env = dict(os.environ, G_MESSAGES_DEBUG="Poppler")
    p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                       timeout=float(os.environ.get("NATRON_TEST_TIMEOUT", "600")) / 2, check=False)
    output = p.stdout.decode("utf-8", "replace")
    print(output)
    if p.returncode != 0 and not os.path.isfile(os.environ.get("OCIO", "")):
        # openfx-io's writers need an OpenColorIO configuration
        raise Skipped("the render failed and there is no OpenColorIO configuration: set OCIO")
    check(p.returncode == 0, "the render failed (exit status %d)" % p.returncode)
    check(CANARY_MESSAGE in output, "%r is not in the render's output: poppler's messages don't reach it "
          "(G_MESSAGES_DEBUG=Poppler), so the test can't see whether poppler-data is missing" % CANARY_MESSAGE)
    found = [m for m in MISSING_DATA if m in output]
    check(not found, "poppler did not find poppler-data (%s in the render's output): the package's "
          "Resources/poppler is missing or incomplete, or ReadPDF no longer gives it to poppler" % ", ".join(found))
    check(os.path.isfile(image) and os.path.getsize(image) > 0, "the render wrote no %s" % image)
    print("ReadPDF: a PDF with a Japanese font that it doesn't embed is read with the bundled poppler-data")


run(main)
