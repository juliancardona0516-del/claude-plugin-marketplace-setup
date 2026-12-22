#!/bin/sh
# Fuentes (SIL Open Font License 1.1) desde google/fonts, fijadas a un commit. Las ya descargadas se conservan.
set -e
D=$(cd "$(dirname "$0")" && pwd)/fonts; mkdir -p "$D"
GF=https://raw.githubusercontent.com/google/fonts/86aced91de05cd4f96a06838124cca45be337b2b
get() { [ -s "$D/$1" ] || { curl -fsSL -g -o "$D/$1" "$GF/$2" && echo "fonts/$1"; }; }
get UncialAntiqua-Regular.ttf "ofl/uncialantiqua/UncialAntiqua-Regular.ttf"
get OFL-UncialAntiqua.txt "ofl/uncialantiqua/OFL.txt"
get IMFellEnglish-Regular.ttf "ofl/imfellenglish/IMFeENrm28P.ttf"
get IMFellEnglish-Italic.ttf "ofl/imfellenglish/IMFeENit28P.ttf"
get OFL-IMFellEnglish.txt "ofl/imfellenglish/OFL.txt"
