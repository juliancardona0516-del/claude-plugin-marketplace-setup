#!/usr/bin/env python3
"""Efectos de sonido sincronizados con la línea de luz, loop exacto → build/efectos.wav (48 kHz, estéreo).
Sin voz, sin música.
  todo el loop   viento nocturno: aire grave y un soplo más claro que sube y baja (3 ondas por ciclo)
  mientras dibuja  trazo continuo de lápiz: ruido filtrado según la velocidad de la punta (render.nib), más brillante
                 cuando va rápida, con chasquidos de fibra de papel; el paneo sigue a la punta
  cada huella    una pisada muy suave en la tierra y un brillo mínimo
  la cresta      el lápiz sube y baja por las montañas (es el mismo trazo; sus esquinas dan un toque leve)
  polvo de luz   cada huella se deshace con un centelleo que sube
  se recoge      la línea vuelve a ser un punto: un soplo que se cierra
  la estrella    el punto sube y se vuelve estrella: una campanita aguda
  se enciende    abajo se enciende el punto nuevo: el toque de la punta al tocar el papel
  0,3–1,6 s      un brillo de aurora recorre las letras (legibles desde el cuadro 0): un centelleo suave de izquierda a derecha
Los lechos (viento y trazo) se calculan periódicos; los golpes se colocan igual en tres ciclos y se queda el central.
"""
import json, math, os, sys
import numpy as np
from scipy.io import wavfile

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.environ.get('LIB', '/home/user/juliancardona0516-del/lemo-opuscar')
sys.path.insert(0, os.path.join(LIB, 'core', 'audio')); sys.path.insert(0, HERE)
import sampler as S                                  # noqa: E402
from sfx import SR, add, bp, lp, hp                  # noqa: E402
from render import EVENTOS, nib, W, FPS, DUR, tau_of, RIDGE_TAU, foot_screen, N_STEPS   # noqa: E402

CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
T = float(CFG['DURACION_S']); n1 = int(round(T * SR)); TAU = 2 * math.pi
tt = lambda d: np.arange(int(round(d * SR))) / SR
pan_of = lambda x: float(np.clip((x - W / 2) / (W / 2), -1, 1)) * .75


def norm(x, p=1.0): m = np.abs(x).max(); return x * (p / m) if m > 0 else x


def periodic_noise(n, shape, seed):
    r = np.random.default_rng(seed); X = np.fft.rfft(r.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR)
    return norm(np.fft.irfft(X * shape(f), n))


def lognorm(fc, w): return lambda f: np.exp(-((np.log(np.maximum(f, 1) / fc)) / w) ** 2)


# ── lechos periódicos ──
def wind():
    t = np.arange(n1) / SR; st = np.zeros((n1, 2))
    for c in range(2):
        low = periodic_noise(n1, lognorm(220, .8), 10 + c)
        air = periodic_noise(n1, lognorm(1400, .5), 20 + c)
        sw = .5 + .5 * np.sin(TAU * 3 * t / T + c * .9 + .4)
        st[:, c] = low * (.6 + .4 * sw) + .35 * air * sw ** 2
    return st


def pen_track():
    """Velocidad, paneo y dibujo de la punta, muestreados a 240 Hz y llevados a la tasa de audio (periódicos)."""
    K = int(T * 240); ts = np.arange(K) / 240
    v = np.zeros(K); x = np.zeros(K); dr = np.zeros(K)
    for i, t in enumerate(ts):
        xx, yy, vv, d = nib(t); v[i] = abs(vv); x[i] = xx; dr[i] = d
    from scipy.ndimage import gaussian_filter1d
    v = gaussian_filter1d(v, 4, mode='wrap'); dr = gaussian_filter1d(dr, 6, mode='wrap'); x = gaussian_filter1d(x, 6, mode='wrap')
    ta = np.arange(n1) / SR
    def up(a): return np.interp(ta, np.append(ts, T), np.append(a, a[0]))
    return up(v), up(x), up(dr)


def pencil():
    """Trazo continuo de lápiz sobre papel, desde la velocidad de la punta (estilo One-line, §7)."""
    v, x, dr = pen_track()
    amp = np.sqrt(np.clip(v / 520, 0, 2)) * dr
    bright = np.clip(v / 600, 0, 1)
    dull = periodic_noise(n1, lognorm(1300, .55), 31)
    hiss = periodic_noise(n1, lognorm(4400, .45), 32)
    r = np.random.default_rng(33)                                            # fibras: chasquidos con densidad ∝ velocidad
    ticks = np.zeros(n1); p = np.clip(v / 600, 0, 1.5) * dr * 160 / SR
    hit = r.uniform(0, 1, n1) < p; ticks[hit] = r.uniform(.3, 1, hit.sum()) * r.choice([-1, 1], hit.sum())
    ticks = hp(ticks, 2500)
    mono = amp * ((1 - bright) * dull + bright * hiss * .8) + .5 * ticks * amp
    pan = np.clip((x - W / 2) / (W / 2), -1, 1) * .6
    l, rr = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
    return np.stack([mono * l, mono * rr], 1) * 1.414


