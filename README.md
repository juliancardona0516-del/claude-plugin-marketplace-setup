# claude-plugin-marketplace-setup

Código de los Shorts del canal **Alquimia Visual**: videos verticales (1080×1920, 30 fps) dibujados y sonorizados por
completo en código Python. Las reglas comunes a todos están en [ALQUIMIA.md](ALQUIMIA.md).

| Short | Estilo | Frase | Firma |
|---|---|---|---|
| [01](alquimia-01/) | Chinese Ink Wash | El agua es blanda, y aun así vence a la piedra. | atribuida a Lao Tse |
| [02](alquimia-02/) | Gilded Illumination | No es que tengamos poco tiempo, es que perdemos mucho. | atribuida a Séneca |
| [03](alquimia-03/) | Copperplate Engraving | Tienes poder sobre tu mente, no sobre lo que pasa afuera. | atribuida a Marco Aurelio |
| [10](alquimia-10/) | Silhouette Rhythm | Lo que callas con calma, lo vuelves fuerza. | Alquimia Visual |
| [11](alquimia-11/) | Firefly Pointillism | Que cada vela encendida sea un deseo de paz, salud y nuevos comienzos. | Alquimia Visual |
| [12](alquimia-12/) | 2.5D Pixel Art | Que esta Navidad la casa se llene menos de cosas y más de abrazos. | Alquimia Visual |
| [13](alquimia-13/) | Paper-cut Lightbox | El mejor regalo no cabe en una caja: es el tiempo que compartes. | Alquimia Visual |
| [14](alquimia-14/) | Silhouette Rhythm | No cierres el año contando lo que perdiste, sino lo que aprendiste. | Alquimia Visual |
| [15](alquimia-15/) | Scratchboard Long Take | Un año nuevo no cambia tu vida; lo que haces cada día, sí. | Alquimia Visual |
| [17](alquimia-17/) | Impasto | Aprovecha el día: confía lo menos posible en el mañana. | atribuida a Horacio |
| [18](alquimia-18/) | Shadow Puppetry | El que lee mucho y anda mucho, ve mucho y sabe mucho. | Miguel de Cervantes |
| [19](alquimia-19/) | One-line Drawing | Caminante, no hay camino, se hace camino al andar. | Antonio Machado |
| [20](alquimia-20/) | Neon Tubes | Una vida sin examen no merece ser vivida. | atribuida a Sócrates |
| [21](alquimia-21/) | Ukiyo-e | Antes de pedirle algo al año nuevo, dale las gracias al que se va. | Alquimia Visual |
| [22](alquimia-22/) | Gilded Illumination | El hierro se oxida si no se usa; así también el ingenio se pierde sin ejercicio. | atribuida a Leonardo da Vinci |
| [23](alquimia-23/) | Stained Glass | Una golondrina no hace verano, ni un solo día hace a alguien feliz. | Aristóteles |
| [24](alquimia-24/) | Chalkboard | Más contento me causa poner riquezas en mi entendimiento que mi entendimiento en las riquezas. | Sor Juana Inés de la Cruz |
| [25](alquimia-25/) | Silhouette Rhythm | Si lloras porque se fue el sol, también te pierdes las estrellas. | Rabindranath Tagore |
| [26](alquimia-26/) | CRT ASCII Terminal | Mal plan es el que no se puede cambiar. | atribuida a Publilio Siro |
| [27](alquimia-27/) | Watercolor Brush | Esta noche no importa lo que hay en la mesa, sino quién se sienta a ella. | Alquimia Visual |
| [28](alquimia-28/) | Impasto Oil Painting | Honraré la Navidad en mi corazón y procuraré guardarla todo el año. | Charles Dickens |
| [29](alquimia-29/) | Woodcut Print | Hacer es la mejor manera de decir. | atribuida a José Martí |
| [30](alquimia-30/) | Scratchboard Long Take | Una casa no se mide en metros, sino en la luz que te espera al llegar. | Alquimia Visual |
| [31](alquimia-31/) | Impasto Oil Painting | Un padre no te carga para siempre… te sostiene cuando caes, te espera cuando dudas, y un día te suelta… porque te enseñó a volar solo. | Alquimia Visual |
| [32](alquimia-32/) | Paper-cut Lightbox | Una madre es el primer hogar que conocemos. | Alquimia Visual |
| [35](alquimia-35/) | Watercolor Brush | Los abuelos son raíces: no se ven, pero sostienen todo el árbol. | Alquimia Visual |
| [36](alquimia-36/) | Firefly Pointillism | Juntos, el camino pesa menos. | Alquimia Visual |
| [37](alquimia-37/) | Chinese Ink Wash | Detrás de cada hijo que vuela alto, hay unos padres que sostuvieron el hilo. | Alquimia Visual |
| [38](alquimia-38/) | Watercolor Brush | Los que amamos no se van del todo… la memoria los guarda jóvenes, riendo bajo el mismo árbol. Lo único que se apaga es el ruido; el amor se queda en silencio. | Alquimia Visual |
| [43](alquimia-43/) | Watercolor Brush | Enero: «este año sí». Diciembre: «¿en qué momento se acabó?» | Alquimia Visual |
| [Respira 2027](alquimia-respira-2027/) | Watercolor Brush nocturno | Respiración guiada con Kitsu: antes de que acabe el año… respira. | Alquimia Visual |

## Qué hay en cada carpeta

- `config.json`: frase, firma, colores y audio.
- `render.py` y módulos propios: la imagen. `efectos.py`, `mix.py`: el sonido.
- `TREATMENT.md`: decisiones de dirección. `CREDITS`: fuentes, sonidos y textos.
- `*_miniatura.png`: cuadro 0. `verificacion.txt`: comprobación del video con ffmpeg.

## Reconstruir un Short

Hace falta `ffmpeg` y una copia de [Lemo-Opuscar](https://github.com/lemomo-ai/lemo-opuscar) con su entorno Python en
`.venv`. `LIB` indica dónde está:

```bash
LIB=/ruta/a/lemo-opuscar sh alquimia-30/build.sh
```

## Qué no está aquí

- Los MP4 y WAV: los genera `build.sh`.
- Las grabaciones de voz (`voz/`) que usan los Shorts 01, 02, 03 y Respira 2027.
