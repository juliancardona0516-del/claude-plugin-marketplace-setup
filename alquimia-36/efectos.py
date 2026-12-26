#!/usr/bin/env python3
"""Efectos del Short 36 (sin voz, sin música): grillos lejanos, viento entre los árboles, destellos al llegar cada luz, el globo que prende."""
from sonido import *
import linea as LN


def grillos(f, ritmo, seed, pan):
    """Tren de pulsos periódico: ritmo cantos por ciclo de 12 s."""
    r = np.random.default_rng(seed); x = np.zeros(n1); d = tt(.018); p = np.sin(TAU * f * d) * np.hanning(len(d))
    for k in range(ritmo):
        t0 = (k + r.uniform(-.06, .06)) * T / ritmo
        for j in range(3): i = int(((t0 + j * .033) % T) * SR); m = min(len(p), n1 - i); x[i:i + m] += p[:m] * (.8 + .2 * j)
    return np.stack([x * math.sqrt((1 - pan) / 2), x * math.sqrt((1 + pan) / 2)], 1)


def destello(f, d, seed):
    t = tt(d * 5); return norm(sum(np.sin(TAU * f * q * t) * g * np.exp(-t / (d / q)) for q, g in ((1, 1), (2.76, .35), (5.4, .12))) * np.minimum(1, t / .004) + .06 * ruido(d * 5, 3000, 9000, seed, .001, .02)[:len(t)])


def main():
    r = np.random.default_rng(36); w = .75 + .25 * np.sin(TAU * 2 * tg / T); junto = ss(3, 6, tg) - ss(9.3, 11.3, tg)
    cama = estereo(330, .75, 1) * (.030 * w)[:, None] + estereo(2100, .6, 2) * (.006 * w ** 2)[:, None] + (grillos(4150, 17, 3, -.6) * .016 + grillos(4480, 13, 4, .7) * .012 + grillos(3900, 22, 5, .1) * .007) * (1 - .45 * junto)[:, None]; E = []
    for i, a in enumerate(LN.AMIGAS): E.append((destello([1480, 1720, 1390, 1930, 1610, 2080][i], .16, i), a - .05, .060, [.3, .5, -.4, .3, -.2, .4][i])); E.append((ruido(.55, 220, 900, 20 + i, .1), a - .55, .018, [.6, -.6, .6, -.6, -.6, .6][i]))
    for i in range(170):                                                  # el camino se llena: muchos destellos mínimos
        t = 3 + 3.1 * r.random() ** .75; E.append((destello(r.uniform(2200, 5200), r.uniform(.02, .06), 100 + i), t, r.uniform(.004, .016), r.uniform(-.7, .7)))
    E.append((ruido(1.1, 120, 900, 300, .12, .35), LN.GLOBO - .08, .13, .25)); E.append((ruido(3.0, 180, 620, 301), LN.SUBE[0], .030, .3)); x = tt(1.2); E.append((norm(bp(np.random.default_rng(9).standard_normal(len(x)), 2500, 8000) * np.exp(-((x - .55) / .22) ** 2)), LN.GLOBO + .1, .028, 0))
    for i in range(26): E.append((ruido(r.uniform(.004, .010), 1500, 7000, 320 + i, .0005, .003), r.uniform(LN.GLOBO + .2, 9.2), r.uniform(.010, .030), .3))      # la llama
    for i in range(80): t = 9.25 + 2.0 * r.random(); E.append((destello(r.uniform(1600, 3800), r.uniform(.02, .05), 400 + i), t, r.uniform(.003, .012) * (1 - (t - 9.25) / 2.4), r.uniform(-.9, .9)))
    E.append((ruido(2.0, 300, 1500, 480), 9.3, .035, 0)); montar(E, cama, sala=.6, k=.14)


if __name__ == '__main__': main()
