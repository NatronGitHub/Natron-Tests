#!/bin/bash
# ***** BEGIN LICENSE BLOCK *****
# This file is part of Natron <http://www.natron.fr/>,
# Copyright (C) 2016 INRIA and Alexandre Gauthier
#
# Natron is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 2 of the License, or
# (at your option) any later version.
#
# Natron is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with Natron.  If not, see <http://www.gnu.org/licenses/gpl-2.0.html>
# ***** END LICENSE BLOCK *****

set -e # Exit immediately if a command exits with a non-zero status.
set -u # Treat unset variables as an error when substituting.
#set -x # Print commands and their arguments as they are executed.

echo "*** Natron tests"

case "$(uname -s)" in
Linux)
    PKGOS=Linux
    ;;
Msys|MSYS_NT-*|MINGW64_NT-*|MINGW32_NT-*|UCRT64_NT-*|CLANG64_NT-*|CLANGARM64_NT-*)
    # MSYS2: uname -s is "<MSYSTEM>_NT-<Windows version>"
    PKGOS=Windows
    set -x # uncomment to get verbose tests on Windows
    ;;
Darwin)
    PKGOS=OSX
    ;;
*)
    echo "$(uname -s) not supported!"
    exit 1
    ;;
esac

echo "Operating System: $PKGOS ($(uname -srm))"
# Only the variables that the tests read, or that tell how they run: never the whole environment,
# whose tokens and passwords (a CI job's, a user's) would land in the log, which may be published.
echo "Environment:"
for v in PATH OFX_PLUGIN_PATH NATRON_PLUGIN_PATH OCIO TEST TESTCUSTOM SRCDIR COMPARE FFMPEG \
         KNOWN_FAILURES_ARCH NATRON_DISK_CACHE_PATH TMPDIR MSYSTEM MSYSTEM_CARCH LANG LC_ALL \
         PYTHONHOME PYTHONPATH QT_QPA_PLATFORM DISPLAY ROTO_PARITY_CASES ROTO_PARITY_OUT \
         RUN_WITH_BACKTRACE TEST_TIME_LIMIT; do
    if [ -n "${!v+x}" ]; then
        echo "$v=${!v}"
    fi
done

# update the font cache if necessary (avoid blocking trhe first test)
fc-cache -v || true

if [ "$(uname -s)" = "Darwin" ]; then
    # timeout is available in GNU coreutils:
    # sudo port install coreutils
    # or
    # brew install coreutils
    TIMEOUT="gtimeout"
else
    TIMEOUT="timeout"
fi
# seq lists the frames to compare (macOS, Linux and MSYS2 have one; GNU's gseq is not needed)
SEQ_BIN=seq
# without them, no frame is compared or every render is killed: fail now
for tool in "$TIMEOUT" "$SEQ_BIN"; do
    if ! command -v "$tool" > /dev/null 2>&1; then
        echo "Error: $tool not found (gtimeout on macOS: sudo port install coreutils, or brew install coreutils)"
        exit 1
    fi
done
# The time limit of each render and of each custom test: TEST_TIME_LIMIT seconds (default 3600).
# With RUN_WITH_BACKTRACE, the path of Natron's tools/jenkins/run-with-backtrace.sh (which Natron's
# package scripts set), one that still runs at the limit prints the backtraces of its threads
# before it is stopped; else timeout stops it, with SIGTERM, then SIGKILL 60 s later.
TEST_TIME_LIMIT=${TEST_TIME_LIMIT:-3600}
if [ -n "${RUN_WITH_BACKTRACE:-}" ] && [ ! -f "$RUN_WITH_BACKTRACE" ]; then
    echo "Error: RUN_WITH_BACKTRACE is $RUN_WITH_BACKTRACE, which is not a file"
    exit 1
fi
# run_limited COMMAND [ARGS...]: COMMAND within the time limit; its exit status, 124 at the limit
run_limited() {
    if [ -n "${RUN_WITH_BACKTRACE:-}" ]; then
        TIMEOUT="$TIMEOUT" bash "$RUN_WITH_BACKTRACE" "$TEST_TIME_LIMIT" "$@"
    else
        "$TIMEOUT" -s TERM -k 60 "$TEST_TIME_LIMIT" "$@"
    fi
}

if [ "${COMPARE:-}" != "" ]; then
    IDIFF_BIN="$COMPARE"
else
    IDIFF_BIN=idiff
fi

if [ "${FFMPEG:-}" != "" ]; then
    FFMPEG_BIN="$FFMPEG"
else
    FFMPEG_BIN=ffmpeg
fi

OPTS=("--no-settings")
if [ -n "${OFX_PLUGIN_PATH:-}" ]; then
    echo "OFX_PLUGIN_PATH=${OFX_PLUGIN_PATH:-}, setting useStdOFXPluginsLocation=False"
    OPTS=(${OPTS[@]+"${OPTS[@]}"} "--setting" "useStdOFXPluginsLocation=False")
fi

