#!/bin/sh
# Un comando: imagen + efectos + música (si config.audio.musica la pide) + mezcla + MP4 + miniatura + verificación (ALQUIMIA.md).
# Para otra frase: edita config.json (FRASE, AUTOR, GANCHO, PALABRA_CLAVE, METAFORA, audio.voz, SALIDA) y vuelve a ejecutar.
set -e
LIB=${LIB:-/home/user/juliancardona0516-del/lemo-opuscar}   # librería Lemo-Opuscar (core/audio: sampler, sfx; muestras VCSL/VSCO2-CE; entorno Python)
export LIB
cd "$(dirname "$0")"
PY=${PY:-$LIB/.venv/bin/python}
OUT=$($PY -c "import json;print(json.load(open('config.json'))['SALIDA'])")
FPS=$($PY -c "import json;print(json.load(open('config.json'))['FPS'])")
sh fonts.sh
$PY render.py                       # → build/video.mp4, ${OUT}_miniatura.png, build/render.json
$PY efectos.py                      # → build/efectos.wav
[ -f musica.py ] && $PY musica.py    # → build/musica.wav (solo si el Short pide música)
$PY mix.py                          # → build/mix.wav (+ build/mix_sin_musica.wav)
mux() { ffmpeg -v error -y -i build/video.mp4 -i "$1" -map 0:v -map 1:a -c:v copy \
  -c:a aac -b:a 192k -ar 48000 -ac 2 -r "$FPS" -movflags +faststart "$2"; }
mux build/mix.wav "$OUT.mp4"
cp build/mix_sin_musica.wav "${OUT}_audio_sin_musica.wav"   # voz + efectos, sin pérdidas, para el editor
if grep -q '"musica": "sí' build/mix.json; then mux build/mix_sin_musica.wav "${OUT}_sin_musica.mp4"; fi
sh verify.sh "$OUT.mp4"
