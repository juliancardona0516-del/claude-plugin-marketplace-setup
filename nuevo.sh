#!/bin/sh
# Arranca un Short nuevo con la base compartida: sh nuevo.sh <nuevo> <base>   (p. ej. sh nuevo.sh 14 36)
set -e
cd "$(dirname "$0")"; D=alquimia-$1; B=alquimia-$2; mkdir -p "$D/fonts" "$D/build"
for f in comun.py sonido.py mix.py verify.sh build.sh; do cp "$B/$f" "$D/"; done