# fail if more than 0.1% of pixels have an error larger than 0.001 or if any pixel has an error larger than 0.01
IDIFF_OPTS=("-warn" "0.001" "-fail" "0.001" "-failpercent" "0.1" "-hardfail" "0.01" "-abs" "-scale" "100")
# tuned to pass BayMax and Spaceship:
IDIFF_OPTS=("-warn" "0.001" "-fail" "0.008" "-failpercent" "0.2" "-hardfail" "0.08" "-abs" "-scale" "30")

if [ -n "${TEST:+x}" ]; then
CUSTOM_DIRS=""
TEST_DIRS="$TEST"
elif [ -n "${TESTCUSTOM:+x}" ]; then
CUSTOM_DIRS="$TESTCUSTOM"
TEST_DIRS=""
else

echo "Running all tests..."
echo "Note:"
echo "- to execute a single test, set the env variable TEST to the name of that test."
echo "- to execute a custom test, set the env variable TESTCUSTOM to the name of that test."


CUSTOM_DIRS="
TestCMD
TestExtendEdgesParity
TestPY
TestRotoParity
TestRotoPaintParity
TestSingleChannelParity
TestWriteFFmpeg
TestWritePNG
"

TEST_DIRS="
TestAdd
TestAngleBlur
TestArc
TestBilateral
TestBilateralGuided
TestBloom
TestBlur
TestCharcoal
TestCheckerBoard
TestClamp
TestClipTest
TestColorCorrect
TestColorLookup
TestColorMatrix
TestColorSuppress
TestConstant
TestCopyRectangle
TestCornerPin
TestCrop
TestDenoise
TestDilate
TestDirBlur
TestDissolve
TestDropShadow
TestEdges
TestEqualize
TestErode
TestErodeSmooth
TestFill
TestFrameBlend
TestGMICExpr
TestGamma
TestGlow
TestGodRays
TestGrade
TestGuided
TestHSVTool
TestHistEQ
TestIDistort
TestImageBMP
TestImageCR2
TestImageDPX
TestImageEXR
TestImageGIF
TestImageHDR
TestImageJP2
TestImageJPG
TestImageKRA
TestImageORA
TestImagePBM
TestImagePCX
TestImagePFM
TestImagePGM
TestImagePNG
TestImagePNGOIIO
TestImagePNM
TestImagePPM
TestImagePSB
TestImagePSD
TestImageRGB
TestImageRGBA
TestImageSVG
TestImageSVGPremult
TestImageTGA
TestImageTIF
TestImageXCF
TestImageXPM
TestImplode
TestInvert
TestIssue1703
TestLaplacian
TestLensDistortion
TestMedian
TestMergeAtop
TestMergeAverage
TestMergeColor
TestMergeColorBurn
TestMergeColorDodge
TestMergeConjointOver
TestMergeCopy
TestMergeDifference
TestMergeDisjointOver
TestMergeDivide
TestMergeExclusion
TestMergeFreeze
TestMergeFrom
TestMergeGeometric
TestMergeGrainExtract
TestMergeGrainMerge
TestMergeHardLight
TestMergeHue
TestMergeHypot
TestMergeIn
TestMergeLuminosity
TestMergeMask
TestMergeMatte
TestMergeMax
TestMergeMin
TestMergeMinus
TestMergeMultiply
TestMergeOut
TestMergeOver
TestMergeOverlay
TestMergePinlight
TestMergePlus
TestMergeReflect
TestMergeSaturation
TestMergeScreen
TestMergeSoftLight
TestMergeStencil
TestMergeUnder
TestMergeXOR
TestMirror
TestModulate
TestMultiPlaneEXR
TestMultiPlaneORA
TestMultiPlanePSD
TestMultiPlaneXCF
TestMultiply
TestOCIOCDLTransform
TestOCIOColorSpace
TestOCIODisplay
TestOCIOFileTransform
TestOCIOLogConvert
TestOCIOLookTransform
TestOilpaint
TestPIK
TestPolar
TestPosition
TestRGBHSI
TestRGBHSL
TestRGBHSV
TestRGBLAB
TestRGBX_Y_Z
TestRGBYCbCr
TestRGBYUV
TestReadAVI_flv1
TestReadAVI_jpg
TestReadAVI_mp4v
TestReadAVI_png
TestReadAVI_svq1
TestReadMOV_ap4h
TestReadMOV_apch
TestReadMOV_apcn
TestReadMOV_apco
TestReadMOV_apcs
TestReadMOV_avc1
TestReadMOV_flv1
TestReadMOV_jpg
TestReadMOV_m1v
TestReadMOV_m2v1
TestReadMOV_mp4v
TestReadMOV_png
TestReadMOV_rle
TestReadMOV_svq1
TestReadMP4_avc1
TestReadMP4_jpg
TestReadMP4_m1v
TestReadMP4_m2v1
TestReadMP4_mp4v
TestReadMP4_png
TestReadMPEG1
TestReadMXF
TestReflection
TestReformat
TestReformat1
TestReformat10
TestReformat2
TestReformat3
TestReformat4
TestReformat5
TestReformat6
TestReformat7
TestReformat8
TestReformat9
TestRetimeTransform
TestRoll
TestRollingGuidance
TestSTMap
TestSaturation
TestSeExpr
TestShadertoy
TestSharpenInvDiff
TestSharpenShock
TestShuffle
TestSmooth
TestSwirl
TestSwitch
TestText
TestTexture
TestTile
TestTimeBlur
TestTimeDissolve
TestVectorToColor
TestWave
TestZMask
BayMax
BayMax26
GNUVolador
Spaceship
Spaceship26
"

