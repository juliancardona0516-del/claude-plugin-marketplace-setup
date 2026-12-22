#!/usr/bin/env python3
"""Efectos de sonido sincronizados con el campo de girasoles al amanecer, loop exacto → build/efectos.wav (48 kHz, estéreo).
Sin voz, sin música.
  todo el loop   viento en el campo: un lecho de aire y el roce de hojas y pétalos que sube con cada onda de viento
                 (render.gust: 3 ondas por ciclo que cruzan de izquierda a derecha; el roce viaja de un canal al otro)
  todo el loop   pájaros del amanecer lejanos (trinos sintetizados, siempre en los mismos tiempos)
  0,35–1,55 s    el brillo rasante recorre las letras: una pasada suave de espátula sobre el lienzo, de izquierda a derecha
  1,2 s · 7,4 s  ella abre los brazos / los baja: pincelada espesa, larga y lenta
  ≈1–3 s         la bandada cruza el cielo: gorjeos que viajan con ella
  6,0 s          cenit: la luz se vuelve rasante; un arrastre largo de espátula y un brillo de cristal muy bajo
Cada sonido se genera una vez y se coloca igual en tres ciclos; se queda el central: las colas pasan al comienzo sin costura.
Las letras están quietas desde el cuadro 0 (ALQUIMIA.md §3): su efecto es el brillo, no una aparición.
"""
import json, math, os, sys
import numpy as np
from scipy.io import wavfile

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.environ.get('LIB', '/home/user/juliancardona0516-del/lemo-opuscar')
sys.path.insert(0, os.path.join(LIB, 'core', 'audio')); sys.path.insert(0, HERE)
import sampler as S                                  # noqa: E402
from sfx import SR, add, bp, lp, hp                  # noqa: E402
from render import EVENTOS, gust, W                  # noqa: E402  (mismo calendario y el mismo viento que la imagen)

CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
T = float(CFG['DURACION_S']); n1 = int(round(T * SR)); TAU = 2 * math.pi
tt = lambda d: np.arange(int(round(d * SR))) / SR


def norm(x, p=1.0): m = np.abs(x).max(); return x * (p / m) if m > 0 else x


def periodic_noise(n, shape, seed):
    r = np.random.default_rng(seed); X = np.fft.rfft(r.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR)
    return norm(np.fft.irfft(X * shape(f), n))


# ── lechos periódicos ──
def wind():
    """Aire grave + roce de hojas; cada canal sigue la onda de viento en su lado del cuadro."""
    t = np.arange(n1) / SR; st = np.zeros((n1, 2))
    for c, xs in enumerate((180, 900)):
        env = .5 + .5 * gust(xs, t)                                                  # 0..1, periódico (3 por ciclo)
        air = periodic_noise(n1, lambda f: np.exp(-((np.log(np.maximum(f, 1) / 260)) / .8) ** 2), 10 + c)
        leaves = periodic_noise(n1, lambda f: np.exp(-((np.log(np.maximum(f, 1) / 2600)) / .45) ** 2), 20 + c)
        flutter = 1 + .35 * np.sin(TAU * 37 * t / T + c) * np.sin(TAU * 11 * t / T)  # aleteo de pétalos
        st[:, c] = air * (.55 + .45 * env) + .55 * leaves * env ** 2.2 * flutter
    return st


# ── pájaros ──
def chirp(f0, f1, d, seed, harm=.25):
    r = np.random.default_rng(seed); t = tt(d); f = f0 + (f1 - f0) * (t / d) ** .7 + r.normal(0, 30) * np.sin(TAU * 40 * t)
    ph = TAU * np.cumsum(f) / SR; env = np.sin(np.pi * t / d) ** 1.5
    return (np.sin(ph) + harm * np.sin(2 * ph)) * env


def trill(n, f0, f1, d, gap, seed):
    x = np.zeros(int((n * (d + gap) + .05) * SR)); r = np.random.default_rng(seed)
    for k in range(n):
        c = chirp(f0 * r.uniform(.96, 1.04), f1 * r.uniform(.96, 1.04), d, seed + k); s = int(k * (d + gap) * SR); x[s:s + len(c)] += c * (1 - .3 * k / n)
    return x


