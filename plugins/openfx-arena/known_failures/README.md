# Known failures

The tests that `../run_tests.sh` expects to fail, in the format and with the platform and
architecture lists of Natron-Tests' `integration/known_failures/` (see its `README.md`); a name is
the test's file name without `.py`, as in `summary.txt`. A listed test that fails is reported as
`KNOWN FAIL` and doesn't fail the run; a listed test that passes is reported as `UNEXPECTED PASS`
and fails it: remove it from the list and update its issue. Every entry cites an open
NatronGitHub/Natron issue.
