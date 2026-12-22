#!/bin/sh
# Reconstruye Alquimia 38 desde cero (≈ 2 min de placas + ≈ 45 min de render con 4 núcleos).
set -e
D=$(cd "$(dirname "$0")" && pwd); cd "$D"
LIB=${LIB:-/home/user/juliancardona0516-del/lemo-opuscar}; PY=${PY:-$LIB/.venv/bin/python}
sh fonts.sh
$PY placas.py                                        # 5 placas en acuarela (corredor oro/ocaso, patio oro/ocaso/ayer) → build/
$PY render.py --jobs 4                               # build/video.mp4 + miniatura del cuadro 0
LIB=$LIB $PY efectos.py && $PY mix.py                # build/efectos.wav → build/mix.wav (−7 dBTP, ceros desde 21 s)
OUT=$(sed -n 's/.*"SALIDA": "\([^"]*\)".*/\1/p' config.json)
ffmpeg -v error -y -i build/video.mp4 -i build/mix.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k -ar 48000 -ac 2 \
  -r 30 -movflags +faststart "$OUT.mp4"
cp build/mix.wav "${OUT}_efectos.wav"
PY=$PY sh verify.sh "$OUT.mp4"
