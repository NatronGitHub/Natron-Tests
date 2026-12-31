"""Converts a Natron project dump into a reference-host script (.nk text) node by node.

The Natron layer of the conversion: it reads the Natron dumps into the context that SupportExt's
nk.py (in the SupportExt submodule) converts, and registers there the converters of Natron's own
nodes (Read, Write, Viewer, Dot, Roto, Group, Input, Output, the LightWrap PyPlug). Inputs: the ntp
graph dump (ntpdump.py: inputs, curves, Roto shapes) and the effective parameter values dumped by
NatronRenderer (natron_dump.py). Output: the .nk text (graph only), the Roto shapes as JSON for the
loader, and the mapping table (markdown).

Every Natron node gives exactly one reference node (or one Group named after it), with the
same name, the same inputs in the same order and the parameters that give the same result.
"""

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ntpdump  # pylint: disable=wrong-import-position
import supportext  # pylint: disable=wrong-import-position

# make_tiles.py and nk.py: SupportExt's Natron-independent parity tools
supportext.add_to_path()
import make_tiles  # pylint: disable=wrong-import-position
from nk import (FORMAT_NAME, NK_CHANNEL, canonical_xy,  # pylint: disable=wrong-import-position
                GroupBody, Refused, backdrop_text, emit, expr_knobs, fmt, knob_lines, layout,
                mapping_table, plane_exprs, tcl_quote, PSEUDO_NAMES)

# Natron's default node width in the node graph, the scale of its positions
NODE_WIDTH = 104

# Natron's names of the colour plane
COLOUR_PLANES = (None, '', 'uk.co.thefoundry.OfxImagePlaneColour', 'Color', 'Color.RGBA',
                 'Color.RGB')

# Natron's KeyframeTypeEnum, as nk.py names the key interpolations
KEY_TYPES = {0: 'constant', 1: 'linear', 2: 'smooth', 3: 'catmull-rom', 4: 'cubic',
             5: 'horizontal', 6: 'free', 7: 'broken'}

# Natron's layer selectors of a node: the plane read from an input, or written ('channels')
PLANE_KNOBS = {'Source': 'Source_channels', 'A': 'A_channels', 'B': 'B_channels',
               None: 'channels'}

# Notes on the nodes of a project (the --ntp file name), for their mapping rows
NOTES = {
    'Spaceship_Natron_20_fixed.ntp': {
        'Merge15': ('A channels "Color.RGB" in the 2.0 project is only the plane name of an RGB '
                    'input: all channels are merged'),
        'TrackerPM4': 'its track is baked into CornerPin4 "to1"',
    },
}


def is_colour(plane):
    """True if the Natron plane name is the colour plane's."""
    return plane in COLOUR_PLANES


# the saved parameters that don't change the image (labels, interface pages and toggles, the
# helpers of choice parameters)
UNREAD_OK = {'label', 'Label', 'userTextArea', 'hideInputs', 'enableMask_Mask', 'interactive',
             'uniform', 'NatronOfxParamStringSublabelName', 'ParamExistingInstance',
             'customProxyScale', 'proxyThreshold', 'NatronParamFormatChoice', 'cloneCenter',
             'premultChanged', 'rampInteractOpen', 'rampInteractive', 'colorCorrectPage',
             'controlsPage', 'userNatron', 'controls', 'outputLayerChoice', 'outputAChoice',
             'outputBChoice', 'outputGChoice', 'outputRChoice', 'outputChannelsChoice'}


