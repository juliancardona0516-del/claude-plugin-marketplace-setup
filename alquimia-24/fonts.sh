#!/bin/sh
# Fuentes de una sola línea (EMS, SIL OFL 1.1) de Evil Mad Scientist: la tiza las escribe trazo a trazo.
set -e
cd "$(dirname "$0")"; mkdir -p fonts
EMS=https://gitlab.com/oskay/svg-fonts/-/raw/master/fonts/EMS
for f in EMSCasualHand EMSDelight EMSAllure; do [ -s fonts/$f.svg ] || curl -sfL -o fonts/$f.svg "$EMS/$f.svg"; done
LIB=${LIB:-/home/user/juliancardona0516-del/lemo-opuscar}
cp -n "$LIB/styles/chalkboard/demo/fonts/OFL-EMS.txt" fonts/ 2>/dev/null || true
