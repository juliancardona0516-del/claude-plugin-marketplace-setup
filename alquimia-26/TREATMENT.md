# Short 26 · «Mal plan es el que no se puede cambiar.» · CRT ASCII Terminal

**Frase:** «Mal plan es el que no se puede cambiar.» — atribuida a Publilio Siro
**Gancho:** MENSAJE DEL SISTEMA (etiqueta en vídeo inverso)
**Protagonista (§9):** un objeto y un símbolo, no una persona. Un robot hecho de caracteres que, en la pantalla de un monitor, cambia de plan cuando el plan choca con la realidad. Los dos Shorts anteriores tuvieron de protagonista a un perro y a una abuela.

## Idea

El robot sigue su plan, una línea recta de flechas. Aparece un muro que no estaba en el plan. El robot no se queda quieto: recalcula. La búsqueda se abre como una onda y la ruta nueva aparece en ámbar, el único segundo color de la película. Se enciende una sola vez, en el pulso de 5,5 s. Al mismo tiempo la palabra «cambiar.» se vuelve ámbar y la luz del cuarto se entibia. El robot llega a la meta, el cursor parpadea y la pantalla se borra y redibuja el mapa del inicio: el ciclo vuelve a empezar con un plan.

## El cuadro

Todo son caracteres VT323 sobre una rejilla, encendidos por un fósforo verde P1, con la física de un CRT: brillo, líneas de barrido, curvatura leve del vidrio, parpadeo de ≈1 % y grano.

| Capa | Qué es | Cómo se mueve |
|---|---|---|
| Cielo (fondo) | nubes, ciudad con ventanas encendidas, relámpagos | las nubes derivan un mosaico por ciclo; las ventanas parpadean; dos relámpagos (3,1 s y 8,05 s) |
| Lluvia (fondo-medio) | `.` lejana y lenta, `|` cercana y rápida, con estela | caen celda a celda a dos velocidades |
| Vidrio (medio) | gotas `o` que corren y dejan rastro `:` `.` | bajan con paradas y arrancones |
| Cuarto (medio) | pared, monitor CRT, escritorio, teclado, taza | la luz del monitor y los relámpagos lo revelan; el vapor `( ) : '` sube de la taza |
| Primer plano | polvo en una rejilla más grande (20×40), desenfocado | flota en el haz del monitor |
| Pantalla del monitor | mapa, robot `[o]` sobre `/H\`, línea de estado | rejilla de 16×32; todo salta de celda en celda |

**Luz que cambia de color:** la luz verde del monitor ilumina el cuarto. Con la ruta nueva se vuelve ámbar y tiñe la carcasa, el escritorio, el teclado y la frase. Los relámpagos dejan el cuarto en blanco verdoso por un instante. Al redibujarse la pantalla, todo vuelve al verde.

## Ciclo (12 s, 30 fps, 360 cuadros)

| t (s) | Pantalla | Cuarto |
|---|---|---|
| 0 | `> RUTA TRAZADA` y cursor; plan recto `-->--` hacia la meta `*` | lluvia, polvo, vapor |
| 0,3–2,7 | el robot avanza 9 casillas | |
| 2,72–2,95 | el muro `##` se dibuja; `[!]`; choque | |
| 2,90 | `> ERROR: MURO` (las teclas del teclado se iluminan al escribir) | relámpago a 3,1 s |
| 3,55 | `> RECALCULANDO...`; `[?]`; el plan viejo se borra | |
| 3,85–4,95 | la búsqueda se expande (`+` en el frente, `.` detrás) | trueno lejano |
| 4,95–5,45 | la ruta nueva se traza en ámbar | el cuarto se entibia; «cambiar.» se vuelve ámbar |
| 5,45 | `> NUEVA RUTA: OK` | |
| 5,7–9,1 | 19 pasos por la ruta nueva, por encima del muro | relámpago lejano a 8,05 s |
| 9,12 | llega: `[^]`, la meta destella; `> DESTINO ALCANZADO` | |
| 10,45 | `> REINICIAR` | |
| 10,9–11,35 | la pantalla se borra fila a fila y redibuja el mapa del inicio | el ámbar se apaga |
| 11,35–12 | el cursor parpadea, como en el cuadro 0 | |

## Texto

La frase está escrita desde el cuadro 0, en VT323 de 112 px y 3 líneas. «cambiar.» queda sola en la última línea porque es la palabra clave. La firma va debajo, más tenue. La zona alrededor del texto se deja limpia (espacio negativo), así que el contraste nunca baja de 7:1.

## Sonido (sin voz, sin música)

- Ambiente continuo: zumbido del CRT, lluvia en la ventana (a la derecha) y gotas sobre el vidrio. Cierra igual que abre.
- Tecleo suave: una tecla por cada letra que aparece en la línea de estado.
- Ticks de teletipo para los pasos del robot.
- El muro: ráfaga de ticks, un golpe sordo y un aviso grave.
- La búsqueda: un racimo de ticks diminutos.
- La ruta nueva: un tono cálido y suave cuando se enciende el ámbar.
- La llegada: un pitido bajo y corto.
- Truenos lejanos y apagados después de cada relámpago.
- El redibujado: un relé, un breve zumbido de desmagnetizado y un tick por fila.
