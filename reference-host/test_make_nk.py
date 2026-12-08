"""Unit checks of make_nk.py on synthetic nodes: python3 -m unittest test_make_nk."""

import unittest

import make_nk

PAL_PAR = 16 / 15


def transform_ctx(par, center, translate=(0.0, 0.0)):
    """A context with one Natron Transform at the given center and translate."""
    params = {'translate': [{'v': translate[0]}, {'v': translate[1]}],
              'center': [{'v': center[0]}, {'v': center[1]}],
              'scale': [{'v': 1.0}, {'v': 1.0}], 'rotate': [{'v': 0.0}],
              'skewX': [{'v': 0.0}], 'skewY': [{'v': 0.0}]}
    eff = {'Transform1': {'plugin': 'net.sf.openfx.TransformPlugin', 'params': params}}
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
        # a parameter at its Natron default (not saved in the project) is still converted
        ctx = transform_ctx(PAL_PAR, (320.0, 240.0))
        self.assertEqual(ctx.v('Transform1', 'center', 0), 300.0)

    def test_square_pixels_unchanged(self):
        ctx = transform_ctx(1.0, (320.0, 240.0))
        self.assertEqual(ctx.vec('Transform1', 'center', 2), '{320 240}')


if __name__ == '__main__':
    unittest.main()
