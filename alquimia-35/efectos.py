#!/usr/bin/env python3
"""Efectos del Short 35: viento en las hojas, pincel húmedo sobre papel cada vez que algo se pinta, y pájaros."""
from sonido import *
import linea as LN


def pincel(d, lo, hi, seed, vueltas=0., p0=0., p1=0.):
    """Cerdas mojadas que se arrastran: ruido con el grano del papel; vueltas = brochazos de ida y vuelta. Estéreo que viaja."""
    t = tt(d); n = len(t); u = t / d; r = np.random.default_rng(seed); x = bp(r.standard_normal(n), lo, hi); q = 170; g = np.convolve(np.repeat(r.random(n // q + 2), q)[:n], np.ones(260) / 260, 'same')
    e = np.clip(u * 8, 0, 1) * np.clip((1 - u) * 4, 0, 1) * (.5 + .9 * g)
    if vueltas: e = e * (.22 + .78 * np.abs(np.sin(math.pi * u * vueltas)) ** .8)
    y = norm(x * e); th = (p0 + (p1 - p0) * u + 1) * math.pi / 4; return np.stack([y * np.cos(th), y * np.sin(th)], 1)


def pajaro(f, notas, seed):
    d = max(a + b for a, b, _, _ in notas) + .05; out = np.zeros(len(tt(d))); r = np.random.default_rng(seed)
    for t0, l, k0, k1 in notas: t = tt(l); u = t / l; fr = f * (k0 + (k1 - k0) * u) * (1 + .02 * np.sin(TAU * 27 * t + r.uniform(0, 6))); y = np.sin(TAU * np.cumsum(fr) / SR) * np.sin(np.pi * u) ** 1.4; i = int(t0 * SR); out[i:i + len(y)] += y
    return norm(lp(out, 7500))


def main():
    r = np.random.default_rng(35); E = []; lfo = lambda k, p: .5 + .5 * np.sin(TAU * (k * tg / T + p))
    cama = estereo(300, .7, 1) * (.040 * (.4 + .6 * lfo(2, .1)))[:, None] + estereo(3900, .45, 2) * (.017 * (.2 + .8 * lfo(3, .4) ** 2) * (.6 + .4 * lfo(41, 0)))[:, None] + estereo(2300, .5, 3) * (.010 * lfo(2, .1) ** 2 * (.6 + .4 * lfo(29, .3)))[:, None]
    def P(ab, g, *a, **k): y = pincel(ab[1] - ab[0], *a, **k); E.extend([(y[:, 0], ab[0], g, -1), (y[:, 1], ab[0], g, 1)])
    P(LN.AGUADA, .20, 240, 2200, 21, p0=-.6, p1=.7); P((LN.AGUADA[0] + .1, LN.AGUADA[1]), .05, 2400, 6500, 22, p0=-.6, p1=.7)
    P(LN.CIELO, .125, 480, 3000, 23, vueltas=7, p0=-.3, p1=.3); P(LN.PRADO, .08, 700, 3600, 24, vueltas=4, p0=-.5, p1=.6); P(LN.ARBOL, .085, 900, 4800, 25, vueltas=11, p0=.2, p1=-.1); P(LN.TIERRA, .11, 200, 1500, 26)
    for i in range(7): a = LN.RAICES[0] + .48 * i; P((a, a + .74), .105 * (1 - .06 * i), 420, 2800 + 200 * i, 30 + i, p0=(-1) ** i * .1, p1=(-1) ** i * .65)
    for i in range(24): a = LN.FLORES[0] + .3 + 2.4 * i / 24 + r.uniform(-.04, .04); p = r.uniform(-.6, .6); P((a, a + .11), r.uniform(.03, .06), 900, 5200, 60 + i, p0=p, p1=p)
    A = [(0, .09, 1, 1.25), (.13, .08, 1.2, .95), (.25, .14, 1.05, 1.35)]; B = [(0, .16, 1.3, .9), (.22, .16, 1.25, .85)]
    for i, (t, f, n, g, p) in enumerate(((.5, 3300, A, .022, .5), (4.7, 2900, B, .015, -.6), (6.5, 3500, A, .028, -.6), (7.5, 3100, B, .024, -.1), (8.6, 3600, A, .026, .3), (9.9, 3000, B, .021, .6), (11.2, 3400, A, .018, .1))): E.append((pajaro(f, n, i), t, g, p))
    montar(E, cama, sala=.4, k=.10)


if __name__ == '__main__': main()
