# alquimia_18 — «Una vieja historia» (Shadow Puppetry)

Short de Alquimia Visual (id 18 del banco). Cumple `../ALQUIMIA.md`.

Un comando lo rehace todo (el render tarda unos 15 min con 4 procesos):

    sh build.sh

Entrega:
- `alquimia_18.mp4`: solo efectos, sin voz ni música;
- `alquimia_18_efectos.wav`: los mismos efectos, sin pérdidas;
- `alquimia_18_miniatura.png`: cuadro 0;
- `verificacion.txt`.

Para otra frase, cambia en `config.json`:
- `SALIDA`, `GANCHO`, `FRASE` (`|` = salto de línea), `AUTOR`;
- `PALABRA_CLAVE`: su calado lleva el tinte ámbar;
- `audio.voz`: un MP3 opcional. Con voz, `mix.py` aplica las reglas de voz de §5.

Calendario:
- `EVENTOS` en `render.py` fija cuándo se aviva la lámpara sobre las letras, los pájaros de papel y los pasos.
- `MIDS` es el camino del plano medio.
- `efectos.py` lee el mismo calendario, el mismo titileo (`flicker`) y las mismas posiciones, para el paneo.

Para revisar sin renderizar todo: `python render.py --stills 0 .25 .5` guarda cuadros sueltos en `build/stills/`.

`render.py` comprueba en cada cuadro:
- palabras, líneas, tamaño y zona segura;
- contraste ≥ 7:1 de las letras caladas sobre la placa;
- que el primer y el último cuadro sean idénticos.

Necesita la librería Lemo-Opuscar con su entorno Python, y ffmpeg.
