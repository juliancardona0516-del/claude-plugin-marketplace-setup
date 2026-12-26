#!/usr/bin/env python3
"""Efectos del Short 32 (sin voz, sin música): lluvia sobre papel que cesa y vuelve, alas y nubes de papel, polluelos, goteo, luna."""
from sonido import *
import linea as LN


def pio(seed, f0):
    r = np.random.default_rng(seed); d = r.uniform(.085, .12); t = tt(d); u = t / d; f = f0 * (1 + .30 * np.sin(np.pi * u) - .12 * u); p = TAU * np.cumsum(f) / SR; x = (np.sin(p) + .22 * np.sin(2 * p)) * np.sin(np.pi * u) ** 1.3
    return norm(np.concatenate([x, np.zeros(int(.035 * SR)), x[::1] * .7]) if r.random() < .6 else x)


def gota(f): t = tt(.16); return norm(np.sin(TAU * (f * t + 900 * t * t)) * np.exp(-t / .028))


def main():
    a, b, c, d = LN.LLUVIA; ll = 1 - ss(a - .3, b, tg) + ss(c, d + .2, tg); r = np.random.default_rng(32); E = []; cama = estereo(3200, .75, 1) * (.046 * ll ** 1.4)[:, None] + estereo(900, .6, 2) * (.018 * ll)[:, None] + estereo(260, .8, 3) * .007
    for i in range(520):                                                     # gotas sobre papel: toques secos y cortos
        t = r.uniform(0, T); k = float(np.interp(t, tg, ll))
        if r.random() < k: E.append((ruido(r.uniform(.010, .028), r.uniform(500, 1500), r.uniform(2600, 7000), i, .0006, r.uniform(.003, .009)), t, r.uniform(.025, .15) * k, r.uniform(-.8, .8)))
    for i, (t, q) in enumerate(LN.GOTEO): E.append((gota([820, 690, 940][q]), t + .30, .060, [-.5, .5, -.3][q]))
    for i, t in enumerate((LN.NUBES[0] + .1, LN.NUBES[2] + .1)): E.append((papel(1.7, 40 + i, 16, hi=4200), t, .045, 0))
    for i in range(3): E.append((papel(.62, 50 + i, 70), LN.ALAS[0] + .10 * i, .085, -.3 + .3 * i)); E.append((papel(.55, 60 + i, 60), LN.ALAS[2] + .10 * i, .070, .3 - .3 * i))
    for i, (x, y) in enumerate(LN.POLLOS): E.append((papel(.20, 70 + i, 90), x, .045, [0, -.25, .25][i])); E.append((papel(.22, 80 + i, 60), y, .030, [0, -.25, .25][i]))
    for i, (t, q) in enumerate(LN.PIOS): E.append((pio(90 + i, [3300, 3750, 4100][q]), t, .085, [0, -.3, .3][q]))
    t = tt(3.0)                                                              # la luna: un brillo sin melodía, muy bajo
    E.append((norm(sum(np.sin(TAU * f * t + q) * g for f, g, q in ((523, 1, 0), (784, .7, 1), (1047, .4, 2))) * np.sin(np.pi * np.clip(t / 3, 0, 1)) ** 2), LN.LUNA[0] + .3, .014, 0)); montar(E, cama)


if __name__ == '__main__': main()
