# -*- coding: utf-8 -*-
"""BayMax's 2.6 project, made by ../make_26_project.py (see README.md).

The source is the project of ../BayMax/conf2: its SwitchMaster shows Reset_Alpha_to_1 (the final
comp) on frames 1 to 9 and 39 to 40, and the outputs of intermediate nodes on frames 10 to 38, so
that one conf of the 2.6 project (frames 1 to 40) covers every frame of the old confs. The 2.6
project reads its images from ../BayMax (the generator rewrites the paths).
"""

SOURCE = '../BayMax/Natron2_BayMaxProject_20_fixed_switched.ntp'
OUTPUT = 'Natron2_BayMaxProject_26.ntp'
REPORT = 'Natron2_BayMaxProject_26-upgrade.md'

# (nodes, [(parameter, value)], why): found by rendering every node in the old and new projects
# (../diff_projects.py) and following the first node that differs. Natron's node upgrade carries
# over the values that the old nodes had, their old defaults included; these entries undo the
# new behaviours of the upgraded plug-ins, where parameters allow it.
_ADJUSTED = [
    # Legacy parity: LensDistortion 3 and later distort over the format of Source, here
    # the attic picture's (5180x3452, through the merges' B inputs), unless Use RoD is checked;
    # version 2 distorted over the RoD of Source (openfx-misc Distortion.cpp, "version 3.0: use
    # format instead of rod"). LensDistortion 5's new Lens is Spherical by default, which ignores
    # the Asymmetric Distortion (0.2, 0.2) of this node, and its new Crop To Format crops the
    # RoD, which version 2 did not
    (('LensDistortion',), [('useRoD', True), ('lens', 'anamorphic'), ('cropToFormat', False)],
     'LensDistortion 5 distorts over the format of Source and ignores Asymmetric with a Spherical '
     'lens: distort over the RoD, as LensDistortion 2, with an Anamorphic lens and no crop'),
    # Legacy parity: with (Un)premult on, Grade 3 leaves alpha unprocessed and multiplies
    # the colour back by the input alpha (openfx-misc Grade.cpp, version 3.0), where Grade 2 also
    # graded alpha and multiplied the colour back by the graded alpha. These grades only multiply
    # (Multiply 0, and keyed from 1.3 to 0.6; gamma 1): with (Un)premult off, Grade 3 gives Grade 2's
    # alpha, and its colour where Multiply is 0 (RemoveUpperWindow); Relight_Badge's colour Multiply
    # is then squared (adjust())
    (('RemoveUpperWindow', 'Relight_Badge'), [('premult', False)],
     'Grade 3 leaves alpha unprocessed with (Un)premult on, Grade 2 graded it: the same output '
     'with (Un)premult off'),
    # Legacy parity: SeNoise 2 samples the noise on another plane than SeNoise 1
    # (openfx-io SeNoise.cpp: version 1 rotates by rotY * rotX, rotY with permuted axes, and
    # samples (x + 1, y + 1); version 2 rotates by Rx(-XRotate) Ry(-YRotate) and samples (x, y)).
    # The same plane, for the old X Rotate 27 and Y Rotate 27: X Rotate 117 and Y Rotate -27 give
    # the same third axis, the remaining turn about it is a Rotate of 90 degrees, and the
    # Translate moves the samples by the pixel that version 1 adds, about the Center (480, 270)
    # (solved in README.md)
    (('SeNoise1',), [('XRotate', 117.0), ('YRotate', -27.0), ('transformRotate', 90.0),
                     ('transformTranslate', (-751.0, 209.0))],
     'SeNoise 2 samples the noise on another plane: the same plane as SeNoise 1 with X Rotate 27, '
     'Y Rotate 27'),
    # Legacy parity: GodRays 2 makes the colours of its 2^Steps images geometric from
    # From Color to To Color (openfx-misc LightUtils::geometricColor), where GodRays 1 took a power mean of
    # them in the Gamma space (GodRays.cpp, godRaysColorV1). The geometric colours that fit GodRays 1's
    # for From 3, To (0, 0, 0, 1) and Gamma 2.0688 (least squares over the 32 images, with the same mean
    # colour): From 3.0058 and To 0.0596 in R, G and B, From 3.1046 and To 1.1983 in alpha, with Gamma 1
    # (which only sets the floor of the colours, 0.001, below these)
    (('GodRays1',), [('fromColor', (3.0058, 3.0058, 3.0058, 3.1046)),
                     ('toColor', (0.0596, 0.0596, 0.0596, 1.1983)), ('gamma', (1., 1., 1., 1.))],
     'GodRays 2 interpolates the colours geometrically, GodRays 1 by a power mean: the geometric '
     'colours closest to the old ones'),
    # Legacy parity: Radial 3 computes the Softness at the pixel centre, Radial 2
    # at the pixel corner nearest to the centre, half a pixel closer on each axis, which no ellipse
    # gives exactly. An ellipse 0.4 pixel wider on each side and 0.6 pixel taller, with a Softness of
    # 0.998, is the closest one found (simulated on every pixel of the format: max 0.00078, mean
    # 0.00017, against 0.0042 and 0.0014 unchanged)
    (('Radial',), [('bottomLeft', (-0.4, -0.6)), ('size', (960.8, 541.2)), ('softness', 0.998)],
     'Radial 3 computes the Softness at the pixel centre, Radial 2 at the corner nearest to the '
     'centre: the closest ellipse, slightly larger'),
]

ADJUSTMENTS = [(node, param, value, why)
               for nodes, params, why in _ADJUSTED
               for node in nodes
               for param, value in params]


def adjust(app, note):
    """Squares Relight_Badge's colour Multiply (see below)."""
    # Legacy parity: Relight_Badge's input has an alpha of 4.6 under its mask.
    # Grade 2, with (Un)premult on and A processed, divided the colour by that alpha and multiplied it
    # back by the graded alpha (SupportExt ofxsMaskMix.h, ePremultRuleLegacy), so the colour came out
    # multiplied by Multiply squared, and the alpha by Multiply. With (Un)premult off (above), Grade 3
    # gives the same where the colour's Multiply is the square of the alpha's (Multiply is animated)
    p = app.getNode('Relight_Badge').getParam('multiply')
    for d in range(3):
        if not p.setExpression('thisParam.getValueAtTime(frame, 3) ** 2', False, d):
            raise ValueError('Relight_Badge: cannot set the expression of multiply')
    note('Relight_Badge', 'multiply R, G, B = the square of multiply A, as Grade 2 with (Un)premult '
         'gave on an alpha above 0 (legacy parity)')