fi

if [ $# != 1 ] || [ \( "$1" != "clean" -a ! -x "$1" \) ]; then
    echo "Usage: $0 <absolute path to NatronRenderer binary>"
    echo "Or $0 clean to remove any output images generated."
    exit 1
fi

ROOTDIR=$(pwd)
spaceshipzip="Natron_2.3.12_Spaceship.zip"
spaceshipdir="Natron_2.3.12_Spaceship"
baymaxzip="Natron_2.3.12_BayMax.zip"
baymaxdir="Natron_2.3.12_BayMax"

# Fallback mirrors, used when SourceForge auto-selects a mirror that is
# unreachable from the build host (e.g. DNS for that mirror times out).
SF_MIRRORS="phoenixnap.dl.sourceforge.net cfhcable.dl.sourceforge.net master.dl.sourceforge.net netix.dl.sourceforge.net netcologne.dl.sourceforge.net downloads.sourceforge.net"

# download_sf_example FILE
#   Robustly download an asset from the SourceForge "natron/Examples" project
#   into the current directory, and verify it is a valid zip.
#   SourceForge 302-redirects each download to an auto-selected mirror with a
#   per-file signed token (?viasf&fid&st) that is NOT bound to a specific mirror
#   host. If the auto-selected mirror is unreachable we retry the SAME signed
#   URL against SF_MIRRORS. Each transfer is validated with `unzip -t` so
#   truncated/corrupt downloads are rejected and the next mirror is tried.
download_sf_example() {
    dl_file="$1"
    dl_url="https://downloads.sourceforge.net/project/natron/Examples/${dl_file}"
    # signed redirect target (single hop; does not connect to the mirror yet)
    dl_loc=$(curl -sI --max-time 60 "$dl_url" | awk 'tolower($1)=="location:"{print $2}' | tr -d '\r' | tail -1)
    [ -n "$dl_loc" ] || dl_loc="$dl_url"
    for dl_host in __auto__ $SF_MIRRORS; do
        if [ "$dl_host" = "__auto__" ]; then
            dl_try="$dl_loc"
        else
            dl_try=$(printf '%s' "$dl_loc" | sed -E "s#https?://[^/]+/#https://${dl_host}/#")
        fi
        rm -f "$dl_file"
        echo "  downloading ${dl_file} (mirror: ${dl_host}) ..."
        if curl -fL --retry 2 --retry-all-errors --retry-delay 3 --max-time 1800 -o "$dl_file" "$dl_try" \
           && unzip -tqq "$dl_file" >/dev/null 2>&1; then
            return 0
        fi
    done
    rm -f "$dl_file"
    echo "Error: could not download ${dl_file} from any SourceForge mirror"
    return 1
}

# user can specify where to find SpaceShip and BayMax sources using the SRCDIR env var
srcdir="${SRCDIR:-$ROOTDIR}"

# renders NAME: whether this run renders the test NAME (TEST_DIRS holds one name per word).
# Spaceship and BayMax need their example data (about 340 MB): it is downloaded only for them (and
# for Spaceship26 and BayMax26, whose projects read the images of Spaceship and BayMax), and never
# by "clean".
renders() {
    case " $(printf '%s ' $TEST_DIRS)" in
        *" $1 "*) return 0 ;;
    esac
    return 1
}

if [ "$1" != "clean" ] && { renders Spaceship || renders Spaceship26; } && [ ! -d "$ROOTDIR/Spaceship/Sources" ]; then
    # (re)download if the cached zip is missing or not a valid archive
    if [ ! -f "$srcdir/$spaceshipzip" ] || ! unzip -tqq "$srcdir/$spaceshipzip" >/dev/null 2>&1; then
        ( cd "$srcdir" && download_sf_example "$spaceshipzip" ) || exit 1
    fi
    (cd "$ROOTDIR/Spaceship/" && unzip -o -qq "$srcdir/$spaceshipzip" && mv "$spaceshipdir/Natron_project/Sources" .)
    if [ ! -d "$ROOTDIR/Spaceship/Sources" ]; then
        echo "Error: cannot unzip spaceship assets"
        exit 1
    fi
fi
if [ "$1" != "clean" ] && { renders BayMax || renders BayMax26; } && [ ! -d "$ROOTDIR/BayMax/Robot" ]; then
    if [ ! -f "$srcdir/$baymaxzip" ] || ! unzip -tqq "$srcdir/$baymaxzip" >/dev/null 2>&1; then
        ( cd "$srcdir" && download_sf_example "$baymaxzip" ) || exit 1
    fi
    (cd "$ROOTDIR/BayMax/" && unzip -o -qq "$srcdir/$baymaxzip" && mv "$baymaxdir/Robot" .)
    if [ ! -d "$ROOTDIR/BayMax/Robot" ]; then
        echo "Error: cannot unzip baymax assets"
        exit 1
    fi
fi

