#!/bin/sh
# Short 29 de punta a punta: fuentes → video (render.py) → efectos → mezcla → mux → verificación del loop.
set -e
cd "$(dirname "$0")"
LIB=${LIB:-/home/user/juliancardona0516-del/lemo-opuscar}; PY=${PY:-$LIB/.venv/bin/python}
sh fonts.sh
$PY render.py --jobs 4
$PY efectos.py
$PY mix.py
OUT=$($PY -c "import json;print(json.load(open('config.json'))['SALIDA'])")
ffmpeg -v error -y -i build/video.mp4 -i build/mix.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k -ar 48000 -ac 2 -r 30 -movflags +faststart "$OUT.mp4"
cp build/mix.wav "${OUT}_efectos.wav"
sh verify.sh "$OUT.mp4"
