"""Línea de tiempo del Short 30 (12 s, loop), común a la imagen (render.py) y al sonido (efectos.py).
Mundo en metros: x a la derecha, y arriba, z hacia delante. La cámara solo se traslada (no gira)."""
import math
import numpy as np
from scipy.interpolate import CubicSpline

T = 12.0
TAU = 2 * math.pi


def ssf(a, b, x):
    u = min(max((x - a) / (b - a), 0.0), 1.0); return u * u * (3 - 2 * u)


def g(x, z):
    """Altura de la nieve: la ladera sube hacia la casa."""
    return .05 * z + .5 * np.sin(.09 * x + .3) * np.sin(.05 * z) + .002 * (np.asarray(x) ** 2)


# ── la casa
HOUSE = dict(x0=-9.0, x1=-1.0, z0=70.0, z1=76.0, wall=3.2, ridge=6.0)     # frente (z0) hacia la cámara
WINDOW = (-6.2, -3.8, 1.2, 2.6)                                           # x0, x1, y0, y1 sobre la base
CHIMNEY = (-3.2, -2.3, 72.0, 73.2)                                         # x0, x1, z0, z1 (sale del faldón derecho)
MAILBOX = (1.6, 66.0)


def trail_x(z): return .9 * np.sin(np.asarray(z) / 26.0 + .4) - .5


# ── la cámara: claves (t, x, z, altura sobre la nieve); spline cúbico periódico → velocidad continua en la costura
KEYS = [(0.0, 0.0, 0.0), (2.4, .7, 14.5), (4.8, -.2, 29.0), (6.7, .5, 39.2), (7.7, .6, 41.8), (8.5, .55, 42.2),
        (9.7, .3, 30.0), (11.0, .1, -5.0)]
CRANE = (8.2, 11.9)                         # la grúa: sube y retrocede, y baja de nuevo al comienzo del sendero
_tk = np.array([k[0] for k in KEYS] + [T])
_kx = np.array([k[1] for k in KEYS] + [KEYS[0][1]])
_kz = np.array([k[2] for k in KEYS] + [KEYS[0][2]])
_SX = CubicSpline(_tk, _kx, bc_type='periodic'); _SZ = CubicSpline(_tk, _kz, bc_type='periodic')


def height(t):
    a, b = CRANE; u = min(max((t - a) / (b - a), 0.0), 1.0)
    return 1.8 + 8.2 * math.sin(math.pi * u ** .8) ** 2


def camera(t):
    t = t % T; x, z = float(_SX(t)), float(_SZ(t)); h = height(t)
    return np.array([x, float(g(x, z)) + h, z])


# ── la luz: anochecer (0) → noche (1) → anochecer
def night(t): return ssf(.6, 6.5, t) * (1 - ssf(9.2, 11.8, t))


def glow(t):
    """La ventana: brasa a lo lejos, luz llena al llegar (sigue a la cercanía de la cámara)."""
    d = HOUSE['z0'] - camera(t)[2]
    return .35 + .65 * min(max((60 - d) / 32, 0), 1) ** 1.3


# ── el gancho: la cuchilla vuelve a cortar su filete, de izquierda a derecha
KNIFE = (0.75, 1.85)

# ── montones de nieve que se sueltan de una rama (sonido) y su caída en la imagen
SNOWDROPS = [(3.3, 1), (6.2, -1), (10.4, 1)]
