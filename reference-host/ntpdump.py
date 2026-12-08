"""Dump a Natron .ntp project (boost XML) to JSON: nodes, inputs, knobs."""
import json
import re
import sys
import xml.etree.ElementTree as ET


def knob_dims(k):
    dims = []
    for d in k.findall('item'):
        e = {}
        v = d.findtext('Value')
        if v is not None:
            e['v'] = v
        if d.findtext('HasAnimation') == '1':
            e['anim'] = keys(d.find('Curve/KeyFrameSet'))
        ex = d.findtext('Expression')
        if ex:
            e['expr'] = ex
        if d.findtext('HasMaster') == '1':
            e['master'] = [d.findtext('MasterDimension'), d.findtext('MasterNodeName'),
                           d.findtext('MasterKnobName')]
        dims.append(e)
    return dims


def keys(kfs):
    if kfs is None:
        return []
    return [(float(kf.findtext('Time')), float(kf.findtext('Value')),
             int(kf.findtext('InterpolationMethod')), float(kf.findtext('LeftDerivative')),
             float(kf.findtext('RightDerivative'))) for kf in kfs.findall('item')]


def point(p):
    out = {}
    for c in ('X', 'Y', 'Left_X', 'Left_Y', 'Right_X', 'Right_Y'):
        a = p.find(c + '_animation/KeyFrameSet')
        out[c] = keys(a) if a is not None and a.findtext('count') != '0' else float(p.findtext(c))
    return out


def roto_item(it):
    d = {}
    ri = it.find('.//RotoItemSerialization')
    d['name'] = ri.findtext('Name')
    d['params'] = {}
    rdi = it.find('RotoDrawableItemSerialization')
    if rdi is not None:
        for k in rdi.findall('Item'):
            d['params'][k.findtext('Name')] = {'dims': knob_dims(k),
                                               'choice': k.findtext('ChoiceLabel')}
    d['cps'] = [point(p) for p in it.findall('CP')]
    d['fps'] = [point(p) for p in it.findall('FP')]
    d['closed'] = it.findtext('Closed')
    d['tags'] = sorted(set(c.tag for c in it))
    return d


def roto(rc):
    items = []
    for layer in rc.iter('BaseLayer'):
        for it in layer.findall('Item'):
            items.append(roto_item(it))
    return items


def node(n):
    out = {'plugin': n.findtext('Plugin_id'), 'label': n.findtext('Plugin_label'),
           'version': int(n.findtext('Plugin_major_version') or 1), 'knobs': {}, 'inputs': {}}
    for k in n.findall('item'):
        name = k.findtext('Name')
        if name is None:
            continue
        ent = {'type': k.findtext('Type'), 'dims': knob_dims(k)}
        cl = k.findtext('ChoiceLabel')
        if cl:
            ent['choice'] = cl
        sa = k.find('StringsAnimation')
        if sa is not None and sa.findtext('count') not in (None, '0'):
            firsts = [x.text for x in sa.iter('first')]
            seconds = [x.text for x in sa.iter('second')]
            ent['strings'] = list(zip(firsts, seconds))
        pc = k.find('ParametricCurves')
        if pc is not None:
            ent['curves'] = [keys(c.find('KeyFrameSet')) for c in pc.findall('item')]
        out['knobs'][name] = ent
    im = n.find('Inputs_map')
    if im is not None:
        for it in im.findall('item'):
            out['inputs'][it.findtext('first')] = it.findtext('second')
    rc = n.find('RotoContext')
    if rc is not None:
        out['roto'] = roto(rc)
    ch = n.find('Children')
    if ch is not None and len(ch):
        out['children'] = {c.findtext('Plugin_script_name'): node(c) for c in ch.iter('item')
                           if c.findtext('Plugin_id')}
    return out


def node_gui(items, out):
    """{'Group.Child': {x, y, w, h, color}} from the project's NodesGui items (y points down)."""
    for it in items:
        name = it.findtext('Name')
        if name is None or it.findtext('X_position') is None:
            continue
        out[name] = {'x': float(it.findtext('X_position')), 'y': float(it.findtext('Y_position')),
                     'w': float(it.findtext('Width')), 'h': float(it.findtext('Height')),
                     'color': [float(it.findtext(c)) for c in 'rgb']}
        node_gui(it.findall('item'), out)


def attach_gui(nodes, gui, prefix=''):
    for name, n in nodes.items():
        if prefix + name in gui:
            n['gui'] = gui[prefix + name]
        if 'children' in n:
            attach_gui(n['children'], gui, prefix + name + '.')


def format_from_label(label):
    """(width, height, pixel aspect ratio) from a Natron format label: "[name ]WxH[ PAR]".

    Natron reads the project format from this label too (old labels have spaces around x).
    """
    m = re.search(r'(\d+)\s*x\s*(\d+)(?:\s+([0-9.]+))?\s*$', label)
    if not m:
        raise ValueError('format label %r' % label)
    return int(m.group(1)), int(m.group(2)), float(m.group(3) or 1)


def project_format(path):
    """The project output format of the .ntp, as format_from_label.

    Natron (Project::getProjectDefaultFormat) reads it from the choice label; without one (older
    projects) it takes the choice index in its built-in formats, then the project's additional
    ones, but the built-in list has grown since: the index is not reliable, so it is refused.
    """
    for it in ET.parse(path).getroot().find('Project').findall('item'):
        if it.findtext('Name') == 'outputFormat':
            label = it.findtext('ChoiceLabel')
            if not label:
                raise ValueError('%s: the output format has no label (an older project): resave '
                                 'it with a recent Natron' % path)
            return format_from_label(label)
    raise ValueError('no output format in %s' % path)


def main(path):
    root = ET.parse(path).getroot()
    nc = root.find('Project/NodesCollection')
    nodes = {n.findtext('Plugin_script_name'): node(n) for n in nc.findall('item')}
    gui = {}
    ng = root.find('ProjectGui/NodesGui')
    if ng is not None:
        node_gui(ng.findall('item'), gui)
    attach_gui(nodes, gui)
    # PyPlug children are not in the project's node list: keep their positions under the group
    for name, g in gui.items():
        if '.' in name and name.split('.', 1)[0] in nodes:
            top = nodes[name.split('.', 1)[0]]
            top.setdefault('child_gui', {})[name.split('.', 1)[1]] = g
    json.dump(nodes, sys.stdout, indent=1)


if __name__ == '__main__':
    main(sys.argv[1])
