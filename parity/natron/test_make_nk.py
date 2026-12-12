"""Unit checks of make_nk.py on synthetic nodes: python3 -I test_make_nk.py.

The checks of the Natron layer: Natron's context (make_nk.Ctx) and its project format. The
converters' own checks are SupportExt's parity/test_nk.py.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_nk  # pylint: disable=wrong-import-position
import ntpdump  # pylint: disable=wrong-import-position
import nk  # pylint: disable=wrong-import-position  # SupportExt, on sys.path through make_nk

PAL_PAR = 16 / 15


def transform_ctx(par, center, translate=(0.0, 0.0)):
    """A context with one Natron Transform at the given center and translate."""
    params = {'translate': [{'v': translate[0]}, {'v': translate[1]}],
              'center': [{'v': center[0]}, {'v': center[1]}],
              'scale': [{'v': 1.0}, {'v': 1.0}], 'rotate': [{'v': 0.0}],
              'skewX': [{'v': 0.0}], 'skewY': [{'v': 0.0}],
              'skewOrder': [{'v': 0, 'option': 'XY'}], 'filter': [{'v': 0, 'option': 'Cubic'}],
              'clamp': [{'v': False}], 'invert': [{'v': False}], 'motionBlur': [{'v': 0.0}],
              'transformAmount': [{'v': 1.0}]}
    eff = {'Transform1': {'plugin': 'net.sf.openfx.TransformPlugin', 'params': params}}
    # nothing saved: every value is Natron's default
    graph = {'Transform1': {'plugin': 'net.sf.openfx.TransformPlugin', 'knobs': {}}}
    return make_nk.Ctx(graph, eff, '/nonexistent', par=par)


class CanonicalXYTest(unittest.TestCase):

    def test_pal_center_x_in_pixels(self):
        # 320 canonical is 300 pixels at PAR 16/15; y and the non-position values unchanged
        ctx = transform_ctx(PAL_PAR, (320.0, 240.0), (16.0, 8.0))
        self.assertEqual(ctx.vec('Transform1', 'center', 2), '{300 240}')
        self.assertEqual(ctx.vec('Transform1', 'translate', 2), '{15 8}')
        self.assertEqual(ctx.vec('Transform1', 'scale', 2), '1')

    def test_pal_default_written(self):
        # the Transform converter writes the center although the project saves no value
        ctx = transform_ctx(PAL_PAR, (320.0, 240.0))
        knobs = nk.conv_transform(ctx, 'Transform1')[1]
        self.assertEqual(knobs['center'], '{300 240}')

    def test_square_pixels_unchanged(self):
        ctx = transform_ctx(1.0, (320.0, 240.0))
        self.assertEqual(ctx.vec('Transform1', 'center', 2), '{320 240}')

    def test_table_exact_downscale(self):
        # scale 0.5: an offset of 1/64 pixel is half a table entry, not on the table
        ctx = transform_ctx(1.0, (0.0, 0.0), (0.2421875, 0.0))
        ctx.eff['Transform1']['params']['scale'] = [{'v': 0.5}, {'v': 0.5}]
        self.assertFalse(nk.table_exact(ctx, 'Transform1'))
        ctx.eff['Transform1']['params']['translate'] = [{'v': 0.0}, {'v': 0.0}]
        self.assertTrue(nk.table_exact(ctx, 'Transform1'))

    def test_format_labels(self):
        self.assertEqual(ntpdump.format_from_label(' 960x540'), (960, 540, 1.0))
        self.assertEqual(ntpdump.format_from_label('PAL 720x576 1.07'), (720, 576, 1.07))
        self.assertEqual(ntpdump.format_from_label(' 960 x 540 1'), (960, 540, 1.0))


if __name__ == '__main__':
    unittest.main()
