# alquimia_20 — «Lección de vida» (Neon Tubes)

Short de Alquimia Visual (id 20 del banco). Cumple `../ALQUIMIA.md`.

Un comando lo rehace todo (el render tarda unos 15 min con 4 procesos):

    sh build.sh

Entrega:
- `alquimia_20.mp4`: solo efectos, sin voz ni música;
- `alquimia_20_efectos.wav`: los mismos efectos, sin pérdidas;
- `alquimia_20_miniatura.png`: cuadro 0;
- `verificacion.txt`.

Para otra frase, cambia en `config.json`:
- `SALIDA`, `GANCHO`, `FRASE` (`|` = salto de línea), `AUTOR`;
- `PALABRA_CLAVE`: es el tubo que falla y vuelve a encenderse, en el color `acento`;
- `colores.tubo` / `colores.acento`: los colores de gas;
- `audio.voz`: un MP3 opcional. Con voz, `mix.py` aplica las reglas de voz de §5.

Calendario (en `render.py`):
- `DROP`: la gota grande;
- `FLICK` y `STRIKE`: el fallo y el arranque de la palabra clave;
- `EYE_BLINK`: el ojo;
- `CAT_UP` / `CAT_DOWN`: el gato;
- `DRIZZLE`: la ventana de gotas en el charco.

`EVENTOS` los da en segundos del vídeo, y `efectos.py` lee el mismo calendario.

Para revisar sin renderizar todo: `python render.py --stills 0 .25 .5` guarda cuadros sueltos en `build/stills/`.

`render.py` comprueba en cada cuadro:
- palabras, líneas, tamaño y zona segura;
- contraste ≥ 7:1 de cada palabra sobre su entorno;
- que el primer y el último cuadro sean idénticos.

Necesita la librería Lemo-Opuscar con su entorno Python, y ffmpeg.
