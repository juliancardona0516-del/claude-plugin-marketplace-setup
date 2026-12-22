# alquimia_27 — «Nochebuena» (Watercolor Brush)

Short de Alquimia Visual (frase 27). Cumple `../ALQUIMIA.md`. La idea y el ciclo están en `TREATMENT.md`.

Para rehacerlo todo (el render tarda unos 3 min con 4 núcleos):

    sh build.sh

Entrega:
- `alquimia_27.mp4`: solo efectos, sin voz ni música.
- `alquimia_27_efectos.wav`: los mismos efectos, sin pérdidas.
- `alquimia_27_miniatura.png`: el cuadro 0.
- `verificacion.txt`.

Para otra frase, cambia en `config.json`:
- `SALIDA`, `GANCHO`, `FRASE` (`|` = salto de línea), `AUTOR`.
- `PALABRA_CLAVE`: va en oro y se aviva cuando la mesa está completa.

Las capas pintadas están en `pueblo.py` (cielo, montañas, pueblo, interior frío y cálido, casa, primer plano) y se
pintan con el motor `acuarela.py`.

En `render.py` está el reloj del ciclo, que usa también `efectos.py`:
- `CHAIR_ORDER` y `CHAIR_T`: qué silla se llena de luz y cuándo.
- `KEY_T`: la palabra clave se aviva.
- `ERASE` y `ERASE_TOP`: la aguada color papel que sube y borra (no llega al texto).
- `STROKES`: las pinceladas del repintado (capa, inicio, duración, banda, sentido).
- `INT_PAINT` y `LIGHT_POP`: la aguada del interior y las luces que se vuelven a encender.
- `PAR`: el parallax de cada capa.

Para cuadros sueltos: `python render.py --stills 0 3 6 9.2 10.5` (en segundos) → `build/stills/`.
