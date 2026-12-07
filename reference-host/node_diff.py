#!/usr/bin/env python3
"""Renders a Natron-Tests project in Natron and its reference-host version, node by node.

For every node on the rendered path, both hosts write the node's output for each frame as a
32-bit float, linear (no colour conversion) OpenEXR file cropped to the project format. The
images are then compared per node and per frame (mean and max absolute difference per channel,
with idiff for the final node), and the first node of the graph where a difference appears is
reported.

The reference host runs through a wrapper (REFERENCE_HOST_RUN) that takes a Python script:
this script writes that loader. Its non-commercial mode limits every output to
1920x1080, which is why each probe Write is preceded by a Crop to the project format.

Usage:
  node_diff.py --project-dir DIR --ntp PROJECT.ntp --nk REFERENCE.nk --roto ROTO.json
             --natron-renderer PATH --work /tmp/ff9/... [--frames 1-9] [--steps natron,ref,cmp]
"""

import argparse
import json
import os
import re
import subprocess
import sys

# The reference host runs through a wrapper that takes a Python script (headless, with a timeout);
# Natron through a crash-catching wrapper when there is one. Both can be overridden.
REFERENCE_RUN = os.environ.get('REFERENCE_HOST_RUN', os.path.expanduser('~/ff9/nuke-run.sh'))
NATRON_WRAPPER = os.environ.get('NATRON_WRAPPER', '/tmp/ff9/natron-lldb.sh')
NOT_RENDERED = ('Viewer', 'Write', 'Tracker', 'BackDrop')


def parse_frames(spec):
    """Parses '1-9' or '1,5,9' into a list of ints."""
    frames = []
    for part in spec.split(','):
        if '-' in part:
            a, b = part.split('-')
            frames.extend(range(int(a), int(b) + 1))
        else:
            frames.append(int(part))
    return frames


def node_classes(nk_text):
    """{name: class} for the top-level nodes, in file (topological) order.

    The nodes inside a Group (between its block and end_group) are not top-level.
    """
    out = {}
    cls = None
    depth = 0
    for line in nk_text.splitlines():
        if line.strip() == 'end_group':
            depth -= 1
            continue
        m = re.match(r'^\s*([A-Za-z0-9_]+) \{$', line)
        if m:
            cls = m.group(1)
            continue
        m = re.match(r'^\s*name (\S+)$', line)
        if m and cls:
            if depth == 0:
                out[m.group(1)] = cls
            if cls == 'Group':
                depth += 1
            cls = None
    return out


def probe_names(nk_text):
    classes = node_classes(nk_text)
    return [n for n, c in classes.items() if not c.startswith(NOT_RENDERED)]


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


