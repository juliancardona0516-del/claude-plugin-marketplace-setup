#!/bin/sh
# Reconstruye «Respira 2027» de punta a punta. Necesita las grabaciones en ../voz/respira_2027 (privadas, fuera del repositorio).
set -e
D=$(cd "$(dirname "$0")" && pwd); cd "$D"
LIB=${LIB:-/home/user/juliancardona0516-del/lemo-opuscar}; PY=${PY:-$LIB/.venv/bin/python}
sh fonts.sh
$PY mezcla.py
[ -n "$SOLO_MONTAJE" ] || { $PY placas.py && $PY render.py --jobs 4; }
OUT=$(sed -n 's/.*"SALIDA": "\([^"]*\)".*/\1/p' config.json)
ffmpeg -v error -y -i build/video.mp4 -i build/mix.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 256k -ar 48000 -ac 2 -r 30 -movflags +faststart "$OUT.mp4"
cp build/mix.wav "${OUT}_audio.wav"
ffmpeg -v error -y -i "$OUT.mp4" -vf "select='not(mod(n,64))',scale=270:-1,tile=8x2:padding=6" -frames:v 1 -q:v 3 "${OUT}_hoja.jpg"
PY=$PY sh verify.sh "$OUT.mp4"
