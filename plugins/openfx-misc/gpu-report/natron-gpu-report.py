#!/usr/bin/env python3
r"""Checks the CUDA renders of Natron's plug-ins on your PC, and writes a report.

It renders about 30 settings of the plug-ins that can use the GPU, with CUDA and on the CPU (four of
them with OpenCL too), compares the images, and writes one text file to attach to
https://github.com/NatronGitHub/Natron/issues/3433.

Nothing needs to be installed: Natron contains the Python that runs it. On Windows, press the
Windows key, type cmd, press Enter, and paste this line:

  "C:\Program Files\Natron\bin\natron-python.exe" "%USERPROFILE%\Downloads\natron-gpu-report.py"

If the window's last line starts with PS, paste this one instead:

  & "C:\Program Files\Natron\bin\natron-python.exe" "$HOME\Downloads\natron-gpu-report.py"

If Natron was installed for one user only, its folder is %LOCALAPPDATA%\Programs\Natron (with PS:
$env:LOCALAPPDATA\Programs\Natron) instead of C:\Program Files\Natron.

It takes 3 to 10 minutes on a usual PC. It doesn't change Natron's preferences and sends nothing
over the network. It writes the report and a new folder next to it, which you can delete
afterwards (Natron itself also creates its folder .Natron in your home folder if there is none).

The report has the versions of the system, the graphics card and its driver, the results, and the
end of Natron's log for each problem. The script removes your user name, the name of your PC and
the folders of your files from it: have a look at it before you attach it.
"""

# How it works: each render is a NatronRenderer of its own (so that a crash or a hang only loses
# that one), which runs this same file with -t; GPU_REPORT_CASE then selects the part "inside
# Natron". The API that rendered is read from Natron's log (NATRON_GPU_RENDER_LOG=1): Natron
# renders on the CPU when the GPU fails, with the right image, so an image alone never shows that
# the GPU was used. Standard library only, Python 3.9 or later. run_tests.sh doesn't run it;
# offline_test.py tests it without Natron (README.md).
import argparse
import array
import datetime
import glob
import json
import math
import os
import platform
import re
import shutil
import signal
import struct
import subprocess
import sys
import time
import traceback

ISSUE = "https://github.com/NatronGitHub/Natron/issues/3433"
W, H = 1920, 1080
WINDOWS = os.name == "nt"

# A sample passes within ABS, or within REL times its value. Motion blur takes samples until its
# error is small enough, and a rounding can make the GPU take one sample more or fewer than the
# CPU (SupportExt's doc/gpu-filters.md): at most MB_PIXELS pixels may be past these bounds, each
# by at most MB_ABS.
ABS, REL, MB_PIXELS, MB_ABS = 1e-6, 1e-5, 100, 1e-3

OFX, CIMG = "net.sf.openfx.", "net.sf.cimg."
ROT = {"rotate": 15}
MOVE = {"translate": {0: (0, 0), 20: (W * 0.1, H * 0.1)}, "rotate": {0: 0, 20: 20}, "motionBlur": 1}
PIN = {
    "from1": (0, 0),
    "from2": (W, 0),
    "from3": (W, H),
    "from4": (0, H),
    "to1": (0.06 * W, 0.05 * H),
    "to2": (0.95 * W, 0.1 * H),
    "to3": (0.9 * W, 0.93 * H),
    "to4": (0.1 * W, 0.88 * H),
}
SCALE = {"reformatType": "scale"}
CHANNELS = {"NatronOfxParamProcessR": False, "NatronOfxParamProcessA": False}
TILT = {"cardRotate": (5, 30, 14)}
TUMBLE = {"cardRotate": {0: (0, 25, 10), 20: (20, 55, 30)}, "motionBlur": 1}

