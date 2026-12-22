# ALQUIMIA.md — Reglas fijas para los Shorts de **Alquimia Visual**

Estas reglas se aplican a **todos** los Shorts del canal, salvo que se indique lo contrario de forma explícita en el pedido concreto.

---

## 1. Formato técnico

| Parámetro | Valor |
|---|---|
| Resolución | **1080 × 1920** (vertical 9:16) |
| Cuadros por segundo | **30 fps** constantes |
| Códec de vídeo | **H.264** (`libx264`, `yuv420p`, `-movflags +faststart`) |
| Códec de audio | AAC 48 kHz estéreo |
| Sonoridad | Ver §5: **−14 LUFS** se aplica a la mezcla con voz y a la mezcla final con música, que hace el autor |

Referencia ffmpeg (cuantizador constante para que el primer y el último cuadro, ambos fotogramas I, se codifiquen igual):

```bash
-c:v libx264 -pix_fmt yuv420p -r 30 -qp 14 -preset slow \
-force_key_frames "expr:eq(n,0)+eq(n,N-1)" -x264-params keyint=400:min-keyint=1:scenecut=0 \
-movflags +faststart -c:a aac -b:a 192k -ar 48000 -ac 2
```

No uses `-crf`: el control de tasa cuantiza distinto el último fotograma I y el loop deja de ser idéntico (SSIM 0,986 medido).

## 2. Loop perfecto

- El **último cuadro es idéntico al primero**.
- **Todo movimiento es cíclico** con periodo igual a la duración total `T`
  (p. ej. `θ(t) = 2π·t/T`, ruido muestreado sobre un círculo, rotaciones de 360°/T, etc.).
  Nada de movimientos lineales que no regresen a su estado inicial.
  En código: fase `φ = (n mod (N−1)) / (N−1)`, así el cuadro `N−1` usa exactamente `φ = 0`.
- **Sin fundido a negro.**
- El **audio también es un loop sin costura**: las colas y la reverberación del final continúan sobre el comienzo. Renderiza tres ciclos idénticos y quédate con el central, y usa el mismo ruido en cada ciclo.
- **Sin silencio final** en el Short publicado. La música que lo cubre la añade el autor (ver §5).

## 3. Texto

Tres elementos, en este orden de arriba abajo:

1. **Gancho**: arriba, en **versalitas / mayúsculas pequeñas**.
2. **Frase**: **legible y completa desde el cuadro 0** (no se escribe letra a letra ni aparece con retraso).
   - Máximo **20 palabras**.
   - **3–4 líneas**.
   - Cuerpo mínimo de **64 px** (en la práctica, ~110 px queda bien).
3. **Firma** (autor): pequeña, debajo de la frase.

Opcional: una **palabra clave** de la frase en el color de acento del estilo, siempre que cumpla el contraste de §4.

## 4. Zona segura de Shorts y contraste

Ningún texto en:

| Zona prohibida | Porcentaje | Píxeles (1080×1920) |
|---|---|---|
| Superior | 12 % | y < **230** |
| Inferior | 20 % | y > **1536** |
| Derecha | 15 % | x > **918** |

→ Caja útil para texto: **x ∈ [0, 918] · y ∈ [230, 1536]** (dejar además un margen izquierdo cómodo, ~60–100 px).

- **Contraste mínimo 7:1** (WCAG AAA) entre el texto y lo que tiene detrás, en **todos** los cuadros. Si el fondo se mueve, usar placa, degradado o sombra que lo garantice, o reservar el papel limpio para el texto y animar solo fuera de él.
- Los colores de acento saturados suelen fallar: el bermellón `#B02E22` da ~5,5:1 sobre papel `#F2ECDE`; `#7E1F18` da ~7,5:1.

## 5. Sonido: solo efectos, sin música

**No generar música.** El autor del canal añade el fondo musical en su editor.

- El vídeo lleva **solo efectos de sonido sincronizados con la imagen**: cada acción visible tiene su sonido (una gota que cae, tinta que se extiende, algo que se despega…), adaptado al material y al estilo.
- Puede haber tramos sin sonido cuando no ocurre nada en pantalla; los cubre la música que añade el autor.
- Los efectos se entregan también como **WAV sin pérdidas** con la duración exacta del vídeo, para mezclarlos en el editor.

