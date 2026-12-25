# openfx-io's writers at a render scale, headless (NatronRenderer -t): a project with an image sequence writer
# (WritePNG, else WriteOIIO) and a movie writer (WriteFFmpeg), both fed by ReadPFM, rendered by
# "NatronRenderer -w ... <project> 1-3", once without --render-scale, and twice with --render-scale 0.5: to
# the Proxy Files of the project, for its Proxy Scale 0.5, and to those given with --proxy-file. Without it,
# the Files are full size (200x120) and no Proxy File is written; at 1/2, every frame of the sequence and the
# movie are 100x60, in the Proxy Files only: a render at a reduced scale never writes to the File. The sizes
# are read back: the PNG header of each frame, and the region of definition that ReadFFmpeg gives the movie.
# --render-scale 0.25 fails (exit status 1) with the writers' message, and writes nothing: Natron never sets
# the Proxy Scale. run_tests.sh gives the NatronRenderer to run in NATRON_RENDERER and a work directory in
# IO_TEST_OUT; the NatronRenderer processes run under NATRON_TEST_WRAPPER, if set, as this one does. Skipped
# if a plug-in is missing from OFX_PLUGIN_PATH.
import os
import struct
import subprocess

from NatronEngine import natron
from natronheadless import Skipped, check, require_plugins, run

READER = "fr.inria.openfx.ReadPFM"
SEQUENCE_WRITERS = ("fr.inria.openfx.WritePNG", "fr.inria.openfx.WriteOIIO")
MOVIE_WRITER = "fr.inria.openfx.WriteFFmpeg"
MOVIE_READER = "fr.inria.openfx.ReadFFmpeg"
WIDTH, HEIGHT = 200, 120
FRAMES = (1, 2, 3)
# what run_tests.sh gives NatronRenderer: no settings, no default OpenFX locations, no bundled plug-ins
SETTINGS = ["--no-settings", "--setting", "useStdOFXPluginsLocation=False", "--setting", "useBundledPlugins=False"]


def write_pfm(path):
    """A WIDTH x HEIGHT colour PFM image: a horizontal ramp."""
    with open(path, "wb") as f:
        f.write(b"PF\n%d %d\n-1.0\n" % (WIDTH, HEIGHT))
        row = b"".join(struct.pack("<3f", x / float(WIDTH), 0.5, 1.0 - x / float(WIDTH)) for x in range(WIDTH))
        f.write(row * HEIGHT)


def png_size(path):
    """The (width, height) in the IHDR chunk of the PNG file path, or None if it is not a PNG file."""
    try:
        with open(path, "rb") as f:
            header = f.read(24)
    except OSError:
        return None
    if len(header) < 24 or header[:8] != b"\x89PNG\r\n\x1a\n" or header[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", header[16:24])


def render(project, out, name, scale, proxy_files, failure=None):
    """Renders frames 1-3 of the two writers of project with NatronRenderer, at scale (None: no --render-scale),
    with their Files in <out>/<name>/, and their Proxy Files there too if proxy_files, else those of the project;
    returns the paths of the sequence (with ####) and of the movie, and of their Proxy Files. If failure is set, the
    render must fail (exit status 1) with that text in its output."""
    renderer = os.environ.get("NATRON_RENDERER", "")
    check(os.path.isfile(renderer), "NATRON_RENDERER (%r) is not a file: run the test with run_tests.sh" % renderer)
    folder = os.path.join(out, name)
    os.makedirs(folder)
    sequence = os.path.join(folder, "frame####.png")
    movie = os.path.join(folder, "movie.mov")
    if proxy_files:
        proxies = (os.path.join(folder, "proxy####.png"), os.path.join(folder, "proxy.mov"))
    else:
        proxies = project_proxies(out)
    cmd = os.environ.get("NATRON_TEST_WRAPPER", "").split() + [renderer] + SETTINGS + ["--cache-dir", os.path.join(folder, "cache")]
    if scale is not None:
        cmd += ["--render-scale", str(scale)]
    cmd += ["-w", "SequenceWriter", sequence, "-w", "MovieWriter", movie]
    if proxy_files:
        cmd += ["--proxy-file", "SequenceWriter", proxies[0], "--proxy-file", "MovieWriter", proxies[1]]
    cmd += [project, "1-3"]
    print("running: %s" % " ".join(cmd))
    p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       timeout=float(os.environ.get("NATRON_TEST_TIMEOUT", "600")) / 2, check=False)
    output = p.stdout.decode("utf-8", "replace")
    if p.returncode != 0 and not os.path.isfile(os.environ.get("OCIO", "")):
        # openfx-io's writers need an OpenColorIO configuration
        print(output)
        raise Skipped("the render failed and there is no OpenColorIO configuration: set OCIO")
    if failure is None:
        check(p.returncode == 0, "%s: exit status %d:\n%s" % (name, p.returncode, output))
    else:
        check(p.returncode == 1, "%s: exit status %d, not 1:\n%s" % (name, p.returncode, output))
        check(failure in output, "%s: %r is not in the output:\n%s" % (name, failure, output))
    return (sequence, movie), proxies


