# openfx-arena tests in Natron

**TL;DR:** these tests check, in a Natron package, what openfx-arena's plug-ins
([openfx-arena](https://github.com/NatronGitHub/openfx-arena)) need from the package itself, which
a minimal OpenFX host can't show. The first one checks that ReadPDF reads a PDF whose Japanese text
uses a font that the PDF doesn't embed. That only works with the poppler-data that the package
bundles. Run the tests with `plugins/openfx-arena/run_tests.sh`, giving it a Natron and the plug-in
under test.

Some of openfx-arena's plug-ins depend on files that the plug-in doesn't carry. ReadPDF renders
PDF pages with poppler. To map the character codes of a CJK font that a PDF doesn't embed, poppler
needs the CMaps and the character-collection tables of poppler-data. ReadPDF gives poppler the
directory `../Resources/poppler`, relative to the directory of the host's executable. Natron's
packages copy poppler-data there. Without it, such text is not drawn. openfx-arena's own CI can't
check this, because it has no package layout. The tests here run a package's NatronRenderer on its
bundled plug-ins. Each test is a headless script (`headless_*.py`, run with `NatronRenderer -t`)
that builds a project, saves it and renders it with another NatronRenderer process, as a user does
from the command line. Natron's package and weekly workflows run them on each package's bundled
Arena.ofx.bundle, with `OFX_PLUGIN_PATH` set to its `Plugins/OFX/Natron` directory.

This document first lists the tests, then says how to run them and what they need, and ends with a
few notes for writing new ones.

## The tests

The tests of a contract are in `functional/`; the tests of one past bug are in `regression/`.

- `functional/headless_arena_readpdf_cjk.py`: ReadPDF and poppler-data. The test writes a one-page
  PDF with a line of Japanese text in KozMinPr6N-Regular, a font of the Adobe-Japan1 character
  collection, encoded with the CMap UniJIS-UCS2-H. The PDF doesn't embed the font. The test saves a
  project in which ReadPDF reads the PDF and WriteOIIO writes the page as a TIFF file, and renders
  it with `NatronRenderer -w`. poppler-glib passes poppler's errors on as GLib messages of the
  domain `Poppler`, which GLib prints only for the domains that `G_MESSAGES_DEBUG` names, so the
  render runs with `G_MESSAGES_DEBUG=Poppler`. The test fails if the render fails, if it writes no
  image, or if its output has one of poppler's messages about missing poppler-data ("Missing
  language pack for 'Adobe-Japan1' mapping", "Unknown CMap"). poppler reports these before it
  looks for a font, so the test needs no CJK font on the machine. So that the test can't pass
  when poppler's messages don't reach the output (another GLib log handler, a change of
  poppler-glib), the page also has an operator that PDF doesn't have, `NatronTestCanary`, which
  poppler reports ("Unknown operator 'NatronTestCanary'") and skips: the test fails if that
  message is missing. A COMMERCIAL package has no ReadPDF (it leaves poppler out), so the test is
  skipped there, which Natron's package runs count as a failure of the suite; COMMERCIAL packages
  are never built in CI.

- `functional/headless_arena_readsvg_transform_page.py`: ReadSVG 4's Transform tab in the Read
  node. Natron creates the params and pages of a reader on its Read node, and keeps the pages when
  another file changes the reader. The test reads an SVG, a PNG and the SVG again, and checks that
  the transform's params are on a page "Transform" for the SVG, and that no param is left on it for
  the PNG, so that it has no tab. Then it saves and loads the project. It needs openfx-io's ReadPNG.

- `functional/headless_arena_text_pages.py`: the tabs of Text 7. The test checks that its pages are
  Controls, Font and Transform, in this order, and that some params are on each, for a new node and
  in a project that is saved and loaded. It also checks that Text 6, for old projects, has no
  Transform page. Neither this test nor the previous one shows the tabs or the handles in the
  Viewer, which need the GUI.

- `regression/headless_arena_text_load_unmodified.py`: Text and Natron's project load. Text
  rebuilt its Font name menu each time an instance was created, and Natron takes a menu that a
  plug-in rebuilds then as a change of the saved value: every project with a Text node loaded
  marked modified. The test saves a project with a Text 7 and a Text 6 node on their default font,
  loads it, and fails if the load says "the project is marked modified" (Natron prints that line
  at the end of a load). So that it can't pass when the load's messages don't reach it, it also
  checks that the load printed Natron's "Loading project" line. A project whose Custom font(s)
  adds a family to the menu still loads modified, since its menu really changes; the test doesn't
  cover that case.

The tests use Natron's `Tests/gui/natronheadless.py` (see Natron's
`Documentation/source/devel/guitesting.rst`), which `run_tests.sh` fetches at the Natron commit
under test, `NATRON_COMMIT`.

## Running

```sh
NATRON_BIN_DIR=/path/to/natron OFX_PLUGIN_PATH=/path/to/natron/Plugins/OFX/Natron \
  OCIO=/path/to/OpenColorIO-Configs/blender/config.ocio NATRON_COMMIT=<Natron commit> \
  plugins/openfx-arena/run_tests.sh [test.py ...]
```

- `NATRON_BIN_DIR`: the directory of the `NatronRenderer` launcher, e.g. the top directory of an
  extracted Linux package. The test checks poppler-data where that NatronRenderer's package keeps
  it, so it tests a package, not a build tree.
- `OFX_PLUGIN_PATH`: colon-separated directories, exactly one of which holds an
  `Arena.ofx.bundle`, the plug-in under test. Natron loads no other OpenFX plug-ins: not its
  bundled ones, nor those of the default OpenFX locations, nor the user's settings. The test also
  needs openfx-io's WriteOIIO, from the same directories.
- `OCIO`: an OpenColorIO configuration with an `sRGB` color space (the blender configuration of
  Natron's OpenColorIO-Configs), which ReadPDF and WriteOIIO need. A test whose render fails
  without one is skipped, with that reason.
- The other variables (`NATRON_COMMIT`, `NATRON_TEST_WRAPPER`, `OUT`, `TEST_TIMEOUT`,
  `NATRON_TESTS_NO_SKIP`, `KNOWN_FAILURES_ARCH`) are those of the other suites: see the comment at
  the top of `plugins/run_headless_suite.sh`, the runner that this suite's `run_tests.sh` and
  the openfx-io suite's share, and Natron-Tests' `README.md`.

A test whose plug-ins are not in `OFX_PLUGIN_PATH` is skipped, and says which ones are missing;
with `NATRON_TESTS_NO_SKIP=1`, as in Natron's workflows, a skipped test fails. Each test's log,
the files it rendered and its project are in `$OUT/<test>/`, and the results in `$OUT/summary.txt`.
The tests listed in `known_failures/` (see its `README.md`) are expected to fail.

## Writing a test

A test is a `headless_<name>.py` script that defines `main(app)` and ends with
`natronheadless.run(main)`. It passes if `main` returns, is skipped if `main` raises
`natronheadless.Skipped` (when a plug-in it needs is missing, it says which), and fails otherwise.
It works in the directory that `ARENA_TEST_OUT` names. When it needs a render from the command
line, it starts NatronRenderer from `NATRON_RENDERER`, with the same `--no-settings` and
`--setting` options as `plugins/run_headless_suite.sh`, so that the child process loads the same
plug-ins. It runs that process under `NATRON_TEST_WRAPPER` if that variable is set, as the test
itself runs.