# name: (plug-in, major version, parameters ({time: value}: keys)). The end of a name says more:
# "-mask" connects a mask, "-motionblur" has the bounds of motion blur.
CASES = {
    "Blur-5": (CIMG + "CImgBlur", 5, {"size": (5, 5)}),
    "Transform-rotate": (OFX + "TransformPlugin", 2, ROT),
    "GodRays-scale": (OFX + "GodRays", 2, {"scale": (0.5, 0.5)}),
    "Erode-5": (CIMG + "CImgErode", 3, {"size": (5, 5)}),
    "Transform-motionblur": (OFX + "TransformPlugin", 2, MOVE),
    "TransformMasked-mask": (OFX + "TransformMaskedPlugin", 2, ROT),
    "TransformMasked-mix": (OFX + "TransformMaskedPlugin", 2, dict(ROT, mix=0.5)),
    "CornerPin-perspective": (OFX + "CornerPinPlugin", 2, PIN),
    "CornerPin-feline": (OFX + "CornerPinPlugin", 2, dict(PIN, downscaleFiltering="feline")),
    "CornerPinMasked-mask": (OFX + "CornerPinMaskedPlugin", 2, PIN),
    "Card3D-rotate": (OFX + "Card3D", 2, TILT),
    "Card3D-motionblur": (OFX + "Card3D", 2, TUMBLE),
    "Reformat-up": (OFX + "Reformat", 3, dict(SCALE, reformatScale=(1.3, 1.3))),
    "Reformat-down": (OFX + "Reformat", 3, dict(SCALE, reformatScale=(0.45, 0.45))),
    "GodRays-rotate": (OFX + "GodRays", 2, {"scale": (0.5, 0.5), "rotate": 25, "steps": 10}),
    "Blur-100": (CIMG + "CImgBlur", 5, {"size": (100, 100)}),
    "Blur-channels": (CIMG + "CImgBlur", 5, dict(CHANNELS, size=(5, 5))),
    "Laplacian-5": (CIMG + "CImgLaplacian", 5, {"size": (5, 5)}),
    "Sharpen-5": (CIMG + "CImgSharpen", 5, {"size": (5, 5)}),
    "Soften-5": (CIMG + "CImgSoften", 5, {"size": (5, 5)}),
    "ErodeBlur-5": ("eu.cimg.ErodeBlur", 5, {"size": (5, 5)}),
    "ErodeBlur-mask": ("eu.cimg.ErodeBlur", 5, {"size": (-5, -5)}),
    "Erode-mask": (CIMG + "CImgErode", 3, {"size": (20, 20)}),
    "Erode-channels": (CIMG + "CImgErode", 3, dict(CHANNELS, size=(5, 5))),
    "Erode-200": (CIMG + "CImgErode", 3, {"size": (200, 200)}),
    "Dilate-5": (CIMG + "CImgDilate", 3, {"size": (5, 5)}),
    "Dilate-mask": (CIMG + "CImgDilate", 3, {"size": (20, 20)}),
    "Dilate-channels": (CIMG + "CImgDilate", 3, dict(CHANNELS, size=(5, 5))),
    "Dilate-200": (CIMG + "CImgDilate", 3, {"size": (200, 200)}),
    "Transform-rows": (OFX + "TransformPlugin", 2, dict(ROT, downscaleFiltering="rows")),
    "Sharpen-amount": (CIMG + "CImgSharpen", 5, {"size": (5, 5), "amount": 2e6}),
}
# The plug-in must send these to the CPU by itself: the GPU has no Rows filter, and its Sharpen is
# exact up to an Amount of 2^20 only.
CPU_CASES = ["Transform-rows", "Sharpen-amount"]
OPENCL_CASES = ["Blur-5", "Transform-rotate", "GodRays-scale", "Erode-5"]


# ---------------------------------------------------------------- inside Natron


def set_param(node, name, value):
    """Sets a parameter: a value, a tuple, the name of an option, or keys ({time: value})."""
    p = node.getParam(name)
    if p is None:
        raise RuntimeError("no parameter %s" % name)
    if isinstance(value, dict):
        for t, v in value.items():
            if isinstance(v, tuple):
                for d, x in enumerate(v):
                    p.setValueAtTime(x, t, d)
            else:
                p.setValueAtTime(v, t)
    elif isinstance(value, str):
        options = [str(o) for o in p.getOptions()]
        if value not in options:
            raise RuntimeError("no option %s in %s" % (value, name))
        p.set(options.index(value))
    elif isinstance(value, tuple):
        p.set(*value)
    else:
        p.set(value)


def checkerboard(app, size, colors):
    """A CheckerBoard node with boxes of size pixels and four RGBA colors."""
    n = app.createNode(OFX + "CheckerBoardPlugin")
    set_param(n, "boxSize", (size, size))
    for i, c in enumerate(colors):
        set_param(n, "color%d" % i, c)
    return n


def render_case(natron, name, out):
    """Renders frame 1 of a case to the file out. Returns the time of the render, in seconds."""
    plugin, major, params = CASES[name]
    app = natron.getInstance(0)
    app.getProjectParam("outputFormat").set("HD 1920x1080")
    source = checkerboard(
        app,
        37,
        [(0.1, 0.5, 0.9, 1), (0.8, 0.3, 0.2, 0.5), (0.2, 0.9, 0.4, 0.25), (1.5, 0.05, 0.6, 0.75)],
    )
    node = app.createNode(plugin, major)
    if node is None:
        raise RuntimeError("no plug-in %s version %d" % (plugin, major))
    node.setScriptName("GPUTEST")
    for k, v in params.items():
        set_param(node, k, v)
    inputs = [node.getInputLabel(i) for i in range(node.getMaxInputCount())]
    node.connectInput(inputs.index("Source"), source)
    if name.endswith("-mask"):
        node.connectInput(
            inputs.index("Mask"),
            checkerboard(
                app,
                61,
                [(1, 1, 1, 1), (0, 0, 0, 0), (0.5, 0.5, 0.5, 0.5), (0.25, 0.25, 0.25, 0.25)],
            ),
        )
        if node.getParam("enableMask_Mask"):
            set_param(node, "enableMask_Mask", True)
    writer = app.createWriter(out)
    set_param(writer, "bitDepth", "32f")
    set_param(writer, "compression", "none")  # so that read_exr() needs no decoder
    writer.connectInput(0, node)
    start = time.perf_counter()
    app.render(writer, 1, 1)
    seconds = time.perf_counter() - start
    if not os.path.exists(out):  # (render() doesn't raise)
        raise RuntimeError("the render wrote no image")
    return seconds


