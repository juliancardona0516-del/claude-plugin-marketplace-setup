#!/usr/bin/env python3
"""Efectos de sonido sincronizados con la pizarra, loop exacto → build/efectos.wav (48 kHz, estéreo).
Sin voz, sin música.
  todo el loop   el tono de una sala de noche, la vela (soplo y chasquidos) y un aire leve por la ventana
  pluma          raspa el papel mientras escribe cada palabra (trazo a trazo, del calendario de render.py)
  estrellas      cada palabra llega arriba y la tiza escribe su estrella: un trazo por brazo, con un toque al apoyar;
                 un brillo de campanita muy bajo (el efecto suave de las letras)
  constelación   la tiza traza la línea entre estrella y estrella
  monedas        se deshacen: granitos de tiza que caen sobre la mesa y un soplo que se los lleva por la ventana;
                 al final, la tiza las vuelve a dibujar
  borrador       una sola pasada de fieltro sobre la pizarra
Los lechos son periódicos; los golpes se colocan igual en tres ciclos y se queda el central.
"""
import json, math, os, sys
import numpy as np
from scipy.io import wavfile

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.environ.get('LIB', '/home/user/juliancardona0516-del/lemo-opuscar')
sys.path.insert(0, os.path.join(LIB, 'core', 'audio')); sys.path.insert(0, HERE)
import sampler as S                                  # noqa: E402
from sfx import SR, add, bp, lp, hp                  # noqa: E402
import render as R                                   # noqa: E402

CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
T = float(CFG['DURACION_S']); n1 = int(round(T * SR)); TAU = 2 * math.pi; W = R.W
tt = lambda d: np.arange(max(int(round(d * SR)), 1)) / SR
pan_of = lambda x: float(np.clip((x - W / 2) / (W / 2), -1, 1)) * .75
vt = R.vt


def norm(x, p=1.0): m = np.abs(x).max(); return x * (p / m) if m > 0 else x


def periodic_noise(n, shape, seed):
    r = np.random.default_rng(seed); X = np.fft.rfft(r.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR)
    return norm(np.fft.irfft(X * shape(f), n))


def lognorm(fc, w): return lambda f: np.exp(-((np.log(np.maximum(f, 1) / fc)) / w) ** 2)


# ── lechos periódicos ──
def room():
    st = np.zeros((n1, 2))
    for c in range(2): st[:, c] = periodic_noise(n1, lognorm(120, .9), 1 + c) * .7 + periodic_noise(n1, lognorm(2500, .5), 5 + c) * .08
    return st


def candle():
    st = np.zeros((n1, 2)); r = np.random.default_rng(3)
    breath = periodic_noise(n1, lognorm(380, .7), 4) * .5
    cr = np.zeros(n1); hit = r.uniform(0, 1, n1) < 3 / SR
    for s in np.flatnonzero(hit):
        k = min(int(r.uniform(.002, .005) * SR), n1 - s); cr[s:s + k] += r.uniform(.3, 1) * r.standard_normal(k) * np.exp(-np.arange(k) / (k / 3))
    mono = breath + bp(cr, 1500, 9000) * 1.2; p = pan_of(250)
    st[:, 0], st[:, 1] = mono * (1 - p) * .7, mono * (1 + p) * .7
    return st


def draft():
    """Aire por la ventana: sube mientras el polvo de las monedas se va."""
    t = np.arange(n1) / SR; tau = (t + R.TAU0) % T
    env = np.zeros(n1)
    for c in R.CRUMBLE: env += np.exp(-(((tau - c - 1.6 + T / 2) % T - T / 2) / 1.3) ** 2)
    x = periodic_noise(n1, lognorm(700, .55), 21)
    st = np.zeros((n1, 2)); p = pan_of(812); st[:, 0] = x * (.2 + env) * (1 - p) * .6; st[:, 1] = x * (.2 + env) * (1 + p) * .6
    return st


# ── golpes ──
def chalk(d, seed, bright=1.0, squeak=False):
    """Tiza en la pizarra: cadena de granos (fricción a saltos) con un ruido brillante; toque al apoyar."""
    r = np.random.default_rng(seed); n = len(tt(d)); x = np.zeros(n); pos = 0
    rate = r.uniform(45, 75)
    while pos < n - 60:
        k = min(int(r.uniform(.002, .006) * SR), n - pos)
        x[pos:pos + k] += r.uniform(.4, 1) * r.standard_normal(k) * np.exp(-np.arange(k) / (k / 3)); pos += int(SR / (rate * r.uniform(.7, 1.3)))
    hiss = r.standard_normal(n) * .35
    y = bp(x + hiss, 1800 * bright, 7500 * bright)
    if squeak and d > .12:
        ts = tt(d); f = r.uniform(2300, 3100); y += .25 * np.sin(TAU * f * ts + 3 * np.sin(TAU * 7 * ts)) * np.sin(np.pi * ts / d) ** 4
    env = np.minimum(1, np.arange(n) / (.006 * SR)) * np.minimum(1, (n - np.arange(n)) / (.012 * SR)) * (.8 + .2 * np.sin(np.pi * np.arange(n) / n))
    tap = np.zeros(n); m = min(int(.02 * SR), n); tap[:m] = bp(r.standard_normal(m), 600, 3000) * np.exp(-np.arange(m) / (.003 * SR)) * 1.4
    return y * env + tap


