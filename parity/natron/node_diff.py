#!/usr/bin/env python3
"""Renders a Natron-Tests project in Natron and its reference-host version, node by node.

The Natron layer of the comparison: it renders the Natron side (NatronRenderer, one float EXR
writer per node, WORK/out/natron_<node>.<frame>.exr), and SupportExt's refhost_diff.py (in the
SupportExt submodule) renders the reference side and compares them.

For every node on the rendered path, both hosts write the node's output for each frame as a
32-bit float, linear (no colour conversion) OpenEXR file cropped to the project format. The
images are then compared per node and per frame (mean and max absolute difference per channel,
with idiff for the nodes of --idiff-nodes), and the first node of the graph where a difference
appears is reported.

The reference host runs through a program named by $REFHOST_RUN (required for the reference steps),
called as `$REFHOST_RUN SCRIPT.py LOG`: it runs SCRIPT.py headless in the reference host's Python,
writes its output to LOG, stops it after $REFHOST_TIMEOUT seconds and exits with the host's status.
refhost_diff.py writes that loader script. Each probe Write is preceded by a Crop to the project
format.
With --non-commercial (the free edition, which limits every output to 1920x1080, opens only its own
.nknc format and gives Python 10 nodes per session), the loader pastes the .nk and the probes as
text, and --steps bake also saves the .nknc; otherwise it opens the .nk and makes the probes in
Python.

Usage:
  node_diff.py --project-dir DIR --ntp PROJECT.ntp --nk REFERENCE.nk --roto ROTO.json
             --tiles TILES.json --natron-renderer PATH --work /tmp/DIR [--frames 1-9]
             [--steps bake,natron,ref,cmp] [--non-commercial]
"""

import argparse
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import natron_ocio  # pylint: disable=wrong-import-position
import supportext  # pylint: disable=wrong-import-position

supportext.add_to_path()  # refhost_diff.py: one of SupportExt's Natron-independent parity tools
import refhost_diff  # pylint: disable=wrong-import-position

# the steps of --steps, run in this order by refhost_diff.run_steps()
STEPS = {'bake', 'natron', 'ref', 'cmp'}


# NatronRenderer runs through the program named by $NATRON_WRAPPER when it is set (for example
# a crash-catching wrapper), else directly.
NATRON_WRAPPER = os.environ.get('NATRON_WRAPPER')

# a directory next to the project's that the project reads: [Project]/../<name>/
PROJECT_SIBLING = re.compile(r'\[Project\]/\.\./(?!\.\.?/)([^/<>"]+)/')


def natron_script(nodes, outdir, first, last):
    """The -l script that adds one float EXR writer per node."""
    lines = ['import NatronEngine', 'nodes = %r' % nodes, 'outdir = %r' % outdir,
             'for name in nodes:',
             '    src = getattr(app, name)',
             '    w = app.createNode("fr.inria.openfx.WriteOIIO")',
             '    w.setScriptName("probe_" + name)',
             '    w = getattr(app, "probe_" + name)',
             '    w.connectInput(0, src)',
             '    w.getParam("filename").set(outdir + "/natron_" + name + ".####.exr")',
             '    w.getParam("frameRange").set(2)',
             '    w.getParam("firstFrame").set(%d)' % first,
             '    w.getParam("lastFrame").set(%d)' % last,
             '    ft = w.getParam("formatType")',
             '    for i in range(ft.getNumOptions()):',
             '        if ft.getOption(i) == "project":',
             '            ft.set(i)',
             '    p = w.getParam("ocioOutputSpaceIndex")',
             '    for i in range(p.getNumOptions()):',
             '        if p.getOption(i).endswith("/Linear") or p.getOption(i) == "Linear":',
             '            p.set(i)',
             '    ip = w.getParam("inputPremult")',
             '    for i in range(ip.getNumOptions()):',
             '        if ip.getOption(i) == "premult":',
             '            ip.set(i)',
             '    b = w.getParam("bitDepth")',
             '    for i in range(b.getNumOptions()):',
             '        if b.getOption(i).startswith("32f") or b.getOption(i) == "float":',
             '            b.set(i)',
             'print("PROBES", len(nodes), w.getParam("ocioOutputSpaceIndex").getOption('
             'w.getParam("ocioOutputSpaceIndex").getValue()), w.getParam("bitDepth").getOption('
             'w.getParam("bitDepth").getValue()))']
    return '\n'.join(lines) + '\n'


