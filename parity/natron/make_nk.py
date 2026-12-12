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
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ntpdump  # pylint: disable=wrong-import-position
import supportext  # pylint: disable=wrong-import-position

supportext.add_to_path()  # make_tiles.py: one of SupportExt's Natron-independent parity tools
import make_tiles  # pylint: disable=wrong-import-position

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


# the saved parameters that don't change the image (labels, interface pages and toggles, the
# helpers of choice parameters)
UNREAD_OK = {'label', 'Label', 'userTextArea', 'hideInputs', 'enableMask_Mask', 'interactive',
             'uniform', 'NatronOfxParamStringSublabelName', 'ParamExistingInstance',
             'customProxyScale', 'proxyThreshold', 'NatronParamFormatChoice', 'cloneCenter',
             'premultChanged', 'rampInteractOpen', 'rampInteractive', 'colorCorrectPage',
             'controlsPage', 'userNatron', 'controls', 'outputLayerChoice', 'outputAChoice',
             'outputBChoice', 'outputGChoice', 'outputRChoice', 'outputChannelsChoice'}


# The 2D positions and sizes (OFX double types XY and XYAbsolute) that the converters write:
# OFX gives them in canonical coordinates, the reference host in pixels, so x is divided by the
# pixel aspect ratio (y is the same in both).
CANONICAL_XY = {
    'net.sf.cimg.CImgBlur': {'size'},
    'net.sf.openfx.TransformPlugin': {'translate', 'center'},
    'net.sf.openfx.DirBlur': {'translate', 'center'},  # for the coming DirBlur converter
    'net.sf.openfx.GodRays': {'center'},  # GodRays has no translate
    'net.sf.openfx.CornerPinPlugin': {'%s%d' % (s, i) for s in ('to', 'from') for i in range(1, 5)},
    'net.sf.openfx.CropPlugin': {'bottomLeft', 'size'},
    'net.sf.openfx.Radial': {'bottomLeft', 'size'},
    'net.sf.openfx.Ramp': {'point0', 'point1'},
    'net.sf.openfx.SeNoise': {'noiseSize', 'transformTranslate', 'transformCenter'},
}


class Ctx:
    """Holds the dumps and helpers to read effective values."""

    def __init__(self, graph, eff, project_dir, non_commercial=False, parent=None, par=1.0):
        self.graph = graph
        self.eff = eff
        self.project_dir = project_dir
        # the pixel aspect ratio of the project format
        self.par = parent.par if parent else par
        # the free non-commercial edition: tiled large inputs, Keymix groups for the masks
        self.non_commercial = parent.non_commercial if parent else non_commercial
        # the inputs cut in tiles, the layers of the multi-layer inputs ({layer: [channels]}) and
        # the placeholders of the nodes without a conversion
        self.tiles = parent.tiles if parent else []
        self.layers = parent.layers if parent else {}
        self.placeholders = parent.placeholders if parent else []
        # the parameters the converters read, per node (to list those set but not read), and the
        # contexts of the groups' nodes
        self.used = {}
        self.groups = {}
        self.input_numbers = {}

    def sub(self, node):
        """The context of the nodes inside the Group node."""
        sub = Ctx(self.graph.get(node, {}).get('children', {}), self.eff[node].get('children', {}),
                  self.project_dir, parent=self)
        self.groups[node] = sub
        return sub

    def unread_all(self, prefix=''):
        """(node, unread parameters) for the nodes, the groups' nodes included."""
        out = [(prefix + n, self.unread(n)) for n in self.eff if self.unread(n)]
        for node, sub in self.groups.items():
            out += sub.unread_all(prefix + node + '.')
        return out

    def p(self, node, name):
        self.used.setdefault(node, set()).add(name)
        return self.eff[node]['params'].get(name)

    def unread(self, node):
        """The parameters saved in the project with a non-zero value that no converter read."""
        def zero(v):
            if v in ('', None):
                return True
            try:
                return float(v) == 0
            except (TypeError, ValueError):
                return False
        saved = self.graph.get(node, {}).get('knobs', {})
        return sorted(k for k, kv in saved.items()
                      if k not in self.used.get(node, ()) and k not in UNREAD_OK
                      and not k.endswith('ChannelIndex')
                      and not all(zero(d.get('v')) for d in kv.get('dims', [{}])))

    def xscale(self, node, name, dim):
        """The factor from Natron's value to the reference's: 1 / PAR for canonical x.

        The converters write these parameters even at their Natron default (which the project
        does not save), so the pixel value is always explicit.
        """
        plugin = self.eff[node].get('plugin') or self.graph.get(node, {}).get('plugin')
        if dim == 0 and name in CANONICAL_XY.get(plugin, ()):
            return 1.0 / self.par
        return 1.0

    def v(self, node, name, dim=0):
        e = self.p(node, name)
        if e is None or isinstance(e, str):
            return None
        val = e[dim].get('v')
        scale = self.xscale(node, name, dim)
        return val * scale if scale != 1.0 and isinstance(val, (int, float)) else val

    def opt(self, node, name):
        e = self.p(node, name)
        return e[0].get('option') if e else None

    def animated(self, node, name, dim=0):
        e = self.p(node, name)
        return bool(e and not isinstance(e, str) and e[dim].get('animated'))

    def value_script(self, node, name, dim=0, scale=1.0, offset=0.0):
        """One dimension as a .nk value: a constant or a curve with the Natron slopes."""
        e = self.p(node, name)[dim]
        scale *= self.xscale(node, name, dim)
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
        """The reference channel set from Natron's R/G/B/A checkboxes."""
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
    """Sets the mask channel of a masked node (the Natron mask channel of the mask input)."""
    if ctx.v(node, 'enableMask_Mask'):
        knobs['maskChannelInput'] = mask_channel(ctx, node)
        if ctx.v(node, 'maskInvert'):
            knobs['invert_mask'] = 'true'


def mask_channel(ctx, node):
    """The reference channel of Natron's mask channel choice ('...Colour.R' -> 'rgba.red').

    Natron reads the choice by its label: a node without the parameter masks with alpha, and
    an empty label (an index without its option) is refused.
    """
    if ctx.p(node, 'maskChannel_Mask') is None:
        return 'rgba.alpha'
    choice = ctx.opt(node, 'maskChannel_Mask')
    if not choice:
        raise ValueError('mask channel without a label: %s' % node)
    plane, _, chan = choice.rpartition('.')
    if chan not in NK_CHANNEL or not (is_colour(plane) or plane == 'RGBA'):
        raise ValueError('mask channel %s: %s' % (choice, node))
    return 'rgba.' + NK_CHANNEL[chan]


def mix_knob(ctx, node, knobs, name='mix'):
    if ctx.p(node, name) is not None and (ctx.animated(node, name) or ctx.v(node, name) != 1.0):
        knobs['mix'] = ctx.scalar(node, name)


class G:
    """The body of a reference Group, built node by node, rendered under the Group's name.

    Inputs are the labels 'in0', 'in1'... of the group inputs, or the labels of the nodes added
    before; the last node added is the output. Node names are '<group>_<label>'.
    """

    def __init__(self, n_inputs):
        self.n_inputs = n_inputs
        self.nodes = []

    def add(self, label, cls, knobs, inputs):
        self.nodes.append((label, cls, knobs, inputs))
        return label

    def text(self, name):
        txt = 'Group {\n inputs %d\n name %s\n}\n' % (self.n_inputs, name)
        for i in range(self.n_inputs):
            txt += 'Input {\n inputs 0\n%s name %s_in%d\n}\nset N%s_in%d [stack 0]\n' % (
                ' number %d\n' % i if i else '', name, i, name, i)
        for label, cls, knobs, inputs in self.nodes:
            full = '%s_%s' % (name, label)
            for src in reversed(inputs):
                txt += 'push %s\n' % ('$N%s_%s' % (name, src) if src else '0')
            txt += node_text(full, cls, dict(knobs), len(inputs))
            txt += 'set N%s [stack 0]\n' % full
        return txt + 'push $N%s_%s\nOutput {\n name Output1\n}\nend_group\n' % (
            name, self.nodes[-1][0])


COLOUR = 'uk.co.thefoundry.OfxImagePlaneColour'
NK_CHANNEL = {'R': 'red', 'G': 'green', 'B': 'blue', 'A': 'alpha'}


def is_colour(plane):
    return plane in (None, '', COLOUR, 'Color', 'Color.RGBA', 'Color.RGB')


def nk_layer(plane):
    """The reference layer of a Natron plane ('RenderLayer.DiffCol' -> 'RenderLayer_DiffCol')."""
    return 'rgba' if is_colour(plane) else plane.replace('.', '_')


# A one-channel plane (Depth.Z, IndexMA.X) read as RGBA. Natron up to 2026-12-04 copied the channel
# into R, G, B and A, which the BayMax project relies on (its depth fog); since commit 65ebb1bb2b
# ("an alpha-only image converted to RGB or RGBA has black colour channels") R, G and B are 0. The
# reference keeps the copy, which is what the project means.
ONE_CHANNEL_NOTE = ('the one-channel plane %s read as RGBA: its channel copied into R, G, B and '
                    'A, as Natron did until commit 65ebb1bb2b and as the project expects (since '
                    'that commit Natron gives R = G = B = 0)')


def plane_exprs(ctx, plane, use=(True, True, True, True)):
    """Expressions giving RGBA from a Natron plane, as Natron converts it (None: colour plane).

    use: Merge's A/B channel checkboxes (an unchecked channel is 0).
    """
    if is_colour(plane) and all(use):
        return None, None
    if is_colour(plane):
        src = ['r', 'g', 'b', 'a']
        note = None
    else:
        layer = nk_layer(plane)
        chans = ctx.layers[layer]
        full = ['%s.%s' % (layer, c) for c in chans]
        note = None
        if len(chans) == 1:
            src = full * 4
            note = ONE_CHANNEL_NOTE % plane
        elif len(chans) == 2:
            src = full + ['0', '1']
        elif len(chans) == 3:
            src = full + ['1']  # an RGB plane is opaque
        else:
            src = full[:4]
    return [s if u else '0' for s, u in zip(src, use)], note


def expr_knobs(exprs):
    return {'expr%d' % i: '"%s"' % e for i, e in enumerate(exprs)}