def run_natron(args, nodes, frames):
    """Renders the probes in batches of --natron-batch writers, one NatronRenderer per batch.

    NatronRenderer renders all the writers of a run at the same time; with many writers that
    share their inputs it can hang (see README.md), so the probes are split.
    """
    outdir = os.path.join(args.work, 'out')
    os.makedirs(outdir, exist_ok=True)
    env = dict(os.environ)
    env['NATRON_LLDB_ENV'] = 'OFX_PLUGIN_PATH=%s OCIO=%s' % (env['OFX_PLUGIN_PATH'], env['OCIO'])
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
            if os.path.exists(NATRON_WRAPPER):
                cmd.append(NATRON_WRAPPER)
            cmd.append(args.natron_renderer)
            for n in batch:
                cmd += ['-w', 'probe_' + n]
            cmd += ['-l', script, args.ntp]
            log.flush()
            r = subprocess.call(cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                env=env, cwd=args.work)
            print('natron batch %d (%d nodes) exit %d' % (b // size, len(batch), r))
            rc = rc or r
    return rc


LOADER = r'''
import json
import nuke

PROJECT_DIR = {project_dir!r}
NK = {nk!r}
ROTO = {roto!r}
TILES_DIR = {tiles_dir!r}
OCIO_CONFIG = {ocio!r}
WIDTH, HEIGHT = {width}, {height}
FIRST, LAST = {first}, {last}
FRAMES = {frames!r}
PROBES = {probes!r}
OUTDIR = {outdir!r}
FORMAT_NAME = 'ProjectFormat'


def setup_root():
    root = nuke.root()
    root['colorManagement'].setValue('OCIO')
    root['OCIO_config'].setValue('custom')
    root['customOCIOConfigPath'].setValue(OCIO_CONFIG)
    nuke.addFormat('%d %d 1 %s' % (WIDTH, HEIGHT, FORMAT_NAME))
    root['format'].setValue(FORMAT_NAME)
    root['first_frame'].setValue(FIRST)
    root['last_frame'].setValue(LAST)


def probe_text(name):
    return ('push $N%s\nCrop {{\n box {{0 0 %d %d}}\n crop false\n name probecrop_%s\n}}\n'
            'Write {{\n file "%s/ref_%s.####.exr"\n file_type exr\n datatype "32 bit float"\n'
            ' raw true\n channels rgba\n name probe_%s\n}}\n') % (
                name, WIDTH, HEIGHT, name, OUTDIR, name, name)


def add_roto(name, items):
    """Adds the Natron Bezier shapes to the reference Roto node of the same name.

    Control points are absolute, tangents relative to their point, the feather point relative
    to its control point and the feather tangents relative to the feather point. The feather
    distance is the shape feather (fx, fy) and the falloff the shape falloff (ff). Linearly
    keyed points get a key at every frame, so the reference's interpolation does not matter.
    """
    import nuke.rotopaint as rp
    attr = rp.AnimAttributes
    node = nuke.toNode(name)
    curves = node['curves']
    for item in items:
        shape = rp.Shape(curves)
        times = key_times(item)
        for cp, fp in zip(item['cps'], item['fps']):
            p = rp.ShapeControlPoint()
            for t in times:
                cx, cy = value_at(cp['X'], t), value_at(cp['Y'], t)
                fx, fy = value_at(fp['X'], t), value_at(fp['Y'], t)
                p.center.addPositionKey(t, nuke.math.Vector2(cx, cy))
                p.leftTangent.addPositionKey(t, nuke.math.Vector2(
                    value_at(cp['Left_X'], t) - cx, value_at(cp['Left_Y'], t) - cy))
                p.rightTangent.addPositionKey(t, nuke.math.Vector2(
                    value_at(cp['Right_X'], t) - cx, value_at(cp['Right_Y'], t) - cy))
                p.featherCenter.addPositionKey(t, nuke.math.Vector2(fx - cx, fy - cy))
                p.featherLeftTangent.addPositionKey(t, nuke.math.Vector2(
                    value_at(fp['Left_X'], t) - fx, value_at(fp['Left_Y'], t) - fy))
                p.featherRightTangent.addPositionKey(t, nuke.math.Vector2(
                    value_at(fp['Right_X'], t) - fx, value_at(fp['Right_Y'], t) - fy))
            shape.append(p)
        prm = item['params']
        col = [float(e['v']) for e in prm['color']['dims']]
        feather = float(prm['feather']['dims'][0]['v'])
        a = shape.getAttributes()
        for key, val in ((attr.kRedAttribute, col[0]), (attr.kGreenAttribute, col[1]),
                         (attr.kBlueAttribute, col[2]), (attr.kAlphaAttribute, 1.0),
                         (attr.kOpacityAttribute, float(prm['opacity']['dims'][0]['v'])),
                         (attr.kFeatherXAttribute, feather), (attr.kFeatherYAttribute, feather),
                         (attr.kFeatherFallOffAttribute,
                          float(prm['featherFallOff']['dims'][0]['v']))):
            a.set(key, val)
        shape.name = item['name']
        curves.rootLayer.append(shape)
    curves.changed()


def key_times(item):
    ts = set()
    for pt in item['cps'] + item['fps']:
        for v in pt.values():
            if isinstance(v, list):
                ts.update(kf[0] for kf in v)
    if len(ts) <= 1:
        return [min(ts) if ts else 0.0]
    lo, hi = int(min(ts)), int(max(ts))
    return [float(t) for t in range(lo, hi + 1)]


def value_at(v, t):
    """A Natron roto coordinate at time t (keys are linear, held outside the key range)."""
    if not isinstance(v, list):
        return v
    if t <= v[0][0]:
        return v[0][1]
    if t >= v[-1][0]:
        return v[-1][1]
    for a, b in zip(v, v[1:]):
        if a[0] <= t <= b[0]:
            return a[1] + (b[1] - a[1]) * (t - a[0]) / (b[0] - a[0])
    return v[-1][1]


def main():
    setup_root()
    text = open(NK).read().replace('@PROJECT_DIR@', PROJECT_DIR).replace('@TILES_DIR@', TILES_DIR)
    text += ''.join(probe_text(n) for n in PROBES)
    tmp = OUTDIR + '/loaded.nk'
    with open(tmp, 'w') as f:
        f.write(text)
    nuke.nodePaste(tmp)
    for name, items in json.load(open(ROTO)).items():
        add_roto(name, items)
    for name in PROBES:
        for frame in FRAMES:
            try:
                nuke.execute('probe_' + name, frame, frame)
            except Exception as e:
                print('PROBE_ERROR %s %d %r' % (name, frame, e))
    print('LOADER DONE')


main()
'''


def ref_ocio_config(work):
    """A copy of $OCIO that the reference host's OCIO v2 accepts.

    The blender config of Natron's OpenColorIO-Configs lists an unknown display (DCIP3) in
    active_displays, which OCIO v2 rejects: the copy drops the active_displays and active_views
    lines (all displays stay available) and makes the search path absolute. No colour space or
    look changes.
    """
    src = os.environ['OCIO']
    base = os.path.dirname(os.path.abspath(src))
    out = []
    for line in open(src):
        if line.startswith(('active_displays:', 'active_views:')):
            continue
        if line.startswith('search_path:'):
            paths = line.split(':', 1)[1].strip().strip('"').split(':')
            line = 'search_path: "%s"\n' % ':'.join(os.path.join(base, p) for p in paths)
        out.append(line)
    dst = os.path.join(work, 'ocio', 'config.ocio')
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, 'w') as f:
        f.writelines(out)
    return dst


def make_tiles(args):
    """Cuts the inputs larger than the reference host's limit into strips (exact copies)."""
    tiles_dir = os.path.join(args.work, 'tiles')
    os.makedirs(tiles_dir, exist_ok=True)
    for entry in json.load(open(args.tiles)):
        src = os.path.join(args.project_dir, entry['file'])
        for t in entry['tiles']:
            subprocess.check_call(['oiiotool', src, '--cut', t['cut'], '-o',
                                   os.path.join(tiles_dir, t['name'])])
    return tiles_dir


def run_ref(args, nodes, frames):
    outdir = os.path.join(args.work, 'out')
    os.makedirs(outdir, exist_ok=True)
    tiles_dir = make_tiles(args)
    loader = os.path.join(args.work, 'ref_loader.py')
    with open(loader, 'w') as f:
        f.write(LOADER.format(project_dir=args.project_dir, nk=args.nk, roto=args.roto,
                              tiles_dir=tiles_dir,
                              ocio=ref_ocio_config(args.work), width=args.width, height=args.height,
                              first=frames[0], last=frames[-1], frames=frames, probes=nodes,
                              outdir=outdir))
    env = dict(os.environ)
    env['NUKE_TIMEOUT'] = str(args.timeout)
    env['OCIO'] = ref_ocio_config(args.work)
    rc = subprocess.call([REFERENCE_RUN, loader, os.path.join(args.work, 'ref.log')], env=env)
    print('reference exit', rc)
    return rc


def load(path, width, height):
    """An EXR as a y-up float array (height, width, 4) over the project format.

    Both hosts write y-down EXR files whose display window is a format (Natron: the project
    format; the reference host: the node's format), with the data window flipped against
    it: row r of the file is y = full_y + full_height - 1 - r in y-up coordinates. Pixels
    outside the data window are 0.
    """
    import numpy as np
    import OpenImageIO as oiio
    if not os.path.exists(path):
        return None
    buf = oiio.ImageBuf(path)
    spec = buf.spec()
    data = np.asarray(buf.get_pixels(oiio.FLOAT)).reshape(spec.height, spec.width, -1)
    names = list(spec.channelnames)
    arr = np.zeros((height, width, 4), np.float32)
    top = spec.full_y + spec.full_height - 1
    for r in range(spec.height):
        y_up = top - (spec.y + r)
        if not 0 <= y_up < height:
            continue
        x0, x1 = max(0, spec.x), min(width, spec.x + spec.width)
        if x0 >= x1:
            continue
        row = data[r, x0 - spec.x:x1 - spec.x]
        for i, c in enumerate(('R', 'G', 'B', 'A')):
            if c in names:
                arr[y_up, x0:x1, i] = row[:, names.index(c)]
    return arr, 'A' in names


def compare(args, nodes, frames):
    import numpy as np
    outdir = os.path.join(args.work, 'out')
    results = {}
    for name in nodes:
        rows = []
        for fr in frames:
            a = load('%s/natron_%s.%04d.exr' % (outdir, name, fr), args.width, args.height)
            b = load('%s/ref_%s.%04d.exr' % (outdir, name, fr), args.width, args.height)
            if a is None or b is None:
                rows.append({'frame': fr, 'missing': [a is None, b is None]})
                continue
            (na, alpha_a), (rb, alpha_b) = a, b
            d = np.abs(na - rb)
            # the reference image is 1920x1080 at most: flip because EXR rows go top-down in
            # both files, so no flip is needed
            row = {'frame': fr, 'mean': [float(d[..., c].mean()) for c in range(4)],
                   'max': [float(d[..., c].max()) for c in range(4)],
                   'alpha': [alpha_a, alpha_b],
                   'natron_mean': [float(na[..., c].mean()) for c in range(4)]}
            rows.append(row)
        results[name] = rows
    with open(os.path.join(args.work, 'compare.json'), 'w') as f:
        json.dump(results, f, indent=1)
    # summary: per node, worst mean and max over the frames (RGB and A)
    lines = []
    for name in nodes:
        rows = [r for r in results[name] if 'mean' in r]
        if not rows:
            lines.append('%-22s missing %s' % (name, results[name][:1]))
            continue
        mrgb = max(max(r['mean'][:3]) for r in rows)
        xrgb = max(max(r['max'][:3]) for r in rows)
        ma = max(r['mean'][3] for r in rows)
        xa = max(r['max'][3] for r in rows)
        lines.append('%-22s rgb mean %.2e max %.2e | a mean %.2e max %.2e | alpha %s' % (
            name, mrgb, xrgb, ma, xa, rows[0]['alpha']))
    with open(os.path.join(args.work, 'summary.txt'), 'w') as f:
        f.write('\n'.join(lines) + '\n')
    print('\n'.join(lines))
    if args.mapping:
        fill_mapping(args, results)
    if args.idiff_nodes:
        run_idiff(args, [n for n in args.idiff_nodes.split(',') if n in nodes], frames)


def worst(rows):
    """Worst mean and max over the frames, RGB and alpha."""
    rows = [r for r in rows if 'mean' in r]
    if not rows:
        return None
    return (max(max(r['mean'][:3]) for r in rows), max(max(r['max'][:3]) for r in rows),
            max(r['mean'][3] for r in rows), max(r['max'][3] for r in rows))


def fill_mapping(args, results):
    """Writes the mapping table with the measured per-node differences in its last column."""
    out = []
    for line in open(args.mapping):
        cells = line.rstrip('\n').split(' | ')
        name = cells[0].lstrip('| ').strip()
        if line.startswith('| ') and name in results and len(cells) > 2:
            w = worst(results[name])
            cells[-1] = ('not compared' if w is None else
                         'RGB %.1e / %.1e, A %.1e / %.1e' % w) + ' |'
            line = ' | '.join(cells) + '\n'
        out.append(line)
    with open(os.path.join(args.work, 'MAPPING.md'), 'w') as f:
        f.writelines(out)


def run_idiff(args, nodes, frames):
    """idiff on y-up, format-sized copies of both hosts' images of the given nodes."""
    import numpy as np
    import OpenImageIO as oiio
    outdir = os.path.join(args.work, 'out')
    norm = os.path.join(args.work, 'norm')
    os.makedirs(norm, exist_ok=True)
    lines = []
    for name in nodes:
        for fr in frames:
            paths = []
            for host in ('natron', 'ref'):
                arr, _ = load('%s/%s_%s.%04d.exr' % (outdir, host, name, fr), args.width,
                              args.height)
                path = '%s/%s_%s.%04d.exr' % (norm, host, name, fr)
                spec = oiio.ImageSpec(args.width, args.height, 4, 'float')
                buf = oiio.ImageBuf(spec)
                buf.set_pixels(oiio.ROI(), np.ascontiguousarray(arr[::-1]))
                buf.write(path)
                paths.append(path)
            out = subprocess.run(['idiff', '-v', '-a', '-fail', '1', '-warn', '1'] + paths,
                                 capture_output=True, text=True).stdout
            mean = re.search(r'Mean error = ([0-9.e+-]+)', out)
            mx = re.search(r'Max error  = ([0-9.e+-]+)', out)
            lines.append('%s frame %d: idiff mean %s max %s' % (
                name, fr, mean.group(1) if mean else '?', mx.group(1) if mx else '?'))
    with open(os.path.join(args.work, 'idiff.txt'), 'w') as f:
        f.write('\n'.join(lines) + '\n')
    print('\n'.join(lines))


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--project-dir', required=True)
    ap.add_argument('--ntp', required=True)
    ap.add_argument('--nk', required=True)
    ap.add_argument('--roto', required=True)
    ap.add_argument('--tiles', required=True)
    ap.add_argument('--mapping', help='mapping table with {diff:Node} placeholders to fill')
    ap.add_argument('--idiff-nodes', default='', help='nodes to compare with idiff per frame')
    ap.add_argument('--natron-renderer')
    ap.add_argument('--work', required=True)
    ap.add_argument('--frames', default='1-9')
    ap.add_argument('--nodes', default='')
    ap.add_argument('--steps', default='natron,ref,cmp')
    ap.add_argument('--width', type=int, default=960)
    ap.add_argument('--height', type=int, default=540)
    ap.add_argument('--timeout', type=int, default=1800)
    ap.add_argument('--natron-batch', type=int, default=8,
                    help='probes per NatronRenderer run (0: all in one run)')
    args = ap.parse_args()
    if not os.path.isabs(args.work):
        sys.exit('--work must be an absolute path')
    for var in ('OFX_PLUGIN_PATH', 'OCIO'):
        if var not in os.environ:
            sys.exit('set %s' % var)
    os.makedirs(args.work, exist_ok=True)
    frames = parse_frames(args.frames)
    nodes = probe_names(open(args.nk).read())
    if args.nodes:
        keep = args.nodes.split(',')
        nodes = [n for n in nodes if n in keep]
    steps = args.steps.split(',')
    if 'natron' in steps:
        run_natron(args, nodes, frames)
    if 'ref' in steps:
        run_ref(args, nodes, frames)
    if 'cmp' in steps:
        compare(args, nodes, frames)


if __name__ == '__main__':
    main()
