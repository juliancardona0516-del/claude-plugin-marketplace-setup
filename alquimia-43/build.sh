#!/bin/sh
# Reconstruye el Short 43 de punta a punta (≈ 3 min con 4 núcleos).
set -e
D=$(cd "$(dirname "$0")" && pwd); cd "$D"
LIB=${LIB:-/home/user/juliancardona0516-del/lemo-opuscar}; PY=${PY:-$LIB/.venv/bin/python}
sh fonts.sh
$PY placas.py && $PY render.py --jobs 4
LIB=$LIB $PY efectos.py && $PY mix.py
OUT=$(sed -n 's/.*"SALIDA": "\([^"]*\)".*/\1/p' config.json)
ffmpeg -v error -y -i build/video.mp4 -i build/mix.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k -ar 48000 -ac 2 -r 30 -movflags +faststart "$OUT.mp4"
cp build/mix.wav "${OUT}_efectos.wav"
PY=$PY sh verify.sh "$OUT.mp4"
