# alquimia_19 — «Una sola línea» (One-line Drawing)

Short de Alquimia Visual (id 19 del banco). Cumple `../ALQUIMIA.md`.

Un comando lo rehace todo (el render tarda unos 10 min con 4 procesos):

    sh build.sh

Entrega:
- `alquimia_19.mp4`: solo efectos, sin voz ni música;
- `alquimia_19_efectos.wav`: los mismos efectos, sin pérdidas;
- `alquimia_19_miniatura.png`: cuadro 0;
- `verificacion.txt`.

Para otra frase, cambia en `config.json`:
- `SALIDA`, `GANCHO`, `FRASE` (`|` = salto de línea), `AUTOR`;
- `PALABRA_CLAVE`: va en el oro de la línea;
- `audio.voz`: un MP3 opcional. Con voz, `mix.py` aplica las reglas de voz de §5.

Calendario:
- El relato corre en τ y `TAU0` elige qué momento es el cuadro 0 (la miniatura).
- En `render.py`, `STEP_TAU`, `RIDGE_TAU`, `DUST_TAU`, `SHRINK_TAU` y `STAR_TAU` fijan las huellas, la cresta, el polvo,
  el momento en que la línea se recoge y la estrella.
- `EVENTOS` los da en segundos del vídeo.
- `nib(t)` da la punta de la línea (posición y velocidad).
- `efectos.py` lee el mismo calendario y la misma punta: el sonido del lápiz sigue la velocidad real del trazo.

Para revisar sin renderizar todo: `python render.py --stills 0 .25 .5` guarda cuadros sueltos en `build/stills/`.

`render.py` comprueba en cada cuadro:
- palabras, líneas, tamaño y zona segura;
- contraste ≥ 7:1 del texto sobre el cielo;
- que el primer y el último cuadro sean idénticos.

Necesita la librería Lemo-Opuscar con su entorno Python, y ffmpeg.
