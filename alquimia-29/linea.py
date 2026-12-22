"""La línea de tiempo del Short 29 (12 s, loop): la comparten la imagen (render.py) y el sonido (efectos.py).
Coordenadas de la lámina (px de salida, origen arriba a la izquierda de la lámina): x 0–1000, y 0–1072."""
import math
import numpy as np

T = 12.0
TAU = 2 * math.pi


def ssf(a, b, x):
    u = min(max((x - a) / (b - a), 0.0), 1.0); return u * u * (3 - 2 * u)


def twos(t):
    """Personajes a doses (15 imágenes por segundo)."""
    return math.floor(t * 15 + 1e-6) / 15


# ── cámara: vaivén lento (un ciclo exacto) → parallax
def xcam(t): return 12 * math.sin(TAU * t / T) + 3 * math.sin(2 * TAU * t / T + .9)


PAR = {'cielo': .05, 'nubes_altas': .08, 'nubes_bajas': .14, 'lejos': .18, 'niebla': .26, 'medio': .32,
       'ladera': .55, 'primer': 1.0}


def dx(layer, t): return -xcam(t) * PAR[layer]


# ── la luz: amanecer gris → ocre → gris
def light(t): return ssf(1.0, 7.4, t) * (1 - ssf(9.5, 11.7, t))


SUN_X = 770.0


def sun_y(t): return 590 - 335 * light(t)


# ── la semilla y el árbol
SEED = (436.0, 772.0)                       # el hueco en lo alto de la ladera
CRACK = (0.8, 1.35)                         # la tierra se abre
CRACK_CLOSE = (10.92, 11.38)                # … y se cierra
GROW_T0 = 1.45                              # el brote
RETRACT_T0 = 9.95                           # el árbol se vuelve a entintar desde las puntas
SEED_FALL = (10.15, 10.85)                  # la semilla cae del árbol al hueco


def cracks_open(t):
    return ssf(*CRACK, t) * (1 - ssf(*CRACK_CLOSE, t))


# ── flores
BLOOM = (4.35, 6.0)
PETAL_FALL = (9.55, 10.9)

# ── pájaros: llegan, se posan, uno salta, se van
BIRDS = [  # (perca: índice de rama elegido en render.Tree, llegada t0, t1, salida t0, t1, desde (x, y), hacia (x, y), lado)
    dict(arrive=(5.9, 6.6), leave=(9.2, 9.85), frm=(1120, 260), to=(-140, 200), hop=7.35),
    dict(arrive=(6.25, 6.95), leave=(9.35, 9.95), frm=(1130, 470), to=(-120, 360), hop=None),
    dict(arrive=(6.6, 7.25), leave=(9.05, 9.7), frm=(-120, 300), to=(1140, 180), hop=8.2),
]

# ── el gancho: un rodillo de tinta pasa sobre la plaquita tallada («efecto de las letras»)
BRAYER = (2.55, 3.35)

# ── sonidos ligados a la acción
CHIRPS_NEAR = [6.62, 6.98, 7.3, 7.42, 8.05, 8.25, 8.9, 9.25]
