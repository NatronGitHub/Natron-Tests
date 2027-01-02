#!/usr/bin/env python3
"""Tests natron-gpu-report.py offline, with a stand-in for NatronRenderer.

Testers run that script on PCs that we don't have: a fault that it reports as a pass, or a private
name in its report, would only be seen there. The stand-in (this file with -t) writes small EXR
images and Natron's log lines, and has one fault for each case: a wrong image, a NaN, a fallback,
a crash, a hang... Needs no Natron and no GPU; Linux, macOS and Windows, where it also checks the
real crash codes, paths and quoting.

  python3 plugins/openfx-misc/gpu-report/offline_test.py
"""

import array
import glob
import importlib.util
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import time
import unittest

TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "natron-gpu-report.py")
W, H = 20, 16
USER = "J\u00f6rg D'Oe-Smith"  # a user name as it may be: a space, an accent, a quote
PC = "TESTPC-7"


def write_exr(path, change=None):
    """A 32-bit float RGBA image, uncompressed. change(x, y, channel, value) gives another value."""

    def attr(name, kind, data):
        return name + b"\0" + kind + b"\0" + struct.pack("<i", len(data)) + data

    window = struct.pack("<4i", -2, 3, W - 3, H + 2)
    header = b"\x76\x2f\x31\x01\x02\0\0\0"
    header += attr(
        b"channels",
        b"chlist",
        b"".join(c + b"\0" + struct.pack("<iBxxxii", 2, 0, 1, 1) for c in (b"A", b"B", b"G", b"R"))
        + b"\0",
    )
    header += (
        attr(b"compression", b"compression", b"\0") + attr(b"dataWindow", b"box2i", window) + b"\0"
    )
    size, body = 16 * W, b""
    for y in range(H):
        values = [0.1 + 0.01 * x + 0.02 * y + 0.2 * c for c in range(4) for x in range(W)]
        if change:
            values = [change(i % W, y, i // W, v) for i, v in enumerate(values)]
        line = array.array("f", values)
        if sys.byteorder == "big":
            line.byteswap()
        body += struct.pack("<2i", y + 3, size) + line.tobytes()
    offsets = b"".join(struct.pack("<Q", len(header) + 8 * H + y * (size + 8)) for y in range(H))
    with open(path, "wb") as f:
        f.write(header + offsets + body)


def at(count, delta):
    return lambda x, y, c, v: v + delta if c == 1 and y * W + x < count else v


def crash():
    if os.name == "nt":
        import faulthandler

        faulthandler._sigsegv()
    import signal

    os.kill(os.getpid(), signal.SIGKILL)  # (not SIGSEGV: macOS would show its crash dialog)


# what the stand-in does on the GPU: (the APIs in the log, "!": it fails; the change of the image)
FAULTS = {
    "Transform-rotate": ("CUDA", at(3, 1e-3)),  # a wrong image
    "GodRays-scale": ("CUDA", at(1, float("nan"))),  # a NaN on the GPU only
    "Erode-5": ("!CUDA", None),  # a fallback to the CPU
    "Dilate-5": ("OpenCL", None),  # a fallback to another API
    "Erode-200": ("CUDA !CUDA", None),  # a fallback for a part of the image
    "Dilate-mask": ("!CUDA CUDA", None),
    "Transform-motionblur": ("CUDA", at(100, 2e-4)),  # motion blur at its bound: passes
    "Card3D-motionblur": ("CUDA", at(101, 2e-4)),  # past the number of pixels
    "TransformMasked-mask": ("CUDA", at(1, 5e-7)),  # rounding: passes
    "Transform-rows": ("CUDA", None),  # must be on the CPU
    "Sharpen-amount": ("!CUDA", None),  # on the CPU, as it must be: passes
}


def stand_in():
    args, case = sys.argv[1:], os.environ["GPU_REPORT_CASE"]
    settings = dict(args[i + 1].split("=", 1) for i, a in enumerate(args) if a == "--setting")
    gpu = settings.get("enableGPURendering") == "'enabled'"
    order = settings.get("gpuAPIOrder", "''").strip("'").split(",")
    # everything that the real one may find in its surroundings, and that the report must not
    # show; the last line is in another encoding
    text = "Loading %s\nHome %s\n" % (os.getcwd(), os.environ["TEST_HOME"])
    text += "Loaded by %s on %s\nuser %s\n" % (USER, PC, USER)
    data = text.encode("utf-8") + ("The user %s\n" % USER).encode("latin-1") + b"\xff\xfe\r\n"
    sys.stderr.buffer.write(data)
    sys.stderr.flush()
    assert "--no-settings" in args and args[-2:] == ["-t", "case.py"], args
    assert os.path.isfile("case.py")
    # the GPU and the CPU never share a cache: one would get the image of the other
    cache = os.path.join(args[args.index("--cache-dir") + 1], "used-by")
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    user = "%s %s" % (gpu, order) if case != "info" else case
    if os.path.exists(cache):
        with open(cache) as f:
            assert f.read() == user
    with open(cache, "w") as f:
        f.write(user)
    assert "OFXS_GPU_DISABLE" not in os.environ and "NATRON_PLUGIN_PATH" not in os.environ
    result = {"seconds": 0.5}
    if case == "info":
        status = os.environ.get("TEST_STATUS", "Beta")
        result = {"version": [2, 6, 0], "status": status, "build": 1, "gpuAPIOrder": True}
        if os.environ.get("TEST_NO_CUDA"):
            sys.stderr.write("CUDA: not available: no device\n")
        else:
            sys.stderr.write("CUDA: GeForce Test: found (CUDA driver 13.0)\n")
            sys.stderr.write("CUDA: GeForce Test (GPU-0123abcd-91b6-9b0f-24e5-d70b72295861)\n")
        sys.stderr.write("OpenCL: GeForce Test: found\n")
    else:
        assert "case" not in settings and os.environ["NATRON_GPU_RENDER_LOG"] == "1"
        if gpu and case == "Blur-100":
            crash()
        if gpu and case == "Blur-channels":
            time.sleep(60)
        apis, change = FAULTS.get(case, ("CUDA", None))
        if order[0] == "OpenCL" or os.environ.get("TEST_NO_CUDA"):
            apis, change = "OpenCL", None
        if gpu and case == "Laplacian-5":
            result = {"error": "RuntimeError: no parameter size"}
        if not gpu:
            apis = "CUDA" if case == "Dilate-200" else ""  # the CPU render uses the GPU
        for api in apis.split():
            if api[0] == "!":
                sys.stderr.write("%s render failed: GPUTEST frame 1, next: CPU\n" % api[1:])
            else:
                sys.stderr.write("%s render: GPUTEST frame 1 (GeForce Test)\n" % api)
        write_exr(os.environ["GPU_REPORT_OUT"], change if gpu else None)
    with open(os.environ["GPU_REPORT_RESULT"], "w") as f:
        json.dump(result, f)
    sys.stderr.flush()
    status = 0
    if gpu and case == "Soften-5":  # a crash after the render
        status = 0xC0000005 - (1 << 32) if os.name == "nt" else 3
    os._exit(status)


def load_tool():
    spec = importlib.util.spec_from_file_location("natron_gpu_report", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ReportTest(unittest.TestCase):
    def run_tool(self, *args, **env):
        """(exit status, what it printed, the report, {(part, case): verdict})"""
        top = tempfile.TemporaryDirectory(prefix="natron gpu & test ")
        self.addCleanup(top.cleanup)
        home = os.path.join(top.name, "Users", USER)
        out = os.path.join(home, "My reports (1)")
        os.makedirs(out)
        env = dict(
            os.environ,
            TEST_HOME=home,
            USERNAME=USER,
            USER=USER,
            COMPUTERNAME=PC,
            OFXS_GPU_DISABLE="cuda",
            NATRON_PLUGIN_PATH="x",
            PYTHONIOENCODING="ascii",
            HOME=home,
            USERPROFILE=home,
            PYTHONDONTWRITEBYTECODE="1",
            **env,
        )
        command = [sys.executable, TOOL, "--renderer", os.path.abspath(__file__), "--output", out]
        p = subprocess.run(
            command + ["--api", "CUDA", *args],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env=env,
            timeout=600,
        )
        reports = glob.glob(os.path.join(glob.escape(out), "natron-gpu-report-*.txt"))
        self.assertEqual(len(reports), 1, p.stdout.decode("utf-8", "replace"))
        with open(reports[0], encoding="ascii") as f:
            report = f.read()
        self.assertEqual(len(os.listdir(out)), 2)  # the report and its folder
        self.images = glob.glob(os.path.join(glob.escape(out), "*", "*.exr"))
        for private in (USER, PC, "J?rg", "rg D'Oe", "Smith", "My reports", "0123abcd", top.name):
            self.assertNotIn(private, report)
        verdicts, part = {}, None
        for line in report.splitlines():
            part = line.split()[0] if line.endswith("against the CPU") else part
            if re.match(r"[A-Z]\w+-\w+ +[A-Z]{2}", line):
                verdicts[part, line[:22].strip()] = line[23:37].strip()
        return p.returncode, p.stdout.decode("utf-8", "replace"), report, verdicts

    def test_faults(self):
        """Each fault has its verdict, the other cases pass, and a fault doesn't stop the test."""
        status, out, report, verdicts = self.run_tool("--limit", "15")
        expected = {
            "Transform-rotate": "WRONG IMAGE",
            "GodRays-scale": "WRONG IMAGE",
            "Erode-5": "FALLBACK",
            "Card3D-motionblur": "WRONG IMAGE",
            "Dilate-5": "FALLBACK",
            "Erode-200": "FALLBACK",
            "Dilate-mask": "FALLBACK",
            "Transform-rows": "UNEXPECTED GPU",
            "Dilate-200": "ERROR",
            "Blur-100": "CRASH",
            "Blur-channels": "TIME LIMIT",
            "Laplacian-5": "ERROR",
            "Soften-5": "CRASH",
        }
        cases = load_tool().CASES
        self.assertEqual(
            {c: v for (part, c), v in verdicts.items() if part == "CUDA"},
            {c: expected.get(c, "PASS") for c in cases},
        )
        self.assertEqual([v for (part, c), v in verdicts.items() if part == "OpenCL"], ["PASS"] * 4)
        self.assertEqual(status, 1)
        last = "RESULT: PROBLEMS FOUND: 3 wrong image, 4 fallback, 2 crash, 1 time limit, 2 error, "
        last += "1 unexpected gpu; 22 of 35 tests passed"
        self.assertEqual(
            sorted(re.split("[:;,] ", out.splitlines()[-1])), sorted(re.split("[:;,] ", last))
        )
        self.assertEqual(report.splitlines()[-1], out.splitlines()[-1])
        self.assertIn("System: ", report)
        self.assertIn("CUDA: GeForce Test: found (CUDA driver 13.0)", report)
        self.assertIn("1 values are NaN or infinite in one image only", report)
        self.assertIn("101 pixels differ", report)
        self.assertIn("the CPU render used the GPU", report)
        self.assertIn("user <name>", report)
        self.assertIn("The user <name>", report)
        # a wrong image stays in the folder, although the same case then passes with OpenCL
        images = [os.path.basename(f) for f in self.images]
        self.assertIn("Transform-rotate.cuda.exr", images)
        self.assertEqual(len(images), 6)
        if os.name == "nt":
            self.assertIn("0xC0000005, access violation", report)

    def test_all_good(self):
        status, out, _, _ = self.run_tool(
            "--only", "^(Blur-5|Transform-motionblur|TransformMasked|Sharpen-amount)"
        )
        self.assertEqual(
            (status, out.splitlines()[-1]), (0, "RESULT: ALL GOOD: 6 of 6 tests passed, with CUDA")
        )

    def test_no_cuda(self):
        """Without CUDA, four cases render with what there is, and the last line says so."""
        status, out, _, verdicts = self.run_tool(TEST_NO_CUDA="1")
        self.assertEqual(
            (status, out.splitlines()[-1]),
            (1, "RESULT: CUDA NOT FOUND, so it was not tested; without it, 4 of 4 tests passed"),
        )
        self.assertEqual(len(verdicts), 4)

    def test_version(self):
        status, out, _, verdicts = self.run_tool(TEST_STATUS="Snapshot")
        self.assertEqual((status, verdicts), (1, {}))
        self.assertIn("NOTHING WAS TESTED", out.splitlines()[-1])

    def test_time(self):
        status, out, _, verdicts = self.run_tool("--max-minutes", "0", "--only", "^Blur-5$")
        self.assertEqual((status, set(verdicts.values())), (1, {"NOT RUN"}))
        self.assertIn("NOT FINISHED", out.splitlines()[-1])

    def test_view_variable(self):
        """Natron would write the images elsewhere: a clear message instead."""
        with tempfile.TemporaryDirectory(suffix=" %V") as d:
            p = subprocess.run(
                [sys.executable, TOOL, "--renderer", os.path.abspath(__file__), "--output", d],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )
            self.assertEqual((p.returncode, os.listdir(d)), (1, []))
            self.assertIn(b"Natron replaces %v", p.stdout)

    def test_other_folder(self):
        """A report that can't be written goes into the test's folder."""
        with tempfile.TemporaryDirectory() as d:
            tool = load_tool()
            report = tool.Report(os.path.join(d, "missing", "r.txt"), tool.Scrubber([]))
            report.save()
            report.save(d)
            self.assertEqual(os.listdir(d), ["r.txt"])


class CompareTest(unittest.TestCase):
    def compare(self, change, motion_blur=False, reference=None):
        with tempfile.TemporaryDirectory() as d:
            a, b = os.path.join(d, "a.exr"), os.path.join(d, "b.exr")
            write_exr(a, change)
            write_exr(b, reference)
            return load_tool().compare(a, b, motion_blur)

    def test_bounds(self):
        nan, inf = float("nan"), float("inf")
        self.assertTrue(self.compare(None)["ok"])
        self.assertTrue(self.compare(at(5, nan), reference=at(5, nan))["ok"])
        self.assertTrue(self.compare(at(5, 9e-7))["ok"])
        # 5e-6 of the value
        self.assertTrue(self.compare(at(5, 1000.005), reference=at(5, 1000))["ok"])
        self.assertFalse(self.compare(at(5, 1000.05), reference=at(5, 1000))["ok"])
        self.assertFalse(self.compare(at(5, inf), True, at(5, -inf))["ok"])
        self.assertFalse(self.compare(at(5, 0), True, at(5, nan))["ok"])
        self.assertTrue(self.compare(at(1, 9e-4), True)["ok"])
        self.assertFalse(self.compare(at(1, 2e-3), True)["ok"])
        self.assertFalse(self.compare(at(1, 9e-4))["ok"])

    def test_uniform(self):
        """Two empty images are equal: that is no pass."""
        self.assertFalse(self.compare(lambda *a: 0.0, reference=lambda *a: 0.0)["ok"])


class ScrubberTest(unittest.TestCase):
    def test_windows_paths(self):
        scrub = load_tool().Scrubber([])
        for text in (
            r"C:\Users\Jane Roe\Desktop\a.exr",
            "C:/Users/Jane Roe/a.exr",
            r"c:\\Users\\Jane Roe\\a.exr",
            r"C:\Users\JANERO~1\AppData",
            "/home/jane",
            "/Users/jane/x",
            r"C:\Users\O'Jane Roe\a.exr",
        ):
            self.assertNotRegex(scrub(text), "(?i)jane|roe", text)
            self.assertIn("<home>", scrub(text))
        for text in (
            r"can't read D:\Jane Roe films\b.exr",
            r"\\janepc\My share\b.exr",
            "//janepc/My share/b.exr",
            "at /mnt/jane/films/b.exr",
        ):
            self.assertNotRegex(scrub(text), "(?i)jane|share|films", text)
            self.assertIn("<folder>/b.exr", scrub(text))
        for text in (
            r"Cannot write D:\a\b.exr after 5/6 tries",
            r"Cannot write \\srv\a c\b.exr after 5/6 tries",
        ):
            self.assertEqual(scrub(text), "Cannot write <folder>/b.exr after 5/6 tries")
        for text in (
            "see https://github.com/NatronGitHub/Natron/issues",
            "Tesla T4/PCIe/SSE2 (4.6.0)",
            "CUDA: a: found",
        ):
            self.assertEqual(scrub(text), text)
        self.assertEqual(
            scrub("CUDA render: GPUTEST frame 1 (NVIDIA GeForce RTX 3060)"),
            "CUDA render: GPUTEST frame 1 (NVIDIA GeForce RTX 3060)",
        )


if __name__ == "__main__":
    if "-t" in sys.argv:
        stand_in()
    unittest.main()
