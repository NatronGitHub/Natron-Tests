"""Unit checks of node_diff.py's project copy: python3 -I test_node_diff.py."""

import argparse
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import node_diff  # pylint: disable=wrong-import-position


def tree(top):
    """{path: (kind, link target)} of every entry under top: a snapshot of the source tree."""
    out = {}
    for d, dirs, files in os.walk(top):
        for e in dirs + files:
            p = os.path.join(d, e)
            out[os.path.relpath(p, top)] = ('link', os.readlink(p)) if os.path.islink(p) else (
                'dir' if os.path.isdir(p) else 'file', None)
    return out


class NatronProjectTest(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # integration/New reads its own plate and Old's ([Project]/../Old/), as BayMax26 reads
        # BayMax's; Old reads only its own, as BayMax does
        self.top = os.path.join(tmp.name, 'integration')
        for d in ('New', 'Old', 'Other'):
            os.makedirs(os.path.join(self.top, d, 'plate'))
            with open(os.path.join(self.top, d, 'reference1.jpg'), 'w', encoding='utf-8') as f:
                f.write(d)
        self.ntp = {}
        for d, text in (('New', '<File>[Project]/plate/a.exr</File>\n'
                                '<File>[Project]/../Old/plate/b.exr</File>\n'
                                '<File>[Project]/../../x/c.exr</File>\n'),
                        ('Old', '<File>[Project]/plate/a.exr</File>\n')):
            self.ntp[d] = os.path.join(self.top, d, 'p.ntp')
            with open(self.ntp[d], 'w', encoding='utf-8') as f:
                f.write(text)
        self.work = os.path.join(tmp.name, 'work')

    def copy(self, project, batch=0):
        return node_diff.natron_project(argparse.Namespace(ntp=self.ntp[project], work=self.work),
                                        batch)

    def check_resolves(self, copy, project, paths):
        for path in paths:
            with self.subTest(project=project, path=path):
                self.assertEqual(os.path.realpath(os.path.join(os.path.dirname(copy), path)),
                                 os.path.realpath(os.path.join(self.top, project, path)))

    def test_inputs_of_the_project_and_next_to_it(self):
        copy = self.copy('New')
        self.assertEqual(os.path.basename(copy), 'probes0.ntp')
        self.check_resolves(copy, 'New', ('plate', 'reference1.jpg',
                                          os.path.join('..', 'Old', 'plate')))
        project = os.path.dirname(copy)
        # the directories that the project doesn't read are not linked, nor is [Project]/../../
        self.assertFalse(os.path.lexists(os.path.join(project, '..', 'Other')))
        self.assertFalse(os.path.islink(os.path.dirname(project)))
        # a second batch replaces the links
        self.assertEqual(self.copy('New', 1), os.path.join(project, 'probes1.ntp'))

    def test_two_projects_in_one_work_directory(self):
        # in either order, each project gets its own copy, and the source tree is unchanged
        before = tree(self.top)
        for order in (('New', 'Old'), ('Old', 'New')):
            with self.subTest(order=order):
                for project in order:
                    copy = self.copy(project)
                    self.check_resolves(copy, project, ('plate', 'reference1.jpg'))
                self.check_resolves(self.copy('New'), 'New', (os.path.join('..', 'Old', 'plate'),))
                self.assertEqual(tree(self.top), before)


if __name__ == '__main__':
    unittest.main()
