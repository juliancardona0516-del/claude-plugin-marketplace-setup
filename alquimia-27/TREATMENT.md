# Short 27 · «Esta noche no importa lo que hay en la mesa, sino quién se sienta a ella.» · Watercolor Brush

**Frase:** «Esta noche no importa lo que hay en la mesa, sino quién se sienta a ella.»
**Firma:** — Alquimia Visual
**Gancho:** NOCHEBUENA (versalitas espaciadas en Cormorant Garamond, con dos adornos finos)
**Protagonista (§9):** un lugar y un objeto, no una persona: la ventana grande de una casa y la mesa servida con seis
sillas. Quien se sienta a la mesa es solo luz: una forma cálida de cabeza y hombros que llena cada silla.

## Idea

Un pueblo de montaña latinoamericano en Nochebuena, de noche, pintado en acuarela. Por la ventana grande se ve la
mesa ya servida, pero las sillas están vacías y la luz es fría. Una a una, las sillas se llenan de luz cálida: con
cada una suena una campanita y, tras el vidrio, se oye una voz más de la familia. Cuando la mesa está completa, el
interior es oro, la luz se derrama por la fachada y la palabra «quién» se aviva. La comida estuvo siempre ahí; lo que
cambió la noche fue quién llegó.

Luego una aguada color papel sube desde abajo y borra el pueblo (sin tocar el cielo con el texto), y la escena se
vuelve a pintar, pincelada a pincelada: el cielo, las montañas, el pueblo, primero la mesa (una aguada que florece
desde el centro de la ventana), la fachada, el primer plano, y por último las luces, de a una. Al terminar, las
sillas vuelven a estar vacías y frías, como en el cuadro 0: la noche está por empezar otra vez.

## El cuadro

Papel de algodón como blanco; todo son lavados transparentes en absorbancia (las capas se oscurecen al superponerse)
con reservas de papel limpio para lo claro (muros, mantel).

| Capa | Qué es | Cómo se mueve |
|---|---|---|
| Cielo (0,05) | noche añil y violeta, nubes largas, resplandor cálido del pueblo en el horizonte | estrellas que titilan en tres grupos; el resplandor se entibia con el oro |
| Niebla lejana | banco de niebla entre las montañas y el pueblo | deriva (ondas con un número entero de ciclos por loop) |
| Montañas (0,15) | dos cordilleras y quebradas | parallax |
| Pueblo (0,45) | dos filas de casas con balcones, iglesia blanca con campanario, plaza con pesebre, faroles | ventanas encendidas que tiemblan, guirnaldas de luces de colores que corren, faroles que titilan, la estrella y la luz del pesebre, humo de dos chimeneas, niebla baja en la plaza |
| Interior (0,62) | la mesa servida, seis sillas, guirnalda y un cuadro; en versión fría y cálida | se entibia silla a silla; tres velas que titilan; las presencias de luz |
| Casa (0,70) | fachada con tejado, alero con guirnalda, ventana grande con macetas, banca | la luz de la ventana se derrama por la fachada; humo de la chimenea; guirnalda que corre |
| Primer plano (1,2) | farol de hierro y flor de Nochebuena en maceta de barro (el rojo, único acento) | algo desenfocado; la flor se mece; polvo de luz alrededor del farol y de la ventana; niebla rasante |

**Luz que cambia de color en el ciclo:** azul de noche → oro cálido mientras se llenan las sillas → azul otra vez
cuando la aguada borra y la escena se repinta fría.

## Ciclo (12 s, 30 fps, 360 cuadros)

| t (s) | Qué pasa |
|---|---|
| 0–1 | noche azul: mesa servida y sillas vacías; estrellas, luces, humo y niebla ya en movimiento |
| 1,0 · 1,75 · 2,5 · 3,25 · 4,0 · 4,75 | una silla se llena de luz (orden 3, 5, 2, 6, 1, 4 de izquierda a derecha); campanita; entra una voz más tras el vidrio |
| 5,15 | la mesa está completa: «quién» se aviva en oro |
| 5,2–8 | todo en oro; murmullo y risas lejanas de la familia |
| 8,0–9,35 | una aguada color papel sube desde abajo, con borde húmedo ondulado, y borra el pueblo hasta y ≈ 895 |
| 9,45–11,3 | repintado: 15 pinceladas en bandas, a uno y otro lado; la mesa florece desde el centro de la ventana (10,6–11,0) |
| 11,3–11,66 | las luces se vuelven a encender, una a una |
| 11,7–12 | la escena está como en el cuadro 0 |

## Texto

La frase está escrita desde el cuadro 0 sobre el cielo oscuro, en Caveat de 104 px y 4 líneas, centrada en x ≈ 482
(entre x 72 y 891), con un halo ciruela muy oscuro y suave. Recibe la luz del ambiente: se entibia con el oro.
«quién» va en oro y se aviva cuando se llena la última silla. La aguada que borra nunca sube hasta el texto. No se
dibujan estrellas, humo ni polvo bajo el halo, así que el contraste nunca baja de 7:1.

## Sonido (sin voz, sin música)

- Aire de la noche: un soplo muy bajo y continuo que cierra igual que abre.
- Una campanita por cada silla que se llena de luz, cada una a su altura y en su lugar de la mesa (sin melodía).
- La familia, lejos y tras el vidrio: murmullo de voces sin palabras y risas, que crecen con las sillas ocupadas y se
  apagan con la aguada. No hay voces ni al principio ni al final del ciclo.
- «quién» se aviva: un brillo suave, apenas un roce de campanas (el texto está escrito desde el cuadro 0, así que este
  es el único «efecto de letras» que tiene sentido).
- Pincel húmedo sobre papel: un barrido largo y mojado para la aguada que borra, una pincelada por cada banda del
  repintado (paneada según su sentido), una aguada que florece para el interior y destellos mínimos al volver las luces.
