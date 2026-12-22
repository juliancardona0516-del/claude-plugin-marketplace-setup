"""La línea de tiempo del Short 28 (12 s, loop): la comparten la imagen (render.py) y el sonido (efectos.py).

  0,0–1,5  noche; la ventana entreabierta; el cuarto vacío; nieva
  1,0–1,6  alguien se acerca a la ventana: se le ve tenue detrás del vidrio
  1,6–2,5  empuja las dos hojas y las abre de par en par (con un leve tirón hacia dentro antes)
  1,8–3,4  la luz cálida se derrama sobre la calle: la espátula re-pinta la nieve y la fachada, trazo a trazo
  2,6–3,4  se asoma y abre los brazos
  3,4–10   las campanas de la iglesia se mecen (y se apagan poco a poco); el gancho recibe un destello
  4,25–5,1 un petirrojo llega volando y se posa en el alféizar
  4,8–6,0  la persona gira la cabeza hacia él; 5,5–7,5 la mano en el corazón
  6,2/8,2  el petirrojo salta; 7,0 sacude la cola; 9,0 se va volando
  9,3–9,8  la persona le dice adiós con la mano y se retira
  10,0–11  tira de las hojas: la ventana vuelve a quedar entreabierta
  10–11,5  la luz se recoge hacia la ventana: la espátula vuelve a poner la nieve fría, de fuera hacia dentro
  11,5–12  quieto: igual al cuadro 0
"""
import math
import numpy as np

T = 12.0
TAU = 2 * math.pi


def ssf(a, b, x):
    u = min(max((x - a) / (b - a), 0.0), 1.0); return u * u * (3 - 2 * u)


def keys(t, ks):
    """Interpolación suave entre fotogramas clave [(t, valor), …] (valor escalar o vector)."""
    if t <= ks[0][0]: return np.asarray(ks[0][1], np.float64)
    for (t0, v0), (t1, v1) in zip(ks, ks[1:]):
        if t <= t1:
            u = (t - t0) / (t1 - t0); u = u * u * (3 - 2 * u)
            return np.asarray(v0, np.float64) * (1 - u) + np.asarray(v1, np.float64) * u
    return np.asarray(ks[-1][1], np.float64)


def path(t, ks):
    """Trayectoria Catmull-Rom por puntos clave [(t, (x, y)), …]."""
    ts = [k[0] for k in ks]; P = [np.asarray(k[1], np.float64) for k in ks]
    if t <= ts[0]: return P[0]
    if t >= ts[-1]: return P[-1]
    i = max(j for j in range(len(ts) - 1) if ts[j] <= t)
    u = (t - ts[i]) / (ts[i + 1] - ts[i])
    p0 = P[max(i - 1, 0)]; p1 = P[i]; p2 = P[i + 1]; p3 = P[min(i + 2, len(P) - 1)]
    return .5 * ((2 * p1) + (-p0 + p2) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u + (-p0 + 3 * p1 - 3 * p2 + p3) * u ** 3)


# ── cámara: un vaivén lento (un ciclo exacto por loop) que da el parallax entre capas
def xcam(t): return 20 * math.sin(TAU * t / T) + 5 * math.sin(2 * TAU * t / T + .6)


PAR = {'cielo': .04, 'lejos': .15, 'medio': .45, 'casa': .70, 'primer': 1.15}


def dx(layer, t): return -xcam(t) * PAR[layer]


# ── la ventana: ángulo de cada hoja (grados; 0 = cerrada, ~100 = abierta contra la pared)
AJAR_R = 34.0
LEAF_L = [(0, 0.), (1.52, 0.), (1.68, -3.), (2.46, 99.), (2.62, 95.), (2.75, 97.),
          (10.02, 97.), (10.85, -2.), (10.95, 0.)]
LEAF_R = [(0, AJAR_R), (1.50, AJAR_R), (1.64, AJAR_R - 7), (2.38, 103.), (2.52, 98.), (2.66, 100.),
          (10.12, 100.), (10.98, AJAR_R - 3), (11.10, AJAR_R)]


def leaves(t):
    wob = 1.6 * math.sin(TAU * 11 * t / T) * ssf(2.8, 3.4, t) * (1 - ssf(9.4, 9.9, t))        # el viento las mece un poco
    return float(keys(t, LEAF_L)) + wob, float(keys(t, LEAF_R)) - .8 * wob


# ── la luz: calidez del ambiente y el radio del re-pintado (px desde la ventana)
def warmth(t): return ssf(1.75, 3.2, t) * (1 - ssf(10.0, 11.4, t))


R_KEYS = [(0, -160.), (1.80, -160.), (3.40, 1150.), (10.0, 1150.), (11.50, -160.)]


def relay_radius(t):
    if t <= 1.8 or t >= 11.5: return -160.0
    if t <= 3.4: u = (t - 1.8) / 1.6; return -160 + 1310 * (1 - (1 - u) ** 1.6)          # sale deprisa y se posa
    if t <= 10.0: return 1150.0
    u = (t - 10.0) / 1.5; return 1150 - 1310 * u ** 1.25                                     # se recoge hacia la ventana


