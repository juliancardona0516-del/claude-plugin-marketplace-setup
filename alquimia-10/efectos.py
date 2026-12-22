#!/usr/bin/env python3
"""Efectos de sonido sincronizados con el mar y sus congelados, loop exacto → build/efectos.wav (48 kHz, estéreo). Sin voz, sin música.

Dos relojes, como en la imagen:
  tiempo del mar (se detiene en cada congelado): olas suaves que lamen la roca, la ola grande que se acerca,
      el golpe contra la roca (golpe sordo + salpicadura), la espuma que sigue, y las gotas que caen al agua
      (una por cada gota simulada en render.py: las grandes suenan como «plop», las pequeñas como lluvia fina).
      Se construye en tiempo del mar y se lleva al tiempo real: durante el congelado ese sonido calla
      (con fundidos de 12-15 ms), y al soltarse continúa exactamente donde quedó.
  tiempo real (no se detiene): viento leve con ráfagas, y la reverberación de todo, cuya cola sigue sonando
      dentro del congelado («un golpe y luego solo la cola», regla del estilo).
Cada pista se genera en tres ciclos idénticos y se queda el central: las colas pasan al comienzo sin costura.
Las letras están quietas desde el cuadro 0 (ALQUIMIA.md §3): no tienen efecto de aparición.
"""
import json, math, os, sys
import numpy as np
from scipy.io import wavfile

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.environ.get('LIB', '/home/user/juliancardona0516-del/lemo-opuscar')
sys.path.insert(0, os.path.join(LIB, 'core', 'audio')); sys.path.insert(0, HERE)
import sampler as S                                  # noqa: E402
from sfx import SR, add, bp, lp, hp                  # noqa: E402
import render as R                                   # noqa: E402  (mismo calendario, mismas gotas que la imagen)

CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
T = float(CFG['DURACION_S']); n1 = int(round(T * SR)); ns = int(round(R.TS * SR))
TAU = 2 * math.pi
rng = np.random.default_rng(10)
tt = lambda d: np.arange(int(round(d * SR))) / SR


def norm(x, p=1.0): m = np.abs(x).max(); return x * (p / m) if m > 0 else x


def periodic_noise(n, shape, seed):
    r = np.random.default_rng(seed); X = np.fft.rfft(r.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR)
    return norm(np.fft.irfft(X * shape(f), n))


# ═══════════════ tiempo del mar (periodo 9 s) ═══════════════
def sea_bed():
    """Olas suaves que lamen la roca: ruido grave con pequeñas olas (frecuencias enteras en 9 s)."""
    t = np.arange(ns) / SR; st = np.zeros((ns, 2))
    for c in range(2):
        x = periodic_noise(ns, lambda f: np.exp(-((np.log(np.maximum(f, 1) / 420)) / 1.0) ** 2), 60 + c)
        hiss = periodic_noise(ns, lambda f: np.exp(-((np.log(np.maximum(f, 1) / 2600)) / .6) ** 2), 70 + c)
        lap = (.55 + .25 * np.sin(TAU * 7 * t / R.TS + c) + .2 * np.sin(TAU * 11 * t / R.TS + 2.1 + c)) ** 2
        st[:, c] = x * lap + .22 * hiss * lap ** 2
    return st


def approach(d):
    """La ola grande que se acerca: un rumor que crece (d s) y se corta en el golpe."""
    t = tt(d); env = (t / d) ** 2.2
    x = bp(rng.standard_normal(len(t)), 150, 2200) * env + .35 * bp(rng.standard_normal(len(t)), 1800, 6000) * env ** 3
    return norm(x * np.minimum(1, (d - t) / .03))


def impact():
    """Golpe de agua contra la roca: golpe sordo + salpicadura brillante."""
    t = tt(1.4)
    f = 48 + 50 * np.exp(-t / .06); thump = np.sin(TAU * np.cumsum(f) / SR) * np.exp(-t / .22)
    spl = bp(rng.standard_normal(len(t)), 500, 7000) * (1 - np.exp(-t / .006)) * np.exp(-t / .35)
    crack = hp(rng.standard_normal(len(t)), 3000) * np.exp(-t / .03) * .5
    return norm(.45 * lp(thump, 220) + .9 * spl + crack)


def foam(d=1.1):
    t = tt(d); x = hp(lp(rng.standard_normal(len(t)), 9000), 1200) * (1 - np.exp(-t / .02)) * np.exp(-t / .45)
    return norm(x)


