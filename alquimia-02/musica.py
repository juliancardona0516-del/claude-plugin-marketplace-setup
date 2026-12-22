#!/usr/bin/env python3
"""Música suave en loop exacto de DURACION_S → build/musica.wav (48 kHz, estéreo).
Arpa + órgano suave (muestras CC0 de VCSL / VSCO 2 CE vía core/audio/sampler.py), Re dórico.
Sigue la imagen: oro encendido (Rem) → se apaga (Sol) → a oscuras, una sola nota (La) → se enciende (Do) → llega (Re mayor, tercera de picardía).
Cada nota se genera una vez y se coloca igual en tres ciclos; se queda el central: loop sin costura.
"""
import json, os, sys
import numpy as np
from scipy.io import wavfile

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.environ.get('LIB', '/home/user/juliancardona0516-del/lemo-opuscar')
sys.path.insert(0, os.path.join(LIB, 'core', 'audio'))
import sampler as S          # noqa: E402
from sfx import SR, add      # noqa: E402

CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
T = float(CFG['DURACION_S']); n1 = int(round(T * SR))
f = lambda phi: phi * T

# (inicio, fin, acorde del órgano, arpegio del arpa)
SECTIONS = [
    (0.0,     f(.29),  ['D3', 'A3', 'F4'],        ['D4', 'F4', 'A4', 'E5', 'D5', 'A4']),   # oro encendido
    (f(.29),  f(.515), ['G2', 'D3', 'B3'],        ['G4', 'B4', 'D5', 'B4']),               # se apaga
    (f(.515), f(.71),  ['A2'],                    []),                                      # a oscuras: una nota
    (f(.71),  f(.885), ['C3', 'G3', 'E4'],        ['C4', 'E4', 'G4', 'C5', 'E5']),         # se enciende
    (f(.885), T,       ['D3', 'A3', 'F#4'],       ['D4', 'F#4', 'A4']),                    # llega (Re mayor)
]


def main():
    ev = []   # (t, x, gain, pan)
    for (t0, t1, chord, arp) in SECTIONS:
        for i, p in enumerate(chord):
            x = S.note('organ_soft', p, t1 - t0 + .25, vel=.45, attack=.35, release=.9)
            ev.append((t0, x, .30, (-.3, 0, .3)[i % 3]))
        if arp:
            step = (t1 - t0) / (len(arp) + .5)
            for i, p in enumerate(arp):
                ev.append((t0 + .12 + i * step, S.note('harp', p, 2.5, vel=.42 + .06 * (i % 2)), .55, -.25 + .5 * (i / max(len(arp) - 1, 1))))
    buf = np.zeros((n1 * 3, 2))
    for c in range(3):
        for t, x, g, pan in ev: add(buf, x, c * T + t, gain=g, pan=pan)
    buf = S.room(buf, size=.55, mix=.22)
    seg = buf[n1:2 * n1]
    seg = seg / np.abs(seg).max() * .5
    os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
    wavfile.write(os.path.join(HERE, 'build', 'musica.wav'), SR, seg.astype(np.float32))
    print(f'✓ build/musica.wav  {len(seg) / SR:.3f} s  arpa + órgano suave, Re dórico')


if __name__ == '__main__':
    main()