def song(seed):
    """Una frase de pájaro: dos o tres figuras de trino distintas."""
    r = np.random.default_rng(seed); parts = []
    for j in range(r.integers(2, 4)):
        kind = r.integers(0, 3)
        if kind == 0: parts.append(trill(r.integers(3, 7), r.uniform(3200, 4200), r.uniform(4500, 5600), .045, .03, seed * 10 + j))
        elif kind == 1: parts.append(chirp(r.uniform(5200, 6000), r.uniform(2600, 3200), r.uniform(.12, .2), seed * 10 + j))
        else: parts.append(trill(2, r.uniform(2400, 2800), r.uniform(3400, 3900), .09, .06, seed * 10 + j))
        parts.append(np.zeros(int(r.uniform(.04, .12) * SR)))
    return lp(hp(np.concatenate(parts), 1800), 9000)


def dawn_birds():
    out = []
    spec = [(.55, -.7, .05), (2.9, .6, .04), (4.4, -.35, .045), (6.7, .8, .035), (8.15, -.6, .05), (9.9, .25, .04), (11.1, -.85, .03)]
    for i, (t0, pan, g) in enumerate(spec): out.append((t0, song(30 + i), g, pan))
    return out


def flock():
    """La bandada que cruza el cielo: gorjeos cortos que viajan con cada pájaro (misma posición que la imagen)."""
    r = np.random.default_rng(99); out = []
    for i in range(5):
        o = i * .035 + r.uniform(0, .01)
        for k, frac in enumerate((.22, .4, .58, .76)):                             # cuatro llamadas por pájaro mientras cruza
            x = -90 + (W + 180) * frac; tb = ((frac - .23 - o) * T) % T + .07 * i
            pan = float(np.clip(x / W * 2 - 1, -.9, .9))
            out.append((tb, lp(chirp(3600 + 220 * i, 4300 + 150 * k, .06, 70 + i * 4 + k, .4), 7000), .045, pan))
    return out


# ── pintura ──
def knife(d, seed, bright=1.0):
    """Espátula cargada de óleo sobre lienzo: fricción granulada + el chasquido húmedo de la pasta."""
    r = np.random.default_rng(seed); t = tt(d); n = len(t)
    env = np.minimum(1, t / .06) * np.minimum(1, (d - t) / .22) ** 1.2
    grain = 1 + .7 * lp(r.standard_normal(n), 90) / .1                              # la trama del lienzo
    fr = bp(r.standard_normal(n), 380, 3600 * bright) * np.clip(grain, 0, 3)
    wet = lp(r.standard_normal(n), 420) * .6
    return norm((fr + wet) * env)


def glint():
    x = np.zeros(int(2.0 * SR))
    for j, p in enumerate(['A6', 'E7']):
        y = S.note('glockenspiel', p, .4, vel=.22 - .04 * j); s = int(j * .09 * SR); e = min(len(x), s + len(y)); x[s:e] += y[:e - s]
    return lp(x, 6500)


def cues():
    E = EVENTOS; ev = dawn_birds() + flock()
    a, b = E['brillo_letras']
    for k in range(4):                                                             # la pasada sobre las letras, de izq. a der.
        ev.append((a + k * (b - a) / 4.4, knife((b - a) / 3.2, 40 + k, .8), .10, -.6 + .4 * k))
    ev.append((E['brazos_suben'][0] + .1, knife(1.6, 50), .085, .05))
    ev.append((E['brazos_bajan'][0] + .1, knife(1.5, 51, .8), .07, .05))
    ev.append((E['cenit'] - .55, knife(1.9, 52, .9), .09, .0))
    ev.append((E['cenit'] - .1, glint(), .10, .1))
    return ev


def main():
    ev = cues(); buf = np.zeros((n1 * 3, 2))
    for c in range(3):
        for t, x, g, pan in ev: add(buf, x, c * T + t, gain=g, pan=pan)
    buf = S.room(buf, size=.5, mix=.18)
    seg = buf[n1:2 * n1] + wind() * .035
    seg = seg / np.abs(seg).max() * .5
    os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
    wavfile.write(os.path.join(HERE, 'build', 'efectos.wav'), SR, seg.astype(np.float32))
    print(f'✓ build/efectos.wav  {len(seg) / SR:.3f} s  {len(ev)} efectos + viento en el campo')
    j = np.abs(seg[0] - seg[-1]); d = np.abs(np.diff(seg, axis=0)).max(1)
    print(f'  salto en la costura del loop: {j.max():.4f} (p99 de saltos entre muestras {np.percentile(d, 99):.4f})')


if __name__ == '__main__':
    main()
