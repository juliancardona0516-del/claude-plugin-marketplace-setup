# alquimia_26 — «Mensaje del sistema» (CRT ASCII Terminal)

Short de Alquimia Visual (frase 26). Cumple `../ALQUIMIA.md`. La idea y el ciclo están en `TREATMENT.md`.

Para rehacerlo todo (el render tarda unos 7 min con 4 núcleos):

    sh build.sh

Entrega:
- `alquimia_26.mp4`: solo efectos, sin voz ni música.
- `alquimia_26_efectos.wav`: los mismos efectos, sin pérdidas.
- `alquimia_26_miniatura.png`: el cuadro 0.
- `verificacion.txt`.

Para otra frase, cambia en `config.json`:
- `SALIDA`, `GANCHO`, `FRASE` (`|` = salto de línea), `AUTOR`.
- `PALABRA_CLAVE`: se enciende en ámbar con la ruta nueva.

En `render.py` está el reloj del ciclo, que usa también `efectos.py`:
- `STEP1` y `STEP2`: los pasos del robot.
- `WALL_T0` y `BUMP`: el muro y el choque.
- `FLOOD` y `NEWPATH`: la búsqueda y la ruta nueva.
- `AMBER_ON`: el segundo color.
- `STATUS`: lo que se escribe en la línea de estado.
- `LIGHTNING`: los relámpagos.
- `CLEAR0` y `DRAW0`: el redibujado.

Para cuadros sueltos: `python render.py --stills 0 3.1 5.5` (en segundos) → `build/stills/`.
