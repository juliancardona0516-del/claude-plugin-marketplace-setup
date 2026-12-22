# alquimia_02 — Short de Alquimia Visual (Gilded Illumination)

Cumple `../ALQUIMIA.md`. Un comando lo rehace todo:

    sh build.sh

Entrega `alquimia_02.mp4` (voz + efectos + música), `alquimia_02_sin_musica.mp4`, `alquimia_02_audio_sin_musica.wav`, `alquimia_02_miniatura.png` y `verificacion.txt`.

Para otra frase, cambia `config.json`: `SALIDA`, `GANCHO`, `FRASE` (`|` = salto de línea), `PALABRA_CLAVE` (en pan de oro sobre cartela de lapislázuli), `AUTOR`, `CAPITAL` (letra de la capital iluminada; por defecto, la primera de la frase), `audio.voz`, `audio.musica` (`"ninguna"` = sin música, como pide §5 de ALQUIMIA.md).

`render.py` valida palabras, líneas, tamaño, zona segura y contraste ≥ 7:1 en cada cuadro (también el oro de la palabra clave) y que el primer y el último cuadro sean idénticos. `mix.py` comprueba que la voz termine ≥ 1,5 s antes del final.

Necesita la librería Lemo-Opuscar con su entorno Python y las muestras VCSL y VSCO2-CE (`sh tools/fetch.sh instruments vcsl`, `… vsco2ce`), y ffmpeg.
