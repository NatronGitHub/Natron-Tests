# Natron-Tests: integration suite
Render tests of Natron: each test renders a Natron project with NatronRenderer and compares the frames with its reference images, using OpenImageIO's `idiff`.

The initial test suite was written by Alexandre Gauthier-Foichat.

The main repository of Natron is [here](https://github.com/NatronGitHub/Natron).

To run the tests, you need a fully-featured Natron (with its bundled plug-ins) and `idiff` on the `PATH` (or in `$COMPARE`).

Known failures are listed in `known_failures/` (see its README.md): `runTests.sh` reports them as `KNOWN FAIL`, a listed test that passes as `UNEXPECTED PASS`, writes the counts and `RESULT: PASS` or `RESULT: FAIL` to `summary.txt`, and exits with status 1 when a test that isn't listed fails or a listed test passes.

A test whose configuration files all need a later Natron (see `min-natron-version` in "Adding a new test") is reported as `SKIP`, counted on the `SKIP:` line of `summary.txt`, and is neither a pass nor a failure.

`bash runTests_test.sh` checks this counting without Natron, on the results of fake custom tests (see "Adding a new test"), one of them written with CRLF line endings (as Python writes them on Windows), and on fake render tests with and without `min-natron-version`.

`runTests.sh` works in the current directory: from the repository root, run

    cd integration
    ./runTests.sh <NATRON_RENDERER_BINARY_ABSOLUTE_FILE_PATH>

Set `TEST` to a list of test names (`TEST="TestBlur TestCrop"`) to run only those, or `TESTCUSTOM` to a list of custom tests (`TESTCUSTOM=TestPY`, see "Adding a new test"). The `Spaceship` and `BayMax` tests, and their 2.6 versions `Spaceship26` and `BayMax26` (the same projects with their nodes at the latest versions of their plug-ins, which read the images of the old tests), render example projects whose images (about 340 MB) are downloaded from SourceForge the first time a run renders them; set `SRCDIR` to the directory that holds their zips (`Natron_2.3.12_Spaceship.zip`, `Natron_2.3.12_BayMax.zip`) to use a copy.

Each render and each custom test runs under a time limit of `TEST_TIME_LIMIT` seconds (default 3600), through GNU `timeout` (`gtimeout` on macOS, from coreutils): one still running at the limit gets SIGTERM, then SIGKILL 60 s later, and fails. Set `RUN_WITH_BACKTRACE` to the path of Natron's `tools/jenkins/run-with-backtrace.sh` to have it print the backtraces of all the threads of the hung program (gdb or lldb) before it is stopped, as Natron's package tests do; a `RUN_WITH_BACKTRACE` that isn't a file is an error.

Make sure that Natron is using the version of the plug-ins that you expect (whether they are system-wide or bundled) and that it can have access to the OpenColorIO configuration files. (Should be located in ../Resources relative to the NatronRenderer binary)

Adding a new test
-----------------

Each test is a sub-directory which should contain the following:

- A Natron project highlighting the feature to test. If any input images are to be used, place them next 
to the .ntp file and refer to them correctly in the Reader node using relative paths. 

- A configuration file named "conf" containing the following line:
    - Optional first line: `min-natron-version X.Y` (or `X.Y.Z`), the oldest Natron that the test runs on. The lines below then follow it. `runTests.sh` reads the version of the Natron under test from `NatronRenderer --version` (it prints "Natron version 2.6 at commit ..."), compares the numbers one by one (2.10 is later than 2.6, and 2.6 is the same as 2.6.0), and skips the configuration file on an older Natron, printing why. That version is the one that the Natron build reports, set in `Global/Macros.h` on its branch, and a development build between two releases reports the last version set there: write the version that the branch reports when the feature or fix that the test needs lands, not the number of the next release, or the builds that have the fix would skip the test until the version is bumped. If the version can't be read, the configuration files that need a minimum version fail, and so does the run (`CONF ERRORS` in `summary.txt`), even for a known failure; the other configuration files run. A value that isn't a version fails in the same way.
    - Line 1: the filename of the Natron project.
    - Line 2: the frame-range to test against the reference images. For example if you want to test the project against all reference images going from 1 to 10 (included), use 1 10 
    - Line 3: The script-name of the node in the project which has produced the reference frames.
    - Line 4: The file-extension of the reference images. This should be something that the Write node of Natron can output.
      It may be followed by the bit depth to write, as an option of WriteOIIO's "bitDepth" parameter: `png 16i` writes 16-bit PNGs (the FFmpeg reader tests, `TestRead*`, use it so that the comparison doesn't go through a lossy 8-bit JPEG). Without it, the writer chooses the bit depth (8 bits for jpg and png).
    - Line 5: (optional) The quality level (0-100) of the image to write for compression methods that allow a variable amount of compression. The default is 85.

Lines 1 to 4 are required: a configuration file that lacks one fails, and so does the run (`CONF ERRORS` in `summary.txt`), even for a known failure. The last line may lack its newline.

A correct configuration file could be as such:

    test.ntp
    1 1
    Blur1
    jpg
    10

A test may have up to four more configuration files, `conf2` to `conf5`, in the same format, each with its own frame range and output node; the test passes when they all pass. Each may have its own `min-natron-version`: a test whose every configuration file is skipped is a `SKIP`, and one where some are skipped and the others pass is a `PASS`.

