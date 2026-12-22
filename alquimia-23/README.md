# alquimia_23 — «Paso a paso» (Stained Glass)

Short de Alquimia Visual (id 23 del banco). Cumple `../ALQUIMIA.md`.

Un comando lo rehace todo (el render tarda unos 6 min con 4 procesos, más medio minuto de preparación):

    sh build.sh

Entrega:
- `alquimia_23.mp4`: solo efectos, sin voz ni música;
- `alquimia_23_efectos.wav`: los mismos efectos, sin pérdidas;
- `alquimia_23_miniatura.png`: cuadro 0;
- `verificacion.txt`.

Para otra frase, cambia en `config.json`:
- `SALIDA`, `GANCHO`, `FRASE` (`|` = salto de línea), `AUTOR`;
- `PALABRA_CLAVE`: va en el color `clave` (rubí oscuro, en grisalla);
- `audio.voz`: un MP3 opcional. Con voz, `mix.py` aplica las reglas de voz de §5.

Calendario (en `render.py`, en τ, el tiempo del relato):
- `TAU0` elige qué momento es el cuadro 0 (la miniatura: las tres lancetas encendidas y la bandada);
- `BAND`: el rayo de sol que barre las lancetas de izquierda a derecha;
- `CLOUD`: la nube que tapa el sol;
- `HERO`: en qué lanceta está la golondrina; `COMP`: dónde nace cada compañera y su sitio en la bandada;
- `MERGE` / `EXIT`: la bandada vuelve a ser una y sale por la derecha;
- `STEP`: las golondrinas se mueven a 8 cuadros por segundo, como piezas de vidrio;
- `SWEEP`: la banda de luz sobre la filacteria, en segundos del vídeo.

`EVENTOS` los da en segundos del vídeo, y `efectos.py` lee el mismo calendario.
Para revisar sin renderizar todo: `python render.py --stills 0 .25 .5` guarda cuadros sueltos en `build/stills/`.

`render.py` comprueba en cada cuadro:
- palabras, líneas, tamaño y zona segura;
- contraste ≥ 7:1 de cada palabra sobre el vidrio blanco;
- que el primer y el último cuadro sean idénticos.

Necesita la librería Lemo-Opuscar con su entorno Python, y ffmpeg.
