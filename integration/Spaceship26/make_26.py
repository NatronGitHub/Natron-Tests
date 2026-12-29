# -*- coding: utf-8 -*-
"""Spaceship's 2.6 project, made by ../make_26_project.py (see README.md).

The source is ../Spaceship's conf2 project, kept unchanged there: its Switch1 shows NoiseCImg3 (the
final comp) on frames 1 to 10 and 31 to 33, and the outputs of intermediate nodes on frames 11 to
30, so that the one conf of the 2.6 project (frames 1 to 33) covers every node that the references
show. The 2.6 project reads its inputs from ../Spaceship/Sources, which runTests.sh unzips there.
"""

import os
import sys
import xml.etree.ElementTree as ET

SOURCE = '../Spaceship/Spaceship_Natron_20_fixed_switched.ntp'
OUTPUT = 'Spaceship_Natron_26.ntp'
REPORT = 'Spaceship_Natron_26-upgrade.md'

# (node, parameter, value, why): set after the upgrade, so that the upgraded node gives the
# output of the old one. Each one restores what the old node used, a default that changed with
# the node's new major (listed under "Defaults changed" in the upgrade report) or a value that
# the upgrade could not carry over; the first node where each change shows was found by
# rendering every node of the old and new projects (see README.md).
# "# upgrade-bug:" marks the adjustments that only work around the node upgrade: (1) a value at
# the old default gets the new default instead of being carried over; (2) a value whose type
# changed (Int to Double) is dropped; (3) the reconnection resets values (below); (5) a choice
# saved by Natron 2.0 as an index and a string loses its string (below). ((4) is in
# ../make_26_project.py.) They go once Natron's upgrade carries those values.
_COLOUR = 'A.uk.co.thefoundry.OfxImagePlaneColour.'
ADJUSTMENTS = (
    # upgrade-bug: (1)
    [(n, 'blackOutside', False, 'Crop 2: Black Outside is on by default, Crop 1 had none')
     for n in ('Crop3', 'Crop4', 'Crop5', 'Crop6', 'Crop7', 'Crop8', 'Crop9', 'Crop10', 'Crop11')]
    # upgrade-bug: (1)
    + [(n, 'downscaleFiltering', 'supersampling',
        'Transform and CornerPin 2 downscale with the exact filter by default, '
        'version 1 by supersampling')
       for n in ('Transform4', 'Transform5', 'T_Simul_Persp', 'Transform11', 'Transform12',
                 'Transform13', 'Transform14', 'Transform15', 'Transform16', 'Transform17',
                 'Transform19', 'Transform20', 'Transform21', 'Transform22', 'CornerPin4')]
    # upgrade-bug: (1)
    + [(n, 'clampBlack', True, 'ColorCorrect 3: Clamp Black is off by default, on in version 2')
       for n in ('ColorCorrect1', 'ColorCorrect7')]
    # upgrade-bug: (1)
    + [(n, 'NatronOfxParamProcessA', False, 'Blur 5 blurs alpha by default, version 3 did not')
       for n in ('Blur_Defocus', 'BlurCImg8', 'BlurRGB')]
    # upgrade-bug: (1)
    + [(n, 'filter', 'gaussian',
        'Blur 5 uses the FIR Gaussian by default, version 3 the IIR Gaussian')
       for n in ('BlurCImg20', 'BlurAlpha')]
    # upgrade-bug: (1)
    + [(n, p, v, 'ColorLookup 2 defaults: composed master curve, applied to alpha')
       for n in ('ColorLookup2', 'ColorLookup3')
       for p, v in (('masterCurveMode', 'standard'), ('masterOnAlpha', False))]
    # upgrade-bug: (1)
    + [(n, 'clampAlpha', False, 'Premult 3 clamps alpha by default, version 2 did not')
       for n in ('Premult14', 'Premult15')]
    # upgrade-bug: (1)
    + [(n, 'output' + c, _COLOUR + c, 'Shuffle 4 takes R, G, B from B by default, version 2 from A')
       for n in ('Shuffle6', 'Shuffle51') for c in 'RGB']
    # upgrade-bug: (1)
    + [('Radial11', 'falloff', 'quadratic',
        'Radial 3 has a smooth falloff by default, version 2 quadratic')]
    # upgrade-bug: (2)
    + [('DilateCImg1', 'size', (5.0, 5.0),
        'Dilate 3 has a fractional size (default 0); the integer size 5 of version 2 '
        'is not carried over')]
)

