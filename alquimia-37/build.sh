#!/bin/sh
# Reconstruye el Short de punta a punta: imagen, efectos, mezcla, MP4, miniatura, WAV, verificación y hoja de contacto.
# Con SOLO_MONTAJE=1 usa la imagen ya renderizada en build/.
set -e
cd "$(dirname "$0")"; LIB=${LIB:-/home/user/juliancardona0516-del/lemo-opuscar}; PY=${PY:-$LIB/.venv/bin/python}; export LIB PY
sh fonts.sh
[ -d ../.venv/cv/cv2 ] || pip install -q --no-deps --target ../.venv/cv opencv-python-headless==5.1.0.95
[ -n "$SOLO_MONTAJE" ] || $PY render.py
$PY efectos.py; $PY mix.py
OUT=$(sed -n 's/.*"SALIDA": "\([^"]*\)".*/\1/p' config.json)
ffmpeg -v error -y -i build/video.mp4 -i build/mix.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k -ar 48000 -ac 2 -r 30 -movflags +faststart "$OUT.mp4"
cp build/mix.wav "${OUT}_efectos.wav"
ffmpeg -v error -y -i "$OUT.mp4" -vf "select='not(mod(n\,30))',scale=270:480,tile=6x2:padding=6:color=0x101020" -frames:v 1 -q:v 3 "${OUT}_hoja.jpg"
sh verify.sh "$OUT.mp4"