def inside_natron():
    """What this file does in NatronRenderer: one case, or "info". The result is a JSON file."""
    from NatronEngine import natron

    name, result = os.environ["GPU_REPORT_CASE"], {}
    try:
        if name == "info":
            result = {
                "version": [
                    natron.getNatronVersionMajor(),
                    natron.getNatronVersionMinor(),
                    natron.getNatronVersionRevision(),
                ],
                "status": str(natron.getNatronDevelopmentStatus()),
                "build": natron.getBuildNumber(),
                "gpuAPIOrder": natron.getSettings().getParam("gpuAPIOrder") is not None,
            }
        else:
            result = {"seconds": render_case(natron, name, os.environ["GPU_REPORT_OUT"])}
    except BaseException as e:  # (anything that escapes leaves Natron waiting for commands)
        result = {"error": "%s: %s" % (type(e).__name__, e)}
    with open(os.environ["GPU_REPORT_RESULT"], "w", encoding="utf-8") as f:
        json.dump(result, f)
    natron.quit(1 if "error" in result else 0)


# ---------------------------------------------------------------- images


def read_exr(path):
    """Reads an uncompressed 32-bit float EXR.

    Returns (data window, channel names, {y: [array of float, one for each channel]}).
    """
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] != b"\x76\x2f\x31\x01":
        raise ValueError("not an EXR file")
    if struct.unpack_from("<I", data, 4)[0] & 0x1A00:
        raise ValueError("a tiled, deep or multi-part EXR file")
    pos, attrs = 8, {}
    while data[pos] != 0:
        end = data.index(b"\0", pos)
        name = data[pos:end].decode("latin-1")
        pos = data.index(b"\0", end + 1) + 1
        (size,) = struct.unpack_from("<i", data, pos)
        attrs[name] = data[pos + 4 : pos + 4 + size]
        pos += 4 + size
    pos += 1
    if attrs["compression"] != b"\0":
        raise ValueError("a compressed EXR file")
    channels, p = [], 0
    while attrs["channels"][p] != 0:
        end = attrs["channels"].index(b"\0", p)
        channels.append(attrs["channels"][p:end].decode("latin-1"))
        if struct.unpack_from("<i", attrs["channels"], end + 1)[0] != 2:
            raise ValueError("not 32-bit float")
        p = end + 17
    window = struct.unpack("<4i", attrs["dataWindow"])
    width, lines = window[2] - window[0] + 1, {}
    for offset in struct.unpack_from("<%dQ" % (window[3] - window[1] + 1), data, pos):
        y, size = struct.unpack_from("<2i", data, offset)
        if size != 4 * width * len(channels) or len(data) < offset + 8 + size:
            raise ValueError("a truncated EXR file")
        line = array.array("f")
        line.frombytes(data[offset + 8 : offset + 8 + size])
        if sys.byteorder == "big":
            line.byteswap()
        lines[y] = [line[c * width : (c + 1) * width] for c in range(len(channels))]
    return window, channels, lines


def kind(x):
    """0 for a finite number, else which of NaN, +inf, -inf."""
    return 0 if math.isfinite(x) else 1 if math.isnan(x) else 2 if x > 0 else 3


