# alquimia_13 — «Esta Navidad» (Paper-cut Lightbox)

Short de Alquimia Visual (id 13 del banco, para el 23 dic). Cumple `../ALQUIMIA.md`.

Un comando lo rehace todo (el render tarda unos 35 min):

    sh build.sh

Entrega:
- `alquimia_13.mp4`: solo efectos, sin voz ni música;
- `alquimia_13_efectos.wav`: los mismos efectos, sin pérdidas;
- `alquimia_13_miniatura.png`: cuadro 0;
- `verificacion.txt`.

Para otra frase, cambia en `config.json`:
- `SALIDA`, `GANCHO`, `FRASE` (`|` = salto de línea), `AUTOR`;
- `PALABRA_CLAVE`: va en el ámbar de la luz;
- `audio.voz`: un MP3 opcional. Con voz, `mix.py` aplica las reglas de voz de §5.

Calendario:
- `EVENTOS` en `render.py` fija cuándo levantan la cabeza, cuándo él señala, cuándo brilla la estrella, cuándo baja el brazo y cuándo ella apoya la cabeza.
- `efectos.py` lee ese mismo calendario.

Para revisar sin renderizar todo: `python render.py --stills 0 .25 .5` guarda cuadros sueltos en `build/stills/`.

`render.py` comprueba en cada cuadro:
- palabras, líneas, tamaño y zona segura;
- contraste ≥ 7:1 del texto claro sobre el cielo;
- que el primer y el último cuadro sean idénticos.

Necesita la librería Lemo-Opuscar con su entorno Python, y ffmpeg.
