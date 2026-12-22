# Alquimia 31 — «poema visual» (Impasto Oil Painting)

Entregables: `alquimia_31_poema.mp4`, `alquimia_31_poema_miniatura.png` (cuadro 0), `alquimia_31_poema_efectos.wav`, `verificacion.txt`.

- `config.json`: la frase por partes (SEGMENTOS), colores, tipografía, audio (solo efectos, pico −7 dBTP) y el campo KITSU.
- `TREATMENT.md`: las tres estructuras que se consideraron y por qué se eligió la de tres placas.
- `impasto.py`: el trazo de espátula, la luz rasante y el pintor de placas.
- `placas.py`: las placas A (nido), B (pared del risco) y C (valle), por capas para el parallax.
- `render.py`: personajes, escenas, texto y composición. `--stills 0 130 …` saca cuadros sueltos.
- `efectos.py` + `mix.py`: los efectos de sonido y la mezcla.
- `verify.sh` + `verifica_texto.py`: la verificación (formato, texto al segundo exacto, reinicio, audio).
- `build.sh`: todo desde cero.
