# alquimia_24 — «Ella lo escribió» (Chalkboard)

Short de Alquimia Visual (id 24 del banco). Cumple `../ALQUIMIA.md`.

Un comando lo rehace todo (el render tarda unos 8 min con 4 procesos, más medio minuto de preparación):

    sh build.sh

Entrega:
- `alquimia_24.mp4`: solo efectos, sin voz ni música;
- `alquimia_24_efectos.wav`: los mismos efectos, sin pérdidas;
- `alquimia_24_miniatura.png`: cuadro 0;
- `verificacion.txt`.

Para otra frase, cambia en `config.json`:
- `SALIDA`, `GANCHO`, `FRASE` (`|` = salto de línea), `AUTOR`;
- `PALABRA_CLAVE`: va en el color `clave` (tiza amarilla de acento; las dos veces que aparece);
- `audio.voz`: un MP3 opcional. Con voz, `mix.py` aplica las reglas de voz de §5.

Calendario (en `render.py`, en τ, el tiempo del relato):
- `TAU0` elige qué momento es el cuadro 0 (la miniatura: cinco estrellas unidas y la pluma escribiendo la sexta palabra);
- `WORDS`, `WS0`, `WSTEP`, `WDUR`: las palabras que escribe la pluma; `LIFT` y `FLY`: cuándo suben y cuánto tardan;
- `STARS`: dónde queda cada estrella; `STAR_D` y `LINE_D`: lo que tarda la tiza en escribirlas;
- `CRUMBLE` / `REWRITE`: cuándo se deshace cada moneda y cuándo la tiza la vuelve a dibujar;
- `ERASE` / `DRY`: la pasada del borrador y el secado de su huella;
- `SWEEP`: un toque de tiza al comienzo del vídeo, en segundos del vídeo.

`EVENTOS` los da en segundos del vídeo, y `efectos.py` lee los trazos mismos (un raspado por trazo de la pluma, un
grano de tiza por brazo de estrella).

Las fuentes se descargan con `sh fonts.sh` (EMS, de una sola línea: la tiza las escribe por su línea central).

Para revisar sin renderizar todo: `python render.py --stills 0 .25 .5` guarda cuadros sueltos en `build/stills/`.

`render.py` comprueba en cada cuadro:
- palabras, líneas, tamaño y zona segura;
- contraste ≥ 7:1 de cada palabra sobre la pizarra;
- que el primer y el último cuadro sean idénticos.

Necesita la librería Lemo-Opuscar con su entorno Python, y ffmpeg.
