#!/bin/sh
# Fuente (SIL Open Font License 1.1) desde google/fonts, fijada a un commit. La ya descargada se conserva.
set -e
D=$(cd "$(dirname "$0")" && pwd)/fonts; mkdir -p "$D"
GF=https://raw.githubusercontent.com/google/fonts/86aced91de05cd4f96a06838124cca45be337b2b
get() { [ -s "$D/$1" ] || { curl -fsSL -g -o "$D/$1" "$GF/$2" && echo "fonts/$1"; }; }
get VT323-Regular.ttf "ofl/vt323/VT323-Regular.ttf"
get OFL-VT323.txt "ofl/vt323/OFL.txt"
