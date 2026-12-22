#!/bin/sh
# Fuentes (SIL Open Font License 1.1) desde google/fonts, fijadas a un commit. Las ya descargadas se conservan.
set -e
D=$(cd "$(dirname "$0")" && pwd)/fonts; mkdir -p "$D"
GF=https://raw.githubusercontent.com/google/fonts/86aced91de05cd4f96a06838124cca45be337b2b
get() { [ -s "$D/$1" ] || { curl -fsSL -g -o "$D/$1" "$GF/$2" && echo "fonts/$1"; }; }
get PlayfairDisplay-VF.ttf "ofl/playfairdisplay/PlayfairDisplay[wght].ttf"
get PlayfairDisplay-Italic-VF.ttf "ofl/playfairdisplay/PlayfairDisplay-Italic[wght].ttf"
get PlayfairDisplaySC-Bold.ttf "ofl/playfairdisplaysc/PlayfairDisplaySC-Bold.ttf"
get OFL-PlayfairDisplay.txt "ofl/playfairdisplay/OFL.txt"
get OFL-PlayfairDisplaySC.txt "ofl/playfairdisplaysc/OFL.txt"