def project_proxies(out):
    """The Proxy Files of the sequence and movie writers in the project."""
    return os.path.join(out, "project", "proxy####.png"), os.path.join(out, "project", "proxy.mov")


def sequence_frames(sequence):
    """The files of the frames FRAMES of the sequence ("####": the frame number)."""
    return [sequence.replace("####", "%04d" % frame) for frame in FRAMES]


def movie_size(app, path):
    """The (width, height) of the movie path, as ReadFFmpeg reads it."""
    reader = app.createNode(MOVIE_READER)
    check(reader is not None, "createNode(%s) failed" % MOVIE_READER)
    reader.getParam("filename").set(path)
    rod = reader.getRegionOfDefinition(1, 0)
    reader.destroy()
    return int(rod.x2 - rod.x1), int(rod.y2 - rod.y1)


def main(app):
    ids = natron.getPluginIDs()
    sequence_writers = [p for p in SEQUENCE_WRITERS if p in ids]
    if not sequence_writers:
        raise Skipped("none of %s found (OFX_PLUGIN_PATH=%s)" % (", ".join(SEQUENCE_WRITERS),
                                                                  os.environ.get("OFX_PLUGIN_PATH", "")))
    require_plugins(READER, MOVIE_WRITER, MOVIE_READER)
    out = os.environ.get("IO_TEST_OUT") or os.getcwd()
    source = os.path.join(out, "source.pfm")
    write_pfm(source)

    app.addFormat("IOScale %dx%d 1" % (WIDTH, HEIGHT))
    app.getProjectParam("outputFormat").set("IOScale")
    reader = app.createNode(READER)
    check(reader is not None, "createNode(%s) failed" % READER)
    reader.getParam("filename").set(source)
    os.makedirs(os.path.join(out, "project"))
    for plugin, name, proxy in zip((sequence_writers[0], MOVIE_WRITER), ("SequenceWriter", "MovieWriter"),
                                   project_proxies(out)):
        writer = app.createNode(plugin)
        check(writer is not None, "createNode(%s) failed" % plugin)
        writer.setScriptName(name)
        writer.connectInput(0, reader)
        param = writer.getParam("proxy")
        check(param is not None, "%s has no Proxy File (proxy): openfx-io's writers have one since "
              "NatronGitHub/openfx-io#830" % plugin)
        param.set(proxy)
        # the render scale of the Proxy File: the renders at 0.5
        param = writer.getParam("proxyScale")
        check(param is not None, "%s has no Proxy Scale (proxyScale): openfx-io's writers have one since "
              "NatronGitHub/openfx-io#830" % plugin)
        param.set(0.5)
    project = os.path.join(out, "render_scale.ntp")
    check(app.saveProjectAs(project), "could not save %s" % project)
    print("project %s: %s and %s" % (project, sequence_writers[0], MOVIE_WRITER))

    # the Proxy Files of the project are written last, so that no case finds those of another
    for name, scale, proxy_files in (("full", None, False), ("half", 0.5, True), ("half-project", 0.5, False)):
        (sequence, movie), (proxy_sequence, proxy_movie) = render(project, out, name, scale, proxy_files)
        if scale is None:
            size, written, not_written = (WIDTH, HEIGHT), (sequence, movie), (proxy_sequence, proxy_movie)
        else:
            size, written, not_written = (WIDTH // 2, HEIGHT // 2), (proxy_sequence, proxy_movie), (sequence, movie)
        for path in sequence_frames(written[0]):
            got = png_size(path)
            print("%s: %s is %s" % (name, os.path.basename(path), got))
            check(got == size, "%s: %s is %s, not %s" % (name, path, got, size))
        got = movie_size(app, written[1])
        print("%s: %s is %s" % (name, os.path.basename(written[1]), got))
        check(got == size, "%s: %s is %s, not %s" % (name, written[1], got, size))
        not_written = sequence_frames(not_written[0]) + [not_written[1]]
        if proxy_files:
            # --proxy-file replaces the Proxy Files of the project
            not_written += sequence_frames(project_proxies(out)[0]) + [project_proxies(out)[1]]
        for path in not_written:
            check(not os.path.exists(path), "%s: %s was written" % (name, path))
    # Natron never sets the Proxy Scale: --render-scale 0.25 with the project's Proxy Scale 0.5 fails, with the
    # writers' message, and writes nothing
    (sequence, movie), (proxy_sequence, proxy_movie) = render(project, out, "quarter", 0.25, True,
                                                              failure="but Proxy Scale is 0.5")
    for path in sequence_frames(sequence) + [movie] + sequence_frames(proxy_sequence) + [proxy_movie]:
        check(not os.path.exists(path), "quarter: %s was written" % path)
    print("openfx-io writers: full-size Files without --render-scale, half-size Proxy Files at --render-scale 0.5, "
          "from the project or from --proxy-file, and --render-scale 0.25 refused for the Proxy Scale 0.5")


run(main)
