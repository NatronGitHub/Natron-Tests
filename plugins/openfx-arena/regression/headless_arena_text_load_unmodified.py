# openfx-arena's Text, headless (NatronRenderer -t): loading a saved project with Text nodes doesn't mark it modified.
# Text rebuilds its Font name menu when an instance is created (the installed fonts, with its Custom font(s)). Natron
# counts a menu rebuilt by a plug-in in its create-instance action as a change of the saved value, even when the
# options are the same, and says so at the end of the load: "Project load: plug-ins changed parameter values in:
# <nodes> (the project is marked modified)". Every project with a Text node (Text 6 or 7) loaded modified, and asked
# to be saved when closed, though nothing had changed (fixed in
# https://github.com/NatronGitHub/openfx-arena/pull/433: Text now leaves the menu alone when its options don't
# change). (A project whose Custom font(s) adds a family still loads modified: the menu really changes there.)
# The test saves a project with a Text 7 and a Text 6 node on their default font, loads it, and fails if the load
# says that the project is marked modified. So that the test can't pass when the load's messages don't reach its
# output, it also checks that the output has Natron's "Loading project" line. run_tests.sh gives a work directory in
# ARENA_TEST_OUT. Skipped if Text is missing from OFX_PLUGIN_PATH.
import os

from natronheadless import check, output_of, require_plugins, run

TEXT = "net.fxarena.openfx.Text"
MODIFIED = "the project is marked modified"
LOADING = "Loading project"


def main(app):
    """Saves a project with Text 7 and Text 6 nodes, loads it, and checks that the load doesn't mark it modified."""
    require_plugins(TEXT)
    out = os.environ.get("ARENA_TEST_OUT", os.getcwd())
    project = os.path.join(out, "text_load.ntp")
    for major in (7, 6):
        node = app.createNode(TEXT, major)
        check(node is not None, "createNode(%s, %d) failed" % (TEXT, major))
        node.setScriptName("Text%d" % major)
    check(app.saveProjectAs(project), "could not save %s" % project)
    loaded, log = output_of(app.loadProject, project)
    check(loaded is not None, "loadProject(%s) failed:\n%s" % (project, log))
    check(LOADING in log, "the load printed no \"%s\" line: the test can't see its messages:\n%s" % (LOADING, log))
    lines = [line for line in log.splitlines() if MODIFIED in line]
    check(not lines, "the load marked the project modified:\n%s" % "\n".join(lines))
    for major in (7, 6):
        check(loaded.getNode("Text%d" % major) is not None, "no Text%d in the loaded project" % major)


run(main)