def natron_project(args, batch):
    """Copies the project for one NatronRenderer run, next to links to its inputs.

    NatronRenderer saves the project it renders, with the probes the -l script adds: each run
    gets a fresh copy, and the project in the repository is never written. The copy is in
    WORK/natron-project/<name>/<name>/, <name> the project's directory name, with links to the
    entries of the project's directory, and WORK/natron-project/<name>/ has links to the
    directories next to it that the project reads ([Project]/../x, as the Natron 2.6 projects
    that read the inputs of an older project do). Each project has its own root, so that two
    projects compared in the same WORK never take each other's links for their copy.

    Args:
        args: the command-line arguments (ntp, work).
        batch: the batch number, in the copy's name.

    Returns:
        The path of the copy.
    """
    src_dir = os.path.dirname(os.path.realpath(args.ntp))
    name = os.path.basename(src_dir)
    root = os.path.join(args.work, 'natron-project', name)
    proj = os.path.join(root, name)
    os.makedirs(proj, exist_ok=True)
    with open(args.ntp, encoding='utf-8', errors='replace') as f:
        siblings = set(PROJECT_SIBLING.findall(f.read()))
    links = [(os.path.join(proj, e), os.path.join(src_dir, e)) for e in os.listdir(src_dir)
             if not e.endswith('.ntp')]
    links += [(os.path.join(root, e), os.path.join(os.path.dirname(src_dir), e))
              for e in sorted(siblings) if e != name]
    for link, target in links:
        if os.path.lexists(link):
            os.remove(link)  # a link of an earlier run of this project
        os.symlink(target, link)
    ntp = os.path.join(proj, 'probes%d.ntp' % batch)
    shutil.copyfile(args.ntp, ntp)
    return ntp


def run_natron(args, nodes, frames):
    """Renders the probes in batches of --natron-batch writers, one NatronRenderer per batch.

    NatronRenderer renders all the writers of a run at the same time; with many writers that
    share their inputs it can hang (see README.md), so the probes are split.
    """
    outdir = os.path.join(args.work, 'out')
    os.makedirs(outdir, exist_ok=True)
    env = dict(os.environ)
    env['NATRON_LLDB_ENV'] = 'OFX_PLUGIN_PATH=%s OCIO=%s' % (env['OFX_PLUGIN_PATH'], args.ocio)
    if env.get('NATRON_PLUGIN_PATH'):
        # PyPlugs (LightWrap...) when the renderer is not an installed Natron
        env['NATRON_LLDB_ENV'] += ' NATRON_PLUGIN_PATH=%s' % env['NATRON_PLUGIN_PATH']
    rc = 0
    size = args.natron_batch or len(nodes)
    with open(os.path.join(args.work, 'natron.log'), 'w') as log:
        for b in range(0, len(nodes), size):
            batch = nodes[b:b + size]
            script = os.path.join(args.work, 'natron_probes%d.py' % (b // size))
            with open(script, 'w') as f:
                f.write(natron_script(batch, outdir, frames[0], frames[-1]))
            cmd = ['timeout', '-s', 'TERM', str(args.timeout)]
            if NATRON_WRAPPER:
                cmd.append(NATRON_WRAPPER)
            cmd.append(args.natron_renderer)
            for n in batch:
                cmd += ['-w', 'probe_' + n]
            cmd += ['-l', script, natron_project(args, b // size)]
            log.flush()
            r = subprocess.call(cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                env=env, cwd=args.work)
            print('natron batch %d (%d nodes) exit %d' % (b // size, len(batch), r))
            rc = rc or r
    return rc


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    refhost_diff.add_arguments(ap)
    ap.add_argument('--ntp', required=True)
    ap.add_argument('--natron-renderer')
    ap.add_argument('--steps', default='natron,ref,cmp')
    ap.add_argument('--natron-batch', type=int, default=8,
                    help='probes per NatronRenderer run (0: all in one run)')
    args = ap.parse_args()
    if not os.path.isabs(args.work):
        sys.exit('--work must be an absolute path')
    if 'OFX_PLUGIN_PATH' not in os.environ:
        sys.exit('set OFX_PLUGIN_PATH')
    try:
        # $OCIO, else the configuration of the Natron of --natron-renderer
        args.ocio = natron_ocio.natron_config(None, args.natron_renderer)
    except ValueError as e:
        sys.exit(str(e))
    steps = args.steps.split(',')
    unknown = set(steps) - STEPS
    if unknown:
        sys.exit('--steps: unknown step(s) %s (steps: %s)'
                 % (', '.join(sorted(unknown)), ', '.join(sorted(STEPS))))
    if 'natron' in steps and not args.natron_renderer:
        sys.exit('--steps natron needs --natron-renderer')
    try:
        frames = refhost_diff.parse_frames(args.frames)
    except ValueError as e:
        sys.exit('--frames %s: %s' % (args.frames, e))
    os.makedirs(args.work, exist_ok=True)
    nodes = refhost_diff.probe_list(args)
    try:
        failed = refhost_diff.run_steps(args, steps, nodes, frames, 'natron',
                                        render_test=run_natron)
    except refhost_diff.RefhostError as e:
        sys.exit('node_diff.py: %s' % e)
    if failed:
        sys.exit('node_diff.py: %d run(s) failed, see the logs in %s' % (failed, args.work))


if __name__ == '__main__':
    main()
