#!/usr/bin/env python3
"""Efectos del Short 43, loop exacto → build/efectos.wav (48 kHz, estéreo). Sin voz, sin música. Mismo reloj que la imagen (linea.py).

Enero: brisa y pájaros, lápiz que tacha cada vez más rápido y papel que sube, galope, arbolito clavado y apisonado.
Diciembre: al corte se encienden las luces (y las letras); chisporroteo, doce hojas que se arrancan, una que cae en la cabeza.
Aguada: pincel mojado de izquierda a derecha, y vuelven brisa y pájaros. Tres ciclos iguales; se guarda el central.
"""
import json, math, os, sys
import numpy as np
from scipy.io import wavfile
HERE = os.path.dirname(os.path.abspath(__file__)); LIB = os.environ.get('LIB', '/home/user/juliancardona0516-del/lemo-opuscar')
sys.path.insert(0, os.path.join(LIB, 'core', 'audio')); sys.path.insert(0, HERE)
import sampler as S                                  # noqa: E402
from sfx import SR, add, bp, lp, hp                  # noqa: E402
import linea as LN                                   # noqa: E402
T = LN.T; n1 = int(round(T * SR)); TAU = 2 * math.pi
tt = lambda d: np.arange(int(round(d * SR))) / SR
norm = lambda x, p=1.: x * (p / (np.abs(x).max() + 1e-12))
ss = lambda a, b, x: (lambda u: u * u * (3 - 2 * u))(np.clip((x - a) / (b - a), 0, 1))


def bed(f0, wd, seed):
    X = np.fft.rfft(np.random.default_rng(seed).standard_normal(n1)); f = np.fft.rfftfreq(n1, 1 / SR)
    return norm(np.fft.irfft(X * np.exp(-(np.log(np.maximum(f, 1) / f0) / wd) ** 2), n1))


def ruido(d, lo, hi, seed, att=.005, dec=None):
    t = tt(d); x = bp(np.random.default_rng(seed).standard_normal(len(t)), lo, hi)
    return norm(x * np.minimum(1, t / att) * (np.exp(-t / dec) if dec else np.sin(np.pi * np.clip(t / d, 0, 1)) ** .7) * np.minimum(1, (d - t) / .008))


def lapiz(d, seed):
    t = tt(d); return norm(ruido(d, 1800, 7500, seed) * (.35 + .65 * np.abs(np.sin(np.pi * t / d * 7))) + .3 * ruido(d, 500, 1300, seed + 1))


def pajaro(seed):
    r = np.random.default_rng(seed); out = np.zeros(int(.75 * SR)); p = 0.; f0 = r.uniform(3100, 4300)
    for _ in range(int(r.integers(2, 5))):
        d = r.uniform(.05, .11); t = tt(d); f = f0 * (1 + r.uniform(-.16, .16) + r.uniform(-.22, .22) * t / d + .02 * np.sin(TAU * 38 * t)); x = np.sin(TAU * np.cumsum(f) / SR) * np.sin(np.pi * t / d) ** 1.4
        i = int(p * SR); out[i:i + len(x)] += x[:len(out) - i]; p += d + r.uniform(.03, .08)
    return norm(out)


def golpe(f, d, seed, noise=.4): t = tt(d * 5); return norm(np.sin(TAU * f * (t + .012 * (1 - np.exp(-t / .02)))) * np.exp(-t / d) + noise * ruido(d * 5, 200, 1600, seed, .001, d * .4)[:len(t)])


def hoja(seed, k):
    """Arrancar (rasgón corto) y aletear."""
    r = np.random.default_rng(seed); a = ruido(.10 + .03 * (1 - k), 1500, 9000, seed, .002, .045); d = .42; t = tt(d); fl = ruido(d, 700, 4200, seed + 1) * (.25 + .75 * np.abs(np.sin(TAU * r.uniform(8, 13) * t))) * np.exp(-t / .18)
    out = np.zeros(int(.56 * SR)); out[:len(a)] += a; i = int(.07 * SR); out[i:i + len(fl)] += .55 * fl; return norm(out)