class Ctx:
    """Holds the dumps and helpers to read effective values."""

    def __init__(self, graph, eff, project_dir, non_commercial=False, parent=None, par=1.0,
                 notes=None):
        self.graph = graph
        self.eff = eff
        self.project_dir = project_dir
        # the pixel aspect ratio of the project format
        self.par = parent.par if parent else par
        # the free non-commercial edition: tiled large inputs, Keymix groups for the masks
        self.non_commercial = parent.non_commercial if parent else non_commercial
        # the project's notes on its nodes ({node: note}, NOTES)
        self.notes = parent.notes if parent else (notes or {})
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
        if dim == 0 and name in canonical_xy(plugin, self.version(node)):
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
        """The choice as its option ID (such as 'cubic', not the label 'Cubic'), or None.

        natron_dump.py records ChoiceParam.getOption() of the value, which is the option ID: the
        plug-in's kOfxParamPropChoiceEnum, or the label of an option that has none.
        """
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

    # the context interface of nk.py (see its docstring)

    def inputs(self, node):
        """{label: source} from the effective dump (labels like 'B', 'A', 'Mask', 'Source')."""
        out = {}
        for key, src in self.eff[node]['inputs'].items():
            if src:
                out[key.split(':', 1)[1]] = src
        return out

    def input_slots(self, node):
        """[(index, label, source or None)] of every input, in the dump's order."""
        return [(int(k.split(':', 1)[0]), k.split(':', 1)[1], src)
                for k, src in self.eff[node]['inputs'].items()]

    def plugin(self, node):
        """The plug-in ID of the node as NatronRenderer loaded it."""
        return self.eff[node]['plugin']

    def saved_plugin(self, node):
        """The plug-in ID of the node as the project saves it."""
        return self.graph[node]['plugin']

    def version(self, node):
        """The plug-in major version the project saves for the node (1 when it saves none)."""
        return self.graph.get(node, {}).get('version', 1)

    def saved(self, node, name):
        """The parameter as the project saves it (ntpdump.py's dump: its curves), or None."""
        return self.graph.get(node, {}).get('knobs', {}).get(name)

    def curves(self, node, name):
        """The saved curves of a parameter as nk.py reads them, or None.

        Each curve is a list of keys (time, value, interpolation name, left slope, right slope).
        """
        saved = self.saved(node, name)
        if not saved:
            return None
        return [[(k[0], k[1], KEY_TYPES.get(k[2], str(k[2])), k[3], k[4]) for k in keys]
                for keys in saved['curves']]

    def mask(self, node):
        """The mask channel ('R', 'G', 'B' or 'A' of the colour plane), or None without a mask.

        Natron's mask is on when enableMask_Mask is set. It reads the channel choice by its
        option (opt()): a node without the parameter masks with alpha, and an empty option (an
        index without its option) is refused.
        """
        if not self.v(node, 'enableMask_Mask'):
            return None
        if self.p(node, 'maskChannel_Mask') is None:
            return 'A'
        choice = self.opt(node, 'maskChannel_Mask')
        if not choice:
            raise Refused('mask channel without an option: %s' % node)
        plane, _, chan = choice.rpartition('.')
        if chan not in NK_CHANNEL or not (is_colour(plane) or plane == 'RGBA'):
            raise Refused('mask channel %s: %s' % (choice, node))
        return chan

    def plane(self, node, label):
        """The plane read from input label (written, for None), or None for the colour plane."""
        knob = PLANE_KNOBS[label]
        plane = self.opt(node, knob) if self.p(node, knob) else None
        return None if is_colour(plane) else plane

    @staticmethod
    def layer(plane):
        """The reference layer of a plane: 'RenderLayer.DiffCol' -> 'RenderLayer_DiffCol'."""
        return 'rgba' if is_colour(plane) else plane.replace('.', '_')

    def note(self, node):
        """The project's note on the node for its mapping row, or None."""
        return self.notes.get(node)

    @staticmethod
    def one_channel_note(plane):
        """The mapping note of a one-channel plane read as RGBA."""
        return ONE_CHANNEL_NOTE % plane


