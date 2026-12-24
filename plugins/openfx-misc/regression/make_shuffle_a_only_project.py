"""Makes shuffle_a_only_2.5.0.ntp, the Natron 2.5.0 project of the shuffle_a_only cases.

Run it with the official Natron 2.5.0, from the directory the project goes in:

    cd regression && NatronRenderer -t make_shuffle_a_only_project.py

A Constant "Src", colour (0.1, 0.2, 0.3, 0.4), connected to input A only of a Shuffle 2
("Shuffle2") and a Shuffle 3 ("Shuffle3"), input B left unconnected, with output R from A's
blue, G from A's green, B from A's red and A from A's alpha (cases.py's
SHUFFLE_A_ONLY_SOURCE and SHUFFLE_A_ONLY_CHANNELS).
Natron 2.5.0's Python API has no ChoiceParam.getOptions(): the options are read one by one.
Natron 2.5.0's NatronRenderer exits with status 1 after the script, from a crash at its exit;
the project is saved before.
"""

import os

import NatronEngine  # pylint: disable=import-error

SELECTION = (("outputR", "B"), ("outputG", "G"), ("outputB", "R"), ("outputA", "A"))


def main():
    """Builds the project and saves it in the current directory."""
    app = NatronEngine.natron.getInstance(0)
    src = app.createNode("net.sf.openfx.ConstantPlugin")
    src.setScriptName("Src")
    src.getParam("color").set(0.1, 0.2, 0.3, 0.4)
    for major in (2, 3):
        node = app.createNode("net.sf.openfx.ShufflePlugin", major)
        node.setScriptName("Shuffle%d" % major)
        labels = [node.getInputLabel(i) for i in range(node.getMaxInputCount())]
        assert node.connectInput(labels.index("A"), src), "cannot connect A"
        for name, channel in SELECTION:
            p = node.getParam(name)
            options = [p.getOption(i) for i in range(p.getNumOptions())]
            p.setValue(options.index("A.uk.co.thefoundry.OfxImagePlaneColour." + channel))
    assert app.saveProjectAs(os.path.join(os.getcwd(), "shuffle_a_only_2.5.0.ntp"))


main()