# ── la persona (silueta a contraluz)
def figure(t):
    """Devuelve None si no está; si no, dict con posición, escala, alfa, inclinación, giro de cabeza y brazos."""
    if t < .95 or t > 11.45: return None
    a = ssf(.95, 1.55, t) * (1 - ssf(10.85, 11.4, t))
    depth = float(keys(t, [(0, 0.), (1.0, 0.), (1.62, 1.), (2.5, 1.), (3.2, 2.), (9.6, 2.), (10.2, 1.), (10.9, 1.), (11.4, 0.)]))
    S = 84 + 20 * min(depth, 1) + 8 * max(depth - 1, 0)
    fy = 1262 + 10 * min(depth, 1) + 34 * max(depth - 1, 0)
    fx = 774 + 4 * math.sin(TAU * 2 * t / T)
    breath = .02 * math.sin(TAU * 7 * t / T)
    # brazos: (hombro izq., codo izq., hombro der., codo der.) en grados de pantalla (0 = derecha, 90 = abajo)
    arms = keys(t, [(0, (100, 88, 80, 92)), (1.45, (100, 88, 80, 92)),
                    (1.62, (150, 175, 30, 5)), (2.1, (178, 186, 2, -6)), (2.45, (170, 150, 10, 30)),
                    (2.9, (200, 222, -20, -42)), (3.9, (204, 226, -24, -46)), (4.4, (104, 92, 76, 88)),
                    (5.4, (104, 92, 76, 88)), (5.9, (104, 92, 98, 205)), (7.4, (104, 92, 98, 205)),
                    (7.9, (104, 92, 76, 88)), (9.2, (104, 92, 76, 88)), (9.45, (215, 262, 76, 88)),
                    (9.95, (215, 262, 76, 88)), (10.15, (172, 182, 8, -2)), (10.95, (150, 120, 30, 60)),
                    (11.4, (100, 88, 80, 92))])
    if 9.45 < t < 9.95:                                                    # adiós con la mano
        arms = arms + np.array([0, 18 * math.sin(TAU * (t - 9.45) / .25), 0, 0])
    turn = float(keys(t, [(0, 0.), (4.75, 0.), (5.35, -1.), (7.5, -1.), (8.0, -.2), (8.9, -.2), (9.15, -1.), (10.0, -1.), (10.4, 0.)]))
    nod = .06 * ssf(5.5, 6.0, t) * (1 - ssf(7.3, 7.8, t))
    return dict(x=fx, y=fy, S=S, a=a, breath=breath, arms=arms, turn=turn, nod=nod, lean=max(depth - 1, 0))


# ── el petirrojo
ROBIN_IN = [(4.25, (-50, 1140)), (4.62, (330, 1238)), (4.92, (600, 1345)), (5.10, (676, 1395))]
ROBIN_OUT = [(9.0, (676, 1395)), (9.22, (610, 1318)), (9.48, (330, 1180)), (9.78, (-60, 1060))]
SILL = (676, 1395)


def robin(t):
    """None si no está; si no: posición, dirección (+1 mira a la derecha), batido de alas (None = plegadas), etc."""
    if t < 4.25 or t > 9.78: return None
    if t < 5.10:
        p = path(t, ROBIN_IN); flap = (t - 4.25) * 15.0 if t < 5.02 else None
        return dict(p=p, d=1, flap=flap, tilt=-.15, tail=0.0, hop=0.0, fold=ssf(4.98, 5.12, t))
    if t > 9.0:
        p = path(t, ROBIN_OUT); flap = (t - 9.0) * 15.0
        return dict(p=p, d=-1, flap=flap, tilt=.2, tail=0.0, hop=0.0, fold=1 - ssf(9.0, 9.08, t))
    hop = 0.0
    for th in (6.2, 8.2):
        if th <= t <= th + .22: hop = math.sin(math.pi * (t - th) / .22)
    tail = .5 * math.sin(TAU * (t - 7.0) / .18) * (7.0 <= t <= 7.36) + .25 * ssf(5.1, 5.2, t) * (1 - ssf(5.2, 5.4, t))
    d = 1 if t < 8.85 else -1
    tilt = .18 * ssf(7.5, 7.7, t) * (1 - ssf(8.0, 8.2, t))
    land = math.exp(-((t - 5.16) / .05) ** 2) * .4
    return dict(p=np.array(SILL, np.float64) + [0, -10 * hop + 3 * land], d=d, flap=None, tilt=tilt, tail=tail, hop=hop, fold=1.0)


# ── las campanas
BELL_T0, BELL_P = 3.4, 1.6


def bell_amp(t): return ssf(3.3, 3.9, t) * (1 - ssf(8.6, 10.3, t))


def bell_angle(t, k):
    return math.radians(27) * bell_amp(t) * math.sin(TAU * (t - BELL_T0) / BELL_P + (0, 2.3)[k])


def bell_strikes():
    """(t, campana, fuerza): el badajo golpea en los extremos del vaivén."""
    out = []
    for k in (0, 1):
        ph = (0, 2.3)[k]
        for j in range(40):
            # extremos: TAU*(t−T0)/P + ph = π/2 + jπ
            tt = BELL_T0 + (math.pi / 2 + j * math.pi - ph) * BELL_P / TAU
            if BELL_T0 <= tt < T and bell_amp(tt) > .12: out.append((tt, k, bell_amp(tt)))
    return sorted(out)


# ── el destello del gancho («efecto de las letras»)
GLINT = (3.45, 4.35)


# ── sonidos ligados a la acción
def scrapes():
    """Golpes de espátula del re-pintado: siguen a la ola de luz (fuerza ∝ velocidad del radio)."""
    out = []
    for a, b in ((1.86, 3.36), (10.04, 11.46)):
        t = a; k = 0
        while t < b:
            v = abs(relay_radius(t + .02) - relay_radius(t - .02)) / .04
            out.append((t, min(v / 1400, 1.0), k)); k += 1
            t += .15 + .05 * ((k * 7) % 3) / 2
    return out


CREAKS = [(1.66, 2.48, 1.0), (10.02, 10.95, .8)]
FLUTTERS = [(4.25, 5.06), (9.0, 9.7)]
CHIRPS = [5.52, 6.30, 7.08, 8.36]
