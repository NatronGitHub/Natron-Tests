"""Unit checks of make_nk.py on synthetic nodes: python3 -I test_make_nk.py."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_nk  # pylint: disable=wrong-import-position
import ntpdump  # pylint: disable=wrong-import-position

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
        knobs = make_nk.conv_transform(ctx, 'Transform1')[1]
        self.assertEqual(knobs['center'], '{300 240}')

    def test_square_pixels_unchanged(self):
        ctx = transform_ctx(1.0, (320.0, 240.0))
        self.assertEqual(ctx.vec('Transform1', 'center', 2), '{320 240}')

    def test_table_exact_downscale(self):
        # scale 0.5: an offset of 1/64 pixel is half a table entry, not on the table
        ctx = transform_ctx(1.0, (0.0, 0.0), (0.2421875, 0.0))
        ctx.eff['Transform1']['params']['scale'] = [{'v': 0.5}, {'v': 0.5}]
        self.assertFalse(make_nk.table_exact(ctx, 'Transform1'))
        ctx.eff['Transform1']['params']['translate'] = [{'v': 0.0}, {'v': 0.0}]
        self.assertTrue(make_nk.table_exact(ctx, 'Transform1'))

    def test_format_labels(self):
        self.assertEqual(ntpdump.format_from_label(' 960x540'), (960, 540, 1.0))
        self.assertEqual(ntpdump.format_from_label('PAL 720x576 1.07'), (720, 576, 1.07))
        self.assertEqual(ntpdump.format_from_label(' 960 x 540 1'), (960, 540, 1.0))


def curve_keys(curve):
    """The (x, y) keys of a '{curve L x.. y ..}' lookup curve."""
    tokens = curve.strip('{}').split()[2:]
    return [(float(tokens[i][1:]), float(tokens[i + 1])) for i in range(0, len(tokens), 2)]


class QuantileCurveTest(unittest.TestCase):

    def test_identity(self):
        q = [0.1, 0.3, 0.5, 0.7, 0.9]
        for x, y in curve_keys(make_nk.quantile_curve(q, q)):
            self.assertAlmostEqual(x, y, places=5)

    def test_monotone(self):
        for ref, natron in make_nk.SENOISE_QUANTILES.values():
            keys = curve_keys(make_nk.quantile_curve(ref, natron))
            self.assertTrue(all(b[0] > a[0] and b[1] >= a[1] for a, b in zip(keys, keys[1:])))
            # the end keys continue the end segments
            self.assertLess(keys[0][0], ref[0] - 9)
            self.assertGreater(keys[-1][0], ref[-1] + 9)

    def test_not_increasing_refused(self):
        with self.assertRaises(ValueError):
            make_nk.quantile_curve([0.1, 0.1, 0.5], [0.2, 0.3, 0.4])


def senoise_ctx(rotate):
    """A context with one SeNoise at BayMax's fBm parameters and the given X/Y Rotate."""
    def v(val):
        return [{'v': val}]
    params = {'noiseType': [{'v': 0, 'option': 'fbm'}], 'noiseColored': v(False),
              'noiseSize': [{'v': 9.0}, {'v': 9.0}], 'noiseZ': v(0.0), 'fbmOctaves': v(10),
              'fbmGain': v(0.32), 'fbmLacunarity': v(2.0), 'XRotate': v(rotate),
              'YRotate': v(rotate), 'transformTranslate': [{'v': 0.0}, {'v': 0.0}],
              'transformRotate': v(0.0), 'transformScale': [{'v': 1.0}, {'v': 1.0}],
              'transformCenter': [{'v': 0.0}, {'v': 0.0}]}
    eff = {'SeNoise1': {'plugin': 'net.sf.openfx.SeNoise', 'params': params, 'inputs': {}}}
    graph = {'SeNoise1': {'plugin': 'net.sf.openfx.SeNoise', 'knobs': {}}}
    return make_nk.Ctx(graph, eff, '/nonexistent')


class SeNoiseTest(unittest.TestCase):
    """The histogram table is used only at the parameters it was measured at."""

    def classes(self, rotate):
        group = make_nk.conv_senoise(senoise_ctx(rotate), 'SeNoise1')[1]['_g']
        return [cls for _, cls, _, _ in group.nodes]

    def test_measured_rotation_uses_the_table(self):
        self.assertEqual(self.classes(27.0), ['Noise', 'ColorLookup'])

    def test_other_rotation_keeps_the_grade(self):
        self.assertEqual(self.classes(45.0), ['Noise', 'Grade'])


if __name__ == '__main__':
    unittest.main()