A configuration file that needs Natron 2.6 or later:

    min-natron-version 2.6
    test.ntp
    1 1
    Blur1
    jpg
    10

- Reference output images must be in a lightweight file format (such as jpg) with bad quality compression. We do not really care about the quality since a compression applied on the similar image should yield the same result. Note that output images should tend to be relatively small. There should be exactly the same amount of reference images than specified in the frame-range of the configuration file. 
    They should be named *reference* in sequence, that is the Write node that produced them should have a filename such as **/path/to/reference#.jpg**.
    The Write node that produced them should have had its parameter named "Format type" set to the value "Project format" (the default).

- Optional data can be added in the directory for debugging purposes, like similar projects made on other softwares so that the user can compare the result amongst softwares.

You can submit new tests with a [pull-request](https://github.com/NatronGitHub/Natron-Tests/pulls) containing the new test sub-directory of `integration/`. It will be accepted if it is respecting the points above.

Finally in runTests.sh add the directory name of your test to the TEST_DIRS variable.

A custom test, one that the configuration file can't describe, is a sub-directory with a `script.sh` instead, which `runTests.sh` runs from that directory as `bash script.sh <NatronRenderer> <ffmpeg> <idiff>`, with `RESULTS` (the file `result.txt`) and `FAILED_DIR` (the directory `failed/`) in its environment; add its name to the CUSTOM_DIRS variable. It appends one line per sub-test to `$RESULTS`, `<test>/<sub-test> : PASS` or `<test>/<sub-test> : FAIL` (for example `TestCMD/1 : FAIL`), and exits with status 0 if every sub-test passed, 1 if one failed. The sub-tests are its results, each counted on its own and listed on its own in `known_failures/`. The test itself gets a result, a FAIL, only when the script fails without saying which sub-test (another exit status, a timeout, or status 1 without a FAIL line), or when it writes no line: a test that writes no result has tested nothing.


FFmpeg reader tests
-------------------

The `TestRead*` tests read one frame of a movie with ReadFFmpeg and write it as a 16-bit PNG (`png 16i` in `conf`), compared with a per-codec tolerance (the `case` before the comparison in `runTests.sh`): exact up to 1e-4 for the codecs that decode identically on every CPU, and up to 1% of the pixels, none over 0.08, for the IDCT codecs.

- **References:** the Linux x86_64 outputs of the Natron Linux packages run 46003895608 (Natron RB-2.6, openfx-io 20907ce, FFmpeg 9.0.2), whose ReadFFmpeg makes exact swscale conversions (rounding, last column, 16-bit white).
- **x86_64 against aarch64** (Linux, same run): PNG, QuickTime RLE, H.264 and SVQ1 are identical; ProRes differs by at most 1/65535. The IDCT codecs (MJPEG, FLV1/H.263, MPEG-1, MPEG-2, MPEG-4 part 2), whose IDCT isn't bit-exact across CPUs, differ in at most 0.31% of the pixels over 1e-4 (3.3 times under the 1% limit) and 0.07% over 0.008, with a max of 0.023 (MPEG-1). On arm64, idiff prints a WARNING for all 14 of them; on x86_64 they match the references.
- **Regenerating:** with an FFmpeg of the same major version, run the tests on Linux x86_64, then `for t in TestRead*; do cp $t/output1.png $t/reference1.png; done`, and check the aarch64 outputs against the new references.

Comparison
-----------

`runTests.sh` compares each frame with OpenImageIO's `idiff` (`$COMPARE`, default `idiff`):

    idiff referenceN.ext outputN.ext -o compN.ext <tolerance options>

The tolerance options are `IDIFF_OPTS` in `runTests.sh` (tuned to pass BayMax and Spaceship), or, for a few tests, the per-test options in the `case` before the comparison. A frame fails when `idiff` reports `FAILURE`; its reference, output and difference images are then copied to `failed/`.

Generating test videos
----------------------

    ffmpeg -f lavfi  -i testsrc=size=512x512 -vframes 2 -vcodec mpeg2video input.avi
    ffmpeg -f lavfi  -i testsrc=size=512x512 -vframes 2 -vcodec prores_ks -profile:v 4444 input.avi
    ffmpeg -f lavfi  -i testsrc=size=512x512 -vframes 2 -vcodec dnxhd -profile:v dnxhr_lb out.mov
    
The 2.6 projects
----------------

`BayMax26` and `Spaceship26` test the 2.6 versions of the BayMax and Spaceship projects, in which every node has the latest version of its plug-in, except the nodes that a PyPlug's script makes inside it (their confs need Natron 2.6 or later, `min-natron-version 2.6`). The old projects stay as they are, to test that old projects still render as they did. Three tools make and check the 2.6 projects:

- `make_26_project.py`, run in NatronRenderer, generates a 2.6 project from an old one and a spec, the test's `make_26.py` (see its docstring): it upgrades every node with Natron's node upgrade, sets the parameters that the spec lists so that the upgraded nodes give the old output, or as close to it as their parameters allow, makes the project read the old test's images, and writes a report of what it did next to the project.
- `diff_projects.py` renders nodes of the old and the 2.6 project and compares them, node by node, to find the first node whose upgrade changed the output.
- `benchmark_projects.py` times the renders of both projects, several runs each.

Each test's README lists the adjustments, the differences from the old project that no parameter undoes (a plug-in's new algorithm), and the benchmark.