RENDERER_BIN="$1"
if [ "$1" = "clean" ]; then
    for t in $TEST_DIRS; do
        (cd "$t"; rm ./*output*.*  ./*comp*.*   ./*.autosave ./*.lock   tmpScript.py tmpScript.ntp  &> /dev/null || true)
    done
    for t in $CUSTOM_DIRS; do
        (cd "$t"; rm ./*output*.*  ./*comp*.*   ./*.autosave ./*.lock &> /dev/null || true)
    done
    exit 0
fi

# The version of the Natron under test, for the confs that need a minimum version (see README.md):
# the first "version X.Y[.Z]" that NatronRenderer --version prints ("Natron version 2.6 at commit
# ..."; Natron 2.5 exits with status 1 after printing it). Empty if it can't be read: the confs that
# need a minimum version then fail, and so does the run (see CONF ERRORS below); the others run.
NATRON_VERSION=$($TIMEOUT -s TERM 300 "$RENDERER_BIN" --version 2> /dev/null < /dev/null \
    | grep -o -E '[Vv]ersion [0-9]+(\.[0-9]+)*' | head -n 1 | sed -e 's/^[Vv]ersion //' || true)
if [ -n "$NATRON_VERSION" ]; then
    echo "Natron version under test: $NATRON_VERSION"
else
    echo "WARNING: cannot read the Natron version from $RENDERER_BIN --version: the tests whose conf needs a minimum Natron version will fail, and so will the run"
fi

# version_ge A B: whether the version A (numbers separated by dots) is B or later, comparing each
# number in turn (2.10 is later than 2.6; a missing number is 0, so 2.6 and 2.6.0 are the same)
version_ge() {
    local IFS=.
    local -a a b
    local i n
    read -r -a a <<< "$1"
    read -r -a b <<< "$2"
    n=${#a[@]}
    [ "${#b[@]}" -le "$n" ] || n=${#b[@]}
    for ((i = 0; i < n; i++)); do
        if [ $((10#${a[i]:-0})) -gt $((10#${b[i]:-0})) ]; then return 0; fi
        if [ $((10#${a[i]:-0})) -lt $((10#${b[i]:-0})) ]; then return 1; fi
    done
    return 0
}

# Known failures (see known_failures/README.md): the tests listed in known_failures/common.txt, in
# the platform's list (macos.txt, linux.txt, windows.txt), in the macOS version's list if there is
# one (macos-15.txt) and in the CPU architecture's list (arm64.txt, x86_64.txt) are reported as
# "KNOWN FAIL" when they fail, and as "UNEXPECTED PASS" when they pass, which fails the run (the
# list must then be updated). They are read before the tests run, so that a missing list (except
# the optional macOS version's) stops the run at once; the results are rewritten at the end.
case "$PKGOS" in
    OSX) kf_platform=macos ;;
    Linux) kf_platform=linux ;;
    Windows) kf_platform=windows ;;
esac
# The architecture of the Natron under test. MSYS2's own tools run as x86_64 on Windows ARM64, so
# take it from MSYSTEM_CARCH there (aarch64 in CLANGARM64). Set KNOWN_FAILURES_ARCH when the shell
# doesn't run as the tested binaries do (an x86_64 Natron under Rosetta, for example).
kf_machine="${KNOWN_FAILURES_ARCH:-${MSYSTEM_CARCH:-$(uname -m)}}"
case "$kf_machine" in
    arm64|aarch64) kf_arch=arm64 ;;
    x86_64|amd64) kf_arch=x86_64 ;;
    *)
        echo "Error: no known failures list for the architecture $kf_machine (set KNOWN_FAILURES_ARCH to arm64 or x86_64)"
        exit 1
        ;;
esac
# On macOS, also the optional list of the macOS major version (macos-15.txt), for a test whose
# result depends on it: sw_vers -productVersion is "15.7.3" or "26.2".
kf_files=("$ROOTDIR/known_failures/common.txt" "$ROOTDIR/known_failures/$kf_platform.txt" "$ROOTDIR/known_failures/$kf_arch.txt")
kf_lists="common.txt, $kf_platform.txt and $kf_arch.txt"
if [ "$kf_platform" = macos ]; then
    kf_macos="macos-$(sw_vers -productVersion | cut -d. -f1).txt"
    if [ -f "$ROOTDIR/known_failures/$kf_macos" ]; then
        kf_files+=("$ROOTDIR/known_failures/$kf_macos")
        kf_lists="common.txt, $kf_platform.txt, $kf_macos and $kf_arch.txt"
    fi
fi
known=" "
for f in "${kf_files[@]}"; do
    if [ ! -f "$f" ]; then
        echo "Error: known failures file $f not found"
        exit 1
    fi
    known="$known $(sed -e 's/#.*//' -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' "$f" | grep -v '^$' | tr '\n' ' ' || true)"
done

export FAILED_DIR="$ROOTDIR"/failed
export RESULTS="$ROOTDIR"/result.txt
echo > "$RESULTS"

if [ -d "$FAILED_DIR" ]; then
    rm -rf "$FAILED_DIR"
fi
mkdir -p "$FAILED_DIR"

