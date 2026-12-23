"""pytest configuration of the openfx-misc tests in Natron (see README.md)."""

import os
import shlex
import subprocess

import pytest

# Natron's settings for every case (after --no-settings, its defaults): its "Enable default OpenFX
# plugins location" and "Use bundled plug-ins" preferences off, so that Natron loads the plug-ins of
# --ofx-plugin-path only, not another copy from the default OpenFX locations or its own bundle
NATRON_SETTINGS = ["--setting", "useStdOFXPluginsLocation=False",
                   "--setting", "useBundledPlugins=False"]
# seconds per case (one NatronRenderer run; a case takes 2 to 4 s), $NATRON_MISC_CASE_TIMEOUT
CASE_TIMEOUT = int(os.environ.get("NATRON_MISC_CASE_TIMEOUT", "60"))
STOP_TIMEOUT = 30  # seconds to wait for the exit after SIGTERM
SKIP = 77  # natronrun.py's exit status for a skipped case
XFAIL = 78  # natronrun.py's exit status for an expected failure (a known Natron bug)
HERE = os.path.dirname(os.path.abspath(__file__))


def pytest_addoption(parser):
    """Adds --natron, --ofx-plugin-path and --no-skip."""
    group = parser.getgroup("natron", "openfx-misc tests in Natron")
    group.addoption("--natron", default=os.environ.get("NATRON_RENDERER"),
                    help="the NatronRenderer executable (default: $NATRON_RENDERER)")
    group.addoption("--ofx-plugin-path", default=os.environ.get("OFX_PLUGIN_PATH"),
                    help="the plug-in directories (colon-separated), Natron's only "
                    "OFX_PLUGIN_PATH, with openfx-misc's bundles (default: $OFX_PLUGIN_PATH)")
    group.addoption("--no-skip", action="store_true",
                    help="a skip is a failure: no NatronRenderer or plug-in directory, or a "
                    "plug-in that Natron does not load (run_tests.sh)")


def run(command, env, timeout, cwd=None):
    """Runs a command, stopped with SIGTERM after a timeout.

    SIGTERM, never SIGKILL: a wrapper such as natron-lldb.sh must be able to
    clean up. A process that does not exit STOP_TIMEOUT seconds after SIGTERM
    is left running, and reported.

    Args:
        command: the command, a list of arguments.
        env: its environment.
        timeout: seconds.
        cwd: its working directory (default: the current one).

    Returns:
        (exit status, output): the status is None after a timeout.
    """
    proc = subprocess.Popen(command, env=env, cwd=cwd, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, errors="replace")
    try:
        out, _ = proc.communicate(timeout=timeout)
        return proc.returncode, out
    except subprocess.TimeoutExpired:
        proc.terminate()
        try:
            out, _ = proc.communicate(timeout=STOP_TIMEOUT)
            return None, out + "\n(stopped with SIGTERM after %d s)" % timeout
        except subprocess.TimeoutExpired:
            return None, ("(timeout after %d s; process %d did not stop %d s after SIGTERM)"
                          % (timeout, proc.pid, STOP_TIMEOUT))


class Natron:
    """Runs the cases, one NatronRenderer process each."""

    def __init__(self, renderer, plugin_path, cache, work, no_skip):
        # $NATRON_WRAPPER: a command that runs NatronRenderer, e.g. a debugger
        # script ("natron-lldb.sh"); split as a shell would. A relative path is made absolute:
        # the cases run in another working directory (a name without a separator is looked up
        # on PATH)
        wrapper = shlex.split(os.environ.get("NATRON_WRAPPER", ""))
        if wrapper and (os.sep in wrapper[0] or (os.altsep and os.altsep in wrapper[0])):
            wrapper[0] = os.path.abspath(wrapper[0])
        # --cache-dir (the OFX plug-in cache and the images of this session) is newer than some
        # RB-2.6 builds, e.g. the natron_testing package of 2026-11-29; without it, Natron uses
        # its default cache directory
        status, usage = run(wrapper + [renderer, "-h"], os.environ, CASE_TIMEOUT)
        cache_dir = ["--cache-dir", cache] if status == 0 and "--cache-dir" in usage else []
        self.command = wrapper + [renderer, "--no-settings"] + NATRON_SETTINGS + cache_dir + [
            "-t", os.path.join(HERE, "natronrun.py")]
        # (no __pycache__ in the source tree: Natron imports the case modules from it)
        # the working directory of the cases, out of the source tree: a Debug build of a plug-in
        # writes its OFX log there (ofxPluginLog.txt, appended to by every case)
        self.work = work
        self.env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1",
                        OFX_PLUGIN_PATH=plugin_path,
                        NATRON_MISC_NO_SKIP="1" if no_skip else "0")

    def check(self, name):
        """Runs case name; fails or skips as the case did."""
        status, out = run(self.command, dict(self.env, NATRON_MISC_CASE=name),
                          CASE_TIMEOUT, cwd=self.work)
        lines = out.splitlines()
        if status == SKIP:
            reason = next((line[6:] for line in lines if line.startswith("SKIP: ")), out)
            pytest.skip(reason)
        if status == XFAIL:
            pytest.xfail(next((line[7:] for line in lines if line.startswith("XFAIL: ")), out))
        assert status == 0 and "PASS: " + name in lines, (
            "NatronRenderer exit status %s\n%s" % (status, out))


@pytest.fixture(scope="session")
def natron(request, tmp_path_factory):
    """The session's Natron; skips every test if it cannot run (fails with --no-skip)."""
    config = request.config
    no_skip = config.getoption("--no-skip")
    unavailable = pytest.fail if no_skip else pytest.skip
    plugin_path = config.getoption("--ofx-plugin-path")
    dirs = [d for d in (plugin_path or "").split(os.pathsep) if d]
    if not dirs:
        unavailable("no plug-in directory: use --ofx-plugin-path or $OFX_PLUGIN_PATH")
    for d in dirs:
        if not os.path.isdir(d):
            unavailable("%s (in the plug-in path) is not a directory" % d)
    renderer = config.getoption("--natron")
    if not renderer:
        unavailable("no NatronRenderer: use --natron or $NATRON_RENDERER")
    if not os.access(renderer, os.X_OK):
        unavailable("%s is not an executable" % renderer)
    # absolute: the cases run in their own working directory, where Popen would look for a
    # relative path
    renderer = os.path.abspath(renderer)
    # one cache directory (OFX plug-in cache, images) and one working directory per session or
    # xdist worker (each worker has its own base directory); the working directory is not
    # numbered, so that pytest makes no "natron-workcurrent" symlink to it
    return Natron(renderer, os.pathsep.join(os.path.abspath(d) for d in dirs),
                  str(tmp_path_factory.mktemp("natron-cache")),
                  str(tmp_path_factory.mktemp("natron-work", numbered=False)), no_skip)
