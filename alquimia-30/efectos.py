#!/usr/bin/env python3
"""Efectos de sonido del Short 30, loop exacto → build/efectos.wav (48 kHz, estéreo). Sin voz, sin música.

  · viento de montaña en tres pesos: un soplo bajo continuo, ráfagas en medios y el silbido entre los pinos;
    crece cuando la cámara sube en grúa (linea.height) y vuelve a lo de antes al bajar;
  · la chimenea que crepita: chasquidos de leña y un rumor de fuego, más cerca cuanto más cerca está la casa
    (sigue a la distancia de la cámara a la casa), a la izquierda, donde está la chimenea;
  · nieve que cae: un siseo finísimo con toques mínimos de copos;
  · las letras: la cuchilla raspando el cartón al volver a cortar el filete del gancho (linea.KNIFE), con virutas.
Todo se genera en tres ciclos idénticos (mismo ruido en cada uno) y se queda el central.
"""
import json, math, os, sys
import numpy as np
from scipy.io import wavfile

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.environ.get('LIB', '/home/user/juliancardona0516-del/lemo-opuscar')
sys.path.insert(0, os.path.join(LIB, 'core', 'audio')); sys.path.insert(0, HERE)
import sampler as S                                  # noqa: E402
from sfx import SR, add, bp, lp, hp                  # noqa: E402
import linea as LN                                   # noqa: E402  (mismo reloj que la imagen)

CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
T = float(CFG['DURACION_S']); n1 = int(round(T * SR)); n3 = 3 * n1
TAU = 2 * math.pi
tt = lambda d: np.arange(int(round(d * SR))) / SR


def norm(x, p=1.0): m = np.abs(x).max(); return x * (p / m) if m > 0 else x


def periodic_noise(n, shape, seed):
    r = np.random.default_rng(seed); X = np.fft.rfft(r.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR)
    return norm(np.fft.irfft(X * shape(f), n))


def logband(fc, wd): return lambda f: np.exp(-((np.log(np.maximum(f, 1) / fc)) / wd) ** 2)


def fade_edges(x, a=.005, b=.02):
    n = len(x); i = np.arange(n)
    return x * np.minimum(1, i / max(1, a * SR)) * np.minimum(1, (n - i) / max(1, b * SR))


def curve(fn, n=n1, step=480):
    t = np.arange(n) / SR; ts = t[::step]; v = np.array([fn(x) for x in ts]); return np.interp(t, ts, v)


# ───────────── viento de montaña ─────────────
def wind():
    t = np.arange(n1) / SR; st = np.zeros((n1, 2))
    up = curve(lambda x: (LN.height(x) - 1.8) / 8.2)                                  # 0 a ras de nieve, 1 en lo alto
    gust = .6 + .25 * np.sin(TAU * 2 * t / T + .8) + .15 * np.sin(TAU * 5 * t / T + 2.1)
    for c in range(2):
        low = periodic_noise(n1, logband(140, .8), 11 + c)
        mid = periodic_noise(n1, logband(650, .6), 21 + c)
        # silbido entre los pinos: banda estrecha que sube y baja un poco
        wh = periodic_noise(n1, lambda f: logband(1900, .09)(f) + .6 * logband(2600, .07)(f), 31 + c)
        st[:, c] = low * .9 * (.8 + .4 * up) + mid * .35 * gust * (1 + .9 * up) + wh * .05 * gust ** 2 * (1 + 1.6 * up)
    return st


