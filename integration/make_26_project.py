# -*- coding: utf-8 -*-
"""Makes the 2.6 version of an integration project, with its nodes at their latest versions.

Run it in NatronRenderer of Natron 2.6 or later, with the plug-ins that the tests use:

    NatronRenderer -t integration/make_26_project.py integration/<Test>/make_26.py < /dev/null

The argument is the test's spec, a Python file in the test's directory that defines:

- ``SOURCE``: the project to upgrade, relative to the spec's directory (it may be in
  another test's directory, such as ``../BayMax/Natron2_BayMaxProject_20_fixed_switched.ntp``);
- ``OUTPUT``: the project to write in the spec's directory (the 2.6 version), and
  ``REPORT``, the Markdown file there that lists what the upgrade did to each node
  (``.txt`` files are ignored in integration/);
- ``ADJUSTMENTS`` (optional): the parameters to set after the upgrade so that an upgraded
  node gives the output of the old one, as ``(node, parameter, value, why)`` tuples,
  applied in order. ``value`` is a number, a string (an option of a choice parameter, by
  its ID or label) or a tuple (one number per dimension);
- ``adjust(app, note)`` (optional): the adjustments that a tuple can't express, called
  after the tuples; ``note(node, text)`` records each one in the report.

The script loads SOURCE. It upgrades every node to the latest installed major version of
its plug-in (``app.upgradeAllNodes()``, which also gives a PyPlug the installed version of
its PyPlug, whose script makes the nodes inside it) and applies the adjustments. It fails
if a node outside a PyPlug is not at the latest version of its plug-in, and lists in
REPORT the nodes inside PyPlugs that are not. It also fails if a file path is not relative
to the project (``[Project]/...``, or ``[OCIO]/...`` for the OCIO configuration). It saves
OUTPUT, which rebases the project-relative paths (``App.saveProjectAs``): OUTPUT reads the
same files as SOURCE (``[Project]/x`` becomes ``[Project]/<SOURCE's directory>/x``,
relative to OUTPUT's directory), and the files that the project writes are in OUTPUT's
directory. It writes REPORT.

It exits with status 0 only if all of this succeeded, and then the last line it prints is
``make_26_project: OK``. The node upgrade and its reports are Natron's (see
``App.upgradeAllNodes`` in Natron's Python reference); this script adds nothing to them.
"""

from __future__ import print_function

import os
import sys

import NatronEngine
from NatronEngine import natron

FILE_PARAMS = (NatronEngine.FileParam, NatronEngine.OutputFileParam)
GROUP_ID = 'fr.inria.built-in.Group'  # a Group node; any other Group is a PyPlug


def spec_path():
    """The spec, the argument that follows this script on the command line."""
    me = os.path.basename(__file__) if '__file__' in globals() else 'make_26_project.py'
    for i, a in enumerate(sys.argv):
        if os.path.basename(a) == me and i + 1 < len(sys.argv):
            return os.path.abspath(sys.argv[i + 1])
    raise ValueError('usage: NatronRenderer -t make_26_project.py <Test>/make_26.py')


def load_spec(path):
    """The spec's variables, read as a Python file."""
    spec = {}  # the spec's globals: strings, lists and functions
    spec['__file__'] = path
    spec['__name__'] = 'make_26_spec'
    with open(path) as f:
        exec(compile(f.read(), path, 'exec'), spec)  # pylint: disable=exec-used
    for key in ('SOURCE', 'OUTPUT', 'REPORT'):
        if key not in spec:
            raise ValueError('%s: %s is not set' % (path, key))
    return spec


def all_nodes(group, prefix='', in_pyplug=False):
    """Yields (qualified name, node, whether a PyPlug made it) for the nodes of group.

    The nodes of the Groups and PyPlugs inside group are included.
    """
    for n in group.getChildren():
        name = prefix + n.getScriptName()
        yield name, n, in_pyplug
        if isinstance(n, NatronEngine.Group):
            pyplug = in_pyplug or n.getPluginID() != GROUP_ID
            for c in all_nodes(n, name + '.', pyplug):
                yield c


def node_by_name(app, name):
    """The node of the project whose fully qualified script name is name (Group1.Blur1)."""
    node = app.getNode(name)
    if node is None:
        raise ValueError('no node %s in the project' % name)
    return node


def set_param(node, name, value):
    """Sets a parameter of node to value (see ADJUSTMENTS)."""
    p = node.getParam(name)
    if p is None:
        raise ValueError('%s has no parameter %s' % (node.getScriptName(), name))
    if isinstance(p, NatronEngine.ChoiceParam) and isinstance(value, str):
        p.setValue(value)
        if value not in (p.getValueID(), p.getOption(p.getValue())):
            raise ValueError('%s.%s has no option %s' % (node.getScriptName(), name, value))
    elif isinstance(value, tuple):
        p.set(*value)
    else:
        p.set(value)


def is_input_file(p):
    """Whether p is the path of a file that the project reads."""
    return (isinstance(p, NatronEngine.FileParam)
            and not isinstance(p, NatronEngine.OutputFileParam))


