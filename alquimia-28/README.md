# alquimia_28 — «Feliz Navidad» (Impasto Oil Painting)

Short de Alquimia Visual (frase 28). Cumple `../ALQUIMIA.md`. La idea y el ciclo están en `TREATMENT.md`.

Para rehacerlo todo (placas ≈1 min, render ≈3 min con 4 núcleos):

    sh build.sh

Entrega:
- `alquimia_28.mp4`: solo efectos, sin voz ni música.
- `alquimia_28_efectos.wav`: los mismos efectos, sin pérdidas.
- `alquimia_28_miniatura.png`: el cuadro 0.
- `verificacion.txt`.

Para otra frase, cambia en `config.json`:
- `SALIDA`, `GANCHO`, `FRASE` (`|` = salto de línea), `AUTOR`.
- `PALABRA_CLAVE`: va en oro y se entibia con la luz de la ventana.

Las placas están en `calle.py` (cielo, lejos con el campanario, la calle, la casa con la ventana, primer plano) y se
pintan con el motor `impasto.py`. «medio» y «casa» se pintan dos veces con los mismos trazos (de noche y con la luz
de la ventana abierta); cada píxel guarda la clave de su trazo para el re-pintado.

El reloj del ciclo está en `linea.py` y lo usan `render.py` y `efectos.py`:
- `LEAF_L`, `LEAF_R`: el ángulo de cada hoja de la ventana.
- `warmth` y `relay_radius`: la luz cálida y la ola del re-pintado.
- `figure`, `robin`, `bell_angle`: la persona, el petirrojo y las campanas.
- `GLINT`: el destello del gancho.
- `PAR` y `xcam`: el parallax de cada capa.

Para cuadros sueltos: `python render.py --stills 0 90 165` (número de cuadro) → `build/stills/`.
