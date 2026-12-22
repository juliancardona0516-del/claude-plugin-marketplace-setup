# alquimia_22 — «Leonardo escribió» (Gilded Illumination)

Short de Alquimia Visual (id 22 del banco). Cumple `../ALQUIMIA.md`.

Un comando lo rehace todo (el render tarda unos 5 min con 4 procesos, más medio minuto de preparación):

    sh build.sh

Entrega:
- `alquimia_22.mp4`: solo efectos, sin voz ni música;
- `alquimia_22_efectos.wav`: los mismos efectos, sin pérdidas;
- `alquimia_22_miniatura.png`: cuadro 0;
- `verificacion.txt`.

Para otra frase, cambia en `config.json`:
- `SALIDA`, `GANCHO`, `FRASE` (`|` = salto de línea), `AUTOR`;
- `PALABRA_CLAVE`: va en el color `clave` (bermellón oscuro);
- `audio.voz`: un MP3 opcional. Con voz, `mix.py` aplica las reglas de voz de §5.

Calendario (en `render.py`, en τ, el tiempo del relato):
- `TAU0` elige qué momento es el cuadro 0 (la miniatura);
- `SPIN` y `TURNS`: el giro, que siempre da vueltas enteras;
- `RUST_OFF` / `RUST_ON`: el óxido;
- `TOUCH`: los anillos de oro;
- `WINGS` / `FLAP`: la máquina;
- `DOVES`: las palomas;
- `SWEEP`: la banda de luz sobre la filacteria, en segundos del vídeo.

`EVENTOS` los da en segundos del vídeo, y `efectos.py` lee el mismo calendario (un clic por diente del engranaje real).

Para revisar sin renderizar todo: `python render.py --stills 0 .25 .5` guarda cuadros sueltos en `build/stills/`.

`render.py` comprueba en cada cuadro:
- palabras, líneas, tamaño y zona segura;
- contraste ≥ 7:1 de cada palabra sobre la vitela;
- que el primer y el último cuadro sean idénticos.

Necesita la librería Lemo-Opuscar con su entorno Python, y ffmpeg.
