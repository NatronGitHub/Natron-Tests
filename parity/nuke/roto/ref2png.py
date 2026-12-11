"""Run by "NatronRenderer -t": converts the reference EXRs of $CONV_DIR into the 16-bit RGBA PNGs of $CONV_OUT.

Each <case>_<frame>.exr (as refgen.py names them, the frame on 4 digits) becomes <case>_<frame>.png (the frame
without leading zeros): read by ReadOIIO, written through PFM files (in a temporary folder), with no colour conversion
and no metadata. Its size is the format of $CASES_JSON (the cases.json the EXRs were made from), times the case's
render_scale if it has one.
"""
import glob
import json
import os
import re
import shutil
import struct
import tempfile
import zlib

from NatronEngine import natron

FORMATS = set()  # the project formats added


def read_pfm(path):
    """Returns (width, height, channels, values) of a PFM image, rows from the bottom."""
    with open(path, "rb") as f:
        channels = 3 if f.readline().strip() == b"PF" else 1
        width, height = (int(v) for v in f.readline().split())
        endian = "<" if float(f.readline()) < 0 else ">"
        count = width * height * channels
        return width, height, channels, struct.unpack("%s%df" % (endian, count), f.read(count * 4))


def write_png16(path, width, height, values):
    """Writes RGBA values (rows from the bottom, clipped to [0, 1]) as a 16-bit PNG, with no other chunk."""
    raw = b""
    for y in reversed(range(height)):
        row = values[y * width * 4:(y + 1) * width * 4]
        raw += b"\x00" + struct.pack(">%dH" % len(row), *(int(round(min(max(v, 0.), 1.) * 65535)) for v in row))

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xffffffff)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 16, 6, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def convert(app, spec, exr, outdir, tmpdir):
    """Converts one EXR into its PNG."""
    match = re.match(r"(.+)_(\d{4})\.exr$", os.path.basename(exr))
    if not match:
        raise ValueError("%s: not named <case>_<frame>.exr" % exr)
    base, frame = match.group(1), int(match.group(2))
    scale = spec["cases"][base].get("render_scale", 1.)
    width, height = (int(round(v * scale)) for v in spec["format"])
    size = "Conv%dx%d" % (width, height)
    if size not in FORMATS:
        app.addFormat("%s %dx%d 1" % (size, width, height))
        FORMATS.add(size)
    reader = app.createReader(exr)
    app.getProjectParam("outputFormat").set(size)
    planes = []
    for comps, suffix in (("RGB", "rgb"), ("Alpha", "a")):
        path = os.path.join(tmpdir, "tmp_%s.pfm" % suffix)
        writer = app.createWriter(path)
        writer.connectInput(0, reader)
        writer.getParam("outputComponents").set(comps)
        writer.getParam("formatType").set("project")
        app.render(writer, frame, frame)
        writer.destroy()
        planes.append(read_pfm(path))
        os.remove(path)
    (w, h, _, rgb), (_, _, _, alpha) = planes
    if (w, h) != (width, height):
        raise ValueError("%s: rendered %dx%d, expected %dx%d" % (exr, w, h, width, height))
    values = []
    for i in range(width * height):
        values.extend((rgb[3 * i], rgb[3 * i + 1], rgb[3 * i + 2], alpha[i]))
    write_png16(os.path.join(outdir, "%s_%d.png" % (base, frame)), width, height, values)
    print("CONV", os.path.basename(exr), width, height)
    reader.destroy()


def main(app):
    """Converts every EXR of $CONV_DIR."""
    with open(os.environ["CASES_JSON"]) as f:
        spec = json.load(f)
    tmpdir = tempfile.mkdtemp()
    try:
        for exr in sorted(glob.glob(os.path.join(os.environ["CONV_DIR"], "*.exr"))):
            convert(app, spec, exr, os.environ["CONV_OUT"], tmpdir)
    finally:
        shutil.rmtree(tmpdir)


if __name__ == "__main__":
    status = 1
    try:
        main(natron.getInstance(0))
        status = 0
    finally:
        natron.quit(status)
