# openfx-io's writers at a render scale, headless (NatronRenderer -t): a project with an image sequence writer
# (WritePFM) and a movie writer (WriteFFmpeg), both fed by a 200x120 horizontal ramp that ReadPFM reads, rendered by
# "NatronRenderer -w ... <project> 1-3" four times: without --render-scale; with --render-scale 0.5 to the Proxy Files
# given with --proxy-file; with --render-scale 0.5 to the Proxy Files of the project, for its Proxy Scale 0.5; and with
# --render-scale 0.25. Without --render-scale, the Files are full size (200x120) and no Proxy File is written; at 1/2,
# the sequence and the movie are 100x60, in the Proxy Files only: a render at a reduced scale never writes to the File,
# -w replaces the Files of the project, and --proxy-file its Proxy Files. Every frame of the sequence is read back, its
# size and the first and last columns of its ramp, which tell a downscaled image from a crop; the movie's size is the
# region of definition that ReadFFmpeg gives its frame 1, and its frame range must be 1-3. --render-scale 0.25 fails
# (exit status 1) with the writers' message, and writes nothing: Natron never sets the Proxy Scale. run_tests.sh gives
# the NatronRenderer to run in NATRON_RENDERER and a work directory in IO_TEST_OUT; the NatronRenderer processes run
# under NATRON_TEST_WRAPPER, if set, as this one does, each with a fifth of NATRON_TEST_TIMEOUT. Skipped if a plug-in is
# missing from OFX_PLUGIN_PATH.
import os
import struct
import subprocess

from NatronEngine import natron
from natronheadless import Skipped, check, read_pfm_pixels, require_plugins, run

READER = "fr.inria.openfx.ReadPFM"
SEQUENCE_WRITER = "fr.inria.openfx.WritePFM"
MOVIE_WRITER = "fr.inria.openfx.WriteFFmpeg"
MOVIE_READER = "fr.inria.openfx.ReadFFmpeg"
WIDTH, HEIGHT = 200, 120
FRAMES = (1, 2, 3)
# the NatronRenderer processes that the test starts: four renders, each with a fifth of the test's timeout
RENDERS = 4
# how far the first and last columns of a render may be from the mean of the source columns that they cover: a
# box filter gives that mean, and another downscale is within a source pixel (0.005) of it; a crop of half the
# width is at least 0.25 off in one of the two columns, and a shift by one column of the reduced image 0.01 off
RAMP_TOLERANCE = 0.0075
# what run_tests.sh gives NatronRenderer: no settings, no default OpenFX locations, no bundled plug-ins
SETTINGS = ["--no-settings", "--setting", "useStdOFXPluginsLocation=False",
            "--setting", "useBundledPlugins=False"]


def ramp(x):
    """The colour of the column x of the source image."""
    return x / float(WIDTH), 0.5, 1.0 - x / float(WIDTH)


def write_pfm(path):
    """A WIDTH x HEIGHT colour PFM image: a horizontal ramp."""
    with open(path, "wb") as f:
        f.write(b"PF\n%d %d\n-1.0\n" % (WIDTH, HEIGHT))
        f.write(b"".join(struct.pack("<3f", *ramp(x)) for x in range(WIDTH)) * HEIGHT)


def pfm_size(path):
    """The (width, height) in the header of the PFM file path, or None if it is not a PFM file."""
    try:
        with open(path, "rb") as f:
            if f.readline().strip() not in (b"PF", b"Pf"):
                return None
            return tuple(int(v) for v in f.readline().split())
    except (OSError, ValueError):
        return None


def check_edge_columns(name, path, width):
    """The first and last columns of the frame path, width pixels wide, are the means of the source columns that
    they cover: the frame is the whole source, downscaled, not a crop of it."""
    scale = WIDTH // width
    row = HEIGHT * width // WIDTH // 2
    for column, first in ((0, 0), (width - 1, WIDTH - scale)):
        expected = [sum(ramp(x)[k] for x in range(first, first + scale)) / scale for k in range(3)]
        got = read_pfm_pixels(path, [(column, row)])[0]
        print("%s: %s, column %d %s (expected %s)" % (name, os.path.basename(path), column, got, expected))
        check(all(abs(g - e) <= RAMP_TOLERANCE for g, e in zip(got, expected)),
              "%s: the column %d of %s is %s, not %s within %g: not the downscaled source" %
              (name, column, path, got, expected, RAMP_TOLERANCE))