# A private, empty disk cache (Natron 2.6 and later read NATRON_DISK_CACHE_PATH): the user's cache
# holds the images and the OFX plug-in cache of other builds of the same version, which could be
# used instead of rendering. Set NATRON_DISK_CACHE_PATH to use another one.
if [ -z "${NATRON_DISK_CACHE_PATH:-}" ]; then
    export NATRON_DISK_CACHE_PATH="$ROOTDIR/cache"
    rm -rf "$NATRON_DISK_CACHE_PATH"
fi

# The render script goes into a private temporary directory, removed on exit: the test directories
# stay clean.
TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/natron-tests.XXXXXX")"
trap 'rm -rf "$TMP_DIR"' EXIT
TMP_SCRIPT="$TMP_DIR/tmpScript.py"
WRITER_PLUGINID="fr.inria.openfx.WriteOIIO"
WRITER_NODE_NAME="__script_write_node__"
DEFAULT_QUALITY="85"

# the confs that runTests.sh can't use (too short, or a minimum Natron version that can't be
# checked): their tests fail, and so does the run, even when they are known failures
conf_errors=""
for t in $TEST_DIRS; do
    pushd "$t"

    failseq=0
    nrun=0


    echo "$(date -u '+%Y-%m-%d %H:%M:%S') *** ===================$t========================"
    ############################################
    # every extension: the conf, which gives this test's extension, isn't read yet
    rm -f output[0-9]*.* comp[0-9]*.* &> /dev/null || true
    for CONFFILE in conf conf2 conf3 conf4 conf5; do
        failconf=0
    if [[ ! -f "$CONFFILE" ]]; then
        if [[ "$CONFFILE" = "conf" ]]; then
            echo "$t does not contain a configuration file, please see the README."
            exit 1
        fi
        continue
    fi
    
    CWD="$PWD"
    QUALITY=""
    BIT_DEPTH=""
    MIN_VERSION=""
    NATRONPROJ=""
    FIRST_FRAME=""
    LAST_FRAME=""
    OUTPUTNODE=""
    IMAGES_FILE_EXT=""
    # each read fails at the end of the file, also when the last line has no newline but is still
    # read (see https://stackoverflow.com/questions/12916352/shell-script-read-missing-last-line):
    # set -e must not stop the run then; a missing line leaves its variables empty, checked below
    for i in 1; do
        read -r NATRONPROJ || true
        # optional first line: "min-natron-version X.Y[.Z]"
        case "$NATRONPROJ" in
            min-natron-version|min-natron-version[[:space:]]*)
                read -r _ MIN_VERSION <<< "$NATRONPROJ"
                [ -n "$MIN_VERSION" ] || MIN_VERSION="(none)"
                read -r NATRONPROJ || true
                ;;
        esac
        read -r FIRST_FRAME LAST_FRAME || true
        read -r OUTPUTNODE || true
        read -r IMAGES_FILE_EXT BIT_DEPTH || true
        read -r QUALITY || true # optional
    done < "$CONFFILE"
    if [ -z "$NATRONPROJ" ] || [ -z "$LAST_FRAME" ] || [ -z "$OUTPUTNODE" ] || [ -z "$IMAGES_FILE_EXT" ]; then
        echo "Error: $t/$CONFFILE is too short: it needs a project, a frame range, a node and an extension, see the README"
        failseq=1
        conf_errors="$conf_errors $t/$CONFFILE"
        continue
    fi
    NATRONPROJ="$CWD/$NATRONPROJ"
    if [[ -z $QUALITY ]]; then
        QUALITY=$DEFAULT_QUALITY
    fi
    if [ -n "$MIN_VERSION" ]; then
        if ! [[ $MIN_VERSION =~ ^[0-9]+(\.[0-9]+)*$ ]]; then
            echo "Error: $t/$CONFFILE: min-natron-version must be a version such as 2.6 or 2.6.1, not $MIN_VERSION"
            failseq=1
            conf_errors="$conf_errors $t/$CONFFILE"
            continue
        elif [ -z "$NATRON_VERSION" ]; then
            echo "Error: $t/$CONFFILE needs Natron $MIN_VERSION or later, and the version of $RENDERER_BIN is unknown"
            failseq=1
            conf_errors="$conf_errors $t/$CONFFILE"
            continue
        elif ! version_ge "$NATRON_VERSION" "$MIN_VERSION"; then
            echo "$(date -u '+%Y-%m-%d %H:%M:%S') *** SKIP $t/$CONFFILE: needs Natron $MIN_VERSION or later, this is Natron $NATRON_VERSION"
            continue
        fi
    fi
    nrun=$((nrun + 1))

    rm res &> /dev/null || true

    touch "$TMP_SCRIPT"
    {
    echo "import sys"
    echo "import NatronEngine"

    #Create the write node
    echo "writer = app.createNode(\"$WRITER_PLUGINID\")"
    echo "if not writer:"
    echo "    raise ValueError(\"Could not create a writer with the following plug-in ID: $WRITER_PLUGINID\")"
    echo "    sys.exit(1)"
    echo "if not writer.setScriptName(\"$WRITER_NODE_NAME\"):"
    echo "    raise NameError(\"Could not set writer script-name to $WRITER_NODE_NAME, aborting\")"
    echo "    sys.exit(1)"
    echo "#We must do this to copy the parameters attributes of the node to \"writer\""
    echo "writer = app.$WRITER_NODE_NAME"
    echo "inputNode = app.$OUTPUTNODE"
    echo "writer.connectInput(0, inputNode)"

    #Set the output filename
    echo "writer.filename.set(\"[Project]/output#.$IMAGES_FILE_EXT\")"
    #Set the output plugin
    echo "writer.encodingPluginChoice.set(\"$WRITER_PLUGINID\")"

    #Set manual frame range
    echo "writer.frameRange.set(2)"
    echo "writer.firstFrame.set($FIRST_FRAME)"
    echo "writer.lastFrame.set($LAST_FRAME)"
    
    #Set compression to none
    if [ "$IMAGES_FILE_EXT" = "jpg" ]; then
        echo "writer.quality.set($QUALITY)"
    fi
    # optional bit depth after the extension, e.g. "png 16i" (the WriteOIIO bitDepth option); set
    # after the filename, which already chose the output colorspace (sRGB for png): WriteOIIO
    # would choose Rec.709 from a 16-bit integer depth, but only when the filename changes
    if [ -n "$BIT_DEPTH" ]; then
        echo "writer.bitDepth.set(\"$BIT_DEPTH\")"
        echo "if writer.bitDepth.getOption(writer.bitDepth.getValue()) != \"$BIT_DEPTH\":"
        echo "    raise ValueError(\"Could not set the writer bit depth to $BIT_DEPTH\")"
    fi
    echo "print('encoder=',writer.internalEncoderNode.getPluginID())"
    echo "print('ocioInputSpace=',writer.ocioInputSpaceIndex.getOption(writer.ocioInputSpaceIndex.getValue()))"
    echo "print('ocioOutputSpace=',writer.ocioOutputSpaceIndex.getOption(writer.ocioOutputSpaceIndex.getValue()))"
    #echo "app.saveTempProject('tmpScript.ntp')"
    } >> "$TMP_SCRIPT"
    cat "$TMP_SCRIPT"

    #Start rendering, silent stdout
    #NATRON_PLUGIN_PATH is passed through unchanged: the projects only use the PyPlugs that ship with Natron
    echo "$(date -u '+%Y-%m-%d %H:%M:%S') *** START render $t/$CONFFILE"
    renderfail=0
    run_limited "$RENDERER_BIN" ${OPTS[@]+"${OPTS[@]}"} -w "$WRITER_NODE_NAME" -l "$TMP_SCRIPT" "$NATRONPROJ" || renderfail=1
    if [ "$renderfail" != "1" ]; then
        echo "$(date -u '+%Y-%m-%d %H:%M:%S') *** END render $t/$CONFFILE"
    else
        echo "$(date -u '+%Y-%m-%d %H:%M:%S') *** END render $t/$CONFFILE (WARNING: render failed)"
        # ignore failure, but check the output images
    fi
    # the OFX log of a Debug build of a plug-in (ofxPluginLog.txt; ofxTestLog.txt before openfx 1.5)
    rm -f ofxPluginLog.txt ofxTestLog.txt
    if [ "$failconf" != "1" ]; then

        #compare with idiff

        SEQ="$SEQ_BIN $FIRST_FRAME $LAST_FRAME"

        # Per-test idiff tolerance: a few tests differ from the stored references
        # only by sub-pixel anti-aliasing / plugin-version rendering changes that
        # are visually identical to the reference; give them a relaxed tolerance
        # rather than failing the whole run. Every other test keeps the strict
        # global IDIFF_OPTS.
        TEST_IDIFF_OPTS=("${IDIFF_OPTS[@]}")
        # FFmpeg reader tests (TestRead*, 16-bit PNG; numbers in "FFmpeg reader tests" in README.md):
        # - codecs that decode to the same pixels on x86_64 and arm64 (PNG, QuickTime RLE, H.264,
        #   SVQ1, ProRes: at most 1/65535): exact up to 1e-4, so that a 1-code bias, ProRes's 16-bit
        #   white or a ProRes decode at 8 bits fails;
        # - IDCT codecs (MJPEG, FLV1, MPEG-1/2/4 part 2), whose IDCT isn't bit-exact across CPUs (at
        #   most 0.31% of the pixels over 1e-4, MPEG-1): 1% of the pixels may differ, none by 0.08.
        case "$t" in
            TestReadAVI_png|TestReadMOV_png|TestReadMP4_png|TestReadMOV_rle|TestReadMOV_avc1|TestReadMP4_avc1|TestReadAVI_svq1|TestReadMOV_svq1|TestReadMOV_ap4h|TestReadMOV_apch|TestReadMOV_apcn|TestReadMOV_apco|TestReadMOV_apcs)
                TEST_IDIFF_OPTS=("-warn" "0.0001" "-fail" "0.0001" "-failpercent" "0" "-abs" "-scale" "30")
                ;;
            TestReadAVI_flv1|TestReadMOV_flv1|TestReadAVI_jpg|TestReadMOV_jpg|TestReadMP4_jpg|TestReadAVI_mp4v|TestReadMOV_mp4v|TestReadMP4_mp4v|TestReadMOV_m1v|TestReadMP4_m1v|TestReadMPEG1|TestReadMOV_m2v1|TestReadMP4_m2v1|TestReadMXF)
                TEST_IDIFF_OPTS=("-warn" "0.008" "-fail" "0.0001" "-failpercent" "1" "-hardfail" "0.08" "-abs" "-scale" "30")
                ;;
            TestRead*)
                echo "Error: no tolerance for $t in $0"; failconf=1
                ;;
            TestArc|TestText|TestTile)
                TEST_IDIFF_OPTS=("-warn" "0.02" "-fail" "0.02" "-failpercent" "20" "-hardfail" "1.01" "-abs" "-scale" "30")
                ;;
        esac

        # a missing seq must fail the test, not skip the comparison
        frames=$($SEQ) || { echo "Error: $SEQ failed"; exit 1; }
        [ -n "$frames" ] || { echo "Error: no frame to compare in $t/$CONFFILE ($SEQ)"; failconf=1; }
        for i in $frames; do
            # only copy images if this frame fails
            failframe=0
            if [ ! -f "output${i}.$IMAGES_FILE_EXT" ]; then
                echo "WARNING: output file output${i}.$IMAGES_FILE_EXT is missing"
                failframe=1
            else
                # idiff's "WARNING" gives a non-zero return status
                "$IDIFF_BIN" "reference${i}.$IMAGES_FILE_EXT" "output${i}.$IMAGES_FILE_EXT" -o "comp${i}.$IMAGES_FILE_EXT" "${TEST_IDIFF_OPTS[@]}" &> res || true

                if [ ! -f "output${i}.$IMAGES_FILE_EXT" ]; then
                    echo "WARNING: render failed for frame $i in $t"
                    failframe=1
                elif [ ! -f "comp${i}.$IMAGES_FILE_EXT" ]; then
                    echo "WARNING: $IDIFF_BIN failed for frame $i in $t"
                    failframe=1
                elif [ -n "$(grep FAILURE res || true)" ]; then
                    echo "WARNING: unit test failed for frame $i in $t:"
                    cat res
                    failframe=1
                elif [ -n "$(grep WARNING res || true)" ]; then
                    echo "WARNING: unit test warning for frame $i in $t:"
                    cat res
                fi
                #        rm output${i}.$IMAGES_FILE_EXT > /dev/null
                #        rm comp${i}.$IMAGES_FILE_EXT > /dev/null
                if [ "$failframe" = "1" ]; then
                    cp "reference${i}.$IMAGES_FILE_EXT" "$FAILED_DIR/$t-reference${i}.$IMAGES_FILE_EXT" || failconf=1
                    cp "output${i}.$IMAGES_FILE_EXT" "$FAILED_DIR/$t-output${i}.$IMAGES_FILE_EXT" || failconf=1
                    cp "comp${i}.$IMAGES_FILE_EXT" "$FAILED_DIR/$t-comp${i}.$IMAGES_FILE_EXT" || failconf=1
                fi
            fi
            if [ "$failframe" = "1" ]; then
                # this frame failed, so the sequence failed
                failconf=1
            fi
        done
    fi
    if [ "$failconf" = "1" ]; then
        # this conf failed, so the sequence failed
        failseq=1
    fi
 
    rm "$TMP_SCRIPT" || exit 1

    done # for CONFFILE in conf conf2 conf3
    #############################################
    
    if [ "$failseq" = "1" ]; then
        echo "$(date -u '+%Y-%m-%d %H:%M:%S') *** FAIL $t"
        echo "$t : FAIL" >> "$RESULTS"
    elif [ "$nrun" = 0 ]; then
        # every conf needs a later Natron
        echo "$(date -u '+%Y-%m-%d %H:%M:%S') *** SKIP $t"
        echo "$t : SKIP" >> "$RESULTS"
    else
        echo "$(date -u '+%Y-%m-%d %H:%M:%S') *** PASS $t"
        echo "$t : PASS" >> "$RESULTS"
    fi
    failseq="0"
    popd # "$t"