# Each converter returns (class, knobs, {reference_input_index: natron_label}, rows) where rows are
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
    # Natron's choices outside the frame range and on a missing frame, and the reference's
    outside = {'hold': 'hold', 'loop': 'loop', 'bounce': 'bounce', 'black': 'black'}
    missing = {'nearest': '"nearest frame"', 'error': 'error', 'black': 'black'}
    before, after = ctx.opt(node, 'before') or 'hold', ctx.opt(node, 'after') or 'hold'
    on_missing = ctx.opt(node, 'onMissingFrame') or 'error'
    if before not in outside or after not in outside or on_missing not in missing:
        raise ValueError('Read before %s, after %s, on missing frame %s: %s' % (
            before, after, on_missing, node))
    read = {'file': '"%s"' % fn, 'colorspace': cs_in, 'first': fmt(first), 'last': fmt(last),
            'origfirst': fmt(first), 'origlast': fmt(last), 'before': outside[before],
            'after': outside[after], 'on_error': missing[on_missing]}
    rows = ['file, frame range %s-%s (frame t reads file t: starting time %s = first frame), '
            'before %s, after %s, missing frame %s' % (
                first, last, start, before, after, on_missing),
            'colourspace %s to %s (the same OCIO config, set at the root)' % (
                cs_in, ctx.v(node, 'ocioOutputSpace'))]
    if start != first:
        read['frame_mode'] = '"start at"'
        read['frame'] = fmt(start)
    if comps == 'RGB':
        read['auto_alpha'] = 'true'
        rows.append('output RGB, opaque: auto alpha (alpha 1), as Natron treats an RGB image as '
                    'opaque')
    layer = ctx.opt(node, 'outputLayer') or ''
    read_layers(ctx, fn, first)
    tiling = (input_tiling(ctx, node, fn, (int(first), int(last)) if seq else None)
              if ctx.non_commercial else None)
    if tiling and (tiling.columns > 1 or tiling.rows > 1):
        if start != first:
            raise SystemExit('%s: TiledRead reads frame t from file t (no starting time)' % node)
        ctx.tiles.append({'node': node, 'file': fn.replace('@PROJECT_DIR@/', ''),
                          'frames': list(tiling.frames) if tiling.frames else None})
        read['_tiling'] = tiling
        read['_premult'] = prem == 'unpremult'
        rows.append('the file is %dx%d, larger than the 1920x1080 the non-commercial reference '
                    'host accepts: it is cut into %d tiles (%dx%d, exact copies) at run time '
                    '(SupportExt/parity/make_tiles.py), which the TiledRead gizmo '
                    '(SupportExt/parity/TiledRead.gizmo) reads and puts back in place '
                    '(Transform by whole pixels, impulse filter, Merge plus of disjoint tiles, '
                    'then the '
                    'colourspace conversion); its output format is %dx%d, since the '
                    'non-commercial edition refuses the format of the file'
                    % ((tiling.width, tiling.height, tiling.columns * tiling.rows, tiling.columns,
                        tiling.rows) + tiling.output_format))
        return ('TiledRead', read, {}, rows + ['exact'])
    if layer and not is_colour(layer.rsplit('.', 1)[0]):
        # a multi-layer file: the colour plane is one of its layers, the others pass through
        plane = layer.rsplit('.', 1)[0]
        g = G(0)
        g.add('read', 'Read', read, [])
        exprs, _ = plane_exprs(ctx, plane)
        g.add('colour', 'Expression', expr_knobs(exprs), ['read'])
        if prem == 'unpremult':
            g.add('premult', 'Premult', {}, ['colour'])
        rows.append('multi-layer file: the output layer %s is copied into rgba (Expression), the '
                    'other layers pass through, as Natron gives them to the nodes below' % plane)
        return ('G', {'_g': g}, {}, rows + ['exact'])
    if prem == 'unpremult':
        rows.append('file premult "UnPremultiplied": the reference Read converts the '
                    'unpremultiplied values, then a Premult inside the group premultiplies, as '
                    'Natron does')
        return ('Group', {'read': read}, {}, rows + ['exact'])
    return ('Read', read, {}, rows + ['exact'])




def input_tiling(ctx, node, fn, frames):
    """The make_tiles.py tiling of a Read's input, or None when its first file does not exist."""
    path = fn.replace('@PROJECT_DIR@', ctx.project_dir)
    if not os.path.exists(path % frames[0] if frames else path):
        return None
    try:
        return make_tiles.plan(path, frames, name=node, oiiotool=make_tiles.find_oiiotool())
    except ValueError as e:
        raise SystemExit('%s: %s' % (node, e)) from e


def read_layers(ctx, fn, first):
    """Records the layers of a (multi-layer) input as the reference host names them.

    'RenderLayer.DiffCol.R' is channel 'red' of layer 'RenderLayer_DiffCol'; Z, X, U, V keep their
    name. Channels are in Natron's order: R, G, B, A, then the others in file order.
    """
    import OpenImageIO as oiio
    path = re.sub(r'%0(\d)d', lambda m: '%0*d' % (int(m.group(1)), first),
                  fn.replace('@PROJECT_DIR@', ctx.project_dir))
    inp = oiio.ImageInput.open(path)
    if not inp:
        return
    names = list(inp.spec().channelnames)
    inp.close()
    layers = {}
    for n in names:
        if '.' in n:
            layer, chan = n.rsplit('.', 1)
            layers.setdefault(layer.replace('.', '_'), []).append(NK_CHANNEL.get(chan, chan))
    order = {'red': 0, 'green': 1, 'blue': 2, 'alpha': 3}
    for layer, chans in layers.items():
        ctx.layers[layer] = sorted(chans, key=lambda c: order.get(c, 4))


SOFT_LIGHT = ('2*A{c}<=1 ? B{c}-(1-2*A{c})*B{c}*(1-B{c}) : 4*B{c}<=1 ? '
              'B{c}+(2*A{c}-1)*(((16*B{c}-12)*B{c}+4)*B{c}-B{c}) : '
              'B{c}+(2*A{c}-1)*(sqrt(B{c})-B{c})')

SCREEN = '(A{c}<=1 || B{c}<=1) ? A{c}+B{c}-A{c}*B{c} : max(A{c}, B{c})'


# Natron's formula of the merges whose reference counterpart differs, and why.
MERGE_EXPRESSIONS = {
    'soft-light': (SOFT_LIGHT, 'the reference\'s soft-light uses the SVG 1.2 (2004) formula and '
                   'gives alpha a+b; Natron uses the SVG Compositing (2009/2015) formula'),
    'screen': (SCREEN, 'Natron computes A+B-AB when A or B is at most 1 and max(A, B) otherwise; '
               'the reference takes max(A, B) as soon as A or B is outside [0, 1]'),
}


def merge_expression(ctx, node, op):
    """A Merge as a MergeExpression with Natron's formula, alpha masking included."""
    formula, why = MERGE_EXPRESSIONS[op]
    knobs = {'expr%d' % i: '"%s"' % formula.format(c=c) for i, c in enumerate('rgba')}
    # alpha masking (SupportExt mergePixel): alpha is a+b-ab for the maskable operations
    masking = bool(ctx.v(node, 'screenAlpha')) and op != 'screen'
    if masking:
        knobs['expr3'] = '"Aa+Ba-Aa*Ba"'
    mix_knob(ctx, node, knobs)
    mask_knobs(ctx, node, knobs)
    rows = ['%s: %s; so the node is a MergeExpression with Natron\'s formula on %s; mix %s '
            '(blends with B, as Natron)' % (
                op, why, 'R, G and B, and alpha a+b-ab (alpha masking)' if masking else
                'every channel, alpha included', knobs.get('mix', 1)), 'exact']
    return conv_merge_planes(ctx, node, ('MergeExpression', knobs,
                                         {0: 'B', 1: 'A', 'mask': 'Mask'}, rows))


def conv_merge(ctx, node):
    op = ctx.opt(node, 'operation')
    if op in MERGE_EXPRESSIONS:
        return merge_expression(ctx, node, op)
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
    return conv_merge_planes(ctx, node, ('Merge2', knobs, {0: 'B', 1: 'A', 'mask': 'Mask'},
                                         rows + ['exact']))


def rgba4(ctx, node, name, default):
    vals = [ctx.v(node, name, d) for d in range(4)]
    if ctx.animated(node, name) or any(ctx.animated(node, name, d) for d in range(4)):
        return '{%s}' % ' '.join(ctx.value_script(node, name, d) for d in range(4))
    if all(abs(v - default) < 1e-12 for v in vals):
        return None
    if len(set(vals)) == 1:
        return fmt(vals[0])
    return '{%s}' % ' '.join(fmt(v) for v in vals)


# Natron's (un)premult (SupportExt's ofxsUnPremult and ofxsPremult): the colour is divided by the
# alpha where it is above FLT_EPSILON, and multiplied by the alpha of the result, 0 where it is
# negative. The reference's own (un)premult leaves the pixels whose alpha is above 1 unchanged (an
# Unpremult of alpha 4.6, a Premult of alpha 1.04: measured), and its colour nodes never process the
# channel they (un)premultiply by. So both are Expressions.
UNPREMULT = 'a > 1.1920929e-07 ? {c}/a : {c}'
PREMULT = '{c}*max(a, 0)'
ALPHA_CLAMP = 'max(a, 0)'


def premult_group(ctx, node, res, clamp_black=False):
    """Rebuilds a colour node with Natron's (un)premult on as a group.

    The group has an Expression dividing the colour by the alpha, the node on its channels
    without unpremult (the alpha included when Natron processes it), an Expression multiplying
    the colour by the new alpha, and the mix with the source (Merge copy).

    Args:
        ctx: the conversion context.
        node: the Natron node name.
        res: the converter's (class, knobs, inputs, rows) for the node.
        clamp_black: clamp the colour at 0 before the premult, as Natron's clamp black does
            (for the nodes whose reference counterpart has no such clamp).

    Returns:
        res unchanged when the node does not unpremultiply, else the group's conversion.
    """
    cls, knobs, inmap, rows = res
    if knobs.get('unpremult') != 'rgba.alpha':
        return res
    inner = {k: v for k, v in knobs.items()
             if k not in ('unpremult', 'maskChannelInput', 'invert_mask', 'mix')}
    g = G(1)
    g.add('unpremult', 'Expression',
          {'expr%d' % i: '"%s"' % UNPREMULT.format(c=c) for i, c in enumerate('rgb')}, ['in0'])
    g.add('op', cls, inner, ['unpremult'])
    premult = {'expr%d' % i: '"%s"' % PREMULT.format(c='max(%s, 0)' % c if clamp_black else c)
               for i, c in enumerate('rgb')}
    premult['expr3'] = '"%s"' % ALPHA_CLAMP  # Natron's premult writes max(alpha, 0)
    g.add('premult', 'Expression', premult, ['op'])
    if 'mix' in knobs:
        g.add('mix', 'Merge2', {'operation': 'copy', 'mix': knobs['mix']}, ['in0', 'premult'])
    mask = {k: v for k, v in knobs.items() if k in ('maskChannelInput', 'invert_mask')}
    last = rows[-1:]
    rows = rows[:-1] + ['(un)premult as Natron: an Expression dividing the colour by the alpha '
                        '(above FLT_EPSILON), the node on %s without unpremult, an Expression '
                        'multiplying the colour by the new alpha and clamping the alpha at 0, as '
                        'Natron\'s premult does (the reference\'s own unpremult '
                        'skips alphas above 1 and never processes the alpha)' % knobs.get(
                            'channels', 'rgb')]
    rows += last
    return ('G', dict({'_g': g}, **mask), inmap, rows)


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
    return premult_group(ctx, node, ('Grade', knobs, {0: 'Source', 'mask': 'Mask'},
                                     rows + ['exact']))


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
    if ctx.v(node, 'clampWhite'):
        raise ValueError('ColorCorrect clamp white: %s' % node)
    clamp = bool(ctx.v(node, 'clampBlack'))
    if [ctx.v(node, 'range', d) for d in range(2)] not in ([0, 1], [None, None]):
        raise ValueError('ColorCorrect tone range %s: %s' % (
            [ctx.v(node, 'range', d) for d in range(2)], node))
    lookup = tone_lookup(ctx, node, clamp)
    if lookup:
        knobs['lookup'] = lookup
        tones = ('the tone ranges saved as cubic keys with the chord slopes, which '
                 'Natron evaluates as straight lines, extrapolated linearly: the same keys in the '
                 'reference\'s lookup%s' % (
                     '; with clamp black, flat past an end where Natron clamps the weight at 0'
                     if clamp else ''))
    else:
        tones = ('the default tone ranges (horizontal keys): a smoothstep, flat past the end '
                 'keys, in both hosts (measured: a synthetic render)')
    rows = ['same parameters (%s); %s' % (', '.join(
        '%s %s' % kv for kv in knobs.items() if kv[0] not in ('channels', 'lookup')), tones)]
    if clamp and 'unpremult' in knobs:
        rows.append('clamp black: the reference\'s ColorCorrect has none, the premult Expression '
                    'clamps the colour at 0')
        exact = 'exact'
    elif clamp:
        rows.append('clamp black on in Natron, none in the reference')
        exact = 'approximate (no black clamp)'
    else:
        exact = 'exact'
    return premult_group(ctx, node, ('ColorCorrect', knobs, {0: 'Source', 'mask': 'Mask'},
                                     rows + [exact]), clamp_black=clamp)


