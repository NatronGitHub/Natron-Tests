#!/bin/bash
# Runs openfx-arena's Natron tests (see README.md): headless_*.py with NatronRenderer -t, on the plug-in
# Arena.ofx.bundle, each test with its work directory in ARENA_TEST_OUT.
# Usage: run_tests.sh [test.py ...]   (default: every headless_*.py of functional/ and regression/)
# The environment, the results and the exit status: see ../run_headless_suite.sh, which openfx-io's
# and openfx-arena's suites share.
exec bash "$(dirname "$0")/../run_headless_suite.sh" "$(dirname "$0")" Arena ARENA_TEST_OUT "$@"