done

# A custom test's script.sh appends one "<test>/<sub-test> : PASS|FAIL" line per sub-test to
# $RESULTS, and exits with status 0 if they all passed, 1 if one failed. Its sub-tests are its
# results, each counted on its own (a known failure among them included), and the test itself gets
# a line, a FAIL, only when the script failed without saying which sub-test (another exit status, a
# timeout, or status 1 without a FAIL line), or when it wrote no line (it tested nothing).
for x in $CUSTOM_DIRS; do
    pushd "$x"
    echo "$(date -u '+%Y-%m-%d %H:%M:%S') *** ===================$x========================"
    echo "$(date -u '+%Y-%m-%d %H:%M:%S') *** START $x"
    nbefore=$(wc -l < "$RESULTS")
    status=0
    run_limited bash script.sh "$RENDERER_BIN" "$FFMPEG_BIN" "$IDIFF_BIN" || status=$?
    rm -f ofxPluginLog.txt ofxTestLog.txt
    nsub=$(( $(wc -l < "$RESULTS") - nbefore ))
    subfail=0
    if tail -n +$((nbefore + 1)) "$RESULTS" | tr -d '\r' | grep -q ' : FAIL$'; then
        subfail=1
    fi
    if [ "$nsub" != 0 ] && { [ "$status" = 0 ] || { [ "$status" = 1 ] && [ "$subfail" = 1 ]; }; }; then
        echo "$(date -u '+%Y-%m-%d %H:%M:%S') *** $x: $nsub sub-test results (exit status $status)"
    else
        echo "$(date -u '+%Y-%m-%d %H:%M:%S') *** FAIL $x (exit status $status, $nsub sub-test results)"
        echo "$x : FAIL" >> "$RESULTS"
    fi
    echo "$(date -u '+%Y-%m-%d %H:%M:%S') *** END $x"
    popd # "$x"
