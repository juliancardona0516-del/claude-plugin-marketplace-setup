# alquimia_10 — «Lo que nadie te dice» (Silhouette Rhythm)

Short de Alquimia Visual (id 10 del banco). Cumple `../ALQUIMIA.md`.

Un comando lo rehace todo (el render tarda unos 40 min):

    sh build.sh

Entrega:
- `alquimia_10.mp4`: solo efectos, sin voz ni música;
- `alquimia_10_efectos.wav`: los mismos efectos, sin pérdidas;
- `alquimia_10_miniatura.png`: cuadro 0;
- `verificacion.txt`.

Para otra frase, cambia en `config.json`:
- `SALIDA`, `GANCHO`, `FRASE` (`|` = salto de línea), `AUTOR`;
- `PALABRA_CLAVE`: va en el oro del sol;
- `audio.voz`: un MP3 opcional. Con voz, `mix.py` aplica las reglas de voz de §5.

Tiempo:
- En `render.py`, `CYCLE`, `HIT`, `FREEZE_AT`, `FREEZE` y `OFF` fijan las olas y los congelados.
- `timeline(t)` da, para cada instante real, el tiempo del mar (que se detiene), si está congelado y el tiempo del cielo (que no se detiene).
- `EVENTOS` y `DROPS` (la simulación de las gotas) los usa también `efectos.py`. Por eso cada gota que cae suena cuando toca el agua y el mar calla durante cada congelado.

Para revisar sin renderizar todo: `python render.py --stills 0 .25 .5` guarda cuadros sueltos en `build/stills/`.

`render.py` comprueba en cada cuadro:
- palabras, líneas, tamaño y zona segura;
- contraste ≥ 7:1 del texto claro sobre el cielo;
- que el primer y el último cuadro sean idénticos.

Necesita la librería Lemo-Opuscar con su entorno Python, y ffmpeg.
