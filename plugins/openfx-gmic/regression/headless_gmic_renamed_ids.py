# https://github.com/NatronGitHub/openfx-gmic/issues/370, headless (NatronRenderer -t): a project saved with the plug-in identifier that
# an earlier G'MIC release gave a filter still loads, its node of that identifier, with its values.
# G'MIC 4 renamed "Flip & Rotate Blocs" (2.8.4, Natron 2.5's plug-ins: eu.gmic.FlipRotateBlocs,
# version 1.0) to "Flip & Rotate Blocks" (eu.gmic.FlipRotateBlocks); openfx-gmic registers the old
# identifier as a hidden plug-in of the same filter (its gmic_renamed_ids.txt). Before that fix, the
# project didn't load: NatronRenderer has no plug-in of that identifier (app.loadProject() fails
# without its missingPlugins argument, and a placeholder replaces the node with it).
# The project is made here: a node of the new identifier with a value that is not its default,
# saved as text, then its identifier and version replaced by Natron 2.5's, as that Natron saved it.
import os
import re

import NatronEngine
from NatronEngine import natron
from natronheadless import check, run

OLD_ID = "eu.gmic.FlipRotateBlocs"
NEW_ID = "eu.gmic.FlipRotateBlocks"
OLD_VERSION = (1, 0)  # the version of openfx-gmic's plug-ins in Natron 2.5 (G'MIC 2.8.4)
LABEL = "X-Size (px)"  # a parameter that kept its name
VALUE = 17
TEXT = NatronEngine.Natron.ProjectFileFormatEnum.eProjectFileFormatText


def param_by_label(node, label):
    """The parameter of node whose label is label."""
    found = [p for p in node.getParams() if p.getLabel() == label]
    check(len(found) == 1, "%s: %d parameters labelled %r" % (node.getPluginID(), len(found), label))
    return found[0]


def old_project(text):
    """The text of a project of NEW_ID's node, with OLD_ID and OLD_VERSION instead (as Natron 2.5 saved it)."""
    text, n = re.subn(r"<Plugin_id>%s</Plugin_id>" % re.escape(NEW_ID), "<Plugin_id>%s</Plugin_id>" % OLD_ID, text)
    check(n == 1, "%d <Plugin_id>%s</Plugin_id> in the saved project, expected 1" % (n, NEW_ID))
    for tag, value in zip(("Plugin_major_version", "Plugin_minor_version"), OLD_VERSION):
        text, n = re.subn(r"<%s>\d+</%s>" % (tag, tag), "<%s>%d</%s>" % (tag, value, tag), text)
        check(n == 1, "%d <%s> in the saved project, expected 1" % (n, tag))
    return text


def main(app):
    ids = natron.getPluginIDs()
    check(NEW_ID in ids, "%s not found: GMICn.ofx.bundle not on OFX_PLUGIN_PATH (%s)"
          % (NEW_ID, os.environ.get("OFX_PLUGIN_PATH", "")))
    node = app.createNode(NEW_ID)
    check(node is not None, "createNode(%s) failed" % NEW_ID)
    param = param_by_label(node, LABEL)
    check(param.getDefaultValue() != VALUE, "%s's default is %d: pick another value" % (LABEL, VALUE))
    param.setValue(VALUE)
    name = node.getScriptName()
    new_path = os.path.abspath("renamed-new.ntp")
    old_path = os.path.abspath("renamed-old.ntp")
    check(app.saveProjectCopy(new_path, TEXT), "saving %s failed" % new_path)
    with open(new_path, encoding="utf-8") as f:
        text = old_project(f.read())
    with open(old_path, "w", encoding="utf-8") as f:
        f.write(text)
    # (no missingPlugins argument: the load fails if a node's plug-in is missing)
    loaded = app.loadProject(old_path)
    check(loaded is not None, "%s, with a node of %s, did not load (no plug-in %s?)" % (old_path, OLD_ID, OLD_ID))
    check(not loaded.projectLoadedWithErrors(), "%s loaded with errors" % old_path)
    old = loaded.getNode(name)
    check(old is not None, "%s: no node %s" % (old_path, name))
    print("%s: %s is a %s node" % (old_path, name, old.getPluginID()))
    check(old.getPluginID() == OLD_ID, "%s is a %s node, expected %s" % (name, old.getPluginID(), OLD_ID))
    value = param_by_label(old, LABEL).getValue()
    print("%s: %s = %r" % (name, LABEL, value))
    check(value == VALUE, "%s's %s is %r after the load, expected %r (saved)" % (name, LABEL, value, VALUE))


run(main)