def main():
    t = np.arange(n1) / SR; ene = np.where(t < 5, 1 - ss(LN.CUT_D - .01, LN.CUT_D + .015, t), ss(LN.WIPE[0] + .05, LN.WIPE[1], t)); dic = ss(LN.CUT_D - .005, LN.CUT_D + .06, t) * (1 - ss(LN.WIPE[0] + .1, LN.WIPE[1] - .1, t))
    cyc = np.zeros((n1, 2))
    for c in range(2): cyc[:, c] += (bed(420, .8, 3 + c) * .030 + bed(3800, .5, 13 + c) * .006) * ene * (.8 + .2 * np.sin(TAU * 2 * t / T)) + (bed(150, .6, 23 + c) * .016 + .004 * np.sin(TAU * 120 * t) + bed(6500, .5, 33 + c) * .0035) * dic
    B = np.concatenate([cyc] * 3); r = np.random.default_rng(4)
    ev = []; E = lambda x, at, g, pan=0.: ev.append((x, at, g, pan))
    for i, (at, p) in enumerate(((.32, .5), (1.32, -.6), (2.55, .7), (3.70, -.3), (4.45, .55), (9.72, -.5))): E(pajaro(60 + i), at, .034, p)
    for i, (a, d) in enumerate(LN.STRIKES):
        E(lapiz(d + .03, 100 + i), a, .13, .12); E(ruido(.13, 900, 4200, 140 + i), a + d, .035, .25)
    k = 0; per = 1 / LN.GALLOP_HZ                                                       # galope: cuatro apoyos por zancada
    for j in range(6):
        for q, g in ((.02, .8), (.16, .6), (.46, 1.), (.60, .75)):
            at = LN.CUT_B + (j + q) * per
            if at < LN.CUT_C - .04: E(golpe(112 + 14 * (k % 3), .028, 200 + k, .9), at, .085 * g, -.15 + .3 * (at - LN.CUT_B) / 1.4); E(ruido(.07, 900, 3600, 230 + k, .003, .02), at, .03 * g); k += 1
    E(ruido(1.4, 300, 1500, 9), LN.CUT_B, .035)                                           # aire de la carrera
    E(golpe(78, .06, 300, .8), LN.SLAM, .20, .15); E(ruido(.35, 500, 3500, 301, .002, .09), LN.SLAM + .01, .07, .2)
    for i, p in enumerate(LN.PATS): E(golpe(120 + 8 * i, .03, 310 + i, 1.), p, .10, .12)
    E(ruido(.45, 2200, 8500, 320), LN.TADA - .03, .05, .25)                                # hojas del arbolito
    for i in range(4): E(ruido(.012, 2500, 9000, 330 + i, .0005, .003), LN.CUT_D + .015 + .03 * i, .11, -.6 + .4 * i)     # clic de las luces
    x = tt(.5); E(norm(np.sin(TAU * 1760 * x) * np.exp(-x / .09) + .5 * np.sin(TAU * 2637 * x) * np.exp(-x / .06)), LN.CUT_D + .03, .016)     # las letras se encienden
    a = LN.CUT_D + .15
    while a < LN.WIPE[0] + .25: E(ruido(r.uniform(.003, .009), 3000, 12000, int(a * 1e4), .0004, .002), a, r.uniform(.012, .05), r.uniform(-.8, .8)); a += r.exponential(.075)     # chisporroteo
    for i, p in enumerate(LN.RIPS): E(hoja(400 + i, i / 11), p, .11 + .05 * i / 11, .45 - .1 * (i % 3))
    E(ruido(.10, 400, 2600, 480, .002, .03), LN.LAND - .01, .11, -.2); E(golpe(190, .02, 481, .6), LN.LAND, .05, -.2)
    d = LN.WIPE[1] - LN.WIPE[0] + .1; x = tt(d); w = ruido(d, 350, 3000, 500) * (.7 + .3 * np.sin(TAU * 17 * x + 2 * np.sin(TAU * 5 * x))); p = x / d
    for c in range(3):
        for x_, at, g, pan in ev: add(B, x_, c * T + at, gain=g, pan=pan)
        i = int((c * T + LN.WIPE[0]) * SR); m = min(len(w), len(B) - i); B[i:i + m, 0] += (.12 * w * np.sqrt(1 - .85 * p))[:m]; B[i:i + m, 1] += (.12 * w * np.sqrt(.15 + .85 * p))[:m]
    seg = (B + S.room(B, size=.35, mix=1.) * .08)[n1:2 * n1]; seg = seg / np.abs(seg).max() * .5
    os.makedirs(os.path.join(HERE, 'build'), exist_ok=True); wavfile.write(os.path.join(HERE, 'build', 'efectos.wav'), SR, seg.astype(np.float32))
    print(f'✓ build/efectos.wav {len(seg) / SR:.3f} s · costura {np.abs(seg[0] - seg[-1]).max():.4f} (vecinas {np.abs(np.diff(seg, axis=0)).mean():.4f})')
    m = seg.mean(1); print('  dB por medio segundo:', ' '.join(f'{20 * np.log10(np.sqrt((m[i * SR // 2:(i + 1) * SR // 2] ** 2).mean()) + 1e-9):.0f}' for i in range(20)))


if __name__ == '__main__': main()
