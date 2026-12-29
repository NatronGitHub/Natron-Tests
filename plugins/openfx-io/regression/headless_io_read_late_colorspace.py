# openfx-io #851 (https://github.com/NatronGitHub/openfx-io/pull/851), headless (NatronRenderer -t): a Read whose file
# is missing when its File name is set (a project saved before its footage is downloaded, as Natron's tutorial projects
# are). openfx-io's readers can't guess the File Colorspace, the premultiplication or the components then, and keep
# their defaults (the scene_linear role for ReadOIIO). Before #851, they kept them when the project loaded with the file
# there; now the reader guesses them at the load, as a Read created on that file does (an 8-bit JPEG file: not linear,
# RGB). The test checks the File Colorspace and the Output Components (openfx-io's own test-reader-late-guess checks the
# premultiplication too). A Read whose File Colorspace the user set while the file was missing keeps it. A Read of an
# image sequence (a #### pattern, frames 1001 to 1003) that is missing gets the frame range 1..1; when the project loads
# with the files there, it gets the frame range, the Starting Time and the File Colorspace of a Read created on the
# sequence. run_tests.sh gives a work directory in IO_TEST_OUT. Skipped if ReadOIIO is missing from OFX_PLUGIN_PATH.
import base64
import os

from natronheadless import check, require_plugins, run

READER = "fr.inria.openfx.ReadOIIO"
# an 8x8 grey 8-bit JPEG file, written by oiiotool --pattern constant:color=0.5,0.5,0.5 8x8 3 -d uint8 (its Exif holds
# the OpenImageIO version, and no colorspace)
JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/4QBhRXhpZgAASUkqAEcAAABPcGVuSW1hZ2VJTyAzLjIuMy4wIDogNUQzRkRDQjdCMjdE"
    "M0YxQjExOTZFMTRFNUQwQjJCQzJBREEzRjNDNwABADEBAgA/AAAACAAAAAAAAAD/2wBDAAEBAQEBAQEBAQEBAQEBAQIBAQEB"
    "AQIBAQECAgICAgICAgIDAwQDAwMDAwICAwQDAwQEBAQEAgMFBQQEBQQEBAT/2wBDAQEBAQEBAQIBAQIEAwIDBAQEBAQEBAQE"
    "BAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAT/wAARCAAIAAgDASIAAhEBAxEB/8QAHwAAAQUBAQEB"
    "AQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS"
    "0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWW"
    "l5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEB"
    "AQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMz"
    "UvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOU"
    "lZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEA"
    "PwAooooA/9k="
)


def colorspace(node):
    """The File Colorspace of the Read node."""
    return node.getParam("ocioInputSpace").getValue()


def frame_range(node):
    """The First Frame and Last Frame of the Read node."""
    return (node.getParam("firstFrame").getValue(), node.getParam("lastFrame").getValue())


def create_read(app, filename, name=None):
    """A Read node of the app on filename, named name if given."""
    node = app.createNode("fr.inria.built-in.Read")
    check(node is not None, "createNode(fr.inria.built-in.Read) failed")
    if name is not None:
        node.setScriptName(name)
    node.getParam("filename").setValue(filename)
    return node


def get_node(app, name):
    """The node of the loaded project named name."""
    node = app.getNode(name)
    check(node is not None, "no %s in the loaded project" % name)
    return node


def main(app):
    """Saves a project whose Reads have missing files, writes the files, and checks the Reads after a load."""
    require_plugins(READER)
    out = os.environ.get("IO_TEST_OUT", os.getcwd())
    project = os.path.join(out, "late.ntp")
    image = os.path.join(out, "late.jpg")
    frames = [os.path.join(out, "seq.%04d.jpg" % frame) for frame in (1001, 1002, 1003)]
    for f in [image] + frames:
        if os.path.exists(f):
            os.remove(f)
    check(app.saveProjectAs(project), "could not save %s" % project)  # (so that [Project] is set)
    late = create_read(app, "[Project]/late.jpg", "LateRead")
    missing = colorspace(late)
    user = create_read(app, "[Project]/late.jpg", "UserRead")
    # the user picks another colorspace than the default, in the menu (a user edit, as from Python)
    menu = user.getParam("ocioInputSpaceIndex")
    options = menu.getOptions()
    picked = next((i for i in range(len(options)) if options[i] != menu.getValueID()), None)
    check(picked is not None, "the File Colorspace menu has no option but %s" % menu.getValueID())
    menu.setValue(picked)
    user_space = colorspace(user)
    seq = create_read(app, "[Project]/seq.####.jpg", "LateSequence")
    print("missing file: %s; set by the user: %s; missing sequence: %s, frames %d..%d" %
          ((missing, user_space, colorspace(seq)) + frame_range(seq)))
    check(app.saveProject(project), "could not save %s" % project)
    for f in [image] + frames:
        with open(f, "wb") as jpeg:
            jpeg.write(JPEG)
    loaded = app.loadProject(project)
    check(loaded is not None, "loadProject(%s) failed" % project)
    reference = create_read(loaded, "[Project]/late.jpg")
    guessed = colorspace(reference)
    print("a Read created on the file: %s" % guessed)
    check(guessed != missing,
          "the File Colorspace of an 8-bit JPEG file is %s, the default for a missing file" % guessed)
    check(user_space != guessed, "the colorspace picked for UserRead, %s, is the guessed one: the test can't tell a "
          "kept choice from a guess" % user_space)
    late = get_node(loaded, "LateRead")
    check(colorspace(late) == guessed, "LateRead: File Colorspace %s after the load, not %s (guessed)" %
          (colorspace(late), guessed))
    comps = late.getParam("outputComponents").getValue()
    reference_comps = reference.getParam("outputComponents").getValue()
    check(comps == reference_comps, "LateRead: Output Components %s, not %s" % (comps, reference_comps))
    user = get_node(loaded, "UserRead")
    check(colorspace(user) == user_space, "UserRead: File Colorspace %s after the load, not %s (set by the user)" %
          (colorspace(user), user_space))
    reference_seq = create_read(loaded, "[Project]/seq.####.jpg")
    print("a Read created on the sequence: frames %d..%d" % frame_range(reference_seq))
    check(frame_range(reference_seq) == (1001, 1003), "a Read created on the sequence: frames %d..%d, not 1001..1003" %
          frame_range(reference_seq))
    seq = get_node(loaded, "LateSequence")
    check(frame_range(seq) == frame_range(reference_seq), "LateSequence: frames %d..%d after the load, not %d..%d" %
          (frame_range(seq) + frame_range(reference_seq)))
    check(seq.getParam("startingTime").getValue() == 1001, "LateSequence: Starting Time %d after the load, not 1001" %
          seq.getParam("startingTime").getValue())
    check(colorspace(seq) == guessed, "LateSequence: File Colorspace %s after the load, not %s (guessed)" %
          (colorspace(seq), guessed))


run(main)