# ── golpes ──
def footfall(seed):
    """Una pisada muy suave en tierra."""
    r = np.random.default_rng(seed); t = tt(.22)
    thud = lp(r.standard_normal(len(t)), 260) * np.exp(-t / .045)
    grit = bp(r.standard_normal(len(t)), 1500, 5000) * np.exp(-t / .03) * .25
    return norm(thud) + grit


def tap():
    """La punta toca el papel: un toque de madera breve."""
    t = tt(.1); x = np.zeros(len(t))
    for f, a, tau in [(980, 1, .018), (2100, .5, .01), (520, .4, .03)]: x += a * np.sin(TAU * f * t) * np.exp(-t / tau)
    return x


def shimmer(d, seed, lo=4000, hi=11000, dens=120, rise=True):
    """Centelleo: granos agudos muy cortos, que suben de tono si rise."""
    r = np.random.default_rng(seed); n = int(d * SR); x = np.zeros(n)
    for _ in range(int(dens * d)):
        s = r.integers(0, n - 600); f = r.uniform(lo, hi) * ((1 + .6 * s / n) if rise else 1); k = r.integers(200, 600)
        tk = np.arange(k) / SR; x[s:s + k] += r.uniform(.2, 1) * np.sin(TAU * f * tk) * np.sin(np.pi * np.arange(k) / k) ** 2
    return x * np.sin(np.pi * np.arange(n) / n) ** .8


def gather():
    """La línea se recoge: soplo que se cierra (ruido que baja de brillo y se apaga)."""
    t = tt(1.7); r = np.random.default_rng(7); w = r.standard_normal(len(t)); out = np.zeros(len(t))
    for k in range(8):
        a, b = int(k * len(t) / 8), int((k + 1) * len(t) / 8); fc = 3200 * (.35 ** (k / 7))
        out[a:b] = bp(w, fc * .6, fc * 1.6)[a:b]
    return out * np.sin(np.pi * t / 1.7) ** 1.4


def cues():
    E = EVENTOS; ev = []
    for k, t in enumerate(E['huellas']):
        sole, _, z = foot_screen(k, t); x = float(sole[:, 0].mean()); g = 1 / math.sqrt(z)
        ev.append((t, footfall(100 + k), .06 * g, pan_of(x)))
        ev.append((t + .02, S.note('glockenspiel', 96 - (k % 3) * 2, .5, 30), .012 * g, pan_of(x)))
    for k, t in enumerate(E['polvo']):
        sole, _, z = foot_screen(k, t); x = float(sole[:, 0].mean())
        ev.append((t, shimmer(1.4, 200 + k, dens=70), .02 / math.sqrt(z) + .006, pan_of(x)))
    a, b = E['cresta']                                                       # esquinas de la cresta: toques leves del lápiz
    for k in range(6): ev.append((a + (k + .5) * (b - a) / 6, tap() * .4, .02, -.5 + .2 * k))
    ev.append((E['recoge'][0], gather(), .07, .3))
    ev.append((E['estrella'] + .05, S.note('hand_chimes', 93, 2.5, 45), .05, .55))
    ev.append((E['enciende'], tap(), .07, .05))
    ev.append((E['enciende'] + .05, S.note('glockenspiel', 86, 1.2, 35), .02, .05))
    a, b = E['brillo_letras']
    ev.append((a, shimmer(b - a + .3, 300, 3000, 9000, 90, rise=False), .035, -.3))
    for k, m in enumerate([84, 88, 91, 96]): ev.append((a + .15 + k * .26, S.note('glockenspiel', m, 1.0, 30), .014, -.6 + .3 * k))
    return ev


def main():
    ev = cues(); buf = np.zeros((n1 * 3, 2))
    for c in range(3):
        for t, x, g, pan in ev: add(buf, x, c * T + t, gain=g, pan=pan)
    buf = S.room(buf, size=.6, mix=.22)
    seg = buf[n1:2 * n1] + wind() * .035 + pencil() * .085
    seg = seg / np.abs(seg).max() * .5
    os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
    wavfile.write(os.path.join(HERE, 'build', 'efectos.wav'), SR, seg.astype(np.float32))
    print(f'✓ build/efectos.wav  {len(seg) / SR:.3f} s  {len(ev)} efectos + viento nocturno + trazo de lápiz')
    j = np.abs(seg[0] - seg[-1]); d = np.abs(np.diff(seg, axis=0)).max(1)
    print(f'  salto en la costura del loop: {j.max():.4f} (p99 de saltos entre muestras {np.percentile(d, 99):.4f})')


if __name__ == '__main__':
    main()
