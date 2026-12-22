#!/usr/bin/env python3
"""Efectos de sonido del Short 28, loop exacto → build/efectos.wav (48 kHz, estéreo). Sin voz, sin música.

  · viento suave con nieve: un soplo bajo y continuo con el siseo fino de los copos (ruido periódico: el loop
    cierra igual que abre); crece un poco mientras la ventana está abierta;
  · la ventana: un crujido de bisagras al abrirse (1,7 s) y otro al entornarse (10 s), con un golpecito de marco;
  · espátula sobre lienzo: un raspado de pintura espesa por cada tanda del re-pintado de la luz
    (linea.scrapes(): siguen a la ola que sale de la ventana y a la que vuelve), de la ventana hacia la calle;
  · campanas de iglesia lejanas: un golpe de badajo en cada extremo del vaivén (linea.bell_strikes()), dos
    campanas de distinta altura, muy lejos (filtradas y con mucha sala); se apagan antes del final;
  · el petirrojo: aleteo al llegar y al irse, y unos piídos muy suaves;
  · las letras: un brillo suave cuando el destello recorre el gancho (linea.GLINT).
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


# ───────────── viento con nieve ─────────────
def wind():
    t = np.arange(n1) / SR; st = np.zeros((n1, 2))
    gust = .75 + .15 * np.sin(TAU * 2 * t / T + .4) + .1 * np.sin(TAU * 5 * t / T + 1.7)
    openw = np.array([LN.warmth(x) for x in t[::480]]); openw = np.interp(t, t[::480], openw)
    for c in range(2):
        low = periodic_noise(n1, lambda f: logband(260, .7)(f), 11 + c)
        snow = periodic_noise(n1, lambda f: logband(5200, .5)(f), 21 + c)
        st[:, c] = (low * .9 + snow * .16 * (.7 + .3 * np.sin(TAU * 7 * t / T + c))) * gust * (1 + .3 * openw)
    return st


# ───────────── la ventana ─────────────
def creak(d, seed, f0=210):
    """Bisagra de madera: una fricción a saltos (stick-slip) que sube y baja de tono."""
    r = np.random.default_rng(seed); t = tt(d); u = t / d
    f = f0 * (1 + .35 * np.sin(np.pi * u) + .08 * np.sin(TAU * 3.3 * t))
    ph = TAU * np.cumsum(f) / SR
    pulses = (np.sin(ph) > .93).astype(float) * (1 + .4 * r.standard_normal(len(t)))
    x = bp(pulses, 300, 2600) + .3 * bp(r.standard_normal(len(t)), 900, 3000) * (np.sin(ph) > .6)
    env = np.sin(np.pi * u) ** .6 * (1 - .3 * u)
    return norm(fade_edges(x * env, .02, .06))


def knock(seed):
    r = np.random.default_rng(seed); t = tt(.25)
    x = sum(a * np.sin(TAU * f * t) * np.exp(-t / tau) for f, a, tau in ((180, 1, .05), (420, .5, .03), (900, .25, .015)))
    return norm(x + .3 * bp(r.standard_normal(len(t)), 1500, 5000) * np.exp(-t / .006))


# ───────────── espátula sobre lienzo ─────────────
def scrape(d, seed, wet=.5):
    """Un trazo de espátula: el filo raspa pintura espesa sobre la tela (siseo granulado) y la deja con un golpe blando."""
    r = np.random.default_rng(seed); t = tt(d); n = len(t); u = t / d
    env = np.clip(u / .15, 0, 1) ** .8 * (1 - np.clip((u - .55) / .45, 0, 1)) ** 1.3
    weave = np.abs(np.sin(TAU * r.uniform(55, 80) * t)) ** 3                              # el tejido del lienzo
    grit = bp(r.standard_normal(n), 1600, 7000) * (.55 + .45 * weave)
    body = lp(bp(r.standard_normal(n), 150, 900), 700) * (.6 + .4 * np.sin(TAU * r.uniform(6, 11) * t))
    smack = np.zeros(n); k0 = int(.02 * SR)
    smack[:k0 * 4] = lp(r.standard_normal(k0 * 4), 400) * np.exp(-np.arange(k0 * 4) / (.012 * SR))
    y = norm(grit) * env + wet * norm(body) * env ** 1.4 + .35 * norm(smack)
    return norm(fade_edges(y, .004, .04))


# ───────────── campanas lejanas ─────────────
PARTIALS = [(.5, .55, 3.2), (1.0, 1.0, 2.4), (1.19, .5, 1.6), (1.5, .45, 1.3), (2.0, .4, 1.0), (2.51, .22, .7), (2.66, .2, .6), (3.01, .12, .45)]


def church_bell(f0, seed, d=4.0):
    r = np.random.default_rng(seed); t = tt(d); x = np.zeros(len(t))
    for ratio, a, tau in PARTIALS:
        f = f0 * ratio * (1 + .0015 * r.standard_normal())
        beat = 1 + .25 * np.sin(TAU * r.uniform(.6, 1.6) * t)                                # el batido de la campana
        x += a * np.sin(TAU * f * t + r.uniform(0, TAU)) * np.exp(-t / tau) * beat
    strike = bp(r.standard_normal(len(t)), 1500, 5000) * np.exp(-t / .006) * .3
    return norm(fade_edges(x + strike, .002, .3))


# ───────────── el petirrojo ─────────────
def flap(seed, size=.35):
    r = np.random.default_rng(seed); d = .05 + .05 * size
    x = r.standard_normal(int(d * SR)); tq = np.arange(len(x)) / len(x)
    env = np.sin(np.pi * tq ** .6) ** 1.6
    return norm(bp(x, 500, 2400) * env + bp(r.standard_normal(len(x)), 3000, 9000) * env ** 2 * .3)


def chirp(seed):
    """Un piído corto y alto (el petirrojo canta en trinos finos): dos o tres notas que bajan."""
    r = np.random.default_rng(seed); out = []
    for k in range(int(r.integers(2, 4))):
        d = r.uniform(.035, .07); t = tt(d); f0 = r.uniform(4200, 6200); f1 = f0 * r.uniform(.7, .9)
        f = f0 + (f1 - f0) * t / d; ph = TAU * np.cumsum(f) / SR
        out.append(np.sin(ph) * np.sin(np.pi * t / d) ** 1.5); out.append(np.zeros(int(r.uniform(.02, .05) * SR)))
    return norm(np.concatenate(out))


# ───────────── el brillo de las letras ─────────────
def shimmer(d, seed):
    r = np.random.default_rng(seed); t = tt(d); x = np.zeros(len(t))
    for k in range(14):
        t0 = (d - .3) * k / 13 + .02 * r.standard_normal(); f = r.uniform(3800, 7600)
        m = t >= max(t0, 0); v = t[m] - max(t0, 0)
        x[m] += np.sin(TAU * f * v) * np.exp(-v / .09) * r.uniform(.4, 1)
    env = np.sin(np.pi * np.clip(t / d, 0, 1)) ** .7
    return norm(fade_edges(x * env, .02, .1))


def main():
    buf = np.zeros((n3, 2)); far = np.zeros((n3, 2))
    air = wind()
    for c in range(3): buf[c * n1:(c + 1) * n1] += air * .07
    strikes = LN.bell_strikes(); sc = LN.scrapes()
    for c in range(3):
        o = c * T
        # la ventana
        for i, (a, b, v) in enumerate(LN.CREAKS):
            add(buf, creak(b - a, 30 + i, 190 + 30 * i), o + a, gain=.07 * v, pan=.35)
        add(buf, knock(41), o + 10.93, gain=.05, pan=.35)
        # espátula: de la ventana (derecha) hacia la calle (izquierda) al salir la luz, y al revés al recogerse
        for t0, v, k in sc:
            out = t0 < 6
            u = (t0 - 1.86) / 1.5 if out else 1 - (t0 - 10.04) / 1.42
            pan = .4 - .85 * min(max(u, 0), 1)
            add(buf, scrape(.20 + .08 * ((k * 5) % 3) / 2, 100 + k + (0 if out else 50), wet=.45),
                o + t0, gain=.05 + .07 * v, pan=pan)
        # campanas lejanas
        for t0, k, a in strikes:
            add(far, church_bell((392., 523.)[k] * .5, 60 + k), o + t0, gain=.045 * a, pan=-.1 + .08 * k)
        # el petirrojo
        for i, (a, b) in enumerate(LN.FLUTTERS):
            tf = a; j = 0
            while tf < b:
                pan = -.6 + .9 * (tf - a) / (b - a) if i == 0 else .3 - .9 * (tf - a) / (b - a)
                add(buf, flap(200 + 10 * i + j), o + tf, gain=.035, pan=pan); tf += 1 / 15; j += 1
        for i, tc in enumerate(LN.CHIRPS):
            add(buf, hp(chirp(300 + i), 2500), o + tc, gain=.018, pan=.15)
        # el destello del gancho
        g0, g1 = LN.GLINT
        add(buf, shimmer(g1 - g0 + .2, 77), o + g0, gain=.022, pan=0.)
    far = np.stack([lp(far[:, 0], 2600, 2), lp(far[:, 1], 2600, 2)], 1)
    far = far * .55 + S.room(far, size=.85, mix=1.0) * .9                      # lejos, sobre la ciudad nevada
    mixb = buf + far
    wet = S.room(mixb, size=.45, mix=1.0)                                      # la calle
    seg = (mixb + wet * .12)[n1:2 * n1]
    seg = seg / np.abs(seg).max() * .5
    os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
    wavfile.write(os.path.join(HERE, 'build', 'efectos.wav'), SR, seg.astype(np.float32))
    print(f'✓ build/efectos.wav  {len(seg) / SR:.3f} s · {len(sc)} raspados de espátula · {len(strikes)} golpes de campana '
          f'({strikes[0][0]:.2f}–{strikes[-1][0]:.2f} s) · crujidos {LN.CREAKS[0][0]} y {LN.CREAKS[1][0]} s · '
          f'{len(LN.CHIRPS)} piídos · brillo del gancho {LN.GLINT[0]} s · viento continuo')
    j = np.abs(seg[0] - seg[-1]).max(); dd = np.abs(np.diff(seg, axis=0)).mean()
    print(f'  salto en la costura del loop: {j:.4f} (diferencia típica entre muestras vecinas: {dd:.4f})')


if __name__ == '__main__':
    main()
