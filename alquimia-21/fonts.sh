#!/bin/sh
# Fuentes (SIL Open Font License 1.1) desde google/fonts, fijadas a un commit. Las ya descargadas se conservan.
set -e
D=$(cd "$(dirname "$0")" && pwd)/fonts; mkdir -p "$D"
GF=https://raw.githubusercontent.com/google/fonts/86aced91de05cd4f96a06838124cca45be337b2b/ofl/shipporimincho
get() { [ -s "$D/$1" ] || { curl -fsSL -g -o "$D/$1" "$GF/$2" && echo "fonts/$1"; }; }
get ShipporiMincho-Bold.ttf ShipporiMincho-Bold.ttf
get OFL-ShipporiMincho.txt OFL.txt