# ───────────── la chimenea ─────────────
def crackle():
    """Chasquidos de leña: pocos golpes secos y alguna ráfaga de chispas; rumor grave de fuego debajo."""
    r = np.random.default_rng(404); x = np.zeros(n1)
    tq = 0.0
    while True:
        tq += r.exponential(.11)
        if tq >= T - .05: break
        i0 = int(tq * SR); L = int(r.uniform(.002, .012) * SR)
        burst = r.standard_normal(L) * np.exp(-np.arange(L) / (L / 4)) * r.uniform(.15, 1) ** 1.5
        x[i0:i0 + L] += burst
        if r.uniform() < .12:                                                    # una racha de chispas
            for k in range(int(r.integers(3, 8))):
                j0 = i0 + int(r.uniform(.01, .12) * SR); Lk = int(.002 * SR)
                if j0 + Lk < n1: x[j0:j0 + Lk] += r.standard_normal(Lk) * .4
    x = bp(x, 900, 7000) + .3 * bp(x, 300, 900)
    roar = periodic_noise(n1, logband(180, .7), 405) * .35
    return norm(x) + roar


def proximity(t):
    d = math.hypot(LN.camera(t)[2] - LN.HOUSE['z0'], LN.camera(t)[1] - LN.HOUSE['wall'] - 3)
    return min(max((62 - d) / 36, 0), 1) ** 1.6


# ───────────── nieve que cae ─────────────
def snowfall():
    st = np.zeros((n1, 2))
    for c in range(2):
        hiss = periodic_noise(n1, logband(9000, .45), 51 + c) * .5
        r = np.random.default_rng(61 + c); ticks = np.zeros(n1)
        for _ in range(int(T * 26)):
            i0 = int(r.uniform(0, n1 - 200)); ticks[i0:i0 + 60] += r.standard_normal(60) * np.hanning(60) * r.uniform(.1, .6)
        st[:, c] = hiss + hp(ticks, 4000)
    return st


# ───────────── la cuchilla sobre el cartón ─────────────
def scratch(d, seed):
    r = np.random.default_rng(seed); t = tt(d); u = t / d
    n = r.standard_normal(len(t))
    fib = 1 + .7 * np.abs(np.sin(TAU * 95 * t + 3 * np.sin(TAU * 7 * t)))
    body = bp(n, 2200, 9000) * fib * np.sin(np.pi * np.clip(u, 0, 1)) ** .6
    chips = np.zeros(len(t))
    for k in range(int(d * 22)):
        i0 = int(r.uniform(0, len(t) - 300)); L = int(r.uniform(.001, .004) * SR)
        chips[i0:i0 + L] += bp(r.standard_normal(L), 3000, 10000) * np.hanning(L) * r.uniform(.4, 1.2)
    return norm(fade_edges(norm(body) + norm(chips) * .6, .01, .06))


def main():
    buf = np.zeros((n3, 2))
    air = wind(); fire = crackle(); snow = snowfall()
    prox = curve(proximity)
    for c in range(3):
        sl = slice(c * n1, (c + 1) * n1)
        buf[sl] += air * .05
        buf[sl] += snow * .010
        f = fire * prox * .1
        buf[sl, 0] += f * .82; buf[sl, 1] += f * .55                             # la chimenea, a la izquierda
    for c in range(3):
        k0, k1 = LN.KNIFE
        add(buf, scratch(k1 - k0 + .1, 77), c * T + k0 - .05, gain=.04, pan=-.1)
    wet = S.room(buf, size=.5, mix=1.0)                                        # aire de montaña: un poco de eco
    seg = (buf + wet * .1)[n1:2 * n1]
    seg = seg / np.abs(seg).max() * .5
    os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
    wavfile.write(os.path.join(HERE, 'build', 'efectos.wav'), SR, seg.astype(np.float32))
    print(f'✓ build/efectos.wav  {len(seg) / SR:.3f} s · viento en tres pesos (sube con la grúa {LN.CRANE[0]}–{LN.CRANE[1]} s) · '
          f'chimenea según la cercanía a la casa · nieve que cae · cuchilla del gancho {LN.KNIFE[0]} s')
    j = np.abs(seg[0] - seg[-1]).max(); dd = np.abs(np.diff(seg, axis=0)).mean()
    print(f'  salto en la costura del loop: {j:.4f} (diferencia típica entre muestras vecinas: {dd:.4f})')


if __name__ == '__main__':
    main()
