#!/usr/bin/env python3
"""Efectos del Short 15 (sin voz, sin música): pisadas en la nieve a tempo del zorro, viento de montaña, un pájaro al amanecer."""
from sonido import *
import linea as LN


def pisada(seed, k=1.):
    """Nieve seca que cede: crujido corto de granos y un apoyo sordo."""
    r = np.random.default_rng(seed); d = .16; t = tt(d); x = np.zeros(len(t)); e = np.exp(-((t - .035) / .035) ** 2) + .5 * np.exp(-((t - .085) / .03) ** 2)
    for _ in range(90):
        i = int(r.uniform(0, d - .006) * SR); L = int(r.uniform(.0006, .003) * SR); x[i:i + L] += r.uniform(-1, 1) * np.hanning(L) * e[i]
    return norm(lp(hp(x, 420), 5200) * k + .35 * ruido(d, 300, 1500, seed + 7, .01, .04))


def canto(f, seed):
    r = np.random.default_rng(seed); o = np.zeros(int(.9 * SR)); q = 0.
    for a, b, d in ((1., 1.16, .09), (1.22, 1.0, .11), (1.10, 1.34, .07), (1.34, 1.08, .15)):
        t = tt(d); fr = f * (a + (b - a) * (t / d) ** .8) * (1 + .010 * np.sin(TAU * 27 * t)); x = np.sin(TAU * np.cumsum(fr) / SR) * np.sin(np.pi * t / d) ** .8; i = int(q * SR); o[i:i + len(x)] += x * r.uniform(.7, 1); q += d + r.uniform(.03, .07)
    return norm(o)


def main():
    r = np.random.default_rng(15); w = .6 + .25 * np.sin(TAU * tg / T - .6) + .15 * np.sin(TAU * 3 * tg / T); luz = np.array([LN.sol(x) for x in np.arange(0, T, .02)]); luz = np.interp(tg, np.arange(0, T, .02), luz)
    cama = estereo(300, .45, 1) * (.050 * w * (1.25 - .4 * luz))[:, None] + estereo(820, .22, 2) * (.022 * w ** 3 * (1.3 - .6 * luz))[:, None] + estereo(3400, .5, 3) * .0035; E = []; z = T / LN.PASOS
    for k in range(LN.PASOS):
        for j, (nm, f) in enumerate(LN.FASE.items()): lejos = nm.endswith('i'); E.append((pisada(100 + 4 * k + j), (k + f) * z, (.050 if nm[0] == 'd' else .040) * (.7 if lejos else 1) * r.uniform(.8, 1.15), -.12 + (.10 if nm[0] == 'd' else -.04)))
    for t, x in LN.TRONCOS: E.append((ruido(.9, 160, 900, 300 + int(x), .3), t - .5, .055, 0.))          # el tronco pasa junto a la cámara
    for i, (t, g, p) in enumerate(((5.0, .030, .55), (6.5, .020, .35), (8.3, .024, -.45))): E.append((canto(3100 + 140 * i, 40 + i), t, g, p))
    for i in range(26): u = i / 26; E.append((ruido(.07, 500, 2600, 400 + i, .02), LN.PAJAROS[0] + .4 + 2.7 * u, .008 * math.sin(math.pi * u), .7 - 1.4 * u))
    montar(E, cama, sala=.55, k=.09)


if __name__ == '__main__': main()