def keep_outputs_here(app, back, note):
    """Prefixes the project-relative output paths with back, OUTPUT's directory seen from SOURCE's.

    Saving the project into OUTPUT's directory rebases every project-relative path so that it
    names the same file: the output paths, prefixed so, come back to OUTPUT's directory.
    """
    for name, n, _ in all_nodes(app):
        for p in n.getParams():
            v = p.getValue() if isinstance(p, NatronEngine.OutputFileParam) else ''
            if v.startswith('[Project]'):
                nv = '[Project]/%s/%s' % (back, v[len('[Project]'):].lstrip('/'))
                p.setValue(nv)
                note('%s.%s' % (name, p.getScriptName()), '%s -> %s' % (v, nv))


def list_inputs(app, note):
    """Notes the project-relative input paths."""
    for name, n, _ in all_nodes(app):
        for p in n.getParams():
            v = p.getValue() if is_input_file(p) else ''
            if v.startswith('[Project]'):
                note('%s.%s' % (name, p.getScriptName()), v)


def latest_version_problems(app):
    """The nodes not at the latest installed major version of their plug-in.

    Returns two lists of descriptions: the nodes outside PyPlugs, and the nodes that
    PyPlugs made (their scripts choose the versions).
    """
    outside, inside = [], []
    for name, n, in_pyplug in all_nodes(app):
        majors = natron.getPluginMajorVersions(n.getPluginID())
        if majors and n.getPluginMajorVersion() != max(majors):
            (inside if in_pyplug else outside).append('%s (%s): version %d, latest %d' % (
                name, n.getPluginID(), n.getPluginMajorVersion(), max(majors)))
    return outside, inside


def absolute_paths(app):
    """The file parameters whose value is relative neither to the project nor to OCIO."""
    bad = []
    for name, n, _ in all_nodes(app):
        for p in n.getParams():
            if isinstance(p, FILE_PARAMS):
                v = p.getValue()
                if v and not v.startswith(('[Project]', '[OCIO]')):
                    bad.append('%s.%s = %s' % (name, p.getScriptName(), v))
    return bad


def main():
    """Makes OUTPUT and REPORT from the spec given on the command line."""
    path = spec_path()
    spec = load_spec(path)
    folder = os.path.dirname(path)
    source = os.path.normpath(os.path.join(folder, spec['SOURCE']))
    output = os.path.join(folder, spec['OUTPUT'])
    back = os.path.relpath(folder, os.path.dirname(source)).replace(os.sep, '/')
    lines = ['# What make_26_project.py did to %s, making %s (Natron %s)'
             % (spec['SOURCE'], spec['OUTPUT'], natron.getNatronVersionString()), '']

    proj = app.loadProject(source)  # pylint: disable=undefined-variable
    if proj is None:
        raise RuntimeError('cannot load %s' % source)

    def note(node, text):
        """Records text about node in the report."""
        lines.append('%s: %s' % (node, text))

    lines.append('## Upgrade (app.upgradeAllNodes())')
    lines.append('')
    reports = proj.upgradeAllNodes()
    for r in reports:
        lines.append(r.getDescription().rstrip())
    if not reports:
        lines.append('Every node already had the latest version of its plug-in.')
    lines.append('')

    lines.append('## Adjustments (so that the upgraded nodes give the old output)')
    lines.append('')
    n_adj = 0
    for node, param, value, why in spec.get('ADJUSTMENTS', ()):
        set_param(node_by_name(proj, node), param, value)
        lines.append('%s.%s = %r: %s' % (node, param, value, why))
        n_adj += 1

    adjust = spec.get('adjust')
    if adjust is not None:
        if not callable(adjust):
            raise ValueError('%s: adjust must be a function' % path)
        before = len(lines)
        adjust(proj, note)
        n_adj += len(lines) - before
    if not n_adj:
        lines.append('None.')
    lines.append('')

    outside, inside = latest_version_problems(proj)
    if outside:
        raise RuntimeError('nodes not at the latest version of their plug-in:\n  '
                           + '\n  '.join(outside))
    lines.append('## Nodes inside PyPlugs not at the latest version of their plug-in')
    lines.append('')
    lines.append('The PyPlug\'s script makes these nodes, with the versions it names.')
    lines.append('')
    lines.extend(inside or ['None.'])
    lines.append('')
    bad = absolute_paths(proj)
    if bad:
        raise RuntimeError('file paths not relative to the project:\n  ' + '\n  '.join(bad))

    if back != '.':
        lines.append('## Output files, kept in the directory of %s' % spec['OUTPUT'])
        lines.append('')
        keep_outputs_here(proj, back, note)
        lines.append('')
    if not proj.saveProjectAs(output):
        raise RuntimeError('cannot save %s' % output)
    bad = absolute_paths(proj)
    if bad:
        raise RuntimeError('saved file paths not relative to the project:\n  '
                           + '\n  '.join(bad))
    lines.append('## Input files, as saved')
    lines.append('')
    list_inputs(proj, note)
    lines.append('')
    with open(os.path.join(folder, spec['REPORT']), 'w') as f:
        f.write('\n'.join(lines))
    print('\n'.join(lines))
    print('make_26_project: OK')


if __name__ == '__main__':  # NatronRenderer -t runs the script as __main__
    main()
