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
              'skewOrder': [{'v': 0, 'option': 'XY'}], 'filter': [{'v': 3, 'option': 'cubic'}],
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

    def test_dirblur_by_major(self):
        # DirBlur 1 (Transform-based) has canonical translate and center; DirBlur 2 none
        for major, center in ((1, '{300 240}'), (2, '{320 240}')):
            ctx = transform_ctx(PAL_PAR, (320.0, 240.0))
            for d in (ctx.eff, ctx.graph):
                d['Transform1']['plugin'] = 'net.sf.openfx.DirBlur'
            ctx.graph['Transform1']['version'] = major
            with self.subTest(major=major):
                self.assertEqual(ctx.vec('Transform1', 'center', 2), center)

    def test_format_labels(self):
        self.assertEqual(ntpdump.format_from_label(' 960x540'), (960, 540, 1.0))
        self.assertEqual(ntpdump.format_from_label('PAL 720x576 1.07'), (720, 576, 1.07))
        self.assertEqual(ntpdump.format_from_label(' 960 x 540 1'), (960, 540, 1.0))


def param_ctx(params, graph_knobs=None, notes=None):
    """A context with one node N of the given effective parameters and saved knobs."""
    eff = {'N': {'plugin': 'net.sf.openfx.GradePlugin', 'params': params}}
    graph = {'N': {'plugin': 'net.sf.openfx.GradePlugin', 'knobs': graph_knobs or {}}}
    return make_nk.Ctx(graph, eff, '/nonexistent', notes=notes)


def mask_params(label):
    """The parameters of a node with its mask on, on the channel of the given label."""
    params = {'enableMask_Mask': [{'v': True}]}
    if label is not None:
        params['maskChannel_Mask'] = [{'v': 0, 'option': label}]
    return params


class NatronContextTest(unittest.TestCase):

    def test_mask_off(self):
        self.assertIsNone(param_ctx({'enableMask_Mask': [{'v': False}]}).mask('N'))
        self.assertIsNone(param_ctx({}).mask('N'))

    def test_mask_channel_by_option(self):
        self.assertEqual(param_ctx(mask_params('uk.co.thefoundry.OfxImagePlaneColour.R'))
                         .mask('N'), 'R')
        self.assertEqual(param_ctx(mask_params('Color.A')).mask('N'), 'A')
        self.assertEqual(param_ctx(mask_params('RGBA.G')).mask('N'), 'G')
        # no channel choice: the mask is the alpha
        self.assertEqual(param_ctx(mask_params(None)).mask('N'), 'A')

    def test_mask_channel_refused(self):
        for label in ('', 'Depth.Z', 'RenderLayer.DiffCol.R'):
            with self.subTest(label=label), self.assertRaises(nk.Refused):
                param_ctx(mask_params(label)).mask('N')

    def test_plane(self):
        ctx = param_ctx({'Source_channels': [{'v': 0, 'option': 'Color.RGBA'}],
                         'channels': [{'v': 1, 'option': 'RenderLayer.DiffCol'}]})
        self.assertIsNone(ctx.plane('N', 'Source'))
        self.assertEqual(ctx.plane('N', None), 'RenderLayer.DiffCol')
        self.assertIsNone(ctx.plane('N', 'A'))
        self.assertEqual(ctx.layer('RenderLayer.DiffCol'), 'RenderLayer_DiffCol')
        self.assertEqual(ctx.layer(None), 'rgba')

    def test_curves_key_types(self):
        saved = {'lut': {'curves': [[[0.0, 0.0, 4, 1.0, 1.0], [1.0, 1.0, 5, 0.0, 0.0]]]}}
        self.assertEqual(param_ctx({}, saved).curves('N', 'lut'),
                         [[(0.0, 0.0, 'cubic', 1.0, 1.0), (1.0, 1.0, 'horizontal', 0.0, 0.0)]])
        self.assertIsNone(param_ctx({}).curves('N', 'lut'))

    def test_notes_per_project(self):
        notes = make_nk.NOTES['Spaceship_Natron_20_fixed.ntp']
        self.assertEqual(param_ctx({}, notes=notes).note('TrackerPM4'), notes['TrackerPM4'])
        # another project's node of the same name gets no note
        self.assertIsNone(param_ctx({}).note('TrackerPM4'))

    def test_lightwrap_border_note(self):
        # the FG blur border's option IDs (CImgBlur's): the note is written for black, not nearest
        def rows(boundary):
            params = {'diffuse': [{'v': 15.0}, {'v': 15.0}], 'intensity': [{'v': 50.0}],
                      'fgblur': [{'v': 1.0}, {'v': 1.0}], 'bgblur': [{'v': 0.0}, {'v': 0.0}],
                      'saturation': [{'v': 1.0}], 'lumaTolerance': [{'v': 0.0}],
                      'highlightmerge': [{'v': 0, 'option': 'plus'}],
                      'onlyWrap': [{'v': False}], 'enableGlow': [{'v': False}],
                      'useConstant': [{'v': False}], 'disableLuma': [{'v': True}],
                      'fgblurBoundary': [{'v': 0 if boundary == 'black' else 1,
                                          'option': boundary}]}
            for name in ('Saturation', 'Contrast', 'Gamma', 'Gain'):
                params['ColorCorrect1Master' + name] = [{'v': 1.0}] * 4
            ctx = param_ctx(params)
            return ' '.join(make_nk.conv_lightwrap(ctx, 'N')[3])
        self.assertIn('FG blur border black', rows('black'))
        self.assertNotIn('FG blur border black', rows('nearest'))


