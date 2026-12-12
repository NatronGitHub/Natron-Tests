#!/usr/bin/env python3
"""Compares Natron2_BayMaxProject_20_fixed.ntp with its reference-host version, node by node.

Usage:
  OFX_PLUGIN_PATH=... OCIO=.../blender/config.ocio \\
      python3 diff_baymax.py --natron-renderer PATH --work /tmp/DIR [--frames 1-9]

See README.md; the work is done by ../../../parity/natron/node_diff.py.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(PROJECT_DIR)), 'parity', 'natron'))

import node_diff  # pylint: disable=wrong-import-position


def main():
    # the free non-commercial edition of the reference host
    sys.argv[1:1] = [
        '--non-commercial',
        '--project-dir', PROJECT_DIR,
        '--ntp', os.path.join(PROJECT_DIR, 'Natron2_BayMaxProject_20_fixed.ntp'),
        '--nk', os.path.join(HERE, 'BayMax_reference.nk'),
        '--nknc', os.path.join(HERE, 'BayMax_reference.nknc'),
        '--roto', os.path.join(HERE, 'BayMax_reference_roto.json'),
        '--tiles', os.path.join(HERE, 'BayMax_reference_tiles.json'),
        '--mapping', os.path.join(HERE, 'MAPPING.md'),
        '--idiff-nodes', 'FinalCrop,Reset_Alpha_to_1',
    ]
    node_diff.main()


if __name__ == '__main__':
    main()