def plop(radius, seed):
    """Una gota que cae al agua: clic + burbuja que sube de tono (las pequeñas, más agudas)."""
    r = np.random.default_rng(seed); t = tt(.12)
    size = np.clip((radius - .002) / .01, 0, 1)
    f0 = 2600 - 1700 * size + r.uniform(-150, 150)
    f = f0 * (1 + .7 * (1 - np.exp(-t / .018)))
    bub = np.sin(TAU * np.cumsum(f) / SR) * np.exp(-t / (.02 + .025 * size)) * (1 - np.exp(-t / .002))
    clk = hp(r.standard_normal(len(t)), 2500) * np.exp(-t / .0015) * .6
    return bub + clk


def tick(seed):
    r = np.random.default_rng(seed); t = tt(.01)
    return hp(r.standard_normal(len(t)), 3500) * np.exp(-t / .0012)


def sea_track():
    buf = np.zeros((ns * 3, 2)); bed = sea_bed()
    for c in range(3): buf[c * ns:(c + 1) * ns] += bed * .16
    ap = approach(R.HIT - .35); imp = impact(); fo = foam()
    for c in range(3):
        for w in range(3):
            o = c * R.TS + w * R.SUBJ
            add(buf, ap, o + .35, gain=.30, pan=0.)
            add(buf, imp, o + R.HIT, gain=.45, pan=.0)
            add(buf, fo, o + R.HIT + .05, gain=.20, pan=-.1)
            d = R.DROPS[w]
            for i in range(len(d['tl'])):
                ts = o + R.HIT + d['tl'][i]; pan = float(np.clip(d['Xl'][i] / 1.0, -.9, .9))
                if i % 6 == 0:
                    add(buf, plop(d['rad'][i], 1000 * w + i), ts, gain=.05 + .07 * np.clip((d['rad'][i] - .002) / .01, 0, 1), pan=pan)
                add(buf, tick(5000 * w + i), ts, gain=.035, pan=pan)
    return buf[ns:2 * ns]


# ═══════════════ tiempo real (periodo 12 s) ═══════════════
def wind():
    t = np.arange(n1) / SR; st = np.zeros((n1, 2))
    gust = .6 + .25 * np.sin(TAU * 2 * t / T + .4) + .15 * np.sin(TAU * 5 * t / T + 1.9)
    for c in range(2):
        x = periodic_noise(n1, lambda f: np.exp(-((np.log(np.maximum(f, 1) / 520)) / .55) ** 2), 80 + c)
        wh = periodic_noise(n1, lambda f: np.exp(-((f - 760) / 70) ** 2), 90 + c)
        st[:, c] = (x + .12 * wh * gust) * gust
    return st


def sea_to_real(sea):
    """Lleva la pista del mar al tiempo real: sigue τ(t); en el congelado calla (fundidos cortos)."""
    t = np.arange(n1) / SR; a = (t + R.OFF) % T; k = np.floor(a / R.CYCLE); c = a - k * R.CYCLE
    FA, FD = R.FREEZE_AT, R.FREEZE
    s = np.where(c < FA, c, np.where(c < FA + FD, FA, c - FD))
    idx = np.round((k * R.SUBJ + s) * SR).astype(np.int64) % ns
    gate = np.where(c < FA, np.clip((FA - c) / .012, 0, 1), np.where(c < FA + FD, 0., np.clip((c - FA - FD) / .015, 0, 1)))
    return sea[idx] * gate[:, None], gate


def main():
    sea = sea_track()
    real, gate = sea_to_real(sea)
    buf = np.tile(real, (3, 1))
    wet = S.room(buf, size=.7, mix=1.0)                                  # la cola sigue en el congelado
    seg = real * .85 + wet[n1:2 * n1] * .28 + wind() * .05
    seg = seg / np.abs(seg).max() * .5
    os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
    wavfile.write(os.path.join(HERE, 'build', 'efectos.wav'), SR, seg.astype(np.float32))
    nd = sum(len(d['tl']) for d in R.DROPS)
    print(f'✓ build/efectos.wav  {len(seg) / SR:.3f} s  3 olas (acercamiento, golpe, espuma), {nd} gotas al agua, olas suaves y viento')
    print(f'  congelados (mar en silencio): {R.EVENTOS["congelados"]}')
    j = np.abs(seg[0] - seg[-1]); print(f'  salto en la costura del loop: {j.max():.4f}')


if __name__ == '__main__':
    main()
