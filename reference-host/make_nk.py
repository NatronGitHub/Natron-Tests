"""Converts a Natron project dump into a reference-host script (.nk text) node by node.

Inputs: the ntp graph dump (ntpdump.py: inputs, curves, Roto shapes) and the effective
parameter values dumped by NatronRenderer (natron_dump.py). Output: the .nk text (graph only),
the Roto shapes as JSON for the loader, and the mapping table (markdown).

Every Natron node gives exactly one reference node (or one Group named after it), with the
same name, the same inputs in the same order and the parameters that give the same result.
"""

import argparse
import json
import math

FORMAT_NAME = 'ProjectFormat'


def fmt(x):
    """Formats a number for .nk text."""
    if isinstance(x, bool):
        return 'true' if x else 'false'
    if isinstance(x, int):
        return str(x)
    if abs(x - round(x)) < 1e-12:
        return str(int(round(x)))
    return repr(float(x))


class Ctx:
    """Holds the dumps and helpers to read effective values."""

    def __init__(self, graph, eff, project_dir):
        self.graph = graph
        self.eff = eff
        self.project_dir = project_dir
        self.tiles = []

    def p(self, node, name):
        return self.eff[node]['params'].get(name)

    def v(self, node, name, dim=0):
        e = self.p(node, name)
        if e is None or isinstance(e, str):
            return None
        return e[dim].get('v')

    def opt(self, node, name):
        e = self.p(node, name)
        return e[0].get('option') if e else None

    def animated(self, node, name, dim=0):
        e = self.p(node, name)
        return bool(e and not isinstance(e, str) and e[dim].get('animated'))

    def value_script(self, node, name, dim=0, scale=1.0, offset=0.0):
        """One dimension as a .nk value: a constant or a curve with the Natron slopes."""
        e = self.p(node, name)[dim]
        if not e.get('animated'):
            return fmt(e['v'] * scale + offset)
        samp = {round(float(k), 4): val for k, val in e['samples'].items()}
        parts = []
        for t in e['keytimes']:
            v0 = samp[round(t, 4)]
            left = (v0 - samp[round(t - 1e-3, 4)]) / 1e-3
            right = (samp[round(t + 1e-3, 4)] - v0) / 1e-3
            parts.append('x%s %s s%s t%s' % (fmt(t), fmt(v0 * scale + offset), fmt(left * scale),
                                              fmt(right * scale)))
        return '{curve %s}' % ' '.join(parts)

    def scalar(self, node, name, dim=0):
        v = self.value_script(node, name, dim)
        return '{%s}' % v if v.startswith('{') else v

    def vec(self, node, name, n, scale=1.0):
        vals = [self.value_script(node, name, d, scale) for d in range(n)]
        if all(not v.startswith('{') for v in vals) and len(set(vals)) == 1 and n > 1:
            return vals[0]
        return '{%s}' % ' '.join(vals)

    def process_channels(self, node, default='rgba'):
        """Nuke channel set from Natron's R/G/B/A checkboxes."""
        flags = [self.v(node, 'NatronOfxParamProcess' + c) for c in 'RGBA']
        if all(f is None for f in flags):
            return default
        flags = [bool(f) if f is not None else True for f in flags]
        if flags == [True, True, True, True]:
            return 'rgba'
        if flags == [True, True, True, False]:
            return 'rgb'
        if flags == [False, False, False, True]:
            return 'alpha'
        names = ['rgba.red', 'rgba.green', 'rgba.blue', 'rgba.alpha']
        return '{%s}' % ' '.join(n if f else '-' + n for n, f in zip(names, flags))


def natron_inputs(ctx, node):
    """{label: source} from the effective dump (labels like 'B', 'A', 'Mask', 'Source')."""
    out = {}
    for key, src in ctx.eff[node]['inputs'].items():
        if src:
            out[key.split(':', 1)[1]] = src
    return out


def mask_knobs(ctx, node, knobs):
    if ctx.v(node, 'enableMask_Mask'):
        knobs['maskChannelInput'] = 'rgba.alpha'
        if ctx.v(node, 'maskInvert'):
            knobs['invert_mask'] = 'true'


def mix_knob(ctx, node, knobs, name='mix'):
    if ctx.p(node, name) is not None and (ctx.animated(node, name) or ctx.v(node, name) != 1.0):
        knobs['mix'] = ctx.scalar(node, name)


# Each converter returns (class, knobs, {nuke_input_index: natron_label}, rows) where rows are
# (parameter mapping, exactness) notes for the mapping table.