# Natron's default tone ranges (shadow, highlight): (position, value) of the keys
TONE_RANGES = [[(0.0, 1.0), (0.09, 0.0)], [(0.5, 0.0), (1.0, 1.0)]]
KEY_CUBIC, KEY_HORIZONTAL = 4, 5  # Natron's KeyframeTypeEnum


def tone_lookup(ctx, node, clamp_black):
    """The reference ColorCorrect lookup of Natron's tone ranges, or None for its default.

    Natron's default keys (also a fresh node's) are horizontal: a smoothstep between the keys,
    flat past them, as the reference's default lookup. Older projects save cubic keys with the
    chord slopes, which Natron evaluates as straight lines, extrapolated linearly (a cubic key
    with one neighbour is linear): the same keys in the lookup, which extrapolates its end slopes.
    Linear keys are refused: Natron extrapolates them flat.
    Natron's clamp black also clamps the curves at 0, and a flat key just past an end where a
    curve goes below 0 stops it there. Other curves are refused.
    """
    ctx.used.setdefault(node, set()).add('toneRanges')
    saved = ctx.graph.get(node, {}).get('knobs', {}).get('toneRanges')
    if not saved:
        return None
    curves = saved['curves']
    if (all(k[2] == KEY_HORIZONTAL and k[3] == 0 and k[4] == 0 for keys in curves for k in keys)
            and [[tuple(k[:2]) for k in keys] for keys in curves] == TONE_RANGES):
        return None
    out = []
    for name, keys in zip(('shadow', 'highlight'), curves):
        chords = [(b[1] - a[1]) / (b[0] - a[0]) for a, b in zip(keys, keys[1:])]
        if (len(keys) < 2 or any(k[2] != KEY_CUBIC for k in keys)
                or any(abs(c - chords[0]) > 1e-6 for c in chords)
                or any(abs(k[3] - chords[0]) > 1e-6 or abs(k[4] - chords[0]) > 1e-6
                       for k in keys)):
            raise ValueError('ColorCorrect tone range not a default or a straight line: %s' % node)
        keys = [(k[0], k[1], chords[0]) for k in keys]
        if clamp_black:
            if any(k[1] < 0 for k in keys):
                raise ValueError('ColorCorrect clamp black with a negative tone range: %s' % node)
            # an end that goes below 0 outwards must be at 0 (else it crosses 0 further out)
            if (keys[0][2] > 0 and keys[0][1] != 0) or (keys[-1][2] < 0 and keys[-1][1] != 0):
                raise ValueError('ColorCorrect clamp black with a tone range crossing 0: %s' % node)
            if keys[0][2] > 0:
                keys = [(keys[0][0] - 1e-6, 0.0, 0.0)] + keys
            if keys[-1][2] < 0:
                keys = keys + [(keys[-1][0] + 1e-6, 0.0, 0.0)]
        out.append('%s {curve %s}' % (name, ' '.join(
            'x%s %s s%s' % (fmt(x), fmt(y), fmt(sl)) for x, y, sl in keys)))
    return '{%s}' % ' '.join(out)


REF_SIZE_PER_NATRON = 2.0 * math.sqrt(2.0 * math.log(2.0)) / 2.4  # FWHM / Natron size


