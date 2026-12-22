# Alquimia Visual · Short 30 — «Una casa no se mide en metros, sino en la luz que te espera al llegar.» (Scratchboard Long Take)

Vertical 1080×1920, 30 fps, 12 s exactos, loop perfecto (el último cuadro es idéntico al primero).

| archivo | qué es |
|---|---|
| `alquimia_30.mp4` | el Short (video + efectos) |
| `alquimia_30_miniatura.png` | cuadro 0 |
| `alquimia_30_efectos.wav` | solo los efectos (para mezclar con tu música) |
| `verificacion.txt` | verificación del loop con ffmpeg (SSIM, PSNR, MD5) |
| `alquimia_30_hoja.jpg` | hoja de contactos (un cuadro por segundo) |

Reconstruir: `sh build.sh`. Piezas: `linea.py` (cámara, luz y tiempos, comunes a imagen y sonido), `mundo.py` (el mundo
en 3D dibujado con cortes de tinta y papel), `render.py` (plancha de tipos en el cielo, impresión, validación de
ALQUIMIA.md, render), `efectos.py`, `mix.py`, `verify.sh`. Tratamiento en `TREATMENT.md`.
