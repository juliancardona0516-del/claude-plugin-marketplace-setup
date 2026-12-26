"""Línea de tiempo común a la imagen y al sonido. Todo es periódico: estado(0) = estado(T)."""
import json, math, os
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
T = float(CFG['DURACION_S']); FASES = CFG['FASES']; TAU = 2 * math.pi
EXH = [(f['ini'], f['fin']) for f in FASES if f['tipo'] == 'exhala']; HOLD = [(f['ini'], f['fin']) for f in FASES if f['tipo'] == 'sosten']


def ss(a, b, x):
    t = min(max((x - a) / (b - a), 0.), 1.); return t * t * (3 - 2 * t)


def aire(t):
    """Aire en los pulmones, 0–1: sube al inhalar, quieto en las pausas, baja al exhalar. Es el radio del círculo."""
    for f in FASES:
        if f['ini'] <= t < f['fin']:
            u = (t - f['ini']) / (f['fin'] - f['ini']); e = .5 - .5 * math.cos(math.pi * u)
            return {'inhala': e, 'exhala': 1 - e, 'sosten': 1., 'reposo': 0., 'vacio': 0.}[f['tipo']]
    return 0.


def llama(t):
    """Tamaño de la llama 0–1. En la última exhalación le queda un resto que vuelve al cuadro 0 entre 32 y 33,7 s."""
    a, b = EXH[-1]; v = aire(t)
    if t >= a: v = 1 - .74 * ss(a, b, t) if t < b else .26 * (1 - ss(b, b + 1.7, t))
    return v


def temblor(t):
    """La llama tiembla siempre menos en «Sostén…», donde queda quieta."""
    return 1 - max(ss(a - .35, a + .1, t) * (1 - ss(b - .1, b + .4, t)) for a, b in HOLD)


def parpado(t):
    """1 = ojos cerrados: durante cada inhalación y su pausa, más un parpadeo suelto."""
    v = max(ss(4.15, 4.75, t) * (1 - ss(11.3, 11.9, t)), ss(19.15, 19.75, t) * (1 - ss(26.3, 26.9, t)))
    for p in (2.35, 17.7, 31.0): v = max(v, 1 - min(abs(t - p) / .11, 1))
    return v


def mira(t):
    """Cuánto levanta la cabeza hacia el cielo (1 en el cuadro 0; 0 con los ojos cerrados)."""
    return 1 - max(ss(4., 5.2, t) * (1 - ss(12.2, 14.4, t)), ss(19., 20.2, t) * (1 - ss(27.2, 29.4, t)))


def estrellas(t, d):
    """Brillo de las estrellas añadidas en la última exhalación; d ∈ [0,1) es el turno de cada grupo."""
    a, b = EXH[-1]; return ss(a + 1.2 + 3.6 * d, a + 2.4 + 3.6 * d, t) * (1 - ss(b + .05 + .7 * (1 - d), b + 1.0 + .75 * (1 - d), t))
