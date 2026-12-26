#!/usr/bin/env python3
"""Efectos del Short 14 (sin voz, sin música): viento en la colina, ráfagas, hojas que vuelan, un brillo mínimo cuando se hacen luz."""
from sonido import *
import linea as LN


def main():
    r = np.random.default_rng(14); raf = sum(np.exp(-((tg - a - .28) / .34) ** 2) for a in LN.RAFAGAS); w = .55 + .20 * np.sin(TAU * 2 * tg / T - 1); dia = 1 - ss(4, 6.5, tg) + ss(9, 11.5, tg)
    cama = estereo(260, .60, 1) * (.075 * w * (.7 + .3 * dia))[:, None] + estereo(700, .45, 2) * (.030 * w ** 2 + .085 * raf)[:, None] + estereo(3000, .5, 3) * (.004 + .030 * raf + .004 * w * dia)[:, None]; E = []
    for k, a in enumerate(LN.RAFAGAS):
        E.append((ruido(1.3, 250, 1500, 40 + k, .3), a - .05, .085, [-.3, .1, -.1, .3][k])); E.append((papel(1.1, 50 + k, 150, 1600, 6500), a + .05, .070, [-.1, .1, .2, .35][k]))
        for j in range(26): E.append((papel(r.uniform(.05, .14), 100 + k * 40 + j, 90), a + .15 + 1.0 * r.random() ** 1.2, r.uniform(.010, .036), r.uniform(-.4, .8)))
    for j in range(60):                                                    # hojas que ya son luz
        d = r.uniform(.05, .12); t = tt(d * 5); f = r.uniform(2300, 4800); E.append((norm(np.sin(TAU * f * t) * np.exp(-t / d) * np.minimum(1, t / .006)), .9 + 5.0 * r.random(), r.uniform(.002, .007), r.uniform(-.5, .9)))
    for j in range(46): E.append((papel(r.uniform(.03, .08), 700 + j, 60, 1000, 4200), LN.YEMAS[0] + 2.2 * r.random(), r.uniform(.005, .014), r.uniform(-.4, .3)))                       # yemas
    for j in range(70): E.append((papel(r.uniform(.05, .13), 800 + j, 80), LN.ABRE[0] + 2.3 * r.random(), r.uniform(.007, .022), r.uniform(-.5, .4)))                                     # hojas nuevas
    montar(E, cama, sala=.5, k=.08)


if __name__ == '__main__': main()
