# Alquimia 38 — «poema visual» (Watercolor Brush)

Entregables: `alquimia_38_abuela.mp4`, `alquimia_38_abuela_miniatura.png` (cuadro 0), `alquimia_38_abuela_efectos.wav`, `verificacion.txt`.

- `config.json`: el texto por partes (SEGMENTOS), firma, colores, tipografía, audio (solo efectos, silencio desde 21 s) y KITSU.
- `TREATMENT.md`: estructura, luz, movimiento, texto y sonido.
- `acuarela.py`: el motor de acuarela (absorbancia, lavados con borde acumulado, pincel seco, grano del papel).
- `escena.py`: la geometría del corredor (perspectiva, pilares, sol y manchas de luz).
- `placas.py`: las cinco placas por capas (corredor oro / ocaso; patio oro / ocaso / recuerdo).
- `personajes.py`: abuela, mecedora, nietos, madre e hija, columpio de llanta y el peluche de Kitsu.
- `render.py`: cámara, escenas, polvo en la luz, lavado a sepia, texto y composición. `--stills 0 345 …` saca cuadros sueltos.
- `efectos.py` + `mix.py`: los efectos de sonido (sintetizados) y la mezcla.
- `verify.sh` + `verifica_texto.py` + `verifica_silencio.py`: la verificación (formato, texto al cuadro exacto, silencio en 21 s, audio).
- `build.sh`: todo desde cero.
