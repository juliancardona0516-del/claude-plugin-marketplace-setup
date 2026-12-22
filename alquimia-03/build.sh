#!/bin/sh
# Un comando: imagen + efectos + mezcla (voz + efectos, sin música) + MP4 + miniatura + verificación (ALQUIMIA.md).
# Para otra frase: edita config.json (FRASE, AUTOR, GANCHO, METAFORA, audio.voz, SALIDA) y vuelve a ejecutar.
set -e
LIB=${LIB:-/home/user/juliancardona0516-del/lemo-opuscar}   # librería Lemo-Opuscar (core/audio: sampler, sfx; entorno Python)
export LIB
cd "$(dirname "$0")"
PY=${PY:-$LIB/.venv/bin/python}
OUT=$($PY -c "import json;print(json.load(open('config.json'))['SALIDA'])")
FPS=$($PY -c "import json;print(json.load(open('config.json'))['FPS'])")
sh fonts.sh
$PY render.py                       # → build/video.mp4, ${OUT}_miniatura.png, build/render.json, build/tiempos.json
$PY efectos.py                      # → build/efectos.wav
$PY mix.py                          # → build/mix.wav (voz + efectos; la música la pone el autor)
ffmpeg -v error -y -i build/video.mp4 -i build/mix.wav -map 0:v -map 1:a -c:v copy \
  -c:a aac -b:a 192k -ar 48000 -ac 2 -r "$FPS" -movflags +faststart "$OUT.mp4"
cp build/mix.wav "${OUT}_audio.wav"                          # voz + efectos, sin pérdidas, para el editor
cp build/efectos.wav "${OUT}_efectos.wav"                    # solo efectos, por si quieres remezclar
sh verify.sh "$OUT.mp4"
