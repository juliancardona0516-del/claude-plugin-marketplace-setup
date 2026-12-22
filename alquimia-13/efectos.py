#!/usr/bin/env python3
"""Efectos de sonido sincronizados con el pueblo de papel, loop exacto → build/efectos.wav (48 kHz, estéreo). Sin voz, sin música.
  todo el loop   viento de nieve muy suave (ruido periódico) que respira con la luz (2 respiraciones en 12 s)
  todo el loop   las capas de papel se deslizan con la cámara: roce suave que sube cuando las capas se mueven más rápido
  todo el loop   campanitas lejanas (hand chimes) en tiempos que caben enteros en 12 s; cascabeles de trineo muy lejos
  2,2 s          levantan la cabeza: roce de papel
  3,0 s          él señala la estrella: el brazo de papel se levanta (crujido + deslizamiento)
  3,6 s          la estrella brilla: un brillo de glockenspiel muy suave
  6,4 s          baja el brazo: roce de papel
  8,6 s          ella apoya la cabeza: roce de papel corto
  cada 2 s       las piernas de la niña se balancean: un toque de papel casi inaudible
Cada sonido se genera una vez y se coloca igual en tres ciclos; se queda el central: las colas pasan al comienzo sin costura.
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
from render import EVENTOS                           # noqa: E402  (mismo calendario que la imagen)

CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
T = float(CFG['DURACION_S']); n1 = int(round(T * SR))
rng = np.random.default_rng(13)
tt = lambda d: np.arange(int(round(d * SR))) / SR
TAU = 2 * math.pi


def norm(x, p=1.0): m = np.abs(x).max(); return x * (p / m) if m > 0 else x


def periodic_noise(n, shape, seed):
    r = np.random.default_rng(seed); X = np.fft.rfft(r.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR)
    return norm(np.fft.irfft(X * shape(f), n))


# ── lechos periódicos (exactamente un ciclo de 12 s) ──
def snow_wind():
    """Viento de nieve: ruido oscuro con un silbido suave; respira dos veces por ciclo, como la luz."""
    t = np.arange(n1) / SR; st = np.zeros((n1, 2))
    for c in range(2):
        low = periodic_noise(n1, lambda f: np.exp(-((np.log(np.maximum(f, 1) / 380)) / .9) ** 2), 30 + c)
        whis = periodic_noise(n1, lambda f: np.exp(-((f - 1150) / 160) ** 2), 40 + c)
        sw = .6 + .4 * np.sin(TAU * 3 * t / T + c * 1.3)                           # el silbido sube y baja (3 por ciclo)
        st[:, c] = low + .18 * whis * sw
    breath = 1 + .35 * np.sin(TAU * 2 * t / T - math.pi / 2)
    return st * breath[:, None]


def crinkle(d, density, seed, f_lo=1800, f_hi=7500):
    """Papel que cruje: muchos chasquidos breves dentro de un soplo de fricción."""
    r = np.random.default_rng(seed); n = int(d * SR); t = np.arange(n) / SR; x = np.zeros(n)
    env = np.sin(np.pi * t / d) ** 1.5
    for _ in range(int(density * d)):
        s = int(r.uniform(0, d) * SR); L = int(r.uniform(.0008, .004) * SR)
        if s + L < n: x[s:s + L] += r.uniform(-1, 1) * np.hanning(L) * env[s] * r.uniform(.3, 1)
    fr = bp(r.standard_normal(n), 900, 5000) * env * .35
    return norm(bp(x, f_lo, f_hi) + fr)


def slide(d, seed):
    """Papel que se desliza sobre papel: fricción suave, sin chasquidos."""
    r = np.random.default_rng(seed); t = tt(d)
    x = bp(r.standard_normal(len(t)), 700, 4200) * np.sin(np.pi * t / d) ** 2
    return norm(lp(x, 3200))


def layer_slide():
    """Las capas de papel se mueven con la cámara (cam = 26 sin 2πφ): el roce sigue a la velocidad de las capas."""
    t = np.arange(n1) / SR; st = np.zeros((n1, 2))
    vel = np.abs(np.cos(TAU * t / T)) ** 1.5                                       # |d/dt sin(2πφ)|
    pan = np.sin(TAU * t / T)                                                      # el roce va hacia donde se mueven
    for c in range(2):
        x = periodic_noise(n1, lambda f: np.exp(-((np.log(np.maximum(f, 1) / 1800)) / .7) ** 2), 50 + c)
        side = .5 + .5 * (pan if c else -pan) * .6
        st[:, c] = x * vel * side
    return st


def chimes():
    """Campanitas lejanas: cuatro grupos por ciclo (cada 3 s), notas de un acorde de mi mayor, muy apagadas."""
    out = []
    groups = [['E6', 'B5'], ['G#6', 'E6', 'B5'], ['B5', 'E6'], ['C#6', 'B5', 'G#5']]
    for i, g in enumerate(groups):
        t0 = i * T / 4 + .45
        for j, p in enumerate(g):
            x = S.note('hand_chimes', p, .6, vel=.45 - .07 * j)
            out.append((t0 + j * .34, lp(x, 3800), .30, -.35 + .25 * i))
    for i in range(2):                                                             # cascabeles de trineo, muy lejos
        x = S.hit('sleighbells', vel=.35)
        out.append((i * T / 2 + 5.0, lp(hp(x, 1500), 5200), .10, .55 - 1.1 * i))
    return out


def star_glint():
    """La estrella brilla: un arpegio de glockenspiel apenas audible."""
    x = np.zeros(int(2.4 * SR))
    for j, p in enumerate(['E6', 'G#6', 'B6', 'E7']):
        y = S.note('glockenspiel', p, .3, vel=.35 - .04 * j); s = int(j * .11 * SR); e = min(len(x), s + len(y)); x[s:e] += y[:e - s]
    return lp(x, 7000)


def cues():
    ev = chimes()                                                                  # (t, x, gain, pan)
    E = EVENTOS
    ev.append((E['levantan_cabeza'][0], crinkle(.75, 90, 1), .075, -.05))
    ev.append((E['senala'][0], crinkle(.6, 140, 2), .09, .05))
    ev.append((E['senala'][0] + .1, slide(.7, 3), .06, .05))
    ev.append((E['estrella'] - .15, star_glint(), .22, .35))
    ev.append((E['baja_brazo'][0], slide(.8, 4), .065, .05))
    ev.append((E['baja_brazo'][0] + .25, crinkle(.45, 70, 5), .05, .05))
    ev.append((E['apoya_cabeza'][0], crinkle(.9, 70, 6), .07, .0))
    for k in range(6):                                                             # balanceo de piernas: swing = 16 sin(2π·6φ)
        ev.append((k * T / 6 + T / 24, crinkle(.18, 60, 20 + k), .018, .12))
    return ev


def main():
    ev = cues(); buf = np.zeros((n1 * 3, 2))
    for c in range(3):
        for t, x, g, pan in ev: add(buf, x, c * T + t, gain=g, pan=pan)
    buf = S.room(buf, size=.55, mix=.30)
    seg = buf[n1:2 * n1] + snow_wind() * .018 + layer_slide() * .07
    seg = seg / np.abs(seg).max() * .5
    os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
    wavfile.write(os.path.join(HERE, 'build', 'efectos.wav'), SR, seg.astype(np.float32))
    print(f'✓ build/efectos.wav  {len(seg) / SR:.3f} s  {len(ev)} efectos + viento de nieve y roce de capas')
    j = np.abs(seg[0] - seg[-1]); print(f'  salto en la costura del loop: {j.max():.4f}')


if __name__ == '__main__':
    main()
