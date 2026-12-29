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
# (../diff_projects.py) and following the first node that differs. The entries tagged
# "upgrade-bug: (1)" set a value that the upgrade should have carried over: the old node's value,
# equal to the old version's default, which the upgrade replaced by the new version's default.
# They go when Natron's upgrade carries such values over.
_A = 'A.uk.co.thefoundry.OfxImagePlaneColour.'
_ADJUSTED = [
    # upgrade-bug: (1) Shuffle 4 copies its outputs from B by default, Shuffle 2 from A; these
    # nodes have only A
    (('Shuffle1', 'Shuffle_CopyAlpha', 'Reset_Alpha_to_1'),
     [('outputR', _A + 'R'), ('outputG', _A + 'G'), ('outputB', _A + 'B')],
     'Shuffle 4 takes its outputs from B by default, Shuffle 2 from A, the only input connected'),
    # The next three: only needed with the outputR entry above. Shuffle 4 sets outputG, outputB
    # and outputA from the same input when outputR is set: outputA is set again to the old
    # node's value (the upgrade had carried it over)
    # upgrade-bug: (1)
    (('Shuffle1',), [('outputA', '0')], 'setting outputR to A also set outputA to A.A'),
    # upgrade-bug: (1)
    (('Shuffle_CopyAlpha',), [('outputA', 'A.Composite.Combined.A')],
     'setting outputR to A also set outputA to A.A'),
    # upgrade-bug: (1)
    (('Reset_Alpha_to_1',), [('outputA', '1')], 'setting outputR to A also set outputA to A.A'),
    # upgrade-bug: (1)
    (('Transform1', 'Transform', 'CamMove', 'Transform2'),
     [('downscaleFiltering', 'supersampling')],
     'Transform 2 filters a downscale exactly by default, Transform 1 by supersampling'),
    # upgrade-bug: (1)
    (('Crop2', 'CropGodRays', 'CropLens', 'FinalCrop', 'Crop3'), [('blackOutside', False)],
     'Crop 2 adds a black border by default, Crop 1 did not'),
    # upgrade-bug: (1) (Radial 3 also computes the Softness at the pixel centre, which no
    # parameter undoes)
    (('Radial',), [('falloff', 'quadratic')],
     'Radial 3 has a smooth falloff by default, Radial 2 a quadratic one'),
    # upgrade-bug: (1)
    (('GodRays1',), [('black_outside', False)],
     'GodRays 2 adds a black border by default, GodRays 1 did not'),
    # upgrade-bug: (1)
    (('Blur5', 'Blur_Uniform', 'Blur_Streaks', 'BlurWholeImage', 'Blur1'), [('filter', 'gaussian')],
     'BlurCImg 5 uses the FIR Gaussian filter by default, BlurCImg 3 the recursive Gaussian'),
    # upgrade-bug: (1)
    (('HSVTool1',), [('clampBlack', True)],
     'HSVTool 2 does not clamp negative values by default, HSVTool 1 did'),
    # upgrade-bug: (1)
    (('LensDistortion',), [('direction', 'Distort')],
     'LensDistortion 5 undistorts by default, LensDistortion 2 distorted'),
    # upgrade-bug: (1)
    (('Multiply_Dust_Intensity',), [('NatronOfxParamProcessA', False)],
     'Multiply 3 also multiplies alpha by default, Multiply 2 did not'),
    # Not an upgrade bug: LensDistortion 3 and later distort over the format of Source, here
    # the attic picture's (5180x3452, through the merges' B inputs), unless Use RoD is checked;
    # version 2 distorted over the RoD of Source (openfx-misc Distortion.cpp, "version 3.0: use
    # format instead of rod"). LensDistortion 5's new Lens is Spherical by default, which ignores
    # the Asymmetric Distortion (0.2, 0.2) of this node, and its new Crop To Format crops the
    # RoD, which version 2 did not
    (('LensDistortion',), [('useRoD', True), ('lens', 'anamorphic'), ('cropToFormat', False)],
     'LensDistortion 5 distorts over the format of Source and ignores Asymmetric with a Spherical '
     'lens: distort over the RoD, as LensDistortion 2, with an Anamorphic lens and no crop'),
    # Not an upgrade bug: with (Un)premult on, Grade 3 leaves alpha unprocessed and multiplies
    # the colour back by the input alpha (openfx-misc Grade.cpp, version 3.0), where Grade 2 also
    # graded alpha. These grades multiply the colour by a constant (0 and 0.6, gamma 1 or
    # Multiply 0), which commutes with (un)premultiplying: with (Un)premult off, Grade 3 grades
    # the colour as Grade 2 did with it on, and the alpha too
    (('RemoveUpperWindow', 'Relight_Badge'), [('premult', False)],
     'Grade 3 leaves alpha unprocessed with (Un)premult on, Grade 2 graded it: the same output '
     'with (Un)premult off'),
    # Not an upgrade bug: SeNoise 2 samples the noise on another plane than SeNoise 1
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
]

ADJUSTMENTS = [(node, param, value, why)
               for nodes, params, why in _ADJUSTED
               for node in nodes
               for param, value in params]
