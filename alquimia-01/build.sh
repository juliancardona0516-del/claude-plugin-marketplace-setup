#!/bin/sh
# Un comando: imagen + efectos de sonido (sin música) + mezcla + MP4 + miniatura + verificación (ALQUIMIA.md).
# Para otra frase: edita config.json (FRASE, AUTOR, GANCHO, PALABRA_CLAVE, METAFORA, audio.voz, SALIDA) y vuelve a ejecutar.
set -e
LIB=${LIB:-/home/user/juliancardona0516-del/lemo-opuscar}   # librería Lemo-Opuscar (core/audio/sfx.py, entorno Python)
export LIB
cd "$(dirname "$0")"
PY=${PY:-$LIB/.venv/bin/python}
OUT=$($PY -c "import json;print(json.load(open('config.json'))['SALIDA'])")
FPS=$($PY -c "import json;print(json.load(open('config.json'))['FPS'])")
sh fonts.sh
$PY render.py                       # → build/video.mp4, ${OUT}_miniatura.png, build/render.json
$PY efectos.py                      # → build/efectos.wav (solo efectos)
$PY mix.py                          # → build/mix.wav
ffmpeg -v error -y -i build/video.mp4 -i build/mix.wav -map 0:v -map 1:a -c:v copy \
  -c:a aac -b:a 192k -ar 48000 -ac 2 -r "$FPS" -movflags +faststart "$OUT.mp4"
cp build/mix.wav "${OUT}_audio.wav"   # pista de audio del vídeo (efectos [+ voz]) para el editor, sin pérdidas
sh verify.sh "$OUT.mp4"
