#!/usr/bin/env python3
"""Efectos del Short 37: viento suave que crece con la cometa, papel de la cometa que vibra y pincel cuando se repinta el paisaje."""
from sonido import *
import linea as LN


def pincel(d, lo, hi, seed, vueltas=0.):
    t = tt(d); n = len(t); u = t / d; r = np.random.default_rng(seed); x = bp(r.standard_normal(n), lo, hi); g = np.convolve(np.repeat(r.random(n // 190 + 2), 190)[:n], np.ones(280) / 280, 'same'); e = np.clip(u * 7, 0, 1) * np.clip((1 - u) * 3, 0, 1) * (.45 + .95 * g)
    return norm(x * (e * (.2 + .8 * np.abs(np.sin(math.pi * u * vueltas)) ** .8) if vueltas else e))


def main():
    r = np.random.default_rng(37); E = []; lfo = lambda k, p: .5 + .5 * np.sin(TAU * (k * tg / T + p)); al = ss(*LN.ALZA, tg) - ss(*LN.BAJA, tg); raf = np.exp(-((tg - 4.1) / 1.0) ** 2)      # ráfaga que la levanta
    cama = estereo(260, .65, 1) * (.050 * (.45 + .55 * lfo(2, .1)) * (1 + .5 * al + 1.1 * raf))[:, None] + estereo(720, .5, 2) * (.020 * (.35 + .65 * lfo(3, .3)) * (1 + .9 * al + 1.6 * raf))[:, None] + estereo(3400, .5, 3) * (.0045 * lfo(2, .4) * (1 + raf))[:, None]
    # papel tenso: ruido de papel que aletea; más rápido arriba. La fase cierra en un número entero de vueltas.
    v = 9 + 11 * al; f = np.cumsum(v) / SR; f = f * round(f[-1]) / f[-1]; alet = np.clip(np.sin(TAU * f), 0, 1) ** 3 * (.55 + .45 * lfo(5, .2)) * (.35 + .65 * lfo(3, .6)); mono = lecho(1500, .55, 9) * .6 + lecho(3600, .4, 10) * .5; p = .15 + .30 * al; th = (p + 1) * math.pi / 4
    cama = cama + np.stack([np.cos(th), np.sin(th)], 1) * (mono * alet * (.050 + .050 * al))[:, None]
    for i in range(16): t = [.6, 1.7, 2.9, 3.3, 3.7, 4.0, 4.4, 4.9, 5.5, 6.3, 7.1, 7.9, 8.8, 9.7, 10.5, 11.4][i]; E.append((papel(r.uniform(.14, .30), 40 + i, 90), t, r.uniform(.014, .034), .15 + .3 * float(np.interp(t, tg, al))))      # chasquidos
    E.append((pincel(1.7, 180, 1100, 60), LN.DIFUMINA[0], .050, 0))                      # la tinta se corre en agua
    for i, (a, b) in enumerate(LN.PINTA): E.append((pincel(b - a, 380 + 60 * i, 2700 + 300 * i, 70 + i, vueltas=[4, 5, 6, 3][i]), a, [.055, .070, .085, .050][i], [-.3, .1, .4, -.4][i]))
    montar(E, cama, sala=.45, k=.10)


if __name__ == '__main__': main()
