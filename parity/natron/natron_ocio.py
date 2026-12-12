#!/usr/bin/env python3
"""Writes the copy of Natron's OCIO configuration that the reference host reads.

The reference scripts use the configuration that Natron renders the projects with: the blender
configuration of OpenColorIO-Configs. This finds it (--config, else $OCIO, else the one bundled
with the Natron of --natron-renderer, Resources/OpenColorIO-Configs/blender/config.ocio in its
installation) and writes the copy that the reference host accepts with SupportExt's ref_ocio.py
(see SupportExt/parity/README.md): without the active_displays and active_views lines, which the
reference host's OCIO v2 rejects, and with an absolute search path.

Usage:
  natron_ocio.py [--config CONFIG] [--natron-renderer PATH] [--out FILE]

FILE defaults to ocio/config.ocio, where the reference scripts look for it (next to them).
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import supportext  # pylint: disable=wrong-import-position

supportext.add_to_path()
import ref_ocio  # pylint: disable=wrong-import-position

BUNDLED = os.path.join('Resources', 'OpenColorIO-Configs', 'blender', 'config.ocio')


def natron_config(config=None, natron_renderer=None):
    """Returns the OCIO configuration Natron uses: config, else $OCIO, else Natron's own.

    Args:
        config: an OCIO configuration file, or None.
        natron_renderer: the NatronRenderer of an installed Natron, or None.

    Raises:
        ValueError: no configuration is given or found.
    """
    config = config or os.environ.get('OCIO')
    if config:
        return config
    if natron_renderer:
        exe_dir = os.path.dirname(os.path.realpath(natron_renderer))
        # bin/ (Linux, Windows) or Contents/MacOS/ (macOS), next to Resources/
        bundled = os.path.join(exe_dir, os.pardir, BUNDLED)
        if os.path.exists(bundled):
            return os.path.normpath(bundled)
        raise ValueError('no %s next to %s: set OCIO' % (BUNDLED, natron_renderer))
    raise ValueError('set OCIO, or give the NatronRenderer of an installed Natron')


def main(argv=None):
    """Writes the copy of Natron's configuration as --out and prints its path."""
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--config', help='the OCIO configuration (default: $OCIO, else Natron\'s)')
    ap.add_argument('--natron-renderer', help='the NatronRenderer of an installed Natron')
    ap.add_argument('--out', default=os.path.join('ocio', 'config.ocio'),
                    help='the copy to write (default: ocio/config.ocio)')
    args = ap.parse_args(argv)
    try:
        src = natron_config(args.config, args.natron_renderer)
        # a missing file, and the forms ref_ocio does not rewrite (block or flow lists), are refused
        print(ref_ocio.write_reference_config(src, args.out))
    except (OSError, ValueError) as e:
        sys.exit('natron_ocio.py: %s' % e)


if __name__ == '__main__':
    main()
