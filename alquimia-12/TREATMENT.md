# alquimia_12 — Tratamiento · «Navidad en casa» (para el 16 dic)

**Canal:** Alquimia Visual · **Estilo:** 2.5D Pixel Art (librería Lemo-Opuscar) · **Reglas:** `../ALQUIMIA.md`
**Formato:** 1080×1920 · 30 fps · 12 s exactos (360 cuadros) · loop perfecto · sin voz · solo efectos (la música la pone el autor)

## Texto (quieto, legible desde el cuadro 0, sobre el cielo nocturno)

- Gancho (Cinzel, versales espaciadas): **NAVIDAD EN CASA**
- Frase (Cormorant Garamond): «Que esta Navidad la casa / se llene menos de cosas / y más de **abrazos**.» (14 palabras, 3 líneas). *abrazos* va en el ámbar de las ventanas.
- Firma (Cormorant itálica): «— Alquimia Visual»
- El texto recibe la luz del ambiente: su crema se tiñe apenas del color de las luces del árbol, que cambian en el ciclo, siempre por encima de 7:1.

## Tres estructuras candidatas

1. **La ventana que abraza.** Plano alto 3/4 fijo con deriva cíclica de cámara sobre una cuadra de barrio. La banda nítida del tilt-shift está en la ventana grande. Dentro, una familia en silueta se separa alrededor de la mesa, brinda, ríe y vuelve a abrazarse. Su sombra cae, estirada, sobre el andén.
2. **Luces que se encienden una a una.** Las ventanas del barrio se prenden en cadencia hasta la de la familia. Muy del estilo, pero una ventana apagada en el cuadro 0 rompe el loop o empobrece la miniatura.
3. **Recorrido lateral por la cuadra.** Travelling que pasa frente a varias casas hasta la ventana. Para volver al cuadro 0 hay que deshacer el camino, y en 12 s se lee como ida y vuelta.

**Elegida: 1.** Es la frase actuada: menos cosas (la mesa queda atrás) y más abrazos. Además, el cuadro 0, y por tanto la miniatura, es el abrazo.

## Capas (profundidad, cada una con su velocidad de paralaje)

| Capa | Contenido | Paralaje | Foco |
|---|---|---|---|
| Cielo | Degradado de noche, estrellas que titilan, luna menguante | 0,05 | algo blando |
| Lejos | Ladera con casitas de barrio, ventanas y puntos de luces navideñas | 0,2 | desenfocada (tilt) |
| Niebla alta | Banda de bruma fría que deriva | 0,3 | — |
| Medio | Cuadra de casas con techos de teja, guirnaldas que corren de color, ventana grande con la familia | 0,5 | **nítida** |
| Calle | Andén, calle, dos faroles con charcos de luz; uno chisporrotea | 0,65 | casi nítida |
| Primer plano | Guirnalda colgante y rama, bokeh | 1,0 | muy desenfocado |
| Partículas | Polvo dorado que sube, chispas del farol | 1,0 | — |

Cámara: siempre mirando hacia abajo. Deriva cíclica suave en x/y (seno de periodo 12 s), sin sacudidas. Las siluetas cambian de dibujo a saltos (~4 fps); cámara, luces, niebla y partículas se mueven en cada cuadro.

**Luz que cambia de color:** el árbol de la sala recorre oro → rojo → verde → azul → oro en 12 s. Tiñe la ventana, el charco de luz del andén, la niebla cercana y, levemente, el texto.

## Beat sheet

| Tiempo | Imagen | Sonido |
|---|---|---|
| 0–2,5 s | Familia abrazada (= miniatura) | Grillos, zumbido del farol, sala de noche |
| 2,5–3,6 s | Se separan alrededor de la mesa | — |
| 3,6–5,4 s | Brindis: brazos arriba | Chin de vasos, primeras risas lejanas |
| 5,4–7,6 s | Ríen, cabezas atrás | Risas lejanas apagadas por la ventana |
| 2,1 · 6,9 · 10,2 s | El farol de la derecha parpadea y suelta chispas | Chisporroteo |
| 7,6–8,8 s | Se acercan | — |
| 8,8–12 s | Abrazo | Grillos; la sala cierra igual que abre |

Las letras están quietas desde el cuadro 0 (§3), así que no tienen efecto de aparición.
