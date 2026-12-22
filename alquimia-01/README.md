# alquimia_01 — Short de Alquimia Visual (Chinese Ink Wash)

Cumple `../ALQUIMIA.md`. Un comando lo rehace todo:

    sh build.sh

Para otra frase, cambia `config.json` y vuelve a ejecutar:

| Clave | Qué es |
|---|---|
| `SALIDA` | nombre del MP4 (`<SALIDA>.mp4`, `<SALIDA>_miniatura.png`) |
| `GANCHO` | texto superior, en versalitas |
| `FRASE` | frase (≤ 20 palabras, 3-4 líneas; `|` fuerza un salto de línea; sin `|`, salto automático) |
| `PALABRA_CLAVE` | palabra de la frase en bermellón |
| `AUTOR` | firma |
| `METAFORA` | animación de fondo (`gota-montana`; se añaden otras en `METAFORAS` de `render.py`) |
| `audio.voz` | MP3 de voz (si no existe: solo efectos; nunca TTS) |

El audio es **solo efectos de sonido** (`efectos.py`), sin música: el fondo musical se añade después en el editor. `build.sh` entrega `<SALIDA>.mp4`, `<SALIDA>_miniatura.png` y `<SALIDA>_audio.wav` (pista sin pérdidas).

`render.py` valida las reglas (palabras, líneas, tamaño, zona segura, contraste ≥ 7:1 en cada cuadro, primer = último cuadro) y se detiene si alguna falla; `mix.py` comprueba que la voz termine ≥ 1,5 s antes del final; `verify.sh` escribe `verificacion.txt`.

Necesita la librería Lemo-Opuscar con su entorno Python (`LIB=…` en `build.sh`) y ffmpeg.