Si se proporciona un **MP3 de voz**:

- Usarlo como narración. **No generar TTS.** Si el archivo indicado no existe, avisar y no sustituirlo por otro ni por voz sintética.
- La voz **empieza en 0,4 s**.
- La voz **termina al menos 1,5 s antes del final** → duración mínima `T ≥ duración_voz + 1,9 s` (redondeada a un número entero de cuadros).
- Efectos **~12 dB por debajo** de la voz.
- Voz + efectos normalizados a **−14 LUFS** (pico real ≤ −1 dBTP).
- La música que añada el autor debería quedar **10 dB por debajo de la voz**, con la mezcla final a −14 LUFS.

Sin MP3 de voz: solo efectos, con un **pico real de −6 dBTP** (deja margen a la música). La normalización a −14 LUFS la hace el autor en la mezcla final.

## 6. Entregables y verificación

Entregar siempre:

1. **MP4** (vídeo + efectos [+ voz], sin música).
2. **Miniatura PNG** = cuadro 0 del vídeo (1080×1920).
3. **WAV de audio** del vídeo (efectos [+ voz]) sin pérdidas, para el editor.
4. **Informe de verificación con ffmpeg** (`verificacion.txt`) de que el primer y el último cuadro coinciden.

Verificación:

```bash
# Cuadro 0 (también es la miniatura)
ffmpeg -y -i salida.mp4 -vf "select=eq(n\,0)" -frames:v 1 miniatura.png
# Último cuadro
N=$(ffprobe -v error -count_frames -select_streams v:0 \
     -show_entries stream=nb_read_frames -of csv=p=0 salida.mp4)
ffmpeg -y -i salida.mp4 -vf "select=eq(n\,$((N-1)))" -frames:v 1 ultimo.png
# Comparación
ffmpeg -i miniatura.png -i ultimo.png -lavfi "[0][1]ssim;[0][1]psnr" -f null -
# Sonoridad
ffmpeg -i salida.mp4 -af ebur128=peak=true -f null - 2>&1 | tail -n 12
```

Criterios de aceptación:

- Antes de codificar: los cuadros renderizados 0 y último son **idénticos bit a bit** (mismo MD5).
- Tras codificar en H.264: **SSIM ≥ 0,99** y **PSNR ≥ 45 dB**. Con los ajustes de §1 sale idéntico: SSIM 1,000 y PSNR infinito.
- Audio: pico real ≤ −1 dBTP; con voz, además, −14 LUFS ± 0,5.
- 1080×1920, 30 fps, H.264 y duración exacta comprobados con `ffprobe`.

## 7. Código parametrizado

El código de render debe quedar listo para volver a renderizar con otras frases cambiando solo estos parámetros:

| Parámetro | Descripción |
|---|---|
| `FRASE` | Texto principal (≤ 20 palabras; `|` fuerza salto de línea) |
| `AUTOR` | Firma bajo la frase |
| `GANCHO` | Texto superior en versalitas |
| `PALABRA_CLAVE` | Palabra de la frase en color de acento (opcional) |
| `METÁFORA` | Concepto visual que se anima en bucle; su protagonista se elige según §9 |
| `audio` | Ruta al MP3 de voz (opcional). Sin música |

Un único archivo de configuración (`config.json`) y un comando (`sh build.sh`) que produce el MP4, el PNG, el WAV y el informe de verificación de una vez. El script **valida** las reglas automáticamente (número de palabras, líneas, tamaño de letra, zona segura, contraste en cada cuadro, primer = último cuadro, duración frente a la voz) y se detiene con un mensaje claro si alguna no se cumple.

## 8. Implementación de referencia

`alquimia-01/` (Short nº 1, estilo Chinese Ink Wash de la librería Lemo-Opuscar) cumple todo lo anterior y sirve de plantilla:

| Archivo | Función |
|---|---|
| `config.json` | parámetros de §7 |
| `render.py` | imagen (numpy + PIL), validación de texto y contraste, H.264 con `-qp 14`, miniatura |
| `efectos.py` | efectos sincronizados con las fases de la imagen, loop sin costura (sin música) |
| `mix.py` | voz opcional + efectos y niveles de §5 |
| `verify.sh` | comprobaciones de §6 → `verificacion.txt` |
| `build.sh` | todo en un comando |

Para un Short nuevo: copia la carpeta, cambia `config.json` (y `SALIDA`) y, si cambia la metáfora visual, añade una clase en `METAFORAS` de `render.py` y sus efectos en `cues()` de `efectos.py`.

## 9. Protagonista de la escena

Elige al protagonista según lo que dice la frase:

- **Una persona en silueta** cuando la frase habla de una decisión, una acción o una vivencia humana: caminar, soltar, empezar de nuevo. La silueta actúa la frase.
- **Un lugar, un objeto o un animal** cuando la idea se cuenta mejor como símbolo. Por ejemplo:
  - familia → una casa encendida en la montaña;
  - madre → un nido;
  - esperanza → un globo de luz en la noche.

**Varía entre unos y otros** para que el canal no se vuelva repetitivo. Antes de elegir, mira el protagonista de los últimos Shorts (`METAFORA` en su `config.json`). Si los últimos fueron siluetas y la frase lo admite, prefiere un símbolo, y al revés.

---

## 10. Personaje recurrente: Kitsu

**Por ahora Kitsu no aparece en todos los Shorts:** está en evaluación. Solo sale cuando el pedido de ese Short lo pide de forma explícita. Si el pedido no lo nombra, el Short va sin Kitsu y `config.json` no lleva el campo `KITSU`. Cuando aparece, es testigo o compañero de la escena, **nunca la eclipsa** ni sustituye al protagonista de §9.

**Cómo es**
- Un zorro pequeño de luz, del tamaño de un gato junto a lo que haya en la escena.
- Pelaje naranja; patas y puntas de las orejas negras.
- Máscara kitsune blanca con trazos rojos sobre los ojos y la frente.
- Cola esponjosa cuya punta es una **llama dorada que ilumina su entorno**. Esa luz es real en la escena: tiñe lo que tiene cerca y puede ser una de las luces que cambian durante el ciclo.

**Qué hace**
- **Nunca habla.** No tiene voz ni bocadillos. Como mucho suena con efectos muy bajos: pasos suaves, el chisporroteo de su llama.
- Mira, acompaña o reacciona a lo que pasa: se sienta junto al protagonista, sigue con la mirada algo que se mueve, se acerca a la luz. Sus gestos son pocos y pequeños.
- Ocupa poco: como referencia, no más de un octavo del alto del cuadro, y lejos del centro de la acción.
- No tapa el texto: su cuerpo y el halo de su llama quedan fuera de las cajas de la frase, el gancho y la firma, y el contraste ≥ 7:1 de §4 se sigue cumpliendo con él en el cuadro.
- Cuando aparece, se ve en el cuadro 0 (la miniatura). Como todo lo demás, cierra el loop en la misma pose y el mismo sitio en que empezó.

**Cómo se dibuja según el estilo**
- **Estilos de silueta o monocromos:** Kitsu es negro. Solo se ven la máscara blanca con sus trazos rojos y la llama dorada de la cola.
- **Estilos de tinta o grabado:** Kitsu es el único elemento a color (naranja, puntas negras, máscara y llama) sobre la escena monocroma.
- **El resto de estilos:** se hace con los materiales del estilo (vidrio y plomo, pan de oro, tubo de neón, tiza…). Conserva sus señas: el naranja, las puntas negras, la máscara blanca con trazos rojos y la llama dorada.

**Relación con §9**
- Kitsu no cuenta como protagonista. Cuando el protagonista es un animal, no debe ser otro zorro, para que no se confundan.
- En los Shorts en que aparece, el campo `KITSU` de `config.json` describe en una línea qué hace en la escena (por ejemplo, `"sentado en el alféizar, mira subir las estrellas"`).