def render(project, out, name, scale, proxy_files, failure=None):
    """Renders frames 1-3 of the two writers of project with NatronRenderer, at scale (None: no --render-scale),
    with their Files in <out>/<name>/, and their Proxy Files there too if proxy_files, else those of the project;
    returns the paths of the sequence (with ####) and of the movie, and of their Proxy Files. If failure is set, the
    render must fail (exit status 1) with that text in its output."""
    renderer = os.environ.get("NATRON_RENDERER", "")
    check(os.path.isfile(renderer), "NATRON_RENDERER (%r) is not a file: run the test with run_tests.sh" % renderer)
    folder = os.path.join(out, name)
    os.makedirs(folder)
    sequence = os.path.join(folder, "frame####.pfm")
    movie = os.path.join(folder, "movie.mov")
    if proxy_files:
        proxies = (os.path.join(folder, "proxy####.pfm"), os.path.join(folder, "proxy.mov"))
    else:
        proxies = project_proxies(out)
    cmd = os.environ.get("NATRON_TEST_WRAPPER", "").split() + [renderer] + SETTINGS
    cmd += ["--cache-dir", os.path.join(folder, "cache")]
    if scale is not None:
        cmd += ["--render-scale", str(scale)]
    cmd += ["-w", "SequenceWriter", sequence, "-w", "MovieWriter", movie]
    if proxy_files:
        cmd += ["--proxy-file", "SequenceWriter", proxies[0], "--proxy-file", "MovieWriter", proxies[1]]
    cmd += [project, "1-3"]
    print("running: %s" % " ".join(cmd))
    p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       timeout=float(os.environ.get("NATRON_TEST_TIMEOUT", "600")) / (RENDERS + 1), check=False)
    output = p.stdout.decode("utf-8", "replace")
    if failure is None and p.returncode != 0 and not os.path.isfile(os.environ.get("OCIO", "")):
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
    return os.path.join(out, "project", "proxy####.pfm"), os.path.join(out, "project", "proxy.mov")


def project_files(out):
    """The Files of the sequence and movie writers in the project, which every render replaces with -w."""
    return os.path.join(out, "project", "frame####.pfm"), os.path.join(out, "project", "movie.mov")


def sequence_frames(sequence):
    """The files of the frames FRAMES of the sequence ("####": the frame number)."""
    return [sequence.replace("####", "%04d" % frame) for frame in FRAMES]


def movie_size_and_range(app, path):
    """The (width, height) of frame 1 of the movie path, as ReadFFmpeg reads it, and its frame range."""
    reader = app.createNode(MOVIE_READER)
    check(reader is not None, "createNode(%s) failed" % MOVIE_READER)
    reader.getParam("filename").set(path)
    rod = reader.getRegionOfDefinition(1, 0)
    frames = reader.getParam("originalFrameRange").get()
    reader.destroy()
    return (int(rod.x2 - rod.x1), int(rod.y2 - rod.y1)), (frames.x, frames.y)


def main(app):
    require_plugins(READER, SEQUENCE_WRITER, MOVIE_WRITER, MOVIE_READER)
    out = os.environ.get("IO_TEST_OUT") or os.getcwd()
    source = os.path.join(out, "source.pfm")
    write_pfm(source)

    app.addFormat("IOScale %dx%d 1" % (WIDTH, HEIGHT))
    app.getProjectParam("outputFormat").set("IOScale")
    reader = app.createNode(READER)
    check(reader is not None, "createNode(%s) failed" % READER)
    reader.getParam("filename").set(source)
    os.makedirs(os.path.join(out, "project"))
    for plugin, name, path, proxy in zip((SEQUENCE_WRITER, MOVIE_WRITER), ("SequenceWriter", "MovieWriter"),
                                         project_files(out), project_proxies(out)):
        writer = app.createNode(plugin)
        check(writer is not None, "createNode(%s) failed" % plugin)
        writer.setScriptName(name)
        writer.connectInput(0, reader)
        writer.getParam("filename").set(path)
        if plugin == SEQUENCE_WRITER:
            # Natron's Write node picks WriteOIIO for a .pfm File by default: WritePFM, chosen with a File of the
            # same extension as those of -w, stays the encoder when -w sets the File
            writer.getParam("encodingPluginChoice").set(SEQUENCE_WRITER)
            encoder = writer.getParam("encodingPluginID").get()
            check(encoder == SEQUENCE_WRITER, "the encoder of %s is %s, not %s" % (name, encoder, SEQUENCE_WRITER))
            # PFM has no alpha channel
            writer.getParam("outputComponents").set("RGB")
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
    print("project %s: %s and %s" % (project, SEQUENCE_WRITER, MOVIE_WRITER))

    # the Proxy Files of the project are written last, so that no case finds those of another
    for name, scale, proxy_files in (("full", None, False), ("half", 0.5, True), ("half-project", 0.5, False)):
        (sequence, movie), (proxy_sequence, proxy_movie) = render(project, out, name, scale, proxy_files)
        if scale is None:
            size, written, not_written = (WIDTH, HEIGHT), (sequence, movie), (proxy_sequence, proxy_movie)
        else:
            size, written, not_written = (WIDTH // 2, HEIGHT // 2), (proxy_sequence, proxy_movie), (sequence, movie)
        for path in sequence_frames(written[0]):
            got = pfm_size(path)
            print("%s: %s is %s" % (name, os.path.basename(path), got))
            check(got == size, "%s: %s is %s, not %s" % (name, path, got, size))
            check_edge_columns(name, path, size[0])
        got, frames = movie_size_and_range(app, written[1])
        print("%s: %s is %s, frames %s" % (name, os.path.basename(written[1]), got, frames))
        check(got == size, "%s: %s is %s, not %s" % (name, written[1], got, size))
        check(frames == (FRAMES[0], FRAMES[-1]), "%s: %s has the frames %s, not %s" %
              (name, written[1], frames, (FRAMES[0], FRAMES[-1])))
        not_written = sequence_frames(not_written[0]) + [not_written[1]]
        # -w replaces the Files of the project
        not_written += sequence_frames(project_files(out)[0]) + [project_files(out)[1]]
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
