#!/bin/sh
# Fuente (SIL Open Font License 1.1): Noto Serif (variable; se usa Bold para gancho y frase, Regular para la firma),
# de google/fonts fijado a un commit. Si ya está, se conserva.
set -e
D=$(cd "$(dirname "$0")" && pwd)/fonts; mkdir -p "$D"
GF=https://raw.githubusercontent.com/google/fonts/86aced91de05cd4f96a06838124cca45be337b2b
[ -s "$D/NotoSerif.ttf" ] || curl -fsSL -g -o "$D/NotoSerif.ttf" "$GF/ofl/notoserif/NotoSerif%5Bwdth,wght%5D.ttf"
[ -s "$D/OFL-NotoSerif.txt" ] || curl -fsSL -o "$D/OFL-NotoSerif.txt" "$GF/ofl/notoserif/OFL.txt"