def quill(d, seed):
    """Pluma de ave en papel: un raspado fino, más agudo y más suave que la tiza."""
    r = np.random.default_rng(seed); n = len(tt(d))
    hiss = bp(r.standard_normal(n), 3500, 11000); ticks = np.zeros(n); h = r.uniform(0, 1, n) < 260 / SR; ticks[h] = r.uniform(-1, 1, h.sum())
    env = np.minimum(1, np.arange(n) / (.004 * SR)) * np.minimum(1, (n - np.arange(n)) / (.008 * SR))
    return (hiss * .55 + hp(ticks, 3500)) * env


def felt(d, seed):
    """Borrador de fieltro: un roce ancho que crece y se va, con la madera golpeando al apoyar."""
    r = np.random.default_rng(seed); t = tt(d); n = len(t)
    x = bp(r.standard_normal(n), 250, 2600) * .8 + bp(r.standard_normal(n), 2500, 6000) * .25
    env = np.sin(np.pi * t / d) ** .8 * (1 + .25 * np.sin(TAU * 5 * t))
    knock = np.zeros(n); m = int(.04 * SR); knock[:m] = bp(r.standard_normal(m), 150, 900) * np.exp(-np.arange(m) / (.006 * SR))
    return x * env + knock * .8


def grit(seed):
    r = np.random.default_rng(seed); t = tt(.025)
    return hp(r.standard_normal(len(t)), 3000) * np.exp(-t / .003)


def crumble(d, seed):
    """Una moneda se deshace: lluvia de granitos que caen en la madera."""
    r = np.random.default_rng(seed); n = len(tt(d)); x = np.zeros(n)
    for _ in range(int(90 * d)):
        s = int(r.uniform(0, 1) ** .7 * (n - 1300)); g = grit(int(r.integers(1e6))); x[s:s + len(g)] += g * r.uniform(.2, 1)
    return x + bp(r.standard_normal(n), 2000, 8000) * .12 * np.sin(np.pi * np.arange(n) / n)


def whoosh(seed, d=1.4):
    r = np.random.default_rng(seed); t = tt(d); w = r.standard_normal(len(t)); out = np.zeros(len(t))
    for k in range(8):
        a, b = int(k * len(t) / 8), int((k + 1) * len(t) / 8); fc = 500 + 700 * math.sin(math.pi * (k + .5) / 8)
        out[a:b] = bp(w, fc * .6, fc * 1.6)[a:b]
    return out * np.sin(np.pi * t / d) ** 2


def cues():
    F = R.Film(); E = R.EVENTOS; ev = []
    for k, w in enumerate(F.words):                                       # la pluma escribe: un raspado por trazo
        for j, s in enumerate(w['S']):
            ev.append((vt(s.t0), quill(s.t1 - s.t0 + .02, 1000 * k + j), .045, pan_of(s.P[:, 0].mean())))
    for j, s in enumerate(F.stars):                                       # estrellas y líneas: tiza amarilla
        d = s.t1 - s.t0; line = len(s.P) == 3
        ev.append((vt(s.t0), chalk(d + .02, 2000 + j, .9 if line else 1.0, squeak=line and j % 3 == 0), .05 if line else .07, pan_of(s.P[:, 0].mean())))
    for k, t0 in enumerate(E['estrella']):                                # el efecto suave de las letras
        ev.append((t0 + .02, S.note('glockenspiel', [88, 91, 93, 95, 98, 100][k], 1.4, 18), .006, pan_of(R.STARS[k][0])))
    for k, c in enumerate(R.CRUMBLE):                                     # monedas: polvo, y el aire que se lo lleva
        cx = R.COINS[k][0]
        ev.append((vt(c), crumble(.85, 300 + k), .06, pan_of(cx)))
        ev.append((vt(c + .7), whoosh(310 + k, 1.8), .02, pan_of((cx + 812) / 2)))
    for k, c in enumerate(R.REWRITE):                                     # la tiza vuelve a dibujar cada moneda
        ev.append((vt(c), chalk(.32, 400 + k, 1.1), .06, pan_of(R.COINS[k][0])))
    a, b = R.ERASE
    ev.append((vt(a + .12), felt(b - a - .2, 500), .16, pan_of(300)))
    a, b = E['brillo_letras']                                             # la tiza toca el punto final: un toque
    ev.append((a + .05, chalk(.05, 600), .03, pan_of(480)))
    return ev


def main():
    ev = cues(); buf = np.zeros((n1 * 3, 2))
    for c in range(3):
        for t, x, g, pan in ev: add(buf, x, c * T + t, gain=g, pan=pan)
    buf = S.room(buf, size=.45, mix=.18)                                  # celda de piedra, pequeña
    seg = buf[n1:2 * n1] + room() * .006 + candle() * .02 + draft() * .012
    seg = seg / np.abs(seg).max() * .5
    os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
    wavfile.write(os.path.join(HERE, 'build', 'efectos.wav'), SR, seg.astype(np.float32))
    print(f'✓ build/efectos.wav  {len(seg) / SR:.3f} s  {len(ev)} efectos + sala + vela + aire')
    j = np.abs(seg[0] - seg[-1]); d = np.abs(np.diff(seg, axis=0)).max(1)
    print(f'  salto en la costura del loop: {j.max():.4f} (p99 de saltos entre muestras {np.percentile(d, 99):.4f})')
    q = int(SR / 4); rms = [20 * math.log10(np.sqrt((seg[i:i + q] ** 2).mean()) + 1e-9) for i in range(0, n1, q)]
    print('  RMS por ¼ s (dB):', ' '.join(f'{v:.0f}' for v in rms))


if __name__ == '__main__':
    main()
