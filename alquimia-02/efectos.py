#!/usr/bin/env python3
"""Efectos de sonido sincronizados con la luz sobre el oro, loop exacto → build/efectos.wav (48 kHz, estéreo).
  3,5–6,2 s  los cuadrados de pan de oro se apagan de arriba abajo: campanitas descendentes, cada vez más tenues
  8,5 s      la chispa toca la capital (chasquido + tintineo)
  8,5–10,6 s el oro se enciende en anillos: campanas de mano ascendentes (el estilo: el oro suena al encenderse)
Cada sonido se genera una vez y se coloca igual en tres ciclos; se queda el central.
"""
import json, os, sys
import numpy as np
from scipy.io import wavfile

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.environ.get('LIB', '/home/user/juliancardona0516-del/lemo-opuscar')
sys.path.insert(0, os.path.join(LIB, 'core', 'audio'))
import sampler as S                       # noqa: E402
from sfx import SR, add, bp, lp           # noqa: E402

CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
T = float(CFG['DURACION_S']); n1 = int(round(T * SR))
f = lambda phi: phi * T
rng = np.random.default_rng(5)


def spark():
    t = np.arange(int(.25 * SR)) / SR
    crack = np.zeros(len(t))
    for i in rng.integers(0, int(.08 * SR), 18): crack[i:i + 60] += rng.uniform(-1, 1) * np.hanning(60)
    crack = bp(crack, 2500, 9000) * 3
    tink = np.sin(2 * np.pi * 5200 * t) * np.exp(-t / .03) * .5
    x = crack + tink + lp(rng.standard_normal(len(t)), 600) * np.exp(-t / .03) * .3
    return x / np.abs(x).max()


def cues():
    ev = []
    # apagado: campanitas descendentes (Re dórico), más tenues hacia el final
    down = ['A6', 'G6', 'F6', 'E6', 'D6', 'C6', 'A5', 'G5']
    for i, p in enumerate(down):
        t = f(.29) + i * (f(.515) - f(.29)) / len(down)
        ev.append((t, S.note('hand_chimes', p, 1.2, vel=.35 - .025 * i), .30 - .025 * i, .35 - .1 * i))
    ev.append((f(.71), spark(), .35, -.25))                                 # el toque
    up = ['D5', 'E5', 'F5', 'A5', 'C6', 'D6', 'E6']
    for i, p in enumerate(up):                                              # el oro se enciende a su paso
        t = f(.71) + .08 + (f(.885) - f(.71) - .3) * (1 - (1 - i / (len(up) - 1)) ** 1.6)
        ev.append((t, S.note('hand_chimes', p, 2.0, vel=.5), .32, -.3 + .1 * i))
    ev.append((f(.885), S.note('tubular_bells', 'D5', 3.0, vel=.35), .22, 0.0))   # llega
    return ev


def main():
    ev = cues(); buf = np.zeros((n1 * 3, 2))
    for c in range(3):
        for t, x, g, pan in ev: add(buf, x, c * T + t, gain=g, pan=pan)
    buf = S.room(buf, size=.5, mix=.25)
    seg = buf[n1:2 * n1]
    seg = seg / np.abs(seg).max() * .5
    os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
    wavfile.write(os.path.join(HERE, 'build', 'efectos.wav'), SR, seg.astype(np.float32))
    print(f'✓ build/efectos.wav  {len(seg) / SR:.3f} s  {len(ev)} efectos')


if __name__ == '__main__':
    main()
