#!/usr/bin/env python3
"""Efectos de sonido de Alquimia 31, con loop exacto: build/efectos.wav (48 kHz, estéreo, 20 s).
Sin voz y sin música (la música la pone el autor en edición).

  todo el loop  viento de altura (lecho periódico, más abierto en la pared y en el valle)
                y el crepitar suave de la llama de Kitsu
  escena 1      un roce de plumas cuando el ala se acomoda sobre el aguilucho
  escena 2      aleteo torpe y rápido del aguilucho; impulso y picado del águila; el frenazo al atraparlo;
                batidas graves de la subida
  escena 3      pasitos sobre los palos del nido; las alitas que se abren y se cierran (duda)
  escena 4      pasos del águila; las alas que se abren de ejemplo; una batida; el salto y el aleteo del aguilucho
  escena 5      el aire del planeo; un aleteo lejano; un grito lejano de águila con eco del valle;
                la cola de Kitsu que se agita (chasquido de chispas)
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

CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
T = float(CFG['DURACION_S']); n1 = int(round(T * SR)); TAU = 2 * math.pi; W = 1080
pan_of = lambda x: float(np.clip((x - W / 2) / (W / 2), -1, 1)) * .7
R = np.random.default_rng(31)
tt = lambda d: np.arange(max(int(round(d * SR)), 1)) / SR


def norm(x, p=1.0): m = np.abs(x).max(); return x * (p / m) if m > 0 else x


def periodic_noise(n, shape, seed):
    r = np.random.default_rng(seed); X = np.fft.rfft(r.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR)
    return norm(np.fft.irfft(X * shape(f), n))


def lognorm(fc, w): return lambda f: np.exp(-((np.log(np.maximum(f, 1) / fc)) / w) ** 2)


def scene_gain(t):
    """Nivel del viento por plano (rampas de 40 ms en los cortes); A al principio y al final: el loop no salta."""
    lv = np.select([t < 4, t < 8, t < 12, t < 16, t < 18.8], [1.0, 1.45, .95, 1.1, 1.35], 1.0)
    from scipy.ndimage import uniform_filter1d
    return uniform_filter1d(np.concatenate([lv[-2000:], lv, lv[:2000]]), int(.04 * SR))[2000:-2000]


# ── lechos periódicos ──
def wind():
    t = np.arange(n1) / SR; st = np.zeros((n1, 2))
    gust = .62 + .2 * np.sin(TAU * 3 * t / T + .4) + .12 * np.sin(TAU * 7 * t / T + 1.3) + .06 * np.sin(TAU * 13 * t / T)
    g = scene_gain(t)
    for c in range(2):
        low = periodic_noise(n1, lognorm(260, .8), 11 + c)
        whistle = periodic_noise(n1, lognorm(900 + 140 * c, .25), 21 + c) * (.25 + .2 * np.sin(TAU * 5 * t / T + c))
        st[:, c] = (low * .8 + whistle * .22) * gust * g
    return st


def flame(level):
    """Crepitar suave y periódico: el aliento del fuego y chasquidos breves."""
    t = np.arange(n1) / SR; r = np.random.default_rng(7)
    breath = periodic_noise(n1, lognorm(420, .6), 8) * .35 * (1 + .25 * np.sin(TAU * 41 * t / T))
    cr = np.zeros(n1)
    for s in np.flatnonzero(r.uniform(0, 1, n1) < 4.5 / SR):
        k = min(int(r.uniform(.0015, .004) * SR), n1 - s); cr[s:s + k] += r.uniform(.25, 1) * r.standard_normal(k) * np.exp(-np.arange(k) / (k / 3))
    return (breath + bp(cr, 1800, 9000) * 1.1) * level


# ── piezas ──
def flap(size=1.0, seed=0, d=None):
    """Una batida: soplo de aire con el roce de las plumas. size grande = más grave y largo."""
    r = np.random.default_rng(seed); d = d or (.09 + .16 * size)
    x = r.standard_normal(int(d * SR)); tq = np.arange(len(x)) / len(x)
    env = np.sin(np.pi * tq ** .6) ** 1.6
    air = bp(x, 120 + 200 / size, 900 + 600 / size) * env
    rust = bp(r.standard_normal(len(x)), 2500, 9000) * env ** 2 * (.25 + .15 * r.uniform())
    return norm(air + rust)


def rustle(d, seed, bright=1.0):
    r = np.random.default_rng(seed); x = r.standard_normal(int(d * SR)); tq = np.arange(len(x)) / len(x)
    env = np.sin(np.pi * tq) ** 1.2 * (1 + .5 * np.sin(TAU * 7 * tq * d))
    return norm(bp(x, 1500 * bright, 8000) * env + bp(x, 300, 1200) * env * .4)


def whoosh(d, seed, f0=300, f1=1400):
    r = np.random.default_rng(seed); x = r.standard_normal(int(d * SR)); tq = np.arange(len(x)) / len(x)
    env = np.sin(np.pi * tq ** .8) ** 2
    lo = bp(x, f0, f1); hi = bp(x, f1, f1 * 4) * .3
    return norm((lo + hi) * env)


def twig(seed):
    """Pasito sobre los palos del nido: dos o tres chasquidos secos."""
    r = np.random.default_rng(seed); x = np.zeros(int(.12 * SR))
    for j in range(r.integers(2, 4)):
        s = int(r.uniform(0, .07) * SR); k = int(r.uniform(.004, .01) * SR)
        x[s:s + k] += r.standard_normal(k) * np.exp(-np.arange(k) / (k / 4)) * r.uniform(.5, 1)
    return norm(bp(x, 700, 6000))


def crackle_burst(seed, d=.25):
    r = np.random.default_rng(seed); x = np.zeros(int(d * SR))
    for j in range(9):
        s = int(r.uniform(0, d * .85) * SR); k = int(r.uniform(.001, .003) * SR)
        x[s:s + k] += r.standard_normal(k) * np.exp(-np.arange(k) / (k / 3)) * r.uniform(.3, 1)
    return norm(bp(x, 2500, 11000))


def eagle_cry():
    """Grito de rapaz (síntesis): un silbido áspero que baja, «kiiii-arr»; lejos: filtrado y con el eco del valle."""
    d = 1.05; t = tt(d); r = np.random.default_rng(3)
    f = 3300 - 1150 * (t / d) ** 1.3 + 90 * np.sin(TAU * 7 * t)
    ph = TAU * np.cumsum(f) / SR
    rasp = 1 + .55 * np.sin(TAU * 78 * t) * np.clip((t - .25) / .3, 0, 1)
    env = np.clip(t / .06, 0, 1) * np.exp(-((t - .35) / .5) ** 2 * .9) * np.clip((d - t) / .2, 0, 1)
    x = (np.sin(ph) + .35 * np.sin(2 * ph) + .12 * np.sin(3 * ph)) * rasp * env
    x = x + bp(r.standard_normal(len(t)), 2200, 5000) * env * .18
    x = lp(x, 3800)
    out = np.zeros(int(3.2 * SR)); out[:len(x)] += x
    for dl, g in ((.42, .32), (.95, .16), (1.6, .08)):                  # eco en las paredes del valle
        s = int(dl * SR); out[s:s + len(x)] += lp(x, 2600) * g
    return norm(out)


# ── calendario (sigue a render.py) ──
def cues():
    ev = []
    # escena 1: el ala se acomoda
    ev.append((1.0, rustle(.7, 1, .8), .05, pan_of(520)))
    ev.append((2.3, rustle(.35, 2, 1.2), .035, pan_of(430)))
    # escena 2: aleteo torpe del aguilucho (≈7,5 batidas por segundo, irregular)
    t = 4.47; k = 0
    while t < 5.98:
        x = 400 + (t - 4.45) * 160
        ev.append((t, flap(.35, 100 + k, d=.06), .05 * (.7 + .3 * R.uniform()), pan_of(x))); k += 1
        t += 1 / 7.5 * R.uniform(.8, 1.25)
    ev.append((4.4, twig(150), .06, pan_of(400)))
    ev.append((4.98, flap(1.6, 160), .14, pan_of(268)))               # impulso del águila
    ev.append((5.1, whoosh(.85, 161, 250, 1200), .12, pan_of(470)))   # picado
    ev.append((5.85, whoosh(.35, 162, 150, 900), .16, pan_of(630)))   # frenazo con las alas abiertas
    ph0 = 5.8 + .62 * (1 - .35 / 2 - .5)                                 # batidas de la subida (fase de render.py)
    for j in range(5):
        tb = 6.05 + .62 * j + .1
        if tb < 7.95: ev.append((tb, flap(1.8, 170 + j), .15, pan_of(700 + 30 * j)))
    # escena 3: pasitos y dudas
    for j, tb in enumerate((8.6, 9.45, 11.0)): ev.append((tb, twig(200 + j), .045, pan_of(740)))
    ev.append((9.62, rustle(.45, 210, 1.1), .045, pan_of(740)))
    ev.append((10.35, rustle(.4, 211, 1.0), .035, pan_of(740)))
    # escena 4
    for j, tb in enumerate((12.15, 12.55)): ev.append((tb, twig(300 + j), .06, pan_of(500)))
    ev.append((12.8, rustle(.75, 310, .7), .09, pan_of(450)))
    ev.append((13.72, flap(2.2, 311), .16, pan_of(450)))
    ev.append((13.42, rustle(.45, 312, 1.3), .05, pan_of(740)))
    ev.append((14.28, twig(313), .06, pan_of(740)))
    for j in range(4): ev.append((14.3 + j * .13, flap(.55, 320 + j), .07, pan_of(760 + 80 * j)))
    ev.append((14.6, whoosh(.9, 330, 300, 1500), .05, pan_of(950)))
    # escena 5
    ev.append((16.0, whoosh(2.2, 400, 250, 1100), .05, pan_of(600)))
    ev.append((17.3, flap(.8, 401), .035, pan_of(700)))
    ev.append((16.55, eagle_cry(), .07, pan_of(560)))
    for j in range(4):
        ev.append((17.0 + .35 * j + .08, whoosh(.3, 410 + j, 600, 2500), .02, pan_of(470)))
        ev.append((17.0 + .35 * j, crackle_burst(420 + j), .025, pan_of(470)))
        ev.append((17.17 + .35 * j, crackle_burst(430 + j, .2), .02, pan_of(470)))
    return ev


def flame_pan(t):
    return np.select([t < 4, t < 8, t < 12, t < 16, t < 18.8], [pan_of(110), pan_of(380), pan_of(190), pan_of(110), pan_of(440)],
                     pan_of(110))


def main():
    ev = cues(); buf = np.zeros((n1 * 3, 2))
    for c in range(3):
        for t, x, g, pan in ev: add(buf, x, c * T + t, gain=g, pan=pan)
    buf = S.room(buf, size=.6, mix=.22)                                  # aire abierto de montaña
    seg = buf[n1:2 * n1]
    t = np.arange(n1) / SR
    fl = flame(1.0) * (1 + .6 * ((t > 16.9) & (t < 18.6)))
    p = flame_pan(t); seg = seg + np.stack([fl * (1 - p), fl * (1 + p)], 1) * .012
    seg = seg + wind() * .03
    seg = seg / np.abs(seg).max() * .5
    os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
    wavfile.write(os.path.join(HERE, 'build', 'efectos.wav'), SR, seg.astype(np.float32))
    print(f'✓ build/efectos.wav  {len(seg) / SR:.3f} s  {len(ev)} efectos + viento + llama')
    j = np.abs(seg[0] - seg[-1]); d = np.abs(np.diff(seg, axis=0)).max(1)
    print(f'  salto en la costura del loop: {j.max():.4f} (p99 de saltos entre muestras {np.percentile(d, 99):.4f})')
    q = int(SR / 2); rms = [20 * math.log10(np.sqrt((seg[i:i + q] ** 2).mean()) + 1e-9) for i in range(0, n1, q)]
    print('  RMS por ½ s (dB):', ' '.join(f'{v:.0f}' for v in rms))


if __name__ == '__main__':
    main()