def conv_blur(ctx, node):
    sx, sy = ctx.v(node, 'size', 0), ctx.v(node, 'size', 1)
    nx, ny = sx * REF_SIZE_PER_NATRON, sy * REF_SIZE_PER_NATRON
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
    if ctx.opt(node, 'filter') == 'box':
        knobs['size'] = fmt(sx) if sx == sy else '{%s %s}' % (fmt(sx), fmt(sy))
        knobs['filter'] = 'box'
        rows[0] = 'size %s %s, filter box (the same size); boundary %s' % (
            fmt(sx), fmt(sy), boundary)
    rows = ['; '.join(rows), 'approximate']
    crop = bool(ctx.v(node, 'cropToFormat'))
    # CImg's premult: the colour divided by the alpha before the blur, multiplied by the (new)
    # alpha after it, as the colour nodes do
    premult = bool(ctx.v(node, 'premult')) and knobs['channels'] != 'alpha'
    if premult and (ctx.opt(node, 'premultChannel') not in (None, 'a', 'A')
                    or ctx.v(node, 'mix') not in (None, 1)):
        raise ValueError('CImg Blur premult on %s, mix %s: %s' % (
            ctx.opt(node, 'premultChannel'), ctx.v(node, 'mix'), node))
    if boundary != 'black' and not crop and not premult:
        return ('Blur', knobs, {0: 'Source', 'mask': 'Mask'}, rows)
    # the reference repeats the edge pixels of the input's bounding box: a BlackOutside first;
    # Natron's crop to format clips the output to the format (black outside): a Crop after
    g = G(1)
    last = 'in0'
    if premult:
        g.add('unpremult', 'Expression',
              {'expr%d' % i: '"%s"' % UNPREMULT.format(c=c) for i, c in enumerate('rgb')}, [last])
        last = 'unpremult'
    if boundary == 'black':
        g.add('black', 'BlackOutside', {}, [last])
        last = 'black'
        rows.insert(-1, 'boundary black: a BlackOutside before the Blur (the reference repeats the '
                    'edge pixels outside the bounding box)')
    g.add('blur', 'Blur',
          {k: v for k, v in knobs.items() if k not in ('maskChannelInput', 'invert_mask')},
          [last])
    last = 'blur'
    if premult:
        premult_knobs = {'expr%d' % i: '"%s"' % PREMULT.format(c=c) for i, c in enumerate('rgb')}
        ch = knobs['channels']
        if ch == 'rgba' or ('rgba.alpha' in ch and '-rgba.alpha' not in ch):
            premult_knobs['expr3'] = '"%s"' % ALPHA_CLAMP  # the alpha it blurs, clamped at 0
        g.add('premult', 'Expression', premult_knobs, [last])
        last = 'premult'
        rows.insert(-1, 'premult: an Expression dividing the colour by the alpha (above '
                    'FLT_EPSILON) before the Blur, and one multiplying it by the alpha after it; '
                    'past the frame, where the alpha of the input\'s bounding box may be below '
                    '1, the unpremultiplied border is spread into the frame by the Blur, and the '
                    'two hosts\' bounding boxes differ there')
    if crop:
        g.add('crop', 'Crop', {'box': '{0 0 {width} {height}}', 'crop': 'true'}, [last])
        rows.insert(-1, 'crop to format: a Crop to the format, black outside, after the Blur')
    mask = {k: v for k, v in knobs.items() if k in ('maskChannelInput', 'invert_mask')}
    return ('G', dict({'_g': g}, **mask), {0: 'Source', 'mask': 'Mask'}, rows)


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
    if ctx.opt(node, 'type') not in (None, 'gaussian', 'Gaussian'):
        raise ValueError('CImgNoise type %s: %s' % (ctx.opt(node, 'type'), node))
    # one pair of random seeds per channel: CImg draws each channel independently
    expr = ('{c} + {s} * sqrt(-2 * log(max(1e-12, random(x, y, frame * 8 + {a})))) * '
            'cos(2 * pi * random(x, y, frame * 8 + {b}))')
    chans = 'rgba' if 'alpha' in ch or ch == 'rgba' else 'rgb'
    knobs = {'expr%d' % i: '"%s"' % expr.format(c=c, s=fmt(sigma), a=2 * i + 1, b=2 * i + 2)
             for i, c in enumerate(chans)}
    rows = ['%s noise, sigma %s, on %s -> Expression with Gaussian noise of the same sigma '
            '(Box-Muller on random(), independent in each channel); the random values differ' % (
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
    exact = 'exact'
    pure_translation = (not ctx.animated(node, 'rotate') and not ctx.v(node, 'rotate')
                        and all(not ctx.animated(node, 'scale', d) and ctx.v(node, 'scale', d) == 1
                                for d in range(2))
                        and all(not ctx.animated(node, s) and not ctx.v(node, s)
                                for s in ('skewX', 'skewY')))
    sub_pixel = any(ctx.animated(node, 'translate', d) or ctx.v(node, 'translate', d) % 1
                    for d in range(2))
    downscale = ctx.opt(node, 'downscaleFiltering')
    if (knobs['filter'] != 'impulse' and downscale != 'rows'
            and not table_exact(ctx, node)):
        # the same kernel in both hosts (cubic: B = 0, C = 0, bit-identical weights)
        rows.append('downscale filtering %s: Natron evaluates the filter at the exact positions, '
                    'and widens it by exactly 1 / scale when scaling down; the reference reads '
                    'the same kernel from a table of 64 entries per pixel, along the output rows, '
                    'every round(64 x scale) entries when scaling down, as Natron\'s downscale '
                    'filtering "rows" does (which matches it to about 1e-08)' % (
                        downscale or 'absent (an older plug-in: exact)'))
        exact = 'approximate (filter sampled exactly, the reference through a 1/64-pixel table)'
    if pure_translation and sub_pixel and ctx.v(node, 'black_outside'):
        rows.append('a sub-pixel translation with black outside: the reference fills the 1 or 2 '
                    'border pixels from the repeated edge (only the outermost is black), Natron '
                    'filters the edge with black')
        exact = 'approximate (border pixels)'
    mb = ctx.v(node, 'motionBlur')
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


def table_exact(ctx, node):
    """True if every sample of the Transform falls on an entry of the reference's 1/64 table.

    That is a still scale and translation (no rotation or skew) whose source positions of the
    pixel centres, (x + 0.5 - center - translate) / scale + center, are whole table entries from
    the pixel centres (1/64 pixel, 1 / (64 x scale) when scaling down, with an integer table step
    64 x scale): the table then gives the exact kernel values (an integer translation, a scale of
    0.5).
    """
    def still(name, dims):
        return not any(ctx.animated(node, name, d) for d in range(dims))
    if not all(still(n, k) for n, k in (('rotate', 1), ('skewX', 1), ('skewY', 1),
                                        ('scale', 2), ('translate', 2), ('center', 2))):
        return False
    if ctx.v(node, 'rotate') or ctx.v(node, 'skewX') or ctx.v(node, 'skewY'):
        return False

    def whole(v):
        return abs(v - round(v)) < 1e-9
    for d in range(2):
        s, tr, c = (ctx.v(node, n, d) for n in ('scale', 'translate', 'center'))
        if not s or not whole(64 / s) or (s < 1 and not whole(64 * s)):
            return False
        # the offset of the samples from the pixel centres, in table entries: scaled by the
        # table step 64 x scale when scaling down
        if not whole(64 * min(s, 1) * ((0.5 - c - tr) / s + c - 0.5)):
            return False
    return True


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
    # Natron evaluates the ramp at the pixel centres (x + 0.5, y + 0.5), the reference at the
    # pixel coordinates (x, y): the reference points are half a pixel lower and to the left
    knobs = {'p0': '{%s %s}' % tuple(fmt(v - 0.5) for v in p0),
             'p1': '{%s %s}' % tuple(fmt(v - 0.5) for v in p1),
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
    rows = ['p0 %s, p1 %s, type %s; %s; the points shifted by -0.5 pixel (Natron samples the ramp '
            'at the pixel centres, the reference at the pixel corners)' % (
                p0, p1, knobs['type'], note), 'exact']
    colour = c1 if all(c == 0 for c in c0) else c0
    if 'Source' in natron_inputs(ctx, node) and colour[3] != 1:
        # Natron puts the ramp over its source; the reference's Ramp mixes the source and the
        # colour by the ramp, which is the same only for an opaque colour: a Ramp on black,
        # then a Merge over
        g = G(1)
        g.add('black', 'Constant',
              {'channels': 'rgba', 'color': '0', 'format': '"%s"' % FORMAT_NAME}, [])
        g.add('ramp', 'Ramp', knobs, ['black'])
        merge = {'operation': 'over'}
        mix_knob(ctx, node, merge)
        g.add('over', 'Merge2', merge, ['in0', 'ramp'])
        rows[0] += ('; colour alpha %s: a Ramp on black, then a Merge over the source (Natron '
                    'puts the ramp over its source)' % fmt(colour[3]))
        return ('G', {'_g': g}, {0: 'Source'}, rows)
    mix_knob(ctx, node, knobs)
    return ('Ramp', knobs, {0: 'Source', 'mask': 'Mask'}, rows)


# Natron's Radial falloff curves of t in [0, 1] (SupportExt ofxsCurves.h), as Expressions of t
RADIAL_FALLOFFS = {
    'quadratic': '({t} < 0.5 ? 2 * pow({t}, 2) : 1 - 2 * pow(1 - {t}, 2))',
    'linear': '{t}',
    'smooth0': 'pow({t}, 2) * (2 - {t})',
    'smooth1': '{t} * (1 + {t} * (1 - {t}))',
    'smooth': 'pow({t}, 2) * (3 - 2 * {t})',
}


def conv_radial(ctx, node):
    """Radial: the reference's Radial, or an Expression of Natron's falloff.

    The reference's Radial has one falloff: a smoothstep of the distance at the pixel centres
    (measured to 2e-07). Natron's version 3 draws its softness at the pixel centres
    too; before version 3, at the pixel corner closest to the centre, with the edge antialiased
    by the pixel corners. So the reference's Radial is used for version 3 with the smooth falloff
    and colour 0 black; before version 3, an Expression computes Natron's falloff, whatever its
    choice; version 3 with another falloff, or an Expression with an input, is refused.
    """
    x, y = ctx.v(node, 'bottomLeft', 0), ctx.v(node, 'bottomLeft', 1)
    w, h = ctx.v(node, 'size', 0), ctx.v(node, 'size', 1)
    c0, c1 = color4(ctx, node, 'color0'), color4(ctx, node, 'color1')
    version = ctx.graph.get(node, {}).get('version', 1)
    falloff = ctx.opt(node, 'falloff') or ('smooth' if version >= 3 else 'quadratic')
    if falloff not in RADIAL_FALLOFFS:
        raise ValueError('Radial falloff %s: %s' % (falloff, node))
    knobs = {'area': '{%s %s %s %s}' % (fmt(x), fmt(y), fmt(x + w), fmt(y + h)),
             'softness': fmt(ctx.v(node, 'softness')),
             'plinear': fmt(bool(ctx.v(node, 'plinear'))),
             'color': '{%s}' % ' '.join(map(fmt, c1))}
    if version >= 3:
        if falloff != 'smooth' or any(c0):
            raise ValueError('Radial version %d, falloff %s, color0 %s: %s' % (
                version, falloff, c0, node))
        return ('Radial', knobs, {0: 'Source', 'mask': 'Mask'}, [
            'area = bottom-left + size %s, softness %s, falloff smooth (the reference\'s, at the '
            'pixel centres as in version 3), plinear %s, color1 -> color' % (
                knobs['area'], knobs['softness'], knobs['plinear']),
            'exact if Natron\'s version 3 is the same smoothstep (the reference\'s is, to 2e-07; '
            'not rendered here)'])
    if 'Source' in natron_inputs(ctx, node):
        raise ValueError('Radial before version 3 with an input: %s' % node)
    # Natron's own falloff, in an Expression (pixel indices x y; centre and radius in pixels):
    # d at the pixel corner closest to (dc) and farthest from (df) the centre, t = the falloff of
    # (1 - dc) / softness, antialiased by (1 - dc) / (df - dc) on the edge
    cx, cy, rx, ry = x + w / 2. - 0.5, y + h / 2. - 0.5, w / 2., h / 2.
    soft = ctx.v(node, 'softness')

    def dist(off):
        return ('sqrt(pow(max(abs(x - %s) %s 0.5, 0) / %s, 2) + '
                'pow(max(abs(y - %s) %s 0.5, 0) / %s, 2))' % (
                    fmt(cx), off, fmt(rx), fmt(cy), off, fmt(ry)))
    lin = 'clamp((1 - dc) / %s)' % fmt(soft) if soft > 0 else '1'
    smooth = RADIAL_FALLOFFS[falloff].format(t=lin)
    if bool(ctx.v(node, 'plinear')):
        smooth = 'pow(%s, 3)' % smooth
    v = '(dc >= 1 ? 0 : s * (df <= 1 ? 1 : (1 - dc) / (df - dc)))'
    knobs_e = expr_knobs(['%s + %s * %s' % (fmt(a), fmt(b - a), v) for a, b in zip(c0, c1)])
    knobs_e.update({'temp_name0': 'dc', 'temp_expr0': '"%s"' % dist('-'),
                    'temp_name1': 'df', 'temp_expr1': '"%s"' % dist('+'),
                    'temp_name2': 's', 'temp_expr2': '"%s"' % smooth})
    g = G(0)
    g.add('black', 'Constant',
          {'channels': 'rgba', 'color': '0', 'format': '"%s"' % FORMAT_NAME}, [])
    g.add('color', 'Expression', knobs_e, ['black'])
    rows = ['area = bottom-left + size %s, softness %s, falloff %s, plinear %s; color0 %s and '
            'color1 %s: an Expression computing Natron\'s falloff (version %d: at the pixel corner '
            'closest to the centre, antialiased edge) on a Constant, since the reference\'s Radial '
            'has a smoothstep falloff at the pixel centres' % (
                knobs['area'], knobs['softness'], falloff, knobs['plinear'], c0, c1, version)]
    return ('G', {'_g': g}, {}, rows + ['exact up to float rounding'])


def conv_constant(ctx, node):
    c = color4(ctx, node, 'color')
    knobs = {'channels': 'rgba', 'color': '{%s}' % ' '.join(map(fmt, c)),
             'format': '"%s"' % FORMAT_NAME}
    return ('Constant', knobs, {}, ['color %s, size %sx%s (the project format)' % (
        c, ctx.v(node, 'size', 0), ctx.v(node, 'size', 1)), 'exact'])


def conv_shuffle(ctx, node):
    """Shuffle: each output channel from a channel of a plane of A or B, or 0 or 1.

    Every output channel here comes from A or is a constant: an Expression on A. Otherwise, a
    Shuffle2 with both inputs.
    """
    srcs = []
    for name in ('outputR', 'outputG', 'outputB', 'outputA'):
        o = ctx.opt(node, name) or str(ctx.v(node, name))
        if o in ('0', '1'):
            srcs.append((None, o))
            continue
        inp, rest = o.split('.', 1)
        plane, ch = rest.rsplit('.', 1)
        srcs.append((inp, '%s.%s' % (nk_layer(plane), NK_CHANNEL.get(ch, ch))))
    desc = ' '.join(c if i is None else '%s.%s' % (i, c) for i, c in srcs)
    if all(i in (None, 'A') for i, _ in srcs):
        knobs = expr_knobs([c for _, c in srcs])
        return ('Expression', knobs, {0: 'A'},
                ['R G B A from %s (an Expression on A)' % desc, 'exact'])
    slot = {'A': 0, 'B': 1}
    maps = []
    for i, ((inp, c), dst) in enumerate(zip(srcs, ('red', 'green', 'blue', 'alpha'))):
        if inp is None:
            raise ValueError('Shuffle constant with two inputs: %s' % node)
        layer, chan = c.split('.')
        if layer != 'rgba':
            raise ValueError('Shuffle2 from a layer: %s' % node)
        ci = ['red', 'green', 'blue', 'alpha'].index(chan)
        maps.append('rgba.%s %d %d rgba.%s 0 %d' % (chan, slot[inp], ci, dst, i))
    knobs = {'fromInput1': '{{1} B A}', 'in1': 'rgba', 'fromInput2': '{{0} B A}', 'in2': 'rgba',
             'out1': 'rgba', 'mappings': '"4 %s"' % ' '.join(maps)}
    return ('Shuffle2', knobs, {0: 'B', 1: 'A'}, ['R G B A from %s' % desc, 'exact'])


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
    if ctx.v(node, 'singleLook') is False or (
            ctx.v(node, 'singleLook') is None and ctx.v(node, 'lookCombination')):
        raise ValueError('OCIOLookTransform look combination %r: %s' % (
            ctx.v(node, 'lookCombination'), node))
    ctx.used.setdefault(node, set()).add('lookCombination')  # ignored with a single look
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
    ctx.used.setdefault(node, set()).add('lookupTable')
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
    rows = ['output %s; shapes made through the Python roto API from the Natron shapes (control '
            'and feather points, feather distance -> shape feather, falloff, colour, opacity) and '
            'saved in the script by node_diff.py --steps bake; Bg2 '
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
    """The same inputs as Natron's viewer; the active input is the first connected one."""
    labels = {int(k.split(':', 1)[0]): k.split(':', 1)[1]
              for k, v in ctx.eff[node]['inputs'].items() if v}
    ins = sorted(labels)
    knobs = {'input_number': str(ins[0])} if ins else {}
    return ('Viewer', knobs, labels,
            ['inputs %s connected as in Natron, active input %s' % (
                ins, ins[0] if ins else '-'), 'not rendered'])


def conv_write(ctx, node):
    fn = ctx.v(node, 'filename').replace('[Project]/', '@PROJECT_DIR@/')
    fn = fn.replace('####', '%04d')
    knobs = {'file': '"%s"' % fn, 'file_type': 'png', 'colorspace': ctx.v(node, 'ocioOutputSpace'),
             'datatype': '"8 bit"', 'channels': 'rgb'}
    return ('Write', knobs, {0: 'Source'},
            ['the test renders through its own writers; PNG 8-bit, Linear to %s' %
             knobs['colorspace'], 'not compared'])


def merge_channel_use(ctx, node, prefix):
    return tuple(ctx.v(node, prefix + c) is not False for c in 'RGBA')


def conv_merge_planes(ctx, node, res):
    """Merge reading planes other than the colour plane, or only some channels of A or B.

    Natron's A channels / B channels checkboxes set the unchecked channels of that input to 0; an
    unchecked output channel is B's. In the reference, an Expression on each input copies the plane
    into rgba (zeroing the unchecked channels), then the merge runs.
    """
    cls, knobs, inmap, rows = res
    pa, pb = ctx.opt(node, 'A_channels'), ctx.opt(node, 'B_channels')
    ua, ub = merge_channel_use(ctx, node, 'AChannels'), merge_channel_use(ctx, node, 'BChannels')
    uo = merge_channel_use(ctx, node, 'OutputChannels')
    ea, na = plane_exprs(ctx, pa, ua)
    eb, nb = plane_exprs(ctx, pb, ub)
    if ea is None and eb is None and all(uo):
        return res
    g = G(2)
    ins = ['in0', 'in1']
    notes = []
    for i, (e, plane, use, note, lab) in enumerate(((eb, pb, ub, nb, 'B'), (ea, pa, ua, na, 'A'))):
        if e is None:
            continue
        g.add('plane' + lab, 'Expression', expr_knobs(e), [ins[i]])
        ins[i] = 'plane' + lab
        notes.append('%s: plane %s%s copied into rgba (Expression)%s' % (
            lab, 'colour' if is_colour(plane) else plane,
            '' if all(use) else ', channels %s only (the others 0)' % ''.join(
                c for c, u in zip('RGBA', use) if u), '; ' + note if note else ''))
    inner = {k: v for k, v in knobs.items() if k not in ('maskChannelInput', 'invert_mask')}
    g.add('op', cls, inner, ins)
    if not all(uo):
        copy = {}
        k = 0
        for c, u in zip(('red', 'green', 'blue', 'alpha'), uo):
            if not u:
                copy['from%d' % k] = 'rgba.' + c
                copy['to%d' % k] = 'rgba.' + c
                k += 1
        g.add('keepB', 'Copy', copy, ['op', ins[0]])
        notes.append('output channels %s only (the others are B\'s: Copy from B)' % ''.join(
            c for c, u in zip('RGBA', uo) if u))
    mask = {k: v for k, v in knobs.items() if k in ('maskChannelInput', 'invert_mask')}
    return ('G', dict({'_g': g}, **mask), inmap, rows[:-1] + notes + rows[-1:])


def conv_hsvtool(ctx, node):
    """HSVTool: the reference's HSVTool has the same hue, saturation and brightness controls."""
    if ctx.v(node, 'enableRectangle') or any(ctx.v(node, n)
                                             for n in ('setSaturation', 'setBrightness')):
        raise ValueError('HSVTool options not converted: %s' % node)
    hr = [ctx.v(node, 'hueRange', d) for d in range(2)]
    sr = [ctx.v(node, 'saturationRange', d) for d in range(2)]
    br = [ctx.v(node, 'brightnessRange', d) for d in range(2)]
    knobs = {'srccolor': '{%s}' % ' '.join(fmt(ctx.v(node, 'srcColor', d)) for d in range(3)),
             'dstcolor': '{%s}' % ' '.join(fmt(ctx.v(node, 'dstColor', d)) for d in range(3)),
             'huesrcs': '{%s %s}' % tuple(map(fmt, hr)),
             'huerotation': ctx.scalar(node, 'hueRotation'),
             'huerolloffrange': ctx.scalar(node, 'hueRangeRolloff'),
             'satsrcs': '{%s %s}' % tuple(map(fmt, sr)),
             'saturation': ctx.scalar(node, 'saturationAdjustment'),
             'satrolloffrange': ctx.scalar(node, 'saturationRangeRolloff'),
             'brtsrcs': '{%s %s}' % tuple(map(fmt, br)),
             'brightness': ctx.scalar(node, 'brightnessAdjustment'),
             'brtrolloffrange': ctx.scalar(node, 'brightnessRangeRolloff')}
    for nat in ('hueRotationGain', 'saturationAdjustmentGain', 'brightnessAdjustmentGain'):
        if ctx.v(node, nat) != 1.0:
            raise ValueError('HSVTool %s: %s' % (nat, node))
    clamp = bool(ctx.v(node, 'clampBlack'))
    premult = bool(ctx.v(node, 'premult'))
    if premult and ctx.opt(node, 'premultChannel') not in (None, 'a', 'A'):
        raise ValueError('HSVTool premult on %s: %s' % (ctx.opt(node, 'premultChannel'), node))
    src = ctx.opt(node, 'Source_channels') if ctx.p(node, 'Source_channels') else None
    if premult and not is_colour(src):
        # a layer: (un)premult by its own alpha; an RGB layer is opaque, so it changes nothing
        if len(ctx.layers.get(nk_layer(src), ())) == 4:
            raise ValueError('HSVTool premult on an RGBA layer: %s' % node)
        premult = False
    rows = ['hue range %s, rotation %s; saturation range %s, adjustment %s; brightness range %s, '
            'adjustment %s; rolloffs 0; clamp black %s (%s); output alpha "%s" is not written '
            '(an RGB plane has no alpha)' % (
                hr, ctx.v(node, 'hueRotation'), sr, ctx.v(node, 'saturationAdjustment'), br,
                ctx.v(node, 'brightnessAdjustment'), clamp,
                'the premult Expression clamps the colour at 0' if clamp and premult else
                'the reference does not clamp', ctx.opt(node, 'outputAlpha')),
            'approximate (HSV conversion)']
    if premult:
        knobs['unpremult'] = 'rgba.alpha'
    return premult_group(ctx, node, ('HSVTool', knobs, {0: 'Source', 'mask': 'Mask'}, rows),
                         clamp_black=clamp)


def onoff4(ctx, node, name):
    vals = [ctx.v(node, name, d) for d in range(4)]
    return fmt(vals[0]) if len(set(vals)) == 1 else '{%s}' % ' '.join(map(fmt, vals))


def conv_clamp(ctx, node):
    knobs = {'channels': ctx.process_channels(node, 'rgba'),
             'minimum': onoff4(ctx, node, 'minimum'),
             'minimum_enable': fmt(bool(ctx.v(node, 'minimumEnable'))),
             'maximum': onoff4(ctx, node, 'maximum'),
             'maximum_enable': fmt(bool(ctx.v(node, 'maximumEnable'))),
             'MinClampTo': onoff4(ctx, node, 'minClampTo'),
             'MinClampTo_enable': fmt(bool(ctx.v(node, 'minClampToEnable'))),
             'MaxClampTo': onoff4(ctx, node, 'maxClampTo'),
             'MaxClampTo_enable': fmt(bool(ctx.v(node, 'maxClampToEnable')))}
    if ctx.v(node, 'premult'):
        knobs['unpremult'] = 'rgba.alpha'
    mix_knob(ctx, node, knobs)
    mask_knobs(ctx, node, knobs)
    rows = ['same parameters (minimum %s, maximum %s, clamp-to values and their switches); '
            'unpremult %s; channels %s' % (knobs['minimum'], knobs['maximum'],
                                            bool(ctx.v(node, 'premult')), knobs['channels']),
            'exact']
    return premult_group(ctx, node, ('Clamp', knobs, {0: 'Source', 'mask': 'Mask'}, rows))


def conv_multiply(ctx, node):
    knobs = {'channels': ctx.process_channels(node, 'rgba'), 'value': onoff4(ctx, node, 'value')}
    if ctx.v(node, 'premult'):
        knobs['unpremult'] = 'rgba.alpha'
    mix_knob(ctx, node, knobs)
    mask_knobs(ctx, node, knobs)
    return premult_group(ctx, node, (
        'Multiply', knobs, {0: 'Source', 'mask': 'Mask'},
        ['value %s, channels %s, unpremult %s' % (knobs['value'], knobs['channels'],
                                                 bool(ctx.v(node, 'premult'))), 'exact']))


def conv_godrays(ctx, node):
    if ctx.v(node, 'skewX') or ctx.v(node, 'skewY') or ctx.v(node, 'invert'):
        raise ValueError('GodRays skew/invert: %s' % node)
    knobs = {'channels': ctx.process_channels(node, 'rgba'),
             'rotate': ctx.scalar(node, 'rotate'),
             'scale': ctx.vec(node, 'scale', 2),
             'center': ctx.vec(node, 'center', 2),
             'from_color': '{%s}' % ' '.join(ctx.value_script(node, 'fromColor', d)
                                             for d in range(4)),
             'to_color': '{%s}' % ' '.join(ctx.value_script(node, 'toColor', d) for d in range(4)),
             'gamma': '{%s}' % ' '.join(ctx.value_script(node, 'gamma', d) for d in range(4)),
             'steps': ctx.scalar(node, 'steps'),
             'max': fmt(bool(ctx.v(node, 'max')))}
    mix_knob(ctx, node, knobs)
    mask_knobs(ctx, node, knobs)
    rows = ['same parameters (rotate, scale %s, center, from colour %s, to colour %s, gamma, steps '
            '%s, max %s); Natron filter %s, the reference has its own sampling' % (
                knobs['scale'], knobs['from_color'], knobs['to_color'], knobs['steps'],
                knobs['max'], ctx.opt(node, 'filter')), 'approximate (sampling)']
    return ('GodRays', knobs, {0: 'Source', 'mask': 'Mask'}, rows)


def conv_lensdistortion(ctx, node):
    if ctx.opt(node, 'model') != 'nuke' or ctx.opt(node, 'outputMode') != 'Image':
        raise ValueError('LensDistortion model: %s' % node)
    squeeze = ctx.v(node, 'anamorphicSqueeze')
    asym = [ctx.v(node, 'asymmetricDistortion', d) for d in range(2)]
    knobs = {'lensType': 'Anamorphic' if squeeze != 1.0 or any(asym) else 'Spherical',
             'distortion1': ctx.scalar(node, 'k1'),
             'distortion2': ctx.scalar(node, 'k2'),
             'distortionCenter': ctx.vec(node, 'center', 2),
             'anamorphicSqueeze': fmt(squeeze),
             'asymmetricDistortion': '{%s %s}' % tuple(map(fmt, asym)),
             'invertDistortion': fmt(ctx.opt(node, 'direction') != 'Distort'),
             'filter': ctx.opt(node, 'filter')}
    rows = ['Natron\'s model named after the reference host: k1 -> distortion1, k2 -> '
            'distortion2, center -> distortion center, squeeze, asymmetric distortion %s (the '
            'reference applies it to anamorphic lenses only: lens type %s); direction %s; '
            'filter %s' % (
                asym, knobs['lensType'], ctx.opt(node, 'direction'), knobs['filter']),
            'approximate (distortion model)']
    if ctx.graph.get(node, {}).get('version', 1) >= 3:
        rows.insert(-1, 'version 3: both normalise the distortion over the input format')
        return ('LensDistortion', knobs, {0: 'Source'}, rows)
    # Before version 3, Natron normalises the distortion over the input's region of definition,
    # the reference over its input format, which below a TiledRead is the last tile's: a
    # Reformat to the project format first (the region of definition of a full-frame input)
    g = G(1)
    g.add('format', 'Reformat', {'format': '"%s"' % FORMAT_NAME, 'resize': 'none',
                                 'center': 'false', 'pbb': 'true'}, ['in0'])
    g.add('lens', 'LensDistortion', knobs, ['format'])
    rows.insert(-1, 'version 2: Natron normalises the distortion over the region of definition '
                'of its input, the reference over its input format: a Reformat to the project '
                'format first (no resize, the pixels kept in place, the bounding box kept), '
                'which gives the same domain when the input covers the project format')
    return ('G', {'_g': g}, {0: 'Source'}, rows)


# The reference's Noise against SeNoise (SeExpr's noise), measured over 150 configurations: its
# fBm has 1.2099 times the amplitude of SeNoise's around 0.5, for any size, octaves, lacunarity,
# gain, z and transform (X/Y rotate not 0); its turbulence is 1.2866 SeNoise's minus 0.0180 per
# octave weight (gain^i). A Grade after the Noise applies the inverse.
FBM_AMPLITUDE = 1.2099
TURBULENCE_SCALE, TURBULENCE_OFFSET = 1.2866, 0.0180
# The whole histogram, where it is measured: for (type, octaves, gain, lacunarity, X Rotate,
# Y Rotate), the values of the reference's Noise and of SeNoise at the same 26 ranks (spread as a
# normal distribution's, -4 to 4 standard deviations), from SupportExt/parity/noise_quantiles.py
# (its 'ref' and 'senoise' lists; 1920x1080, two sizes and 16 z slices each). The size, z and
# translation do not change them: a size of 40 against one of 9.1 moves the quantiles by about
# 0.006 at the ends (4 standard deviations), 0.003 against the pooled entry, which is the
# sampling spread there. The reference is measured only at the rotations of the key; on Natron's
# side, X/Y Rotate 2 to 80 moves the quantiles by at most 0.005. A ColorLookup maps the first onto the second instead of the Grade. For other
# parameters, the Grade (below) matches the mean and the standard deviation only.
SENOISE_QUANTILES = {
    ('fbm', 10, 0.32, 2.0, 27.0, 27.0): (
        (
            0.0707, 0.1022, 0.1366, 0.1702, 0.2009, 0.2304, 0.2611, 0.2952, 0.3311, 0.3671,
            0.4034, 0.4408, 0.4779, 0.5144, 0.5527, 0.5941, 0.6376, 0.6820, 0.7252, 0.7638,
            0.7987, 0.8313, 0.8618, 0.8903, 0.9171, 0.9416),
        (
            0.1674, 0.1868, 0.2076, 0.2286, 0.2506, 0.2740, 0.2990, 0.3258, 0.3544, 0.3846,
            0.4163, 0.4492, 0.4831, 0.5171, 0.5509, 0.5838, 0.6154, 0.6456, 0.6743, 0.7012,
            0.7261, 0.7494, 0.7713, 0.7917, 0.8107, 0.8284)),
}


def quantile_curve(ref, natron):
    """The ColorLookup curve mapping each reference quantile onto Natron's at the same rank.

    Linear between the keys, and continued past the end keys along the end segments (two keys
    10 further out), so the curve is monotone everywhere; equal distributions give the identity.
    """
    keys = []
    for x, y in zip(ref, natron):
        if keys and (x <= keys[-1][0] or y < keys[-1][1]):
            raise ValueError('quantiles not increasing')
        keys.append((x, y))
    if len(keys) < 2:
        raise ValueError('fewer than two quantiles')
    (x0, y0), (x1, y1) = keys[0], keys[1]
    (xa, ya), (xb, yb) = keys[-2], keys[-1]
    keys = ([(x0 - 10, y0 - 10 * (y1 - y0) / (x1 - x0))] + keys
            + [(xb + 10, yb + 10 * (yb - ya) / (xb - xa))])
    return '{curve L %s}' % ' '.join('x%s %s' % (fmt(round(x, 6)), fmt(round(y, 6)))
                                     for x, y in keys)


def conv_senoise(ctx, node):
    """Converts SeNoise: the reference's Noise, then Natron's histogram.

    A ColorLookup maps the noise onto SeNoise's histogram when SENOISE_QUANTILES has its
    parameters, else a Grade gives Natron's mean and standard deviation.

    Only the fBm and turbulence types are converted, without input, mask, mix, Z slope, ramp,
    skew or transform amount, and with X/Y Rotate off the lattice axes (the amplitude ratio is
    measured there): anything else raises ValueError.
    """
    noise_type = ctx.opt(node, 'noiseType')
    if noise_type not in ('fbm', 'turbulence') or ctx.v(node, 'noiseColored'):
        raise ValueError('SeNoise type: %s' % node)
    refused = [lab for lab in ('Source', 'Mask') if natron_inputs(ctx, node).get(lab)]
    for name, default in (('mix', 1), ('noiseZSlope', 0), ('transformSkewX', 0),
                          ('transformSkewY', 0), ('transformAmount', 1), ('replace', False)):
        if ctx.p(node, name) is not None and (ctx.animated(node, name)
                                             or ctx.v(node, name) != default):
            refused.append(name)
    # the ramp multiplies the noise: none, or a constant color1 of 1, keeps it unchanged
    if ctx.opt(node, 'rampType') not in (None, 'none') or any(
            ctx.v(node, 'rampColor1', d) not in (None, 1) for d in range(4)):
        refused.append('ramp')
    for name in ('XRotate', 'YRotate'):
        # within 1 degree of a lattice axis, where the amplitude ratio no longer holds
        if ctx.animated(node, name) or abs(math.remainder(ctx.v(node, name) or 0, 90)) < 1:
            refused.append(name)
    if refused:
        raise ValueError('SeNoise %s not converted: %s' % (', '.join(refused), node))
    knobs = {'output': ctx.process_channels(node, 'rgba'),
             'type': 'fBm' if noise_type == 'fbm' else 'turbulence',
             'size': ctx.vec(node, 'noiseSize', 2),
             'zoffset': ctx.scalar(node, 'noiseZ'),
             'octaves': ctx.scalar(node, 'fbmOctaves'),
             'lacunarity': ctx.scalar(node, 'fbmLacunarity'),
             'gain': ctx.scalar(node, 'fbmGain'),
             'gamma': '1',
             'nyquist': 'false',
             'xrotate': ctx.scalar(node, 'XRotate'),
             'yrotate': ctx.scalar(node, 'YRotate'),
             'translate': ctx.vec(node, 'transformTranslate', 2),
             'rotate': ctx.scalar(node, 'transformRotate'),
             'scale': ctx.vec(node, 'transformScale', 2),
             'center': ctx.vec(node, 'transformCenter', 2)}
    # the SENOISE_QUANTILES key; animated octaves, gain or lacunarity, or values not in the table,
    # keep the Grade
    key = None
    if not any(ctx.animated(node, n) for n in ('fbmOctaves', 'fbmGain', 'fbmLacunarity')):
        key = (noise_type, int(ctx.v(node, 'fbmOctaves')), round(ctx.v(node, 'fbmGain'), 6),
               round(ctx.v(node, 'fbmLacunarity'), 6), round(ctx.v(node, 'XRotate'), 6),
               round(ctx.v(node, 'YRotate'), 6))
    rows = ['%s, size %s, z %s, octaves %s, lacunarity %s, gain %s, x/y rotate %s %s, transform: '
            'the same values; gamma 1 (Natron\'s SeNoise has no gamma); Nyquist clipping off '
            '(SeNoise keeps every octave)' % (
                knobs['type'], knobs['size'], knobs['zoffset'], knobs['octaves'],
                knobs['lacunarity'], knobs['gain'], knobs['xrotate'], knobs['yrotate'])]
    g = G(0)
    g.add('noise', 'Noise', knobs, [])
    if key in SENOISE_QUANTILES:
        ref, natron = SENOISE_QUANTILES[key]
        g.add('histogram', 'ColorLookup', {
            'channels': knobs['output'],
            'lut': '{master %s}' % quantile_curve(ref, natron)}, ['noise'])
        rows.append('then a ColorLookup on %s mapping each quantile of the reference\'s noise '
                    'onto SeNoise\'s at the same rank (%d ranks measured for these type, '
                    'octaves, gain, lacunarity and X/Y rotate, linear between them), so the '
                    'whole histogram is Natron\'s; the pattern is another noise function '
                    '(SeExpr\'s noise lattice), with the same size, octaves and motion' % (
                        knobs['output'], len(ref)))
        return ('G', {'_g': g}, {}, rows + [
            'approximate (another noise function, the same histogram)'])
    if noise_type == 'fbm':
        multiply = 1. / FBM_AMPLITUDE
        add = 0.5 * (1. - multiply)
        how = ('the reference\'s fBm has %s times the amplitude of SeNoise\'s around 0.5' %
               FBM_AMPLITUDE)
    else:
        if ctx.animated(node, 'fbmOctaves') or ctx.animated(node, 'fbmGain'):
            raise ValueError('SeNoise turbulence with animated octaves or gain: %s' % node)
        octaves, gain = int(ctx.v(node, 'fbmOctaves')), ctx.v(node, 'fbmGain')
        weights = sum(gain ** i for i in range(octaves))
        multiply = 1. / TURBULENCE_SCALE
        add = TURBULENCE_OFFSET * weights / TURBULENCE_SCALE
        how = ('the reference\'s turbulence is %s times SeNoise\'s minus %s sum(gain^i) = %s: '
               'the Grade applies the inverse' % (TURBULENCE_SCALE, TURBULENCE_OFFSET,
                                                  fmt(round(TURBULENCE_OFFSET * weights, 4))))
    grade = {'channels': knobs['output'], 'multiply': fmt(round(multiply, 4)),
             'add': fmt(round(add, 4)), 'black_clamp': 'false'}
    g.add('scale', 'Grade', grade, ['noise'])
    rows.append('no histogram measured for these type, octaves, gain, lacunarity and X/Y rotate '
                '(noise_quantiles.py measures one): a Grade on %s, multiply %s, add %s, no clamp: '
                '%s (measured over 150 configurations), so the standard deviation and the mean '
                'are Natron\'s; the pattern is another noise function (SeExpr\'s noise '
                'lattice), with the same size, octaves and motion, and the histogram tails '
                'differ (kurtosis 2.92 in the reference\'s basis noise, 2.53 in SeExpr\'s)' % (
                    grade['channels'], grade['multiply'], grade['add'], how))
    return ('G', {'_g': g}, {}, rows + [
        'approximate (another noise function, the same statistics)'])


def conv_solid(ctx, node):
    c = [ctx.v(node, 'color', d) for d in range(3)]
    knobs = {'channels': 'rgba', 'color': '{%s 1}' % ' '.join(map(fmt, c)),
             'format': '"%s"' % FORMAT_NAME}
    return ('Constant', knobs, {}, ['color %s, alpha 1 (an RGB Solid is opaque)' % c, 'exact'])


def conv_switch(ctx, node):
    # the input of index i, by its label (Natron's inputs are looked up by label)
    labels = {int(k.split(':', 1)[0]): k.split(':', 1)[1] for k in ctx.eff[node]['inputs']}
    knobs = {'which': ctx.scalar(node, 'which')}
    return ('Switch', knobs, labels,
            ['which %s' % knobs['which'], 'exact'])


def conv_input(ctx, node):
    knobs = {'number': str(ctx.input_numbers[node])} if ctx.input_numbers.get(node) else {}
    return ('Input', knobs, {}, ['group input %d' % ctx.input_numbers.get(node, 0), 'exact'])


def conv_output(ctx, node):
    return ('Output', {}, {0: 'Source'}, ['group output', 'exact'])


def conv_group(ctx, node):
    """A Natron Group: the same nodes, converted one by one, inside a reference Group."""
    if ctx.graph.get(node, {}).get('plugin', '') not in ('fr.inria.built-in.Group', ''):
        if ctx.graph[node]['plugin'] in GROUP_PLUGINS:
            return GROUP_PLUGINS[ctx.graph[node]['plugin']](ctx, node)
    sub = ctx.sub(node)
    kids = list(sub.eff)
    labels = [k.split(':', 1) for k in ctx.eff[node]['inputs']]
    labels = {lab: int(i) for i, lab in labels}
    inputs = [k for k in kids if sub.eff[k]['plugin'] == 'fr.inria.built-in.Input']
    sub.input_numbers = {}
    for k in inputs:
        lab = k[len('Input'):] if k.startswith('Input') else k
        sub.input_numbers[k] = labels.get(lab, len(sub.input_numbers))
    text, conv, order = emit(sub, kids, prefix=node + '__')
    rows = ['the Natron group\'s nodes, each converted as at the top level: ' + '; '.join(
        '%s -> %s (%s)' % (k, conv[k][0], '; '.join(conv[k][3][:-1])) for k in order
        if conv[k][0] not in ('Input', 'Output', 'Dot'))]
    exact = 'exact' if all(conv[k][3][-1] == 'exact' for k in order) else 'approximate'
    return ('RawGroup', {'_text': text, '_n': len(inputs)},
            {i: lab for lab, i in labels.items()}, rows + [exact])


def conv_lightwrap(ctx, node):
    """Natron's LightWrap PyPlug becomes the reference's LightWrap, which has the same controls.

    The mapping comes from synthetic cases measured one control at a time (README.md): the
    diffuse, FG blur and BG blur sizes, the intensity, saturation, highlight merge, only wrap,
    glow and constant options give the same result with the same values. The luma key does
    not: for a background of key K = clamp((L - tolerance) / (1 - tolerance)) (L its
    luminance), the reference wraps with weight K and Natron with weight 1 - K. The
    reference's key can't be inverted, so its luma key is always disabled (weight 1): that is
    Natron's weight where the background is dark, and closer to it than K wherever K < 1/3.
    With its luma disabled, Natron also wraps with weight 1 (and, like the reference, skips its
    BG blur).
    """
    d = [ctx.v(node, 'diffuse', i) for i in range(2)]
    if d[0] != d[1]:
        raise ValueError('LightWrap diffuse x != y: %s' % node)
    for name in ('ColorCorrect1MasterSaturation', 'ColorCorrect1MasterContrast',
                 'ColorCorrect1MasterGamma', 'ColorCorrect1MasterGain'):
        if any(ctx.v(node, name, i) != 1.0 for i in range(4)):
            raise ValueError('LightWrap colour correction: %s' % node)
    fg = [ctx.v(node, 'fgblur', i) for i in range(2)]
    bg = [ctx.v(node, 'bgblur', i) for i in range(2)]
    luma = not ctx.v(node, 'disableLuma')
    flags = {name: bool(ctx.v(node, name)) for name in ('onlyWrap', 'enableGlow', 'useConstant')}
    knobs = {'Diffuse': fmt(d[0]), 'Intensity': ctx.scalar(node, 'intensity'),
             'onlywrap': fmt(flags['onlyWrap']),
             'disableluma': 'true',
             'enableglow': fmt(flags['enableGlow']),
             'FGBlur': fmt(fg[0]) if fg[0] == fg[1] else '{%s %s}' % tuple(map(fmt, fg)),
             'BGBlur': fmt(bg[0]) if bg[0] == bg[1] else '{%s %s}' % tuple(map(fmt, bg)),
             'Saturation': ctx.scalar(node, 'saturation'),
             'LumaTolerance': ctx.scalar(node, 'lumaTolerance'),
             'highlightmerge': ctx.opt(node, 'highlightmerge'),
             'useconstant': fmt(flags['useConstant'])}
    if flags['useConstant']:
        knobs['constantcolor'] = '{%s}' % ' '.join(
            fmt(ctx.v(node, 'constantcolor', i)) for i in range(4))
    boundary = ctx.opt(node, 'fgblurBoundary')
    rows = ['the same values (diffuse %s, intensity %s, FG blur %s, BG blur %s, saturation %s, '
            'luma tolerance %s, highlight merge %s, %s; colour correction identity); input A = '
            'foreground, B = background' % (
                d[0], knobs['Intensity'], fg, bg, knobs['Saturation'], knobs['LumaTolerance'],
                knobs['highlightmerge'],
                ', '.join('%s %s' % (k, 'on' if v else 'off') for k, v in flags.items()))]
    if luma:
        rows.append('luma key on in Natron, off in the reference: Natron wraps a background of '
                    'key K with weight 1 - K, the reference with K, and its key cannot be '
                    'inverted; off (weight 1) is the closest where the background is dark')
    else:
        rows.append('luma key off (weight 1 in both)')
    if boundary in ('black', 'dirichlet', None):
        rows.append('FG blur border black: Natron also wraps along the image borders where the '
                    'foreground touches them, the reference does not')
    return ('LightWrap', knobs, {0: 'A', 1: 'B'},
            rows + ['approximate (luma key, small FG blurs, image borders)'])


GROUP_PLUGINS = {'fr.inria.LightWrap': conv_lightwrap}
PLANES_HANDLED = ('net.sf.openfx.MergePlugin', 'net.sf.openfx.ShufflePlugin',
                  'fr.inria.built-in.Read', 'fr.inria.openfx.ReadOIIO', 'fr.inria.built-in.Group',
                  'fr.inria.built-in.Input', 'fr.inria.built-in.Output', 'fr.inria.built-in.Dot')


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
    'net.sf.openfx.HSVToolPlugin': conv_hsvtool,
    'net.sf.openfx.Clamp': conv_clamp,
    'net.sf.openfx.MultiplyPlugin': conv_multiply,
    'net.sf.openfx.GodRays': conv_godrays,
    'net.sf.openfx.LensDistortion': conv_lensdistortion,
    'net.sf.openfx.SeNoise': conv_senoise,
    'net.sf.openfx.Solid': conv_solid,
    'net.sf.openfx.switchPlugin': conv_switch,
    'fr.inria.built-in.Input': conv_input,
    'fr.inria.built-in.Output': conv_output,
    'fr.inria.built-in.Group': conv_group,
    'fr.inria.LightWrap': conv_lightwrap,
}


def knob_lines(knobs, indent=' '):
    return ''.join('%s%s %s\n' % (indent, k, v) for k, v in knobs.items())


def node_text(name, cls, knobs, n_inputs, mask=False):
    """The .nk block of a node; with mask, its mask input follows the n_inputs others."""
    if cls == 'TiledRead':
        # the gizmo: one Read per tile, put in place and added to a black transparent Constant of
        # the output format, then converted from the file's colourspace
        gk = knobs['_tiling'].knobs('@NK_DIR@/tiles')
        gk['in_colorspace'] = knobs['colorspace']
        if knobs.get('auto_alpha') == 'true':
            gk['auto_alpha'] = 'true'
        if knobs['_premult']:
            gk['premultiplied'] = 'true'
        gk['format'] = gk.pop('format')  # last, as in the gizmo's panel
        return 'TiledRead {\n inputs 0\n%s name %s\n}\n' % (knob_lines(gk), name)
    if cls == 'G':
        return knobs['_g'].text(name)
    if cls == 'RawGroup':
        return 'Group {\n inputs %d\n name %s\n}\n%send_group\n' % (
            knobs['_n'], name, knobs['_text'])
    if cls == 'Group':
        read = knobs['read']
        return ('Group {\n inputs 0\n name %s\n}\n'
                ' Read {\n  inputs 0\n%s  name %s_read\n }\n'
                ' Premult {\n  name %s_premult\n }\n'
                ' Output {\n  name Output1\n }\n'
                'end_group\n' % (name, knob_lines(read, '  '), name, name))
    head = '%s {\n' % cls
    if mask:
        head += ' inputs %d+1\n' % n_inputs
    elif n_inputs == 0:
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
    invert = '  invertMask true\n' if knobs.get('invert_mask') == 'true' else ''
    txt += ' Keymix {\n  inputs 3\n  maskChannel %s\n%s  name %s_mask\n }\n' % (
        knobs.get('maskChannelInput', 'rgba.alpha'), invert, name)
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


def convert(ctx, n):
    """The reference node of Natron node n: its converter, wrapped for the planes it reads."""
    plugin = ctx.eff[n]['plugin']
    if plugin not in CONVERTERS:
        plugin = ctx.graph[n]['plugin']
    if plugin not in CONVERTERS:
        return placeholder(ctx, n, plugin)
    return plane_wrap(ctx, n, CONVERTERS[plugin](ctx, n))


def placeholder(ctx, node, plugin):
    """Converts a node without a conversion: a labelled NoOp on its first connected input."""
    ctx.placeholders.append((node, plugin))
    inputs = sorted((int(k.split(':', 1)[0]), k.split(':', 1)[1])
                    for k, src in ctx.eff[node]['inputs'].items() if src)
    knobs = {'tile_color': '0xff0000ff',
             'label': '"PLACEHOLDER: no conversion of %s"' % plugin}
    return ('NoOp', knobs, {0: inputs[0][1]} if inputs else {},
            ['PLACEHOLDER: the converter has no mapping for %s; a NoOp passes its first input '
             'through' % plugin, 'not converted'])


def plane_wrap(ctx, node, res):
    """Natron reads input Source from plane Source_channels and writes plane 'channels'.

    When either is not the colour plane, the node becomes a Group: an Expression copies the input
    plane into rgba (as Natron converts it), the node runs, and when the output plane is a layer a
    Copy puts the result's rgb back into that layer of the input (its rgba unchanged).
    """
    cls, knobs, inmap, rows = res
    plugin = ctx.eff[node]['plugin']
    if plugin in PLANES_HANDLED:
        return res
    src = ctx.opt(node, 'Source_channels') if ctx.p(node, 'Source_channels') else None
    dst = ctx.opt(node, 'channels') if ctx.p(node, 'channels') else None
    if is_colour(src) and is_colour(dst):
        return res
    n_in = max([i for i in inmap if isinstance(i, int)] + [-1]) + 1
    g = G(n_in)
    ins = ['in%d' % i for i in range(n_in)]
    notes = []
    if not is_colour(src):
        exprs, note = plane_exprs(ctx, src)
        g.add('plane', 'Expression', expr_knobs(exprs), ['in0'])
        ins[0] = 'plane'
        notes.append('input plane %s copied into rgba (Expression)%s' % (
            src, '; ' + note if note else ''))
    inner = {k: v for k, v in knobs.items() if k not in ('maskChannelInput', 'invert_mask')}
    g.add('op', cls, inner, ins)
    if not is_colour(dst):
        layer = nk_layer(dst)
        chans = ctx.layers[layer]
        copy = {}
        for i, c in enumerate(chans[:4]):
            copy['from%d' % i] = 'rgba.' + ['red', 'green', 'blue', 'alpha'][i]
            copy['to%d' % i] = '%s.%s' % (layer, c)
        g.add('back', 'Copy', copy, ['in0', 'op'])
        notes.append('output plane %s: the result is copied back into that layer of the input '
                     '(Copy), the input rgba passes through, as in Natron' % dst)
    mask = {k: v for k, v in knobs.items() if k in ('maskChannelInput', 'invert_mask')}
    rows = rows[:-1] + notes + rows[-1:]
    knobs = dict({'_g': g}, **mask)
    return ('G', knobs, inmap, rows)


def emit(ctx, nodes, prefix=''):
    """The .nk text of the nodes (one context: the project, or a group), and their conversions."""
    conv = {n: convert(ctx, n) for n in nodes}
    deps, wired = {}, {}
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
        deps[n] = [d for d in w.values() if d in conv]
    order = topo(nodes, deps)
    out = []
    for n in order:
        cls, knobs, inmap, rows = conv[n]
        w = dict(wired[n])
        mask = w.pop('mask', None)
        n_in = (max(w) + 1) if w else 0
        if mask:
            # a mask is an extra input after the regular ones ("inputs N+1"), pushed first
            n_in = max(n_in, 2 if cls == 'Merge2' else 1)
            out.append('push $N%s%s\n' % (prefix, mask))
        for i in reversed(range(n_in)):
            out.append('push $N%s%s\n' % (prefix, w[i]) if i in w else 'push 0\n')
        if mask and (ctx.non_commercial or cls in ('G', 'RawGroup', 'Group', 'TiledRead')):
            out.append(masked_group_text(n, cls, knobs, n_in))
            why = ('the non-commercial reference host ignores the mask input of a node in '
                   'terminal mode' if ctx.non_commercial else 'a group has no mask input')
            rows.insert(-1, 'masked: %s, so the node is a group of the same node without its '
                        'mask and a Keymix (B = input %s, A = the node, mask = channel %s of the '
                        'mask input), which is what Natron does (B + (result - B) * mix * mask)' % (
                            why, 'B' if cls == 'Merge2' else 'Source',
                            knobs.get('maskChannelInput', 'rgba.alpha')))
        elif mask:
            out.append(node_text(n, cls, knobs, n_in, mask=True))
            rows.insert(-1, 'masked: the mask input is connected, mask channel %s' %
                        knobs.get('maskChannelInput', 'rgba.alpha'))
        else:
            out.append(node_text(n, cls, knobs, n_in))
        out.append('set N%s%s [stack 0]\n' % (prefix, n))
    return ''.join(out), conv, order


# Node graph layout. Both graphs have y pointing down; Natron's positions are the top-left corners
# of its nodes (default 104x30), the reference's of its tiles (default 80x18, a Dot 12x12): every
# node keeps its centre, scaled by the ratio of the default widths, so the graph has the same shape.
LAYOUT_SCALE = 80. / 104.
TILE_SIZE = {'Dot': (12, 12)}
DEFAULT_TILE_SIZE = (80, 18)
COLUMN_STEP = 60  # vertical spacing of the nodes the converter adds inside its groups


def tile_pos(gui, cls):
    """The reference position of a node of class cls at Natron position gui."""
    tw, th = TILE_SIZE.get(cls, DEFAULT_TILE_SIZE)
    return (int(round(LAYOUT_SCALE * (gui['x'] + gui['w'] / 2.) - tw / 2.)),
            int(round(LAYOUT_SCALE * (gui['y'] + gui['h'] / 2.) - th / 2.)))


def backdrop_text(name, gui):
    """A reference backdrop with the same name, colour, place and size as Natron's."""
    rgb = [max(0, min(255, int(round(c * 255)))) for c in gui['color']]
    return ('BackdropNode {\n inputs 0\n name %s\n label %s\n tile_color 0x%02x%02x%02xff\n'
            ' xpos %d\n ypos %d\n bdwidth %d\n bdheight %d\n}\n') % (
                name, name, rgb[0], rgb[1], rgb[2], int(round(LAYOUT_SCALE * gui['x'])),
                int(round(LAYOUT_SCALE * gui['y'])), int(round(LAYOUT_SCALE * gui['w'])),
                int(round(LAYOUT_SCALE * gui['h'])))


def layout(text, graph):
    """Gives every node block of the .nk text an xpos and a ypos.

    A node with a Natron counterpart (at the top level, or inside a Natron group, from the
    group's own positions) gets its place; the nodes a converter group adds (planes, masks,
    tiles, crops) are stacked in a column inside that group, which is itself placed where the
    Natron node is.
    """
    top = {n: v['gui'] for n, v in graph.items() if 'gui' in v}
    stack = [{'pos': top, 'k': 0}]
    out, block, cls = [], None, None
    for line in text.splitlines(True):
        if block is None:
            m = re.match(r'^(\s*)([A-Za-z0-9_]+) \{$', line.rstrip('\n'))
            if m:
                block, cls = [line], m.group(2)
                continue
            if line.strip() == 'end_group':
                stack.pop()
            out.append(line)
            continue
        block.append(line)
        if line.strip() != '}':
            continue
        names = [b.split(None, 1)[1].strip() for b in block if b.strip().startswith('name ')]
        name = names[0] if names else ''
        ctx = stack[-1]
        if cls != 'Root' and not any(b.strip().startswith('xpos ') for b in block):
            gui = ctx['pos'].get(name) if ctx['pos'] else None
            if gui:
                x, y = tile_pos(gui, cls)
            else:
                x, y = 0, COLUMN_STEP * ctx['k']
                ctx['k'] += 1
            indent = re.match(r'^(\s*)', block[0]).group(1) + ' '
            block.insert(len(block) - 1, '%sxpos %d\n%sypos %d\n' % (indent, x, indent, y))
        out.extend(block)
        if cls == 'Group':
            child = graph.get(name, {}).get('child_gui') if ctx['pos'] is top else None
            stack.append({'pos': child, 'k': 0})
        block = None
    return ''.join(out)


def plugins(graph):
    """The plug-in IDs of the graph's nodes, the groups' nodes included."""
    for v in graph.values():
        yield v['plugin']
        yield from plugins(v.get('children', {}))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('graph')
    ap.add_argument('effective')
    ap.add_argument('--nk', required=True)
    ap.add_argument('--roto', required=True)
    ap.add_argument('--mapping', required=True)
    ap.add_argument('--project-dir', required=True)
    ap.add_argument('--tiles', required=True,
                    help='JSON list of the inputs to cut in tiles (make_tiles.py cuts them)')
    ap.add_argument('--ntp', required=True,
                    help='the Natron project, for its output format (size, pixel aspect ratio)')
    ap.add_argument('--frame-range', help='first-last (default: the range of the Read nodes)')
    ap.add_argument('--non-commercial', action='store_true',
                    help='for the free non-commercial edition: inputs larger than 1920x1080 read '
                    'through the TiledRead gizmo, and a Keymix group for every masked node')
    args = ap.parse_args()
    nk_dir = os.path.dirname(os.path.realpath(args.nk))
    graph = json.load(open(args.graph))
    eff = json.load(open(args.effective))
    width, height, par = ntpdump.project_format(args.ntp)
    if par != 1 and any(p in ('fr.inria.built-in.Roto', 'fr.inria.built-in.RotoPaint')
                        for p in plugins(graph)):
        sys.exit('pixel aspect ratio %s with Roto nodes: the Roto shapes are not scaled' % par)
    ctx = Ctx(graph, eff, args.project_dir, args.non_commercial, par=par)
    nodes = [n for n, v in graph.items() if v['plugin'] != 'fr.inria.built-in.BackDrop']
    for n in nodes:
        if n not in eff:
            eff[n] = {'plugin': graph[n]['plugin'], 'inputs': {}, 'params': {}}
        if graph[n]['plugin'] == 'fr.inria.built-in.Viewer':
            # the project's Inputs_map is keyed by input label; a viewer's label is its index + 1
            eff[n]['inputs'] = {'%d:%s' % (int(lab) - 1, lab): src
                                for lab, src in graph[n]['inputs'].items()}
    # the layers of the inputs are needed before any node that reads them
    for n in nodes:
        if graph[n]['plugin'] in ('fr.inria.built-in.Read', 'fr.inria.openfx.ReadOIIO'):
            fn = ctx.v(n, 'filename').replace('[Project]/', '@PROJECT_DIR@/')
            nh = fn.count('#')
            read_layers(ctx, fn.replace('#' * nh, '%%0%dd' % nh) if nh else fn,
                        ctx.v(n, 'firstFrame'))
    text, conv, order = emit(ctx, nodes)
    out = ['# Reference-host version of a Natron-Tests project, generated by make_nk.py%s.\n' % (
        ' --non-commercial' if args.non_commercial else '')]
    if args.non_commercial:
        out.append('# Paths are relative to this file. The non-commercial edition opens the .nknc '
                   'made\n# from it by node_diff.py --steps bake.\n')
    else:
        out.append('# Paths are relative to this file.\n')
    if args.frame_range:
        first, last = map(int, args.frame_range.split('-'))
    else:
        reads = [n for n in nodes if graph[n]['plugin'] in ('fr.inria.built-in.Read',
                                                            'fr.inria.openfx.ReadOIIO')]
        first = min(int(ctx.v(n, 'firstFrame')) for n in reads)
        last = max(int(ctx.v(n, 'lastFrame')) for n in reads)
    root = {'format': '"%d %d 0 0 %d %d %s %s"' % (width, height, width, height, fmt(par),
                                                    FORMAT_NAME),
            'first_frame': str(first), 'last_frame': str(last)}
    # the copy of Natron's OCIO configuration that natron_ocio.py writes next to the script
    root.update({'colorManagement': 'OCIO', 'OCIO_config': 'custom',
                 'customOCIOConfigPath': '"@NK_DIR@/ocio/config.ocio"'})
    out.append('Root {\n inputs 0\n%s}\n' % knob_lines(root))
    # the layers must exist before the nodes that name them (Copy, Shuffle) are pasted
    for layer, chans in sorted(ctx.layers.items()):
        if layer != 'rgba':
            out.append('add_layer {%s %s}\n' % (
                layer, ' '.join('%s.%s' % (layer, c) for c in chans)))
    for n, v in graph.items():
        if v['plugin'] == 'fr.inria.built-in.BackDrop' and 'gui' in v:
            out.append(backdrop_text(n, v['gui']))
    out.append(layout(text, graph))
    rel = os.path.relpath(os.path.realpath(args.project_dir), nk_dir)
    text = ''.join(out).replace('@PROJECT_DIR@', '@NK_DIR@/' + rel).replace(
        '@NK_DIR@', '[file dirname [value root.name]]')
    open(args.nk, 'w').write(text)
    roto = {n: graph[n]['roto'] for n in nodes if 'roto' in graph[n]}
    json.dump(roto, open(args.roto, 'w'), indent=1)
    json.dump(ctx.tiles, open(args.tiles, 'w'), indent=1)
    lines = ['| Natron node | plug-in | reference node | parameter mapping | exact/approximate |'
             ' per-node difference |\n', '|---|---|---|---|---|---|\n']
    for n in order:
        cls, knobs, inmap, rows = conv[n]
        mapping = '; '.join(rows[:-1]).replace('|', '\\|')
        ref = {'Group': 'Group (Read + Premult)',
               'TiledRead': 'TiledRead gizmo (Read tiles + Transform + Merge)',
               'G': 'Group', 'RawGroup': 'Group'}.get(cls, cls)
        lines.append('| %s | %s | %s | %s | %s | {diff:%s} |\n' % (
            n, eff[n]['plugin'], ref, mapping, rows[-1], n))
    open(args.mapping, 'w').write(''.join(lines))
    for node, plugin in ctx.placeholders:
        print('PLACEHOLDER %s: no conversion of %s (a NoOp)' % (node, plugin))
    # to read by hand: a non-zero default looks the same as a value set in the project
    for n, names in ctx.unread_all():
        print('UNREAD %s: %s' % (n, ', '.join(names)))


if __name__ == '__main__':
    main()
