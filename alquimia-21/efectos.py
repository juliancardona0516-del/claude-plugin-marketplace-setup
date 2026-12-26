#!/usr/bin/env python3
"""Efectos del Short 21 (sin voz, sin música): mar bajo el mirador, dos olas que rompen y se recogen, fuegos lejanos, viento, papel."""
from sonido import *
import linea as LN


def main():
    r = np.random.default_rng(21); w = .6 + .4 * np.sin(TAU * 2 * tg / T + 1.2); sube = 0; cae = 0
    for t0, k in LN.OLAS:
        d = (tg - t0 + T / 2) % T - T / 2; sube = sube + k * np.exp(-((d + .35) / .75) ** 2); cae = cae + k * np.where(d > -.1, np.minimum(1, (d + .1) / .12) * np.exp(-np.maximum(d, 0) / 1.0), 0); 
    cama = estereo(190, .7, 1) * (.055 * (.6 + .4 * w))[:, None] + estereo(520, .6, 2) * (.022 + .10 * sube + .09 * cae)[:, None] + estereo(2300, .75, 3) * (.004 + .020 * sube + .085 * cae)[:, None] + estereo(900, .30, 4) * (.012 * w ** 2)[:, None]; E = []
    for i, (t0, k) in enumerate(LN.OLAS):
        E.append((norm(lp(ruido(1.6, 40, 420, 30 + i, .05, .45), 380)), t0 - .08, .20 * k, -.1)); x = ruido(3.0, 1400, 6500, 40 + i, .7); E.append((x, t0 + .9, .040 * k, .25))               # la resaca
        for j in range(int(70 * k)): f = r.uniform(700, 2600); d = r.uniform(.008, .03); t = tt(d * 5); E.append((norm(np.sin(TAU * f * (1 + .25 * t / d) * t) * np.exp(-t / d)), t0 + .25 + 2.2 * r.random() ** 1.4, r.uniform(.003, .014) * k, r.uniform(-.6, .5)))
    for i, (t0, x, y, R, _) in enumerate(LN.FUEGOS):                      # lejos: el golpe llega sordo, luego chispas
        p = (x - 540) / 700; g = R / 168; E.append((norm(lp(ruido(1.5, 35, 300, 60 + i, .012, .26), 260)), t0 + .14, .115 * g, p)); sil = tt(.7); E.append((norm(np.sin(TAU * np.cumsum(900 + 500 * sil / .7) / SR) * np.sin(np.pi * sil / .7) ** 2), t0 - .75, .004 * g, p))
        for j in range(45): E.append((ruido(r.uniform(.003, .010), 1800, 6500, 100 + 60 * i + j, .0005, .003), t0 + .55 + 1.3 * r.random(), r.uniform(.004, .016) * g, p + r.uniform(-.2, .2)))
    for i, t0 in enumerate(LN.SUELTA): p = [-.7, -.5, -.3, -.15, 0, .15][i]; E.append((papel(.35, 500 + i, 60, 900, 4000), t0 - .05, .024, p)); E.append((ruido(1.2, 200, 800, 510 + i), t0, .018, p + .1))
    for i, t0 in enumerate(LN.ESTAMPA): p = [-.7, -.5, -.3, -.15, 0, .15][i]; E.append((golpe(210 + 14 * i, .035, 520 + i, .5), t0 + .02, .022, p)); E.append((ruido(.45, 700, 3200, 530 + i), t0 + .20, .020, p))      # baren sobre el papel
    montar(E, cama, sala=.7, k=.10)


if __name__ == '__main__': main()
