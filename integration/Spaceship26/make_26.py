# -*- coding: utf-8 -*-
"""Spaceship's 2.6 project, made by ../make_26_project.py (see README.md).

The source is ../Spaceship's conf2 project, kept unchanged there: its Switch1 shows NoiseCImg3 (the
final comp) on frames 1 to 10 and 31 to 33, and the outputs of intermediate nodes on frames 11 to
30, so that the one conf of the 2.6 project (frames 1 to 33) covers every node that the references
show. The 2.6 project reads its inputs from ../Spaceship/Sources, which runTests.sh unzips there.
"""

SOURCE = '../Spaceship/Spaceship_Natron_20_fixed_switched.ntp'
OUTPUT = 'Spaceship_Natron_26.ntp'
REPORT = 'Spaceship_Natron_26-upgrade.md'

# (node, parameter, value, why): set after the upgrade, so that the upgraded node gives the
# output of the old one, or comes as close to it as its parameters allow. Natron's node upgrade
# carries over the values that the old nodes had, their old defaults included; these entries
# undo the new behaviours of the upgraded plug-ins. The first node where each change shows was
# found by rendering every node of the old and new projects (see README.md).
ADJUSTMENTS = (
    # Legacy parity: Radial 3 computes the Softness at the pixel centre, Radial 2 at the pixel
    # corner nearest to the centre, half a pixel closer on each axis. The closest ellipse is 0.7
    # pixel wider on each side and 0.78 pixel taller, with a Softness of 0.2997 (simulated on every
    # pixel of the format: max 1e-4, against 0.0084 unchanged)
    [('Radial11', 'bottomLeft', (-200.7, -200.78), 'Radial 3: the Softness at the pixel centre; '
      'the closest ellipse to Radial 2\'s'),
     ('Radial11', 'size', (1361.4, 941.56), 'Radial 3: the Softness at the pixel centre; '
      'the closest ellipse to Radial 2\'s'),
     ('Radial11', 'softness', 0.2997, 'Radial 3: the Softness at the pixel centre; '
      'the closest ellipse to Radial 2\'s')]
    # Legacy parity: the B input of these Merges is opaque (alpha 1). With Alpha masking (the plus
    # Merges Merge40 and Merge401), Merge 3's alpha is max(a, b) where A's alpha is above 1 (up to
    # 1.96 here), and Merge 3's soft-light (Merge45) gives 2ab + b^2 (1 - ab), 2 for two opaque
    # inputs; Merge 1 gave a + b - ab and the W3C soft-light, both 1 where b = 1. With the output
    # alpha unchecked, the output alpha is B's, 1, as before; the colours are unchanged. (Merge 3's
    # colours of plus with Alpha masking are A + B, as before; its soft-light colours stay, see
    # README.md)
    + [(n, 'OutputChannelsA', False, 'Merge 3 changes the alpha where A\'s alpha is above 1 '
        '(Alpha masking) or in soft-light; B is opaque: B\'s alpha, as Merge 1 gave')
       for n in ('Merge40', 'Merge401', 'Merge45')]
)
