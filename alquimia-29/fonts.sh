#!/bin/sh
# Fuentes (SIL Open Font License 1.1): IM Fell English (frase, firma) e IM Fell English SC (gancho tallado),
# de google/fonts fijado a un commit. Las que ya están se conservan.
set -e
D=$(cd "$(dirname "$0")" && pwd)/fonts; mkdir -p "$D"
GF=https://raw.githubusercontent.com/google/fonts/86aced91de05cd4f96a06838124cca45be337b2b
get() {
  [ -s "$D/$1" ] && return 0
  curl -fsSL -g --retry 2 -o "$D/download.part" "$2" || { rm -f "$D/download.part"; echo "✗ no se pudo bajar fonts/$1" >&2; exit 1; }
  mv "$D/download.part" "$D/$1"; echo "fonts/$1"
}
get IMFellEnglish.ttf "$GF/ofl/imfellenglish/IMFeENrm28P.ttf"
get IMFellEnglish-Italic.ttf "$GF/ofl/imfellenglish/IMFeENit28P.ttf"
get IMFellEnglishSC.ttf "$GF/ofl/imfellenglishsc/IMFeENsc28P.ttf"
