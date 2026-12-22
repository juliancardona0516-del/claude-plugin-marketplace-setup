# Alquimia Visual · Short 29 — «Hacer es la mejor manera de decir.» (Woodcut Print)

Vertical 1080×1920, 30 fps, 12 s exactos, loop perfecto (el último cuadro es idéntico al primero).

| archivo | qué es |
|---|---|
| `alquimia_29.mp4` | el Short (video + efectos) |
| `alquimia_29_miniatura.png` | cuadro 0 |
| `alquimia_29_efectos.wav` | solo los efectos (para mezclar con tu música) |
| `verificacion.txt` | verificación del loop con ffmpeg (SSIM, PSNR, MD5) |
| `alquimia_29_hoja.jpg` | hoja de contactos (un cuadro por segundo) |

Reconstruir: `sh build.sh` (baja las fuentes, renderiza, sintetiza los efectos, mezcla, une y verifica).
Piezas: `linea.py` (línea de tiempo común a imagen y sonido), `grabado.py` (motor de grabado: cortes e impresión),
`render.py` (escena, texto en el margen, validación de ALQUIMIA.md, render), `efectos.py`, `mix.py`, `verify.sh`.
Tratamiento en `TREATMENT.md`.
