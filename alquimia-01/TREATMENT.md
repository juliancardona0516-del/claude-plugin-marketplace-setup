# alquimia_01 — Tratamiento

**Canal:** Alquimia Visual · **Estilo:** Chinese Ink Wash (中国水墨) · **Reglas:** `../ALQUIMIA.md`
**Formato:** 1080×1920 · 30 fps · 12 s exactos (360 cuadros) · loop perfecto · −14 LUFS

## Texto en pantalla (estático, legible desde el cuadro 0)

- Gancho (versalitas): **EL MAESTRO DIJO**
- Frase: «El **agua** es blanda, / y aun así vence / a la piedra.» (11 palabras, 3 líneas, 84 px). *agua* en bermellón.
- Firma: «— atribuida a Lao Tse»

## Tres estructuras candidatas

1. **Gota → montaña → gota (bloom y retorno).** Una gota cuelga en papel vacío, cae, florece en una cordillera y la tinta se retira y se recoge otra vez en la gota. El ciclo es la propia metáfora: lo blando da forma a lo duro y vuelve a sí mismo.
2. **Rollo horizontal.** Paneo de derecha a izquierda por un río que talla una garganta. El loop obliga a un rollo cíclico que se repite: se nota la costura.
3. **Pincelada única.** Un trazo de 飞白 cruza el cuadro y se convierte en río. Fuerte, pero no expresa «gota que se vuelve montaña».

**Elegida: 1.** Es la metáfora pedida, cabe en 12 s y su forma es ya un ciclo, así que el loop no se nota.

## Logline y arco

Una gota de tinta cae sobre el agua y se vuelve montaña; la montaña se disuelve y vuelve a ser gota.
Planteamiento (gota suspendida) → giro (impacto y florecimiento) → final (la tinta se recoge y la gota vuelve a su sitio = cuadro 0).

## Referente

- *Aprender:* la pausa y el papel vacío de las animaciones de tinta de los años 80 (florecimiento de tinta, niebla).
- *No tomar:* personajes, composiciones, melodías.

## Plano y cámara

Un único plano fijo sobre el papel (el papel es el escenario). La cámara «respira»: un empuje de 1,5 % que vuelve a 0 en el ciclo (coseno). Texto arriba, en papel limpio; tinta solo en la mitad inferior. 65–75 % de papel vacío.

## Beat sheet (φ = n / 359; 12 s)

| Tiempo | Imagen | Efectos |
|---|---|---|
| 0,0–0,5 s | Gota quieta (cuadro 0 = miniatura) | — (la música la pone el autor) |
| 0,5–1,7 s | La gota cae, se alarga | — |
| 1,7 s | Impacto: anillos de tinta | «tink» + golpe húmedo; anillos de agua |
| 1,7–5,4 s | Florecimiento: montañas lejanas (清), medias (淡), pico cercano (浓) con 皴 y puntos de musgo | Siseo granulado de tinta extendiéndose en el papel mojado |
| 5,4–8,4 s | Montaña quieta; la niebla deriva | — (nada se mueve salvo la niebla) |
| 8,4–11,0 s | La tinta se retira hacia el centro y se recoge en una mancha que se vuelve gota y sube | El mismo siseo, al revés: la tinta se recoge; gota inversa al despegarse (10,9 s) |
| 11,0–12,0 s | La gota llega a su sitio y se queda quieta | «Plic» mínimo al llegar (11,6 s); la reverberación cruza el loop |

## Sonido (solo efectos; la música la añade el autor)

- Sin música (cambio pedido tras la primera versión, que llevaba guqin). Solo efectos sincronizados con la imagen (`efectos.py`):
  impacto de la gota (tink + golpe húmedo) a 1,7 s · anillos en el agua · tinta que se extiende en el papel mojado (1,8–5,4 s) ·
  tinta que se recoge (8,4–10,9 s) · gota que se despega (gota inversa) · «plic» mínimo al llegar a su sitio (11,6 s).
- Loop sin costura: tres ciclos idénticos y se queda el central. Sin voz: pico real −6 dBTP para dejar margen a la música.
- **Voz:** `voz/frase_01.mp3`. Entra a los 0,4 s, efectos ~12 dB por debajo, voz + efectos a −14 LUFS. Sin TTS.

## Tipografía

Cormorant SC SemiBold para el gancho; Cormorant Garamond Italic (peso 600) para la frase y la firma. Tinta cálida `#1C1916` sobre papel `#F2ECDE`. El rojo bermellón del estilo aparece en un solo lugar, la palabra *agua*. Se oscurece a `#7E1F18` para pasar el contraste 7:1 que exige ALQUIMIA.md: el `#B02E22` del estilo da solo ~5,5:1. Es una excepción pedida al estilo, que normalmente no admite texto rojo.
