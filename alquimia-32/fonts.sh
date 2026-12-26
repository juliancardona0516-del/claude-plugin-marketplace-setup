#!/bin/sh
# Fuentes (SIL Open Font License 1.1) desde google/fonts, fijadas a un commit. Las ya descargadas se conservan.
set -e
D=$(cd "$(dirname "$0")" && pwd)/fonts; mkdir -p "$D"
GF=https://raw.githubusercontent.com/google/fonts/86aced91de05cd4f96a06838124cca45be337b2b/ofl/cormorantgaramond
get() { [ -s "$D/$1" ] || { curl -fsSL -g -o "$D/$1" "$GF/$2" && echo "fonts/$1"; }; }
get CormorantGaramond-VF.ttf "CormorantGaramond%5Bwght%5D.ttf"
get CormorantGaramond-Italic-VF.ttf "CormorantGaramond-Italic%5Bwght%5D.ttf"
get OFL-CormorantGaramond.txt "OFL.txt"
