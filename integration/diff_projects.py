#!/usr/bin/env python3
"""Renders nodes of two versions of a project and compares their outputs, node by node.

The tool of the 2.6 projects (make_26_project.py): it renders the same nodes at the same frames in
the old project and in its 2.6 version, and reports, for each node and frame, how much the two
outputs differ. Where the final outputs differ, render the nodes upstream of the differing branch
(--nodes) until the first node that differs is found: that is the node whose upgrade changed the
output.

Each node gets a writer (WriteOIIO), added by a -l script to a copy of the project made in the
work directory, next to links to the entries of the project's directory and to the directories
next to it (its inputs, which a 2.6 project reads from ../<the old test>). With
--format exr the writer writes 32-bit float, linear OpenEXR files at the project format, compared
with idiff's absolute error statistics (no tolerance). With --format jpg it writes what
runTests.sh writes (JPEG, quality 85, the writer's default colourspace), and the comparison uses
runTests.sh's IDIFF_OPTS, so that "FAIL" means that the test would fail if one output were the
reference of the other. --reference also compares each new jpg output with the
reference<frame>.jpg next to the old project, as runTests.sh does.

NatronRenderer runs through $NATRON_WRAPPER when it is set (e.g. a wrapper that runs it in a
debugger), under `timeout -s TERM` (--timeout), each run with an empty disk cache of its own
(NATRON_DISK_CACHE_PATH).
OFX_PLUGIN_PATH, OCIO and NATRON_PLUGIN_PATH are passed through.
The rendered images are deleted after the comparison unless --keep is given.

Usage:
  diff_projects.py --natron-renderer PATH --old DIR/OLD.ntp --new DIR/NEW.ntp
                      --nodes NODE[,NODE...] --frames 1-40 --work /tmp/DIR
                      [--format exr|jpg] [--reference] [--keep] [--batch 8]
"""

import argparse
import os
import re
import shutil
import subprocess
import sys

# runTests.sh's IDIFF_OPTS ("tuned to pass BayMax and Spaceship")
IDIFF_OPTS = ['-warn', '0.001', '-fail', '0.008', '-failpercent', '0.2', '-hardfail', '0.08',
              '-abs', '-scale', '30']
WRAPPER = os.environ.get('NATRON_WRAPPER')
COMPARE = os.environ.get('COMPARE', 'idiff')


def parse_frames(spec):
    """'1-9,12' -> [1, ..., 9, 12]."""
    frames = []
    for part in spec.split(','):
        a, _, b = part.partition('-')
        frames.extend(range(int(a), int(b or a) + 1))
    return frames


def writer_script(nodes, outdir, frames, fmt):
    """The -l script that adds one writer per node, rendering frames[0] to frames[-1]."""
    lines = ['import NatronEngine',
             'for name in %r:' % nodes,
             '    w = app.createNode("fr.inria.openfx.WriteOIIO")',
             '    w.setScriptName("probe_" + name.replace(".", "_"))',
             '    w = getattr(app, "probe_" + name.replace(".", "_"))',
             '    w.connectInput(0, app.getNode(name))',
             '    w.getParam("filename").set(%r + "/" + name + ".#.%s")' % (outdir, fmt),
             '    w.getParam("frameRange").set(2)',
             '    w.getParam("firstFrame").set(%d)' % frames[0],
             '    w.getParam("lastFrame").set(%d)' % frames[-1]]
    if fmt == 'jpg':
        lines.append('    w.getParam("quality").set(85)')
    else:
        # the project format, linear light and 32-bit float, or an error: a writer left at its
        # default would compare in another colour space or bit depth without saying so
        lines += ['    def pick(param, ok):',
                  '        p = w.getParam(param)',
                  '        opts = [p.getOption(i) for i in range(p.getNumOptions())]',
                  '        hits = [i for i, o in enumerate(opts) if ok(o)]',
                  '        if not hits:',
                  '            raise ValueError("%s: no option among %r" % (param, opts))',
                  '        p.set(hits[0])',
                  '    pick("formatType", lambda o: o == "project")',
                  '    pick("ocioOutputSpaceIndex",',
                  '         lambda o: o == "Linear" or o.endswith("/Linear"))',
                  '    pick("bitDepth", lambda o: o.startswith("32f") or o == "float")']
    return '\n'.join(lines) + '\n'


def project_copy(ntp, work, tag):
    """A copy of ntp in work/tag/<its directory's name>, next to links to the entries of its
    directory, and with links to the directories next to it (a 2.6 project reads its images from
    ../<the old test>)."""
    src_dir = os.path.dirname(os.path.realpath(ntp))
    parent = os.path.dirname(src_dir)
    top = os.path.join(work, tag)
    proj = os.path.join(top, os.path.basename(src_dir))
    os.makedirs(proj, exist_ok=True)
    links = [(os.path.join(parent, e), os.path.join(top, e)) for e in os.listdir(parent)
             if e != os.path.basename(src_dir) and os.path.isdir(os.path.join(parent, e))]
    links += [(os.path.join(src_dir, e), os.path.join(proj, e)) for e in os.listdir(src_dir)
              if not (e.endswith('.ntp') or e.startswith(('output', 'comp')))]
    for target, link in links:
        if os.path.islink(link):
            os.remove(link)
        elif os.path.exists(link):  # the copy of another project, with the same links inside
            continue
        os.symlink(target, link)
    dst = os.path.join(proj, os.path.basename(ntp))
    shutil.copyfile(ntp, dst)
    return dst


