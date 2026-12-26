# alquimia_respira_2027 — respiración guiada con Kitsu (Watercolor Brush nocturno)

Vertical 1080×1920, 30 fps, 34 s exactos (1020 cuadros), loop perfecto. Con voz grabada; sin música y sin voz sintética.

| Tiempo | Fase | En pantalla | Voz |
|---|---|---|---|
| 0–4 | reposo | Antes de que acabe el año… respira · firma | voz_1 |
| 4–9 | inhala | INHALA · lo que quieres para 2027 | voz_2 |
| 9–11 | pausa | Sostén… | — |
| 11–17 | exhala | EXHALA · lo que ya no te llevas | voz_3 |
| 17–19 | pausa | sin texto | — |
| 19–24 | inhala | INHALA · una vez más… inhala calma | voz_4 |
| 24–26 | pausa | Sostén… | — |
| 26–32 | exhala | EXHALA · y déjalo ir | voz_5 |
| 32–34 | regreso | sin texto; el del cuadro 0 vuelve a entrar en los últimos 0,6 s | — |

Reconstruir: `sh build.sh` (`SOLO_MONTAJE=1` rehace solo el sonido y el montaje). Las grabaciones se buscan en
`../voz/respira_2027/`, que es privada y no está en el repositorio.

Piezas: `config.json` (fases, textos y niveles), `linea.py` (aire, llama, párpados y estrellas en función del tiempo),
`placas.py` (fondos), `kitsu.py` (personaje), `render.py`, `mezcla.py`, `verify.sh`. Tratamiento en `TREATMENT.md`.
