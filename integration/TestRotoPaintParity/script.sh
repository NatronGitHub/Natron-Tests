#!/bin/bash
# TestRotoPaintParity: RotoPaint scenes compared with the renders of the reference host (see README.md), run by the
# script of ../TestRotoParity on the cases of this folder: script.sh <NatronRenderer> <ffmpeg> <idiff>.
ROTO_PARITY_NAME=TestRotoPaintParity exec bash ../TestRotoParity/script.sh "$@"