# upgrade-bug: (3) the upgrade reconnects the new node, and the first-connection handler of
# Transform and CornerPin (their hidden "changed" flags, absent from a Natron 2.0 project, are
# off) then recentres Transform's center, with a compensating translate key at the current frame,
# and resets CornerPin's from and to points; the color nodes (Grade, ColorLookup...) set their
# (Un)premult checkbox from the input's premultiplication (premultChanged).
# upgrade-bug: (5) Shuffle 2's outputA "B.a", saved by Natron 2.0 as an index and a string,
# becomes A.A in Shuffle 4. adjust() restores the values of the source project, read from its
# file.
RESTORE = {
    'center': ('Transform11', 'Transform12', 'Transform13', 'Transform14', 'Transform15',
               'Transform16', 'Transform17', 'Transform20', 'Transform21'),
    # the compensation of the recentring changes translate too: a key at the current frame when
    # translate is animated, its value when it isn't
    'translate': ('Transform11', 'Transform12', 'Transform13', 'Transform14', 'Transform15',
                  'Transform16', 'Transform17', 'Transform20', 'Transform21'),
    'from1': ('CornerPin4',), 'from2': ('CornerPin4',), 'from3': ('CornerPin4',),
    'from4': ('CornerPin4',), 'to1': ('CornerPin4',), 'to2': ('CornerPin4',),
    'to3': ('CornerPin4',), 'to4': ('CornerPin4',),
}
# set once the values are restored, so that loading the 2.6 project doesn't recentre them again
CHANGED_FLAGS = {'transformCenterChanged': RESTORE['center'], 'srcClipChanged': ('CornerPin4',)}
SHUFFLE_ALPHA_FROM_B = ('Shuffle6', 'Shuffle51')


def adjust(app, note):
    """Restores the values that the upgrade loses (upgrade-bug: (3) and (5) above)."""
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, os.path.join(here, '..', '..', 'parity', 'natron'))
    import ntpdump  # pylint: disable=import-outside-toplevel
    root = ET.parse(os.path.join(here, SOURCE)).getroot()
    old = {it.findtext('Plugin_script_name'): ntpdump.node(it)['knobs']
           for it in root.iter('item') if it.findtext('Plugin_id')}
    size = ntpdump.project_format(os.path.join(here, SOURCE))[:2]
    import NatronEngine  # pylint: disable=import-outside-toplevel
    kinds = NatronEngine.Natron.KeyframeTypeEnum
    # the interpolations of a saved keyframe, by number (Natron's KeyframeTypeEnum)
    interp = [kinds.eKeyframeTypeConstant, kinds.eKeyframeTypeLinear,
              kinds.eKeyframeTypeSmooth, kinds.eKeyframeTypeCatmullRom,
              kinds.eKeyframeTypeCubic, kinds.eKeyframeTypeHorizontal,
              kinds.eKeyframeTypeFree, kinds.eKeyframeTypeBroken]
    for param, nodes in sorted(RESTORE.items()):
        for n in nodes:
            p = app.getNode(n).getParam(param)
            if param not in old[n]:
                # not saved: the old node had its default, the same in both versions, a point
                # normalised to the project format (CornerPin's from and to)
                default = tuple(p.getDefaultValue(d) * size[d] for d in range(p.getNumDimensions()))
                p.set(*default)
                note(n, '%s reset to its default %r, as in the source project (upgrade-bug: (3))'
                     % (param, default))
                continue
            dims = old[n][param]['dims']
            for d, e in enumerate(dims):
                p.removeAnimation(d)
                keys = e.get('anim', ())
                for t, v, kind, _, _ in keys:
                    p.setValueAtTime(v, t, d)
                    p.setInterpolationAtTime(t, interp[kind], d)
                # the saved derivatives, which the old node renders with: a key set again gets
                # those that Natron computes for its interpolation, which differ at the ends
                for t, _, _, left, right in keys:
                    p.setDerivativesAtTime(t, left, right, d)
                if not e.get('anim'):
                    p.setValue(float(e['v']), d)
            note(n, '%s restored to the source project\'s %s (upgrade-bug: (3))'
                 % (param, 'curve' if any(e.get('anim') for e in dims) else 'value'))
    for flag, nodes in sorted(CHANGED_FLAGS.items()):
        for n in nodes:
            app.getNode(n).getParam(flag).setValue(True)
            note(n, '%s = True, so that the restored values are kept (upgrade-bug: (3))' % flag)
    # the (Un)premult checkbox: the source clip handler of the color nodes sets it from the input's
    # premultiplication on the upgrade's reconnection, unless premultChanged is set, which the old
    # nodes did not save
    for n in sorted(old):
        node = app.getNode(n)
        premult = node.getParam('premult') if node else None
        changed = node.getParam('premultChanged') if node else None
        if premult is None or changed is None or changed.getValue():
            continue
        was = old[n].get('premult', {'dims': [{'v': '0'}]})['dims'][0]['v'] == '1'
        if premult.getValue() != was:
            premult.setValue(was)
            changed.setValue(True)
            note(n, 'premult = %s, as in the source project, and premultChanged = True'
                 ' (upgrade-bug: (3))' % was)
    for n in SHUFFLE_ALPHA_FROM_B:
        p = app.getNode(n).getParam('outputA')
        p.setValue('B.uk.co.thefoundry.OfxImagePlaneColour.A')
        note(n, 'outputA = B.A, as Shuffle 2\'s "B.a" (upgrade-bug: (5))')