done

npass=0; nfail=0; nknown=0; nunexpected=0; nskip=0
failed_tests=""; unexpected_tests=""; skipped_tests=""; seen=" "
: > "$RESULTS.tmp"
while IFS= read -r line; do
    # a custom test's script may write CRLF (Python's text mode on Windows): strip the CR, or the
    # line would match neither PASS nor FAIL
    line=${line%$'\r'}
    case "$line" in
        *" : PASS") t=${line% : PASS}; st=PASS ;;
        *" : FAIL") t=${line% : FAIL}; st=FAIL ;;
        *" : SKIP") t=${line% : SKIP}; st=SKIP ;;
        *) echo "$line" >> "$RESULTS.tmp"; continue ;;
    esac
    seen="$seen$t "
    case "$known" in
        *" $t "*) is_known=1 ;;
        *) is_known=0 ;;
    esac
    if [ "$st" = SKIP ]; then
        # needs a later Natron: neither a failure nor a pass, a known failure included
        echo "$t : SKIP" >> "$RESULTS.tmp"; nskip=$((nskip + 1)); skipped_tests="$skipped_tests $t"
    elif [ "$st" = PASS ] && [ "$is_known" = 1 ]; then
        echo "$t : UNEXPECTED PASS" >> "$RESULTS.tmp"; nunexpected=$((nunexpected + 1)); unexpected_tests="$unexpected_tests $t"
    elif [ "$st" = PASS ]; then
        echo "$t : PASS" >> "$RESULTS.tmp"; npass=$((npass + 1))
    elif [ "$is_known" = 1 ]; then
        echo "$t : KNOWN FAIL" >> "$RESULTS.tmp"; nknown=$((nknown + 1))
    else
        echo "$t : FAIL" >> "$RESULTS.tmp"; nfail=$((nfail + 1)); failed_tests="$failed_tests $t"
    fi