def read_ctx(on_missing):
    """A context with one Read of a file that doesn't exist, on_missing its On Missing Frame."""
    params = {'filename': [{'v': '/nonexistent/plate.exr'}], 'firstFrame': [{'v': 1}],
              'lastFrame': [{'v': 10}], 'startingTime': [{'v': 1}],
              'ocioInputSpace': [{'v': 'linear'}], 'ocioOutputSpace': [{'v': 'linear'}],
              'filePremult': [{'v': 1, 'option': 'premult'}]}
    if on_missing is not None:
        params['onMissingFrame'] = [{'v': 0, 'option': on_missing}]
    eff = {'Read1': {'plugin': 'fr.inria.built-in.Read', 'params': params}}
    graph = {'Read1': {'plugin': 'fr.inria.built-in.Read', 'knobs': {}}}
    return make_nk.Ctx(graph, eff, '/nonexistent')


class NoImageInput:
    """Stands for OpenImageIO, which read_layers() imports: no file opens."""

    class ImageInput:

        @staticmethod
        def open(_path):
            return None


class ReadTest(unittest.TestCase):

    def setUp(self):
        saved = sys.modules.get('OpenImageIO')
        sys.modules['OpenImageIO'] = NoImageInput
        self.addCleanup(lambda: sys.modules.__setitem__('OpenImageIO', saved) if saved
                        else sys.modules.pop('OpenImageIO', None))

    def test_on_missing_frame(self):
        # Natron's On Missing Frame is the reference Read's on_error; the default is error
        for option, knob in (('nearest', '"nearest frame"'), ('error', 'error'),
                             ('black', 'black'), (None, 'error')):
            with self.subTest(option=option):
                ctx = read_ctx(option)
                cls, knobs = make_nk.conv_read(ctx, 'Read1')[:2]
                self.assertEqual(cls, 'Read')
                self.assertEqual(knobs['on_error'], knob)
                self.assertNotIn('onMissingFrame', ctx.unread('Read1'))

    def test_on_missing_frame_refused(self):
        # an option without a counterpart is refused, not converted to another one
        with self.assertRaisesRegex(nk.Refused, 'on missing frame checkerboard'):
            make_nk.conv_read(read_ctx('checkerboard'), 'Read1')

    def test_refused_read_is_placeholder(self):
        # a refusal of a Natron node's converter makes the node a placeholder, with the reason,
        # and the conversion goes on
        ctx = read_ctx('checkerboard')
        ctx.eff['Read1']['inputs'] = {}
        cls, knobs = nk.convert(ctx, 'Read1')[:2]
        self.assertEqual(cls, 'NoOp')
        self.assertIn('on missing frame checkerboard', knobs['label'])
        self.assertEqual(len(ctx.placeholders), 1)
        self.assertEqual(ctx.placeholders[0][0], 'Read1')
        self.assertIn('fr.inria.built-in.Read refused (', ctx.placeholders[0][1])


class UnreadTest(unittest.TestCase):

    def test_unread_in_groups(self):
        # the report names the parameters that no converter read, the groups' nodes included,
        # and leaves out those at zero and those of UNREAD_OK
        knobs = {'gain': {'dims': [{'v': 2.0}]}, 'offset': {'dims': [{'v': 0.0}]},
                 'label': {'dims': [{'v': 'x'}]}}
        grade = {'plugin': 'net.sf.openfx.GradePlugin', 'params': {}}
        graph = {'Group1': {'plugin': 'fr.inria.built-in.Group', 'knobs': {},
                            'children': {'Grade1': {'plugin': grade['plugin'],
                                                    'knobs': dict(knobs)},
                                         'Inner': {'plugin': 'fr.inria.built-in.Group',
                                                   'knobs': {},
                                                   'children': {'Grade2': {
                                                       'plugin': grade['plugin'],
                                                       'knobs': dict(knobs)}}}}},
                 'Grade3': {'plugin': grade['plugin'], 'knobs': dict(knobs)}}
        eff = {'Group1': {'plugin': 'fr.inria.built-in.Group', 'params': {},
                          'children': {'Grade1': dict(grade),
                                       'Inner': {'plugin': 'fr.inria.built-in.Group',
                                                 'params': {},
                                                 'children': {'Grade2': dict(grade)}}}},
               'Grade3': dict(grade)}
        ctx = make_nk.Ctx(graph, eff, '/nonexistent')
        sub = ctx.sub('Group1')
        sub.sub('Inner')
        sub.v('Grade1', 'gain')  # read by a converter: not reported
        self.assertEqual(ctx.unread_all(), [('Grade3', ['gain']), ('Group1.Inner.Grade2', ['gain'])])


if __name__ == '__main__':
    unittest.main()