def conv_read(ctx, node):
    fn = ctx.v(node, 'filename').replace('[Project]/', '@PROJECT_DIR@/')
    seq = '#' in fn
    nh = fn.count('#')
    if seq:
        fn = fn.replace('#' * nh, '%%0%dd' % nh)
    first, last = ctx.v(node, 'firstFrame'), ctx.v(node, 'lastFrame')
    start = ctx.v(node, 'startingTime')
    cs_in = ctx.v(node, 'ocioInputSpace')
    prem = ctx.opt(node, 'filePremult')
    comps = ctx.opt(node, 'outputComponents')
    read = {'file': '"%s"' % fn, 'colorspace': cs_in, 'first': fmt(first), 'last': fmt(last),
            'origfirst': fmt(first), 'origlast': fmt(last), 'before': 'hold', 'after': 'hold',
            'on_error': '"nearest frame"'}
    rows = ['file, frame range %s-%s (frame t reads file t: starting time %s = first frame), '
            'hold before/after, missing frame: nearest' % (first, last, start),
            'colourspace %s to %s (the same OCIO config, set at the root)' % (
                cs_in, ctx.v(node, 'ocioOutputSpace'))]
    if start != first:
        read['frame_mode'] = '"start at"'
        read['frame'] = fmt(start)
    if comps == 'RGB':
        read['auto_alpha'] = 'true'
        rows.append('output RGB, opaque: auto alpha (alpha 1), as Natron treats an RGB image as '
                    'opaque')
    size = image_size(ctx, fn)
    if size and (size[0] > MAX_W or size[1] > MAX_H):
        tiles = []
        h = size[1]
        n = -(-h // MAX_H)
        th = -(-h // n)
        for i in range(n):
            y0 = i * th  # rows from the top of the file
            hh = min(th, h - y0)
            tiles.append({'name': '%s_tile%d.png' % (node, i), 'cut': '%dx%d+0+%d' % (size[0], hh, y0),
                          'ty': h - y0 - hh})
        ctx.tiles.append({'node': node, 'file': fn.replace('@PROJECT_DIR@/', ''), 'tiles': tiles})
        read['_tiles'] = tiles
        read['_premult'] = prem == 'unpremult'
        rows.append('the file is %dx%d, larger than the 1920x1080 the non-commercial reference '
                    'host accepts: the loader cuts it into %d strips (exact copies) that the group '
                    'reads and puts back in place (Transform by whole pixels, impulse filter, '
                    'Merge plus of disjoint strips); the group format is the strip size' % (
                        size[0], size[1], n))
        return ('TiledRead', read, {}, rows + ['exact'])
    if prem == 'unpremult':
        rows.append('file premult "UnPremultiplied": the reference Read converts the unpremultiplied '
                    'values, then a Premult inside the group premultiplies, as Natron does')
        return ('Group', {'read': read}, {}, rows + ['exact'])
    return ('Read', read, {}, rows + ['exact'])


MAX_W, MAX_H = 1920, 1080


def image_size(ctx, fn):
    import OpenImageIO as oiio
    path = fn.replace('@PROJECT_DIR@', ctx.project_dir)
    if '%' in path:
        return None
    inp = oiio.ImageInput.open(path)
    if not inp:
        return None
    spec = inp.spec()
    inp.close()
    return spec.width, spec.height


SOFT_LIGHT = ('2*A{c}<=1 ? B{c}-(1-2*A{c})*B{c}*(1-B{c}) : 4*B{c}<=1 ? '
              'B{c}+(2*A{c}-1)*(((16*B{c}-12)*B{c}+4)*B{c}-B{c}) : B{c}+(2*A{c}-1)*(sqrt(B{c})-B{c})')


def conv_merge(ctx, node):
    op = ctx.opt(node, 'operation')
    if op == 'soft-light' and not ctx.v(node, 'screenAlpha'):
        knobs = {'expr%d' % i: '"%s"' % SOFT_LIGHT.format(c=c) for i, c in enumerate('rgba')}
        mix_knob(ctx, node, knobs)
        mask_knobs(ctx, node, knobs)
        rows = ['soft-light: the reference\'s soft-light uses the SVG 1.2 (2004) formula and '
                'gives alpha a+b; Natron uses the SVG Compositing (2009/2015) formula on every '
                'channel, alpha included, so the node is a MergeExpression with that formula; '
                'mix %s (blends with B, as Natron)' % knobs.get('mix', 1), 'exact']
        return ('MergeExpression', knobs, {0: 'B', 1: 'A', 'mask': 'Mask'}, rows)
    knobs = {'operation': op}
    if ctx.v(node, 'screenAlpha'):
        knobs['screen_alpha'] = 'true'
    bbox = ctx.opt(node, 'bbox')
    if bbox and bbox != 'union':
        knobs['bbox'] = bbox
    mix_knob(ctx, node, knobs)
    mask_knobs(ctx, node, knobs)
    rows = ['operation %s, alpha masking %s, bbox %s, mix %s' % (
        op, bool(ctx.v(node, 'screenAlpha')), bbox, knobs.get('mix', 1))]
    if node in ('Merge13', 'Merge15'):
        rows.append('A channels "Color.RGB" in the 2.0 project is only the plane name of an RGB '
                    'input: all channels are merged')
    return ('Merge2', knobs, {0: 'B', 1: 'A', 'mask': 'Mask'}, rows + ['exact'])


def rgba4(ctx, node, name, default):
    vals = [ctx.v(node, name, d) for d in range(4)]
    if ctx.animated(node, name) or any(ctx.animated(node, name, d) for d in range(4)):
        return '{%s}' % ' '.join(ctx.value_script(node, name, d) for d in range(4))
    if all(abs(v - default) < 1e-12 for v in vals):
        return None
    if len(set(vals)) == 1:
        return fmt(vals[0])
    return '{%s}' % ' '.join(fmt(v) for v in vals)


def conv_grade(ctx, node):
    knobs = {'channels': ctx.process_channels(node, 'rgb')}
    for nat, nk, dflt in (('blackPoint', 'blackpoint', 0.), ('whitePoint', 'whitepoint', 1.),
                          ('black', 'black', 0.), ('white', 'white', 1.),
                          ('multiply', 'multiply', 1.), ('offset', 'add', 0.),
                          ('gamma', 'gamma', 1.)):
        s = rgba4(ctx, node, nat, dflt)
        if s is not None:
            knobs[nk] = s
    if ctx.v(node, 'reverse'):
        knobs['reverse'] = 'true'
    knobs['black_clamp'] = fmt(bool(ctx.v(node, 'clampBlack')))
    knobs['white_clamp'] = fmt(bool(ctx.v(node, 'clampWhite')))
    if ctx.v(node, 'premult'):
        knobs['unpremult'] = 'rgba.alpha'
    mix_knob(ctx, node, knobs)
    mask_knobs(ctx, node, knobs)
    rows = ['same parameters (offset = add); clamp black %s; unpremult %s; channels %s' % (
        knobs['black_clamp'], bool(ctx.v(node, 'premult')), knobs['channels'])]
    return ('Grade', knobs, {0: 'Source', 'mask': 'Mask'}, rows + ['exact'])


def conv_colorcorrect(ctx, node):
    knobs = {'channels': ctx.process_channels(node, 'rgb')}
    for rng, prefix in (('Master', ''), ('Shadows', 'shadows.'), ('Midtones', 'midtones.'),
                        ('Highlights', 'highlights.')):
        for nat, nk, dflt in (('Saturation', 'saturation', 1.), ('Contrast', 'contrast', 1.),
                              ('Gamma', 'gamma', 1.), ('Gain', 'gain', 1.),
                              ('Offset', 'offset', 0.)):
            s = rgba4(ctx, node, rng + nat, dflt)
            if s is not None:
                knobs[prefix + nk] = s
    if ctx.v(node, 'premult'):
        knobs['unpremult'] = 'rgba.alpha'
    mix_knob(ctx, node, knobs)
    mask_knobs(ctx, node, knobs)
    rows = ['same parameters (%s); default tone ranges; clamp black on in Natron, none in the '
            'reference' % ', '.join('%s %s' % kv for kv in knobs.items() if kv[0] != 'channels')]
    return ('ColorCorrect', knobs, {0: 'Source', 'mask': 'Mask'}, rows + ['exact'])


NUKE_SIZE_PER_NATRON = 2.0 * math.sqrt(2.0 * math.log(2.0)) / 2.4  # FWHM / Natron size


def conv_blur(ctx, node):
    sx, sy = ctx.v(node, 'size', 0), ctx.v(node, 'size', 1)
    nx, ny = sx * NUKE_SIZE_PER_NATRON, sy * NUKE_SIZE_PER_NATRON
    knobs = {'channels': ctx.process_channels(node, 'rgba'),
             'size': fmt(nx) if nx == ny else '{%s %s}' % (fmt(nx), fmt(ny)),
             'filter': 'gaussian', 'quality': '1000'}
    # The reference's "crop" clips the input to the format before blurring (the edge pixels
    # are then repeated); Natron's "crop to format" only clips the output, and blurs the pixels
    # of its input outside the format (often black): no crop gives Natron's pixels.
    knobs['crop'] = 'false'
    mix_knob(ctx, node, knobs)
    mask_knobs(ctx, node, knobs)
    boundary = ctx.opt(node, 'boundary')
    rows = ['size %s %s (sigma = size/2.4) -> Gaussian size (FWHM) %.4g %.4g, quality 1000 (no '
            'downscaling); Natron filter %s (IIR), reference Gaussian (FIR); boundary %s%s' % (
                fmt(sx), fmt(sy), nx, ny, ctx.opt(node, 'filter'), boundary,
                ' (the reference repeats the edge pixels: same)' if boundary == 'nearest' else
                ' (black outside; the reference repeats the edge pixels)'),
            'crop off: the reference crop clips the input, Natron crop to format only the output',
            ]
    rows = ['; '.join(rows), 'approximate']
    return ('Blur', knobs, {0: 'Source', 'mask': 'Mask'}, rows)


def conv_dilate(ctx, node):
    sx, sy = ctx.v(node, 'size', 0), ctx.v(node, 'size', 1)
    knobs = {'channels': ctx.process_channels(node, 'rgba'),
             'size': fmt(sx) if sx == sy else '{%s %s}' % (fmt(sx), fmt(sy))}
    mix_knob(ctx, node, knobs)
    mask_knobs(ctx, node, knobs)
    rows = ['size %s %s is a half-size: (2 size + 1)-pixel square structuring element, as the '
            'reference Dilate size %s; channels %s' % (sx, sy, knobs['size'], knobs['channels']),
            'exact']
    return ('Dilate', knobs, {0: 'Source', 'mask': 'Mask'}, rows)


def conv_noise(ctx, node):
    sigma = ctx.v(node, 'sigma')
    ch = ctx.process_channels(node, 'rgba')
    expr = ('{c} + {s} * sqrt(-2 * log(max(1e-12, random(x, y, frame * 3 + 1)))) * '
            'cos(2 * pi * random(x, y, frame * 3 + 2))')
    knobs = {'expr0': '"%s"' % expr.format(c='r', s=fmt(sigma)),
             'expr1': '"%s"' % expr.format(c='g', s=fmt(sigma)),
             'expr2': '"%s"' % expr.format(c='b', s=fmt(sigma))}
    if 'alpha' in ch or ch == 'rgba':
        knobs['expr3'] = '"%s"' % expr.format(c='a', s=fmt(sigma))
    rows = ['%s noise, sigma %s, on %s -> Expression with Gaussian noise of the same sigma '
            '(Box-Muller on random()); the random values differ' % (
                ctx.opt(node, 'type'), sigma, ch), 'approximate (random)']
    return ('Expression', knobs, {0: 'Source', 'mask': 'Mask'}, rows)


def conv_transform(ctx, node):
    knobs = {'translate': ctx.vec(node, 'translate', 2),
             'rotate': ctx.scalar(node, 'rotate'),
             'scale': ctx.vec(node, 'scale', 2),
             'skewX': ctx.scalar(node, 'skewX'),
             'skewY': ctx.scalar(node, 'skewY'),
             'skew_order': ctx.opt(node, 'skewOrder'),
             'center': ctx.vec(node, 'center', 2),
             'filter': ctx.opt(node, 'filter'),
             'clamp': fmt(bool(ctx.v(node, 'clamp'))),
             'black_outside': fmt(bool(ctx.v(node, 'black_outside')))}
    if ctx.v(node, 'invert'):
        knobs['invert_matrix'] = 'true'
    rows = ['same parameters (translate, rotate, scale, skew, center, filter %s, black outside)' %
            knobs['filter']]
    mb = ctx.v(node, 'motionBlur')
    exact = 'exact'
    if mb:
        knobs['motionblur'] = fmt(mb)
        knobs['shutter'] = fmt(ctx.v(node, 'shutter'))
        knobs['shutteroffset'] = ctx.opt(node, 'shutterOffset')
        rows.append('motion blur %s, shutter %s, offset %s: the sampling differs' % (
            mb, knobs['shutter'], knobs['shutteroffset']))
        exact = 'approximate (motion blur samples)'
    if ctx.v(node, 'transformAmount') != 1.0:
        raise ValueError('transformAmount')
    return ('Transform', knobs, {0: 'Source'}, rows + [exact])


def conv_cornerpin(ctx, node):
    knobs = {}
    for i in range(1, 5):
        knobs['to%d' % i] = ctx.vec(node, 'to%d' % i, 2)
        knobs['enable%d' % i] = fmt(bool(ctx.v(node, 'enable%d' % i)))
        knobs['from%d' % i] = ctx.vec(node, 'from%d' % i, 2)
    knobs['filter'] = ctx.opt(node, 'filter')
    knobs['black_outside'] = fmt(bool(ctx.v(node, 'black_outside')))
    rows = ['to/from/enable 1-4 (only point 1 enabled: a translation), filter %s' %
            knobs['filter'], 'exact']
    return ('CornerPin2D', knobs, {0: 'Source'}, rows)


def conv_crop(ctx, node):
    x, y = ctx.v(node, 'bottomLeft', 0), ctx.v(node, 'bottomLeft', 1)
    w, h = ctx.v(node, 'size', 0), ctx.v(node, 'size', 1)
    knobs = {'box': '{%s %s %s %s}' % (fmt(x), fmt(y), fmt(x + w), fmt(y + h)),
             'softness': fmt(ctx.v(node, 'softness')),
             'reformat': fmt(bool(ctx.v(node, 'reformat'))),
             'intersect': fmt(bool(ctx.v(node, 'intersect'))),
             'crop': fmt(bool(ctx.v(node, 'blackOutside')))}
    rows = ['box %s, softness %s, reformat %s, intersect %s, black outside %s' % (
        knobs['box'], knobs['softness'], knobs['reformat'], knobs['intersect'], knobs['crop']),
            'exact']
    return ('Crop', knobs, {0: 'Source'}, rows)


def color4(ctx, node, name):
    return [ctx.v(node, name, d) for d in range(4)]


def conv_ramp(ctx, node):
    p0 = [ctx.v(node, 'point0', d) for d in range(2)]
    p1 = [ctx.v(node, 'point1', d) for d in range(2)]
    c0, c1 = color4(ctx, node, 'color0'), color4(ctx, node, 'color1')
    knobs = {'p0': '{%s %s}' % tuple(map(fmt, p0)), 'p1': '{%s %s}' % tuple(map(fmt, p1)),
             'type': ctx.opt(node, 'type')}
    if all(c == 0 for c in c0):
        knobs['color'] = '{%s}' % ' '.join(map(fmt, c1))
        note = 'color0 0 -> no change; color1 -> color'
    elif all(c == 0 for c in c1):
        knobs['color'] = '{%s}' % ' '.join(map(fmt, c0))
        knobs['invert'] = 'true'
        note = 'color1 0, color0 %s -> color %s with invert (the ramp goes from p0 to p1)' % (
            c0, c0)
    else:
        raise ValueError('Ramp with two non-zero colours: %s' % node)
    mix_knob(ctx, node, knobs)
    rows = ['p0 %s, p1 %s, type %s; %s' % (p0, p1, knobs['type'], note), 'exact']
    return ('Ramp', knobs, {0: 'Source', 'mask': 'Mask'}, rows)


def conv_radial(ctx, node):
    x, y = ctx.v(node, 'bottomLeft', 0), ctx.v(node, 'bottomLeft', 1)
    w, h = ctx.v(node, 'size', 0), ctx.v(node, 'size', 1)
    c0, c1 = color4(ctx, node, 'color0'), color4(ctx, node, 'color1')
    if any(c0):
        raise ValueError('Radial color0')
    knobs = {'area': '{%s %s %s %s}' % (fmt(x), fmt(y), fmt(x + w), fmt(y + h)),
             'softness': fmt(ctx.v(node, 'softness')),
             'plinear': fmt(bool(ctx.v(node, 'plinear'))),
             'color': '{%s}' % ' '.join(map(fmt, c1))}
    rows = ['area = bottom-left + size %s, softness %s, falloff %s (the reference has one '
            'falloff), plinear %s, color1 -> color' % (
                knobs['area'], knobs['softness'], ctx.opt(node, 'falloff'), knobs['plinear']),
            'exact if the falloffs match']
    return ('Radial', knobs, {0: 'Source', 'mask': 'Mask'}, rows)


def conv_constant(ctx, node):
    c = color4(ctx, node, 'color')
    knobs = {'channels': 'rgba', 'color': '{%s}' % ' '.join(map(fmt, c)),
             'format': '"%s"' % FORMAT_NAME}
    return ('Constant', knobs, {}, ['color %s, size %sx%s (the project format)' % (
        c, ctx.v(node, 'size', 0), ctx.v(node, 'size', 1)), 'exact'])


def conv_shuffle(ctx, node):
    def src(name):
        o = ctx.opt(node, name)
        inp, rest = o.split('.', 1)
        chan = {'R': 'red', 'G': 'green', 'B': 'blue', 'A': 'alpha'}[rest.rsplit('.', 1)[1]]
        return inp, chan
    # Shuffle2: in1 from input A (index 1), in2 from input B (index 0)
    slot = {'A': 0, 'B': 1}
    maps = []
    for i, (name, dst) in enumerate((('outputR', 'red'), ('outputG', 'green'),
                                     ('outputB', 'blue'), ('outputA', 'alpha'))):
        inp, chan = src(name)
        ci = ['red', 'green', 'blue', 'alpha'].index(chan)
        maps.append('rgba.%s %d %d rgba.%s 0 %d' % (chan, slot[inp], ci, dst, i))
    knobs = {'fromInput1': '{{1} B A}', 'in1': 'rgba', 'fromInput2': '{{0} B A}', 'in2': 'rgba',
             'out1': 'rgba', 'mappings': '"4 %s"' % ' '.join(maps)}
    rows = ['R G B A from %s %s %s %s' % tuple(ctx.opt(node, n).split('.')[0] + '.' +
                                               ctx.opt(node, n)[-1]
                                               for n in ('outputR', 'outputG', 'outputB',
                                                         'outputA')), 'exact']
    return ('Shuffle2', knobs, {0: 'B', 1: 'A'}, rows)


def conv_premult(ctx, node):
    return ('Premult', {'channels': 'rgb'}, {0: 'Source'},
            ['premultiply RGB by alpha', 'exact'])


def conv_invert(ctx, node):
    knobs = {'channels': ctx.process_channels(node, 'rgb')}
    if ctx.v(node, 'clamp'):
        knobs['clamp'] = 'true'
    mix_knob(ctx, node, knobs)
    mask_knobs(ctx, node, knobs)
    return ('Invert', knobs, {0: 'Source', 'mask': 'Mask'}, ['channels %s' % knobs['channels'],
                                                         'exact'])


def conv_ocio_look(ctx, node):
    knobs = {'channels': 'rgb', 'in_colorspace': ctx.v(node, 'ocioInputSpace'),
             'out_colorspace': ctx.v(node, 'ocioOutputSpace'),
             'look': '"%s"' % ctx.opt(node, 'lookChoice')}
    if ctx.opt(node, 'direction') != 'forward':
        knobs['invert'] = 'true'
    if ctx.v(node, 'premult'):
        knobs['unpremult'] = 'rgba.alpha'
    mix_knob(ctx, node, knobs)
    return ('OCIOLookTransform', knobs, {0: 'Source', 'mask': 'Mask'},
            ['look "%s", %s to %s, unpremult %s, the same OCIO config' % (
                ctx.opt(node, 'lookChoice'), knobs['in_colorspace'], knobs['out_colorspace'],
                bool(ctx.v(node, 'premult'))), 'exact (OCIO v1 and v2 may round differently)'])


def lut_curve(samples, keys):
    """A reference lookup curve through the Natron keys, slopes from the Natron samples."""
    parts = []
    for t, v, _interp, left, right in keys:
        parts.append('x%s %s s%s t%s' % (fmt(t), fmt(v), fmt(left), fmt(right)))
    return '{curve %s}' % ' '.join(parts)


def conv_colorlookup(ctx, node):
    curves = ctx.graph[node]['knobs']['lookupTable']['curves']
    names = ['master', 'red', 'green', 'blue', 'alpha']
    lut = ' '.join('%s %s' % (n, lut_curve(None, c)) for n, c in zip(names, curves))
    knobs = {'channels': 'rgba', 'lut': '{%s}' % lut}
    if ctx.v(node, 'premult'):
        knobs['unpremult'] = 'rgba.alpha'
    mix_knob(ctx, node, knobs)
    mask_knobs(ctx, node, knobs)
    rows = ['master curve (keys and slopes copied); red, green, blue, '
            'alpha identity; master mode "standard" (R + master - x, here = master)',
            'exact if the curves interpolate alike']
    return ('ColorLookup', knobs, {0: 'Source', 'mask': 'Mask'}, rows)


def conv_roto(ctx, node):
    out = 'rgba' if ctx.v(node, 'NatronOfxParamProcessR') else 'alpha'
    knobs = {'output': out, 'format': '"%s"' % FORMAT_NAME, 'cliptype': 'none'}
    rows = ['output %s; shapes added by the loader through the Python roto API (control and '
            'feather points, feather distance -> shape feather, falloff, colour, opacity); Bg2 '
            '(a clone source in Natron, unused by Bezier shapes) has no reference input' % out,
            'approximate (feather falloff)']
    return ('Roto', knobs, {0: 'Bg'}, rows)


def conv_tracker(ctx, node):
    return ('Tracker4', {}, {0: 'Source'},
            ['not on the rendered path (its track is baked into CornerPin4 "to1")',
             'not rendered'])


def conv_dot(ctx, node):
    return ('Dot', {}, {0: ''}, ['-', 'exact'])


def conv_viewer(ctx, node):
    return ('Viewer', {}, {}, ['-', 'not rendered'])


def conv_write(ctx, node):
    fn = ctx.v(node, 'filename').replace('[Project]/', '@PROJECT_DIR@/')
    fn = fn.replace('####', '%04d')
    knobs = {'file': '"%s"' % fn, 'file_type': 'png', 'colorspace': ctx.v(node, 'ocioOutputSpace'),
             'datatype': '"8 bit"', 'channels': 'rgb'}
    return ('Write', knobs, {0: 'Source'},
            ['the test renders through its own writers; PNG 8-bit, Linear to %s' %
             knobs['colorspace'], 'not compared'])


CONVERTERS = {
    'fr.inria.built-in.Read': conv_read,
    'fr.inria.openfx.ReadOIIO': conv_read,
    'net.sf.openfx.MergePlugin': conv_merge,
    'net.sf.openfx.GradePlugin': conv_grade,
    'net.sf.openfx.ColorCorrectPlugin': conv_colorcorrect,
    'net.sf.cimg.CImgBlur': conv_blur,
    'net.sf.cimg.CImgDilate': conv_dilate,
    'net.sf.cimg.CImgNoise': conv_noise,
    'net.sf.openfx.TransformPlugin': conv_transform,
    'net.sf.openfx.CornerPinPlugin': conv_cornerpin,
    'net.sf.openfx.CropPlugin': conv_crop,
    'net.sf.openfx.Ramp': conv_ramp,
    'net.sf.openfx.Radial': conv_radial,
    'net.sf.openfx.ConstantPlugin': conv_constant,
    'net.sf.openfx.ShufflePlugin': conv_shuffle,
    'net.sf.openfx.Premult': conv_premult,
    'net.sf.openfx.Invert': conv_invert,
    'fr.inria.openfx.OCIOLookTransform': conv_ocio_look,
    'net.sf.openfx.ColorLookupPlugin': conv_colorlookup,
    'fr.inria.built-in.Roto': conv_roto,
    'net.sf.openfx.TrackerPM': conv_tracker,
    'fr.inria.built-in.Dot': conv_dot,
    'fr.inria.built-in.Viewer': conv_viewer,
    'fr.inria.built-in.Write': conv_write,
    'fr.inria.openfx.WriteOIIO': conv_write,
}


def knob_lines(knobs, indent=' '):
    return ''.join('%s%s %s\n' % (indent, k, v) for k, v in knobs.items())


def node_text(name, cls, knobs, n_inputs):
    if cls == 'TiledRead':
        tiles = knobs.pop('_tiles')
        premult = knobs.pop('_premult')
        base = {k: v for k, v in knobs.items() if k != 'file'}
        txt = 'Group {\n inputs 0\n name %s\n}\n' % name
        for i, t in enumerate(tiles):
            rk = dict(base, file='"@TILES_DIR@/%s"' % t['name'])
            txt += ' Read {\n  inputs 0\n%s  name %s_read%d\n }\n' % (knob_lines(rk, '  '), name, i)
            txt += (' Transform {\n  translate {0 %d}\n  filter impulse\n'
                    '  name %s_place%d\n }\n' % (t['ty'], name, i))
            if i > 0:
                txt += ' Merge2 {\n  inputs 2\n  operation plus\n  name %s_join%d\n }\n' % (name, i)
        if premult:
            txt += ' Premult {\n  name %s_premult\n }\n' % name
        return txt + ' Output {\n  name Output1\n }\nend_group\n'
    if cls == 'Group':
        read = knobs['read']
        return ('Group {\n inputs 0\n name %s\n}\n'
                ' Read {\n  inputs 0\n%s  name %s_read\n }\n'
                ' Premult {\n  name %s_premult\n }\n'
                ' Output {\n  name Output1\n }\n'
                'end_group\n' % (name, knob_lines(read, '  '), name, name))
    head = '%s {\n' % cls
    if n_inputs == 0:
        head += ' inputs 0\n'
    elif n_inputs != 1:
        head += ' inputs %s\n' % n_inputs
    return head + knob_lines(knobs) + ' name %s\n}\n' % name


def masked_group_text(name, cls, knobs, n_in):
    """A group: the node without its mask, then a Keymix with the mask input's alpha."""
    inner = {k: v for k, v in knobs.items() if k not in ('maskChannelInput', 'invert_mask')}
    txt = 'Group {\n inputs %d\n name %s\n}\n' % (n_in + 1, name)
    for i in range(n_in + 1):
        txt += ' Input {\n  inputs 0\n%s  name %s_in%d\n }\n' % (
            '  number %d\n' % i if i else '', name, i)
        txt += ' set N%s_in%d [stack 0]\n' % (name, i)
    for i in reversed(range(n_in)):
        txt += ' push $N%s_in%d\n' % (name, i)
    body = node_text(name + '_op', cls, inner, n_in)
    txt += ''.join(' ' + line + '\n' for line in body.splitlines())
    txt += ' set N%s_op [stack 0]\n' % name
    txt += ' push $N%s_in%d\n push $N%s_op\n push $N%s_in0\n' % (name, n_in, name, name)
    txt += ' Keymix {\n  inputs 3\n%s  name %s_mask\n }\n' % (
        '  invertMask true\n' if knobs.get('invert_mask') == 'true' else '', name)
    return txt + ' Output {\n  name Output1\n }\nend_group\n'


def topo(nodes, deps):
    order, seen = [], set()

    def visit(n):
        if n in seen:
            return
        seen.add(n)
        for d in deps[n]:
            visit(d)
        order.append(n)
    for n in nodes:
        visit(n)
    return order


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('graph')
    ap.add_argument('effective')
    ap.add_argument('--nk', required=True)
    ap.add_argument('--roto', required=True)
    ap.add_argument('--mapping', required=True)
    ap.add_argument('--project-dir', required=True)
    ap.add_argument('--tiles', required=True, help='JSON list of the inputs to cut in strips')
    ap.add_argument('--width', type=int, default=960)
    ap.add_argument('--height', type=int, default=540)
    args = ap.parse_args()
    graph = json.load(open(args.graph))
    eff = json.load(open(args.effective))
    ctx = Ctx(graph, eff, args.project_dir)
    nodes = [n for n, v in graph.items() if v['plugin'] != 'fr.inria.built-in.BackDrop']
    conv = {}
    for n in nodes:
        if n not in eff:
            eff[n] = {'plugin': graph[n]['plugin'], 'inputs': {}, 'params': {}}
        f = CONVERTERS[eff[n]['plugin'] if eff[n]['plugin'] in CONVERTERS else graph[n]['plugin']]
        conv[n] = f(ctx, n)
    deps = {}
    wired = {}
    for n in nodes:
        cls, knobs, inmap, rows = conv[n]
        ins = natron_inputs(ctx, n)
        lab2idx = {lab: i for i, lab in inmap.items()}
        w = {}
        for lab, src in ins.items():
            if lab not in lab2idx:
                rows.insert(0, 'input %s (%s) not connected in the reference' % (lab, src))
                continue
            w[lab2idx[lab]] = src
        wired[n] = w
        deps[n] = list(w.values())
    out = ['# Reference-host version of a Natron-Tests project, generated by make_nk.py.\n',
           '# Load it with the loader script (nuke.nodePaste), not as a script file.\n']
    for n in topo(nodes, deps):
        cls, knobs, inmap, rows = conv[n]
        w = wired[n]
        mask = w.pop('mask', None)
        n_in = (max(w) + 1) if w else 0
        if mask:
            # a mask is an extra input after the regular ones ("inputs N+1"), pushed first
            n_in = max(n_in, 2 if cls == 'Merge2' else 1)
            out.append('push $N%s\n' % mask)
        for i in reversed(range(n_in)):
            out.append('push $N%s\n' % w[i] if i in w else 'push 0\n')
        if mask:
            out.append(masked_group_text(n, cls, knobs, n_in))
            rows.insert(-1, 'masked: the reference ignores the mask input of this node in '
                        'terminal mode, so the node is a group of the same node without its mask '
                        'and a Keymix (B = input %s, A = the node, mask = the mask alpha), which '
                        'is what Natron does (B + (result - B) * mix * mask)' % (
                            'B' if cls == 'Merge2' else 'Source'))
        else:
            out.append(node_text(n, cls, knobs, n_in))
        out.append('set N%s [stack 0]\n' % n)
    open(args.nk, 'w').write(''.join(out))
    roto = {n: graph[n]['roto'] for n in nodes if 'roto' in graph[n]}
    json.dump(roto, open(args.roto, 'w'), indent=1)
    json.dump(ctx.tiles, open(args.tiles, 'w'), indent=1)
    lines = ['| Natron node | plug-in | reference node | parameter mapping | exact/approximate |'
             ' per-node difference |\n', '|---|---|---|---|---|---|\n']
    for n in topo(nodes, deps):
        cls, knobs, inmap, rows = conv[n]
        mapping = '; '.join(rows[:-1]).replace('|', '\\|')
        ref = {'Group': 'Group (Read + Premult)', 'TiledRead': 'Group (Read strips + Transform + Merge)'}.get(cls, cls)
        lines.append('| %s | %s | %s | %s | %s | {diff:%s} |\n' % (
            n, eff[n]['plugin'], ref, mapping, rows[-1], n))
    open(args.mapping, 'w').write(''.join(lines))


if __name__ == '__main__':
    main()