def render(args, ntp, tag, nodes, frames):
    """Renders nodes of ntp in batches; returns the output directory and the exit statuses."""
    outdir = os.path.join(args.work, 'out-' + tag)
    os.makedirs(outdir, exist_ok=True)
    statuses = []
    log_path = os.path.join(args.work, 'render-%s.log' % tag)
    with open(log_path, 'w') as log:
        for b in range(0, len(nodes), args.batch):
            batch = nodes[b:b + args.batch]
            script = os.path.join(args.work, 'probes-%s-%d.py' % (tag, b))
            with open(script, 'w') as f:
                f.write(writer_script(batch, outdir, frames, args.format))
            cmd = ['timeout', '-s', 'TERM', str(args.timeout)]
            if WRAPPER:
                cmd.append(WRAPPER)
            cmd += [args.natron_renderer, '--no-settings',
                    '--setting', 'useStdOFXPluginsLocation=False']
            for n in batch:
                cmd += ['-w', 'probe_' + n.replace('.', '_')]
            cmd += ['-l', script, project_copy(ntp, args.work, tag)]
            log.write(' '.join(cmd) + '\n')
            log.flush()
            # an empty disk cache for each run, so that no run reads the images of another
            env = dict(os.environ)
            env['NATRON_DISK_CACHE_PATH'] = os.path.join(args.work, 'cache-%s-%d' % (tag, b))
            statuses.append(subprocess.call(cmd, stdin=subprocess.DEVNULL, stdout=log,
                                            stderr=subprocess.STDOUT, cwd=args.work, env=env))
            shutil.rmtree(env['NATRON_DISK_CACHE_PATH'], ignore_errors=True)
    return outdir, statuses


def idiff(a, b, opts):
    """(verdict, mean error, max error, pixels over the fail threshold %) of idiff a b."""
    if not (os.path.exists(a) and os.path.exists(b)):
        return 'MISSING', None, None, None
    out = subprocess.run([COMPARE, a, b] + opts, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         universal_newlines=True, check=False).stdout
    mean = re.search(r'Mean error = ([0-9.eE+-]+)', out)
    mx = re.search(r'Max error\s*= ([0-9.eE+-]+)', out)
    over = re.findall(r'\(([0-9.]+)%\) over', out)
    verdict = 'PASS'
    for word in ('FAILURE', 'WARNING'):
        if word in out:
            verdict = 'FAIL' if word == 'FAILURE' else 'WARN'
            break
    return (verdict, float(mean.group(1)) if mean else 0.0, float(mx.group(1)) if mx else 0.0,
            over[-1] if over else '0')


def main():
    """Renders and compares the nodes that the command line names."""
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--natron-renderer', required=True)
    ap.add_argument('--old', required=True)
    ap.add_argument('--new', required=True)
    ap.add_argument('--nodes', required=True, help='comma-separated script names (Group1.Blur1)')
    ap.add_argument('--frames', required=True)
    ap.add_argument('--work', required=True, help='an absolute path, created if needed')
    ap.add_argument('--format', choices=('exr', 'jpg'), default='exr')
    ap.add_argument('--reference', action='store_true',
                    help='also compare the new outputs with the reference<frame>.jpg next to --old')
    ap.add_argument('--keep', action='store_true', help='keep the rendered images')
    ap.add_argument('--batch', type=int, default=8, help='writers per NatronRenderer run')
    ap.add_argument('--timeout', type=int, default=3600)
    args = ap.parse_args()
    if not os.path.isabs(args.work):
        sys.exit('--work must be an absolute path')
    os.makedirs(args.work, exist_ok=True)
    nodes = args.nodes.split(',')
    frames = parse_frames(args.frames)
    opts = IDIFF_OPTS if args.format == 'jpg' else ['-abs', '-fail', '0', '-warn', '0']
    outs = {}
    for tag, ntp in (('old', args.old), ('new', args.new)):
        outs[tag], st = render(args, os.path.abspath(ntp), tag, nodes, frames)
        print('%s: %s, exit %s' % (tag, ntp, st))
    print('node frame verdict mean max over%' + (' ref-verdict ref-max' if args.reference else ''))
    ref_dir = os.path.dirname(os.path.abspath(args.old))
    n_diff = 0
    for n in nodes:
        for fr in frames:
            name = '%s.%d.%s' % (n, fr, args.format)
            v, mean, mx, over = idiff(os.path.join(outs['old'], name),
                                      os.path.join(outs['new'], name), opts)
            n_diff += v != 'PASS'
            line = '%s %d %s %s %s %s' % (n, fr, v, mean, mx, over)
            if args.reference:
                rv, _, rmx, _ = idiff(os.path.join(ref_dir, 'reference%d.jpg' % fr),
                                      os.path.join(outs['new'], name), IDIFF_OPTS)
                line += ' %s %s' % (rv, rmx)
            print(line)
    if not args.keep:
        for d in outs.values():
            shutil.rmtree(d)
    print('diff_projects: %d of %d differ' % (n_diff, len(nodes) * len(frames)))


if __name__ == '__main__':
    main()
