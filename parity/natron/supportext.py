"""Finds the Natron-independent parity tools in this repository's SupportExt submodule.

nk.py, refhost_diff.py, make_tiles.py, TiledRead.gizmo, ref_ocio.py and noise_quantiles.py are in
openfx-supportext's parity/ directory, which Natron-Tests has as its SupportExt submodule
(SupportExt/parity/ from the repository root). Natron-Tests depends on SupportExt, never the
reverse.
"""

import os
import sys

TOOLS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir,
                                      os.pardir, 'SupportExt', 'parity'))


def add_to_path():
    """Puts SupportExt's parity/ directory on sys.path; exits when the submodule is missing.

    Returns:
        The directory, which also holds TiledRead.gizmo.
    """
    # nk.py and refhost_diff.py are missing from a checkout older than the pinned commit
    if not all(os.path.isfile(os.path.join(TOOLS, f)) for f in ('nk.py', 'refhost_diff.py')):
        sys.exit('%s not found or too old: run git submodule update --init SupportExt' % TOOLS)
    if TOOLS not in sys.path:
        sys.path.insert(1, TOOLS)
    return TOOLS
