# alquimia_25 — «Mira hacia arriba» (Silhouette Rhythm)

Short de Alquimia Visual (frase 25). Cumple `../ALQUIMIA.md`.

Para rehacerlo todo (el render tarda unos 4 min con 4 núcleos):

    sh build.sh

Entrega:
- `alquimia_25.mp4`: solo efectos, sin voz ni música.
- `alquimia_25_efectos.wav`: los mismos efectos, sin pérdidas.
- `alquimia_25_miniatura.png`: el cuadro 0.
- `verificacion.txt`.

Para otra frase, cambia en `config.json`:
- `SALIDA`, `GANCHO`, `FRASE` (`|` = salto de línea), `AUTOR`.
- `PALABRA_CLAVE`: va en `acento` y se enciende a `acento_noche` cuando salen las estrellas.

En `render.py` está el reloj del ciclo, que usa también `efectos.py`:
- `sky_phase` (naranja → noche → naranja) y `sun_cap` (el sol se va y vuelve a asomar).
- `HEAD_KEYS` y `TAIL_KEYS`: las poses del perro, sobre el pulso de 0,5 s.
- `STAR_T0` y `STAR_T1`: la estrella fugaz.
- `WAVES_T`: las olas en la orilla.

Para cuadros sueltos: `python render.py --stills 0 2.5 6.6` (en segundos) → `build/stills/`.
