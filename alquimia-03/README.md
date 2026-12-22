# alquimia_03 — Short de Alquimia Visual (Copperplate Engraving)

Cumple `../ALQUIMIA.md`. Un comando lo rehace todo:

    sh build.sh

Entrega:
- `alquimia_03.mp4`: voz y efectos, sin música;
- `alquimia_03_audio.wav`: voz y efectos, sin pérdidas, para el editor;
- `alquimia_03_efectos.wav`: solo efectos;
- `alquimia_03_miniatura.png`;
- `verificacion.txt`.

Para otra frase, cambia `config.json`:
- `SALIDA`, `GANCHO`, `FRASE` (`|` = salto de línea), `AUTOR`;
- `ROTULO`: un pie tipo «Fig. I.»; `null` = sin pie;
- `audio.voz`.

`render.py` comprueba en cada cuadro:
- palabras, líneas, tamaño y zona segura;
- contraste ≥ 7:1;
- que el texto no choque con el reloj al voltearse;
- que el primer y el último cuadro sean idénticos.

`efectos.py` lee el calendario del reloj de `render.py`, así que los efectos siguen a la imagen si cambias los tiempos.

Necesita la librería Lemo-Opuscar con su entorno Python, y ffmpeg.