# A one-channel plane (Depth.Z, IndexMA.X) read as RGBA: Natron copies the channel into R, G, B
# and A, which the BayMax project relies on (its depth fog), as the reference does. From commit
# 65ebb1bb2b (2026-12-04), Natron gave R = G = B = 0: until commit 4ae71c05ed (2026-12-07) in a
# project saved by Natron 2.5 or earlier, which since loads with "Natron 2.5 Alpha to Color" on
# (BayMax's projects, the 2.6 one included, have it on), and until commit 2bbd618602 (2026-12-09)
# in the other projects.
ONE_CHANNEL_NOTE = ('the one-channel plane %s read as RGBA: its channel copied into R, G, B and '
                    'A, in both hosts')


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
        raise Refused('Read before %s, after %s, on missing frame %s: %s' % (
            before, after, on_missing, node))
    read = {'file': tcl_quote(fn, always=True), 'colorspace': tcl_quote(cs_in),
            'first': fmt(first), 'last': fmt(last),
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
        g = GroupBody(0)
        g.add('read', 'Read', read, [])
        exprs, _ = plane_exprs(ctx, plane)
        g.add('colour', 'Expression', expr_knobs(exprs), ['read'])
        if prem == 'unpremult':
            g.add('premult', 'Premult', {}, ['colour'])
        rows.append('multi-layer file: the output layer %s is copied into rgba (Expression), the '
                    'other layers pass through, as Natron gives them to the nodes below' % plane)
        return ('GroupBody', {'_g': g}, {}, rows + ['exact'])
    if prem == 'unpremult':
        rows.append('file premult "UnPremultiplied": the reference Read converts the '
                    'unpremultiplied values, then a Premult inside the group premultiplies, as '
                    'Natron does')
        return ('ReadPremult', {'read': read}, {}, rows + ['exact'])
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


def conv_roto(ctx, node):
    out = 'rgba' if ctx.v(node, 'NatronOfxParamProcessR') else 'alpha'
    knobs = {'output': out, 'format': '"%s"' % FORMAT_NAME, 'cliptype': 'none'}
    rows = ['output %s; shapes made through the Python roto API from the Natron shapes (control '
            'and feather points, feather distance -> shape feather, falloff, colour, opacity) and '
            'saved in the script by node_diff.py --steps bake; Bg2 '
            '(a clone source in Natron, unused by Bezier shapes) has no reference input' % out,
            'approximate (feather falloff)']
    return ('Roto', knobs, {0: 'Bg'}, rows)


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
    knobs = {'file': tcl_quote(fn, always=True), 'file_type': 'png',
             'colorspace': tcl_quote(ctx.v(node, 'ocioOutputSpace')),
             'datatype': '"8 bit"', 'channels': 'rgb'}
    return ('Write', knobs, {0: 'Source'},
            ['the test renders through its own writers; PNG 8-bit, Linear to %s' %
             knobs['colorspace'], 'not compared'])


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
        '%s -> %s (%s)' % (k, PSEUDO_NAMES.get(conv[k][0], conv[k][0]), '; '.join(conv[k][3][:-1]))
        for k in order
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
        raise Refused('LightWrap diffuse x != y: %s' % node)
    for name in ('ColorCorrect1MasterSaturation', 'ColorCorrect1MasterContrast',
                 'ColorCorrect1MasterGamma', 'ColorCorrect1MasterGain'):
        if any(ctx.v(node, name, i) != 1.0 for i in range(4)):
            raise Refused('LightWrap colour correction: %s' % node)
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
    # the option ID of CImgBlur's boundary, which the parameter is an alias of: 'black' (Dirichlet)
    if (boundary or 'black').lower() in ('black', 'dirichlet'):
        rows.append('FG blur border black: Natron also wraps along the image borders where the '
                    'foreground touches them, the reference does not')
    return ('LightWrap', knobs, {0: 'A', 1: 'B'},
            rows + ['approximate (luma key, small FG blurs, image borders)'])


GROUP_PLUGINS = {'fr.inria.LightWrap': conv_lightwrap}

# Natron's own nodes, registered in the context for nk.py's converters and emit()
Ctx.converters = {
    'fr.inria.built-in.Read': conv_read,
    'fr.inria.openfx.ReadOIIO': conv_read,
    'fr.inria.built-in.Roto': conv_roto,
    'fr.inria.built-in.Dot': conv_dot,
    'fr.inria.built-in.Viewer': conv_viewer,
    'fr.inria.built-in.Write': conv_write,
    'fr.inria.openfx.WriteOIIO': conv_write,
    'fr.inria.built-in.Input': conv_input,
    'fr.inria.built-in.Output': conv_output,
    'fr.inria.built-in.Group': conv_group,
    'fr.inria.LightWrap': conv_lightwrap,
}
Ctx.planes_handled = {'fr.inria.built-in.Read', 'fr.inria.openfx.ReadOIIO',
                      'fr.inria.built-in.Group', 'fr.inria.built-in.Input',
                      'fr.inria.built-in.Output', 'fr.inria.built-in.Dot'}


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
    with open(args.graph, encoding='utf-8') as f:
        graph = json.load(f)
    with open(args.effective, encoding='utf-8') as f:
        eff = json.load(f)
    width, height, par = ntpdump.project_format(args.ntp)
    if par != 1 and any(p in ('fr.inria.built-in.Roto', 'fr.inria.built-in.RotoPaint')
                        for p in plugins(graph)):
        sys.exit('pixel aspect ratio %s with Roto nodes: the Roto shapes are not scaled' % par)
    ctx = Ctx(graph, eff, args.project_dir, args.non_commercial, par=par,
              notes=NOTES.get(os.path.basename(args.ntp)))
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
            out.append(backdrop_text(n, v['gui'], NODE_WIDTH))
    out.append(layout(text, {n: v['gui'] for n, v in graph.items() if 'gui' in v},
                      {n: v['child_gui'] for n, v in graph.items() if 'child_gui' in v},
                      NODE_WIDTH))
    rel = os.path.relpath(os.path.realpath(args.project_dir), nk_dir)
    text = ''.join(out).replace('@PROJECT_DIR@', '@NK_DIR@/' + rel).replace(
        '@NK_DIR@', '[file dirname [value root.name]]')
    with open(args.nk, 'w', encoding='utf-8') as f:
        f.write(text)
    roto = {n: graph[n]['roto'] for n in nodes if 'roto' in graph[n]}
    with open(args.roto, 'w', encoding='utf-8') as f:
        json.dump(roto, f, indent=1)
    with open(args.tiles, 'w', encoding='utf-8') as f:
        json.dump(ctx.tiles, f, indent=1)
    with open(args.mapping, 'w', encoding='utf-8') as f:
        f.write(mapping_table(ctx, conv, order, 'Natron node'))
    # (node, plug-in ID) without a converter, (node, 'plug-in ID refused (reason)') refused by it
    for node, what in ctx.placeholders:
        print('PLACEHOLDER %s: %s (a NoOp)' % (
            node, what if ' ' in what else 'no conversion of %s' % what))
    # to read by hand: a non-zero default looks the same as a value set in the project
    for n, names in ctx.unread_all():
        print('UNREAD %s: %s' % (n, ', '.join(names)))


if __name__ == '__main__':
    main()
