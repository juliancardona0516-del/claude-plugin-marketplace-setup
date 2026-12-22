# alquimia_12 — «Navidad en casa» (2.5D Pixel Art)

Short de Alquimia Visual (id 12 del banco, para el 16 dic). Cumple `../ALQUIMIA.md`.

Un comando lo rehace todo:

    sh build.sh

Entrega:
- `alquimia_12.mp4`: solo efectos, sin voz ni música;
- `alquimia_12_efectos.wav`: los mismos efectos, sin pérdidas;
- `alquimia_12_miniatura.png`: cuadro 0;
- `verificacion.txt`.

Para otra frase, cambia en `config.json`:
- `SALIDA`, `GANCHO`, `FRASE` (`|` = salto de línea), `AUTOR`;
- `PALABRA_CLAVE`: va en el ámbar de las ventanas;
- `audio.voz`: un MP3 opcional. Con voz, `mix.py` aplica las reglas de voz de §5.

Calendario:
- `EVENTOS` en `render.py` fija cuándo chisporrotea el farol, cuándo brinda la familia, cuándo ríe y cuándo se abraza.
- `efectos.py` lee ese mismo calendario.

`render.py` comprueba en cada cuadro:
- palabras, líneas, tamaño y zona segura;
- contraste ≥ 7:1 del texto claro sobre el cielo;
- que el primer y el último cuadro sean idénticos.

Necesita la librería Lemo-Opuscar con su entorno Python, y ffmpeg.