def compare(path, reference, motion_blur):
    """{"ok", "abs", "rel": largest differences, "pixels": pixels past the strict bounds, "why"}"""
    a, b = read_exr(path), read_exr(reference)
    r = {"ok": False, "abs": 0.0, "rel": 0.0, "pixels": 0, "why": ""}
    if a[:2] != b[:2]:
        r["why"] = "the images have different sizes or channels: %s and %s" % (a[:2], b[:2])
        return r
    some = {
        x for line in b[2].values() for c in line for x in (c[0], c[len(c) // 2], c[len(c) // 3])
    }
    if len(some) < 2:
        r["why"] = "the CPU image is uniform: there is nothing to compare"
        return r
    other_kind, bad = 0, set()
    for y, line in b[2].items():
        for ca, cb in zip(a[2][y], line):
            if ca == cb or ca.tobytes() == cb.tobytes():  # (the bytes: NaN differs from itself)
                continue
            for x, (u, v) in enumerate(zip(ca, cb)):
                if u == v:
                    continue
                if kind(u) or kind(v):
                    if kind(u) != kind(v):
                        other_kind += 1
                        bad.add((x, y))
                    continue
                d, m = abs(u - v), max(abs(u), abs(v))
                r["abs"] = max(r["abs"], d)
                if d > ABS:
                    r["rel"] = max(r["rel"], d / m)
                    if d > REL * m:
                        bad.add((x, y))
    r["pixels"] = len(bad)
    if other_kind:
        r["why"] = "%d values are NaN or infinite in one image only" % other_kind
    elif bad and not motion_blur:
        r["why"] = "%d pixels differ by more than rounding" % len(bad)
    elif len(bad) > MB_PIXELS:
        r["why"] = "%d pixels differ by more than rounding" % len(bad)
        r["why"] += " (a motion blur may have %d)" % MB_PIXELS
    elif bad and r["abs"] > MB_ABS:
        r["why"] = "a pixel differs by %.2g (a motion blur may differ by %g)" % (r["abs"], MB_ABS)
    r["ok"] = not r["why"]
    return r


# ---------------------------------------------------------------- what the report may say


class Scrubber:
    """Removes the user's name, the PC's name and the folders from a text.

    folders: (what replaces it, path) for the folders that have a name in the report. Names of one
    or two letters stay, as do common ones such as "admin": they would also match in ordinary
    words.
    """

    def __init__(self, folders):
        self.folders = []
        for name, path in folders:
            for p in {path, os.path.realpath(path)} if path else ():
                if len(p) > 3:
                    forms = {p, p.replace("\\", "/"), p.replace("\\", "\\\\")}
                    self.folders += [(name, f) for f in forms]
        self.folders.sort(key=lambda f: -len(f[1]))
        variables = ("USERNAME", "USER", "LOGNAME", "COMPUTERNAME", "HOSTNAME", "USERDOMAIN")
        names = {os.environ.get(v, "") for v in variables}
        names |= {os.path.basename(os.path.expanduser("~"))}
        names |= {platform.node(), platform.node().split(".")[0]}
        names = {n for n in names if len(n) > 2}
        names -= {n for n in names if n.lower() in ("root", "user", "admin", "localhost")}
        # a letter outside ASCII may be damaged by then: a "?", or the bytes of its UTF-8 form
        damaged = "[?\u0080-\U0010ffff]{1,4}"
        self.names = [
            "".join(re.escape(c) if c < "\x80" else damaged for c in n)
            for n in sorted(names, key=len, reverse=True)
        ]

    def __call__(self, text):
        for name, path in self.folders:
            text = re.sub(re.escape(path), lambda _: name, text, flags=re.I)
        # any other home folder, up to the next separator: a user name may contain spaces
        text = re.sub(
            r"(?i)((?:[a-z]:)?[\\/]+(?:users|home|documents and settings)[\\/]+)"
            r"[^\\/\r\n\"<>|:*?]+",
            "<home>",
            text,
        )
        # the folders of any other path: a Windows drive, a network share, Linux and macOS (they
        # may contain spaces, so they end at the line's last separator, or at a file with a usual
        # extension)
        file = r"\.(?:exr|txt|json|xml|ocio|py|ofx|dll|exe)\b(?![\\/])"
        name = r"(?:(?!" + file + r")[^\r\n\"<>|:*?])*[\\/]"
        for path in (
            r"(?<![A-Za-z])[A-Za-z]:[\\/]" + name,
            r"(?<![\w:\\/>])[\\/]{2}" + name,
            r"(?<![\w.:/>])/(?:[^\s/\"':]+/){2,}",
        ):
            text = re.sub(path, "<folder>/", text)
        for n in self.names:
            text = re.sub("(?<![A-Za-z0-9])%s(?![A-Za-z0-9])" % n, "<name>", text, flags=re.I)
        text = re.sub(r"GPU-[0-9a-fA-F]{8}-[0-9a-fA-F-]+", "<GPU id>", text)
        # printable ASCII: the report looks the same in any editor
        return "".join(c if c in "\n\t" or " " <= c <= "~" else "?" for c in text)


def is_interactive():
    """Whether somebody can answer. Not stdin alone: Windows says that NUL is a terminal."""
    return all(f is not None and f.isatty() for f in (sys.stdin, sys.stdout))


def output_of(command, limit=60):
    """What a command prints, or "" if it fails."""
    try:
        p = subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=limit,
        )
        return p.stdout.decode("utf-8", "replace").strip() if p.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def system_lines():
    """The operating system, the processor, the graphics cards and their drivers."""
    system = platform.platform()
    if WINDOWS:
        build = sys.getwindowsversion().build
        system = "Windows %s, build %d" % ("11" if build >= 22000 else platform.release(), build)
    lines = ["System: %s, %s, %d threads" % (system, platform.machine(), os.cpu_count() or 0)]
    smi = shutil.which("nvidia-smi")
    if WINDOWS and not smi:
        for v, rest in (("SystemRoot", "System32"), ("ProgramW6432", "NVIDIA Corporation\\NVSMI")):
            p = os.path.join(os.environ.get(v, ""), rest, "nvidia-smi.exe")
            smi = p if not smi and os.path.isfile(p) else smi
    query = ["--query-gpu=name,driver_version,memory.total", "--format=csv,noheader"]
    out = output_of([smi] + query) if smi else ""
    lines += ["NVIDIA card: %s (name, driver, memory)" % s.strip() for s in out.splitlines()] or [
        "NVIDIA card: not found by nvidia-smi"
    ]
    if WINDOWS:
        query = "Get-CimInstance Win32_VideoController | "
        query += "ForEach-Object { $_.Name + ', driver ' + $_.DriverVersion }"
        out = output_of(["powershell", "-NoProfile", "-NonInteractive", "-Command", query])
        lines += ["Graphics adapter: " + s.strip() for s in out.splitlines() if s.strip()]
    return lines


# ---------------------------------------------------------------- Natron


def renderer_in(folder):
    """NatronRenderer in a folder, or next to the program of Natron that folder names, or None."""
    exe = "NatronRenderer.exe" if WINDOWS else "NatronRenderer"
    programs = ("natron.exe", "natron", exe.lower())
    if os.path.isfile(folder) and os.path.basename(folder).lower() in programs:
        folder = os.path.dirname(folder)
    for sub in ("bin", "", "Contents/MacOS", "Natron.app/Contents/MacOS"):
        p = os.path.join(folder, *sub.split("/"), exe)
        if os.path.isfile(p):
            return os.path.abspath(p)
    return None


def find_renderer(interactive):
    """NatronRenderer of this Python's Natron, else of the installed one, else of the user's answer.

    The second and third serve a double click on this file, which another Python may open. Exits
    if there is no answer, or nobody to ask (interactive is false).
    """
    here = os.path.dirname(os.path.abspath(sys.executable))
    if renderer_in(here):  # this is Natron's own Python
        return renderer_in(here)
    roots = [os.path.join(glob.escape(os.path.dirname(os.path.abspath(__file__))), "Natron*")]
    if WINDOWS:
        for v, rest in (
            ("ProgramW6432", ""),
            ("ProgramFiles", ""),
            ("ProgramW6432", "INRIA"),
            ("LOCALAPPDATA", "Programs"),
        ):
            if os.environ.get(v):
                roots.append(os.path.join(glob.escape(os.environ[v]), rest, "Natron*"))
    elif sys.platform == "darwin":
        roots += ["/Applications/Natron*", os.path.expanduser("~/Applications/Natron*")]
    else:
        roots += ["/opt/Natron*", os.path.expanduser("~/Natron*")]
    found = []
    for folder in (f for r in roots for f in sorted(glob.glob(r))):
        p = renderer_in(folder)
        if p and p not in found:
            found.append(p)
    if len(found) == 1:
        return found[0]
    if not interactive:
        sys.exit(
            "%s: give Natron's folder with --natron"
            % ("Several Natron are installed" if found else "Natron was not found")
        )
    for i, p in enumerate(found):
        print("  %d: %s" % (i + 1, p))
    while True:
        question = "Which Natron? Its number, or its folder: "
        answer = input(question if found else "Natron was not found. Its folder: ")
        answer = answer.strip().strip('"')
        if answer.isdigit() and 0 < int(answer) <= len(found):
            return found[int(answer) - 1]
        p = answer and renderer_in(answer)
        if p:
            return p
        print("No NatronRenderer there.")


class Natron:
    """Runs NatronRenderer, one process for each render."""

    def __init__(self, renderer, work, limit, plugins):
        # (.py: the offline test)
        self.command = ([sys.executable] if renderer.endswith(".py") else []) + [renderer]
        self.work, self.limit, self.plugins, self.stuck = work, limit, plugins, None
        shutil.copyfile(os.path.abspath(__file__), os.path.join(work, "case.py"))
        # the user's own settings for Natron, its plug-ins and Python must not change the result
        self.env = {
            k: v
            for k, v in os.environ.items()
            if not k.upper().startswith(
                ("NATRON_", "OFX_PLUGIN_PATH", "OFXS_", "PYTHON", "CUDA_", "GPU_REPORT_", "OCIO")
            )
        }
        self.env.update(NATRON_GPU_RENDER_LOG="1", CUDA_CACHE_PATH=os.path.join(work, "cuda-cache"))
        if plugins:
            self.env["OFX_PLUGIN_PATH"] = plugins

    def run(self, case, label, order=None, out=""):
        """Runs a case, or "info".

        label names its files and its cache. order: Natron's order of the APIs, None without GPU.

        Returns {"exit": status, "late": past the time limit, "result": what inside_natron() wrote
        or None, "log", "out": what Natron printed}.
        """
        base = os.path.join(self.work, "%s.%s" % (case, label))
        env = dict(
            self.env,
            GPU_REPORT_CASE=case,
            GPU_REPORT_RESULT=base + ".json",
            GPU_REPORT_OUT=out.replace("\\", "/"),
        )
        # the values are Python expressions; single quotes need no escape in a Windows command
        # line. Each label has its own cache, or a render could read the image of another
        command = self.command + [
            "--no-settings",
            "--setting",
            "useStdOFXPluginsLocation=False",
            "--setting",
            "useBundledPlugins=%s" % (not self.plugins),
            "--cache-dir",
            os.path.join(self.work, "cache-" + label),
        ]
        if case != "info":
            command += [
                "--setting",
                "enableGPURendering='%s'" % ("enabled" if order else "disabled"),
            ]
            command += ["--setting", "gpuAPIOrder='%s'" % order] if order else []
        r = {"late": False, "result": None, "exit": None}
        start = time.monotonic()
        with open(base + ".out.txt", "wb") as o, open(base + ".log.txt", "wb") as e:
            p = subprocess.Popen(
                command + ["-t", "case.py"],
                stdin=subprocess.DEVNULL,
                stdout=o,
                stderr=e,
                cwd=self.work,
                env=env,
            )
            try:
                while p.poll() is None and not r["late"]:
                    try:
                        p.wait(0.5)  # (short: on Windows, Ctrl-C doesn't interrupt a wait)
                    except subprocess.TimeoutExpired:
                        r["late"] = time.monotonic() - start > self.limit
                if r["late"]:
                    self.stop(p)
            except BaseException:  # Ctrl-C
                self.stop(p)
                raise
        r["exit"] = p.returncode
        with open(base + ".log.txt", "rb") as e, open(base + ".out.txt", "rb") as o:
            r["log"] = e.read().decode("utf-8", "replace").replace("\r\n", "\n")
            r["out"] = o.read().decode("utf-8", "replace").replace("\r\n", "\n")
        try:
            with open(base + ".json", encoding="utf-8") as f:
                r["result"] = json.load(f)
        except (OSError, ValueError):
            pass
        return r

    def stop(self, process):
        """Stops a process that run() started, and only that one."""
        process.terminate()
        try:
            process.wait(30)
        except subprocess.TimeoutExpired:
            self.stuck = process.pid


def failed(run, limit):
    """Why a run has no usable result, as (verdict, reason), or None."""
    if run["late"]:
        return "TIME LIMIT", "stopped after %d s" % limit
    if run["result"] and "error" in run["result"]:
        return "ERROR", "; ".join(
            [run["result"]["error"]] + re.findall(r"Persistent message: (.*)", run["out"])[:2]
        )
    if run["exit"] != 0 or run["result"] is None:
        code = run["exit"]
        if code is not None and code < 0:
            try:
                code = signal.Signals(-code).name
            except ValueError:
                pass
        elif code and code > 255:
            code = "0x%08X%s" % (
                code,
                {
                    0xC0000005: ", access violation",
                    0xC0000409: ", stack overrun or abort",
                    0xC00000FD: ", stack overflow",
                    0xC0000374: ", heap corruption",
                    0xC0000135: ", a DLL is missing",
                }.get(code, ""),
            )
        return "CRASH", "exit status %s%s" % (code, ", after the render" if run["result"] else "")
    return None


def gpu_used(log):
    """From Natron's log: (the APIs that rendered the tested node, those that failed), each once."""
    return tuple(
        list(dict.fromkeys(re.findall(r"(\w+) %s: GPUTEST frame " % what, log)))
        for what in ("render", "render failed")
    )


def check(natron, name, order, want):
    """Renders a case on the GPU and on the CPU, and compares the images.

    order: Natron's order of the APIs. want: the API that must render, "cpu", or None for any.
    Returns {"case", "verdict", "why": the reason, "api": what rendered, "gpu", "cpu": seconds or
    None, "diff": compare()'s result or None, "log": the end of Natron's log after a problem}.
    """
    r = {
        "case": name,
        "verdict": "PASS",
        "why": "",
        "gpu": None,
        "cpu": None,
        "diff": None,
        "log": "",
    }
    side = order.split(",")[0].lower()  # CUDA and OpenCL have files and caches of their own
    labels = (side, side + "-cpu")
    images = [os.path.join(natron.work, "%s.%s.exr" % (name, s)) for s in labels]
    gpu = last = natron.run(name, labels[0], order, images[0])
    used, refused = gpu_used(gpu["log"])
    problem = failed(gpu, natron.limit)
    r["api"] = "+".join(used) or ("?" if problem else "CPU")
    if not problem:
        r["gpu"] = gpu["result"]["seconds"]
        if natron.stuck is None:
            last = natron.run(name, labels[1], None, images[1])
            problem = failed(last, natron.limit)
        else:
            problem = "ERROR", "not run"
        if problem:
            problem = problem[0], "on the CPU: " + problem[1]
        elif gpu_used(last["log"])[0]:
            problem = "ERROR", "the CPU render used the GPU"
    if not problem:
        last, r["cpu"] = gpu, last["result"]["seconds"]
        try:
            r["diff"] = compare(images[0], images[1], name.endswith("-motionblur"))
        except (OSError, ValueError, KeyError, IndexError, struct.error) as e:
            problem = "ERROR", "can't compare the images: %s" % e
        else:
            if not r["diff"]["ok"]:
                problem = "WRONG IMAGE", r["diff"]["why"]
            elif want == "cpu":
                if used:
                    problem = "UNEXPECTED GPU", "this setting must render on the CPU"
            elif refused:  # also when another part of the image was rendered on the GPU
                problem = "FALLBACK", "%s failed (the image is right)" % "+".join(refused)
            elif want and used != [want]:
                problem = "FALLBACK", "%s rendered it, not %s (the image is right)" % (
                    "+".join(used) or "the CPU",
                    want,
                )
    if problem:
        r["verdict"], r["why"] = problem
        lines = last["out"].splitlines()[-15:] if "Traceback" in last["out"] else []
        r["log"] = "\n".join(lines + last["log"].splitlines()[-40:])
    if r["verdict"] != "WRONG IMAGE":
        for f in images:
            try:
                os.remove(f)
            except OSError:  # missing, or open in an antivirus program: it stays in the folder
                pass
    return r


# ---------------------------------------------------------------- the report


def table_line(r):
    """The line of one result of check() in the report."""
    seconds = ["%7.2f" % r[k] if r[k] is not None else "      -" for k in ("gpu", "cpu")]
    d = r["diff"]
    diff = (
        "%8.1e %8.1e %6d" % (d["abs"], d["rel"], d["pixels"]) if d else "       -        -      -"
    )
    return (
        "%-22s %-14s %-7s %s %s %s  %s"
        % (r["case"], r["verdict"], r["api"], seconds[0], seconds[1], diff, r["why"])
    ).rstrip()


def conclusion(groups, api, found):
    """(the last line, the exit status)"""
    results = [r for g in groups for r in g["results"]]
    bad = [r for r in results if r["verdict"] not in ("PASS", "NOT RUN")]
    missing = sum(r["verdict"] == "NOT RUN" for r in results)
    counts = {}
    for r in bad:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
    problems = ", ".join("%d %s" % (n, v.lower()) for v, n in counts.items())
    passed = "%d of %d tests passed" % (sum(r["verdict"] == "PASS" for r in results), len(results))
    if not results:
        return "RESULT: NOTHING WAS TESTED", 1
    if bad:
        return "RESULT: PROBLEMS FOUND: %s; %s" % (problems, passed), 1
    if missing:
        return (
            "RESULT: NOT FINISHED: %d not run, no problem in the others; %s" % (missing, passed),
            1,
        )
    if not found:
        return "RESULT: %s NOT FOUND, so it was not tested; without it, %s" % (api, passed), 1
    return "RESULT: ALL GOOD: %s, with %s" % (passed, api), 0


class Report:
    """The text file: head, a table for each group of results, the logs, and the last line."""

    def __init__(self, path, scrub):
        self.path, self.scrub, self.head, self.groups = path, scrub, [], []
        self.last = "RESULT: NOT FINISHED"

    def save(self, fallback=None):
        """Writes the file, or ignores that it can't.

        After each case, so that a closed window doesn't lose everything; then at the end, with
        another folder (fallback) in case the file can't be written (open in an editor, for
        example).
        """
        try:
            self.write()
        except OSError:
            if fallback:
                self.path = os.path.join(fallback, os.path.basename(self.path))
                self.write()

    def write(self):
        lines = ["Report of natron-gpu-report.py, for " + ISSUE, ""] + self.head
        for g in self.groups:
            lines += [
                "",
                g["title"],
                "",
                "%-22s %-14s %-7s %7s %7s %8s %8s %6s"
                % ("Case", "Verdict", "API", "GPU s", "CPU s", "abs", "rel", "pixels"),
            ]
            lines += [table_line(r) for r in g["results"]]
        lines += [
            "",
            "GPU s, CPU s: the time of the render; the first ones on the GPU include the",
            "compilation of the plug-in's GPU code. abs: the largest difference between both",
            "images; rel: relative to the value, where abs is past its bound.",
            "pixels: those past %g and %g x the value." % (ABS, REL),
        ]
        for g in self.groups:
            for r in g["results"]:
                if r["log"]:
                    lines += [
                        "",
                        "---- End of Natron's log: %s, %s" % (r["case"], r["verdict"]),
                        r["log"],
                    ]
        lines += ["", self.last]
        text = "\n".join(s[:400] for s in self.scrub("\n".join(lines)).split("\n"))
        with open(self.path, "w", encoding="ascii", errors="replace") as f:
            f.write(text + "\n")


def parse_args():
    """The command line; a tester needs none of these options."""
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument(
        "--natron",
        metavar="FOLDER",
        help="the folder of Natron (default: this Python's Natron, else the installed one)",
    )
    p.add_argument(
        "--output",
        metavar="FOLDER",
        help="where the report goes (default: the folder of this script, else the current one)",
    )
    p.add_argument(
        "--api",
        default="Metal" if sys.platform == "darwin" else "CUDA",
        choices=["CUDA", "Metal", "OpenCL"],
        help="default: %(default)s",
    )
    p.add_argument("--only", metavar="REGEX", default="", help="only the cases whose name matches")
    p.add_argument(
        "--limit",
        type=float,
        default=180,
        metavar="SECONDS",
        help="time limit of one render (default: %(default)s)",
    )
    p.add_argument(
        "--max-minutes",
        type=float,
        default=20,
        help="start no case after this time (default: %(default)s)",
    )
    p.add_argument(
        "--any-version",
        action="store_true",
        help="also test a Natron that isn't 2.6.0-beta1 or later",
    )
    p.add_argument(
        "--plugins",
        metavar="FOLDER",
        help="for developers: test the plug-ins of this folder instead of Natron's",
    )
    # a program to run as NatronRenderer: wrappers, the offline test
    p.add_argument("--renderer", help=argparse.SUPPRESS)
    return p.parse_args()


def main():
    """Makes the folder and the report, and runs the tests. Returns the exit status."""
    args = parse_args()
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")  # a console may not have the characters of a path
    if WINDOWS:
        # inherited by NatronRenderer: no dialog waits for a click after a crash or a missing DLL
        try:
            import ctypes

            ctypes.windll.kernel32.SetErrorMode(0x0001 | 0x0002)
        except (ImportError, AttributeError, OSError):
            pass
    renderer = os.path.abspath(args.renderer) if args.renderer else None
    if args.natron and not renderer:
        renderer = renderer_in(args.natron)
    if args.natron and not renderer:
        sys.exit("No NatronRenderer in the folder given with --natron")
    renderer = renderer or find_renderer(is_interactive())

    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    work = None
    here = os.path.dirname(os.path.abspath(__file__))
    for folder in [args.output] if args.output else [here, os.getcwd()]:
        try:
            if "%v" in os.path.abspath(folder).lower():
                raise OSError("Natron replaces %v in the name of a folder")
            work = os.path.join(os.path.abspath(folder), "natron-gpu-test-" + stamp)
            os.mkdir(work)
            try:
                path = os.path.join(os.path.dirname(work), "natron-gpu-report-%s.txt" % stamp)
                with open(path, "w"):
                    break
            except OSError:  # (C:\ lets a user create folders, not files)
                os.rmdir(work)
                raise
        except OSError as e:
            error, work = e, None
    if not work:
        sys.exit("Can't write there, use --output: %s" % error)
    scrub = Scrubber(
        [
            ("<test folder>", work),
            ("<Natron>", os.path.dirname(os.path.dirname(renderer))),
            ("<plug-ins>", args.plugins or ""),
            ("<folder>", os.path.dirname(work)),
            ("<home>", os.path.expanduser("~")),
        ]
    )
    report = Report(path, scrub)
    natron = Natron(renderer, work, args.limit, args.plugins and os.path.abspath(args.plugins))
    status = 1
    try:
        status = run_tests(args, natron, report)
    except KeyboardInterrupt:
        report.last = "RESULT: NOT FINISHED: stopped by the user"
    except Exception:
        report.head += ["", "The script itself failed:"] + traceback.format_exc().splitlines()
        report.last = "RESULT: NOT FINISHED: the script itself failed"
    finally:
        report.save(work)
        for d in glob.glob(os.path.join(glob.escape(work), "*cache*")):
            shutil.rmtree(d, ignore_errors=True)
    print()
    print("The report: " + report.path)
    print("Have a look at it, then attach it to " + ISSUE)
    print("You can delete the folder " + work)
    if natron.stuck:
        print("NatronRenderer doesn't stop: end the process %d yourself." % natron.stuck)
    print()
    print(scrub(report.last))
    return status


def run_tests(args, natron, report):
    """Fills the report, and saves it after each case. Returns the exit status."""
    start = time.monotonic()
    print("Starting Natron...", flush=True)
    report.head = [datetime.date.today().isoformat()] + system_lines()
    info = natron.run("info", "info")
    problem = failed(info, natron.limit)
    if problem:
        report.head += ["", "Natron doesn't start: %s, %s" % problem]
        report.head += info["log"].splitlines()[-40:]
        report.last = "RESULT: PROBLEMS FOUND: NatronRenderer doesn't start (%s)" % problem[1]
        return 1
    i = info["result"]
    version = "%s %s%s" % (
        ".".join(str(v) for v in i["version"]),
        i["status"],
        " %d" % i["build"] if i["build"] else "",
    )
    report.head += ["Natron: " + version]
    devices = [s for s in info["log"].splitlines() if re.match(r"(CUDA|Metal|OpenCL|OpenGL): ", s)]
    report.head += ["Natron says: " + s for s in devices]
    print("\n".join(report.scrub(s) for s in report.head[1:]))
    beta1 = i["version"] >= [2, 6, 0] and i["status"] in ("Beta", "RC", "Release")
    if not i["gpuAPIOrder"] or not (beta1 or args.any_version):
        report.last = "RESULT: NOTHING WAS TESTED: this needs Natron 2.6.0-beta1 or later, this is "
        report.last += version
        return 1
    has = {a: any(re.match(a + ": .*: found", s) for s in devices) for a in (args.api, "OpenCL")}
    found = has[args.api]
    cases = [c for c in CASES if re.search(args.only, c)]
    few = [c for c in OPENCL_CASES if c in cases]
    if found:
        groups = [("%s against the CPU" % args.api, cases, args.api + ",CPU", args.api)]
        if args.api == "CUDA" and has["OpenCL"]:  # (the macOS plug-ins have no OpenCL)
            groups.append(("OpenCL against the CPU", few, "OpenCL,CPU", "OpenCL"))
    else:
        title = "%s was not found: what renders without it, against the CPU" % args.api
        groups = [(title, few, "%s,OpenCL,CPU" % args.api, None)]
    total, n = sum(len(g[1]) for g in groups), 0
    print("\n%d tests, about 3 to 10 minutes. The first ones are the slowest: the driver" % total)
    print("compiles the GPU code of each plug-in once, up to half a minute each. The PC may be")
    print("slow meanwhile. Ctrl-C stops the test.\n", flush=True)
    for title, names, order, want in groups:
        group = {"title": title, "results": []}
        report.groups.append(group)
        for name in names:
            n += 1
            late = time.monotonic() - start > 60 * args.max_minutes
            if late or natron.stuck:
                why = "past %g minutes" % args.max_minutes
                why = "a render can't be stopped" if natron.stuck else why
                r = {"case": name, "verdict": "NOT RUN", "why": why, "api": "-", "log": ""}
                r.update(gpu=None, cpu=None, diff=None)
            else:
                print("[%2d/%d] %-22s " % (n, total, name), end="", flush=True)
                r = check(natron, name, order, "cpu" if want and name in CPU_CASES else want)
                text = "%s, %s" % (r["verdict"], r["api"])
                if r["cpu"] is not None:
                    text += " %.2f s, CPU %.2f s" % (r["gpu"], r["cpu"])
                print(report.scrub(text + (": " + r["why"] if r["why"] else "")), flush=True)
            group["results"].append(r)
            report.save()
    report.head.append("Duration: %d minutes %d s" % divmod(time.monotonic() - start, 60))
    report.last, status = conclusion(report.groups, args.api, found)
    return status


if os.environ.get("GPU_REPORT_CASE"):
    inside_natron()
elif __name__ == "__main__":
    code = 1
    try:
        code = main()
    except SystemExit as e:
        code = e.code
        if isinstance(code, str):
            print(code)
            code = 1
    except Exception:
        traceback.print_exc()
    if WINDOWS and is_interactive():
        try:
            input("Press Enter to close. ")  # (the window of a double click closes at the end)
        except (EOFError, KeyboardInterrupt):
            pass
    sys.exit(code)
