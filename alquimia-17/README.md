# alquimia_17 — «Para quien lo necesite» (Impasto)

Short de Alquimia Visual (id 17 del banco). Cumple `../ALQUIMIA.md`.

Un comando lo rehace todo (el render tarda unos 20 min con 4 procesos):

    sh build.sh

Entrega:
- `alquimia_17.mp4`: solo efectos, sin voz ni música;
- `alquimia_17_efectos.wav`: los mismos efectos, sin pérdidas;
- `alquimia_17_miniatura.png`: cuadro 0;
- `verificacion.txt`.

Para otra frase, cambia en `config.json`:
- `SALIDA`, `GANCHO`, `FRASE` (`|` = salto de línea), `AUTOR`;
- `PALABRA_CLAVE`: va en oro;
- `audio.voz`: un MP3 opcional. Con voz, `mix.py` aplica las reglas de voz de §5.

Calendario:
- `EVENTOS` en `render.py` fija el brillo de las letras, cuándo ella abre y baja los brazos, el cenit, las ráfagas y la bandada.
- `gust()` es la onda de viento: mueve el campo, las flores, el pelo y el polen.
- `efectos.py` lee ese mismo calendario y el mismo viento.

Para revisar sin renderizar todo: `python render.py --stills 0 .25 .5` guarda cuadros sueltos en `build/stills/`.

`render.py` comprueba en cada cuadro:
- palabras, líneas, tamaño y zona segura;
- contraste ≥ 7:1 del texto claro sobre el cielo;
- que el primer y el último cuadro sean idénticos.

Necesita la librería Lemo-Opuscar con su entorno Python, y ffmpeg.
