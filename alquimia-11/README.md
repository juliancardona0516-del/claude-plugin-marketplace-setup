# alquimia_11 — «Noche de Velitas» (Firefly Pointillism)

Short de Alquimia Visual (id 11 del banco). Cumple `../ALQUIMIA.md`.

Un comando lo rehace todo (el render tarda unos 10 min):

    sh build.sh

Entrega:
- `alquimia_11.mp4`: solo efectos, sin voz ni música;
- `alquimia_11_efectos.wav`: los mismos efectos, sin pérdidas;
- `alquimia_11_miniatura.png`: cuadro 0;
- `verificacion.txt`.

Para otra frase, cambia en `config.json`:
- `SALIDA`, `GANCHO`, `FRASE` (`|` = salto de línea), `AUTOR`;
- `PALABRA_CLAVE`: va en ámbar;
- `audio.voz`: un MP3 opcional. Con voz, `mix.py` aplica las reglas de voz de §5.

Calendario:
- `EVENTOS` en `render.py` fija cuándo se apaga el fósforo, cuándo el farol se deshace en luciérnagas, cuándo el niño se levanta,
  alza la mano y se agacha, el destello sincronizado, el fósforo nuevo y el momento en que las luciérnagas vuelven a ser la llama.
- `chispas()` da el tiempo de cada chispa de las velas.
- `efectos.py` lee ese mismo calendario y esas chispas.

Para revisar sin renderizar todo: `python render.py --stills 0 .25 .5` guarda cuadros sueltos en `build/stills/`.

`render.py` comprueba en cada cuadro:
- palabras, líneas, tamaño y zona segura;
- contraste ≥ 7:1 del texto claro sobre la noche;
- que el primer y el último cuadro sean idénticos.

Necesita la librería Lemo-Opuscar con su entorno Python, y ffmpeg.
