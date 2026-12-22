#!/bin/sh
# Fuentes (SIL Open Font License 1.1) desde google/fonts, fijadas a un commit. Las ya descargadas se conservan.
set -e
D=$(cd "$(dirname "$0")" && pwd)/fonts; mkdir -p "$D"
GF=https://raw.githubusercontent.com/google/fonts/86aced91de05cd4f96a06838124cca45be337b2b
get() { [ -s "$D/$1" ] || { curl -fsSL -g -o "$D/$1" "$GF/$2" && echo "fonts/$1"; }; }
get BodoniModa-VF.ttf "ofl/bodonimoda/BodoniModa[opsz,wght].ttf"
get BodoniModa-Italic-VF.ttf "ofl/bodonimoda/BodoniModa-Italic[opsz,wght].ttf"
get OFL-BodoniModa.txt "ofl/bodonimoda/OFL.txt"