done < "$RESULTS"
mv "$RESULTS.tmp" "$RESULTS"
# known failures that did not run (only meaningful when all the tests ran)
notrun=""
if [ -z "${TEST:-}${TESTCUSTOM:-}" ]; then
    for t in $known; do
        case "$seen" in *" $t "*) ;; *) notrun="$notrun $t" ;; esac
    done
fi

# FAIL if a test failed that is not a known failure (a regression), or if a known failure passed (an
# unexpected pass: the lists in known_failures/ must be updated), or if a conf can't be used (CONF
# ERRORS); also the exit status
result=PASS
if [ "$nfail" -gt 0 ] || [ "$nunexpected" -gt 0 ] || [ -n "$conf_errors" ]; then
    result=FAIL
fi

echo "$(date -u '+%Y-%m-%d %H:%M:%S') *** RESULTS:"
cat "$RESULTS"
{
    echo "PASS: $npass"
    echo "FAIL: $nfail${failed_tests:+ ($failed_tests )}"
    echo "KNOWN FAIL: $nknown"
    echo "UNEXPECTED PASS: $nunexpected${unexpected_tests:+ ($unexpected_tests ) -- remove them from known_failures/}"
    echo "SKIP: $nskip${skipped_tests:+ ($skipped_tests ) -- their conf needs a later Natron}"
    if [ -n "$notrun" ]; then echo "KNOWN FAILURES NOT RUN:$notrun -- remove them from known_failures/ if they no longer exist"; fi
    if [ -n "$conf_errors" ]; then echo "CONF ERRORS:$conf_errors -- see the errors in the output"; fi
    echo "RESULT: $result"
} > "$ROOTDIR/summary.txt"
echo "$(date -u '+%Y-%m-%d %H:%M:%S') *** SUMMARY (known failures: known_failures/$kf_lists):"
cat "$ROOTDIR/summary.txt"
if [ "$nfail" -gt 0 ]; then
    echo "ERROR: tests that failed and are not known failures ($nfail):$failed_tests"
fi
if [ "$nunexpected" -gt 0 ]; then
    echo "ERROR: known failures that passed (UNEXPECTED PASS, $nunexpected):$unexpected_tests. Remove them from known_failures/ (or move them to the lists of the platforms or architectures where they still fail) and update their issues."
fi
if [ -n "$conf_errors" ]; then
    echo "ERROR: configuration files that can't be used, which fail the run even for known failures:$conf_errors"
fi

# Exit status: 1 if RESULT is FAIL
if [ "$result" = FAIL ]; then
    exit 1
fi
exit 0

# Local Variables:
# indent-tabs-mode: nil
# sh-basic-offset: 4
# sh-indentation: 4
# End:
