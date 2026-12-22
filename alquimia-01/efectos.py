#!/usr/bin/env python3
"""Efectos de sonido (sin música) en loop exacto de DURACION_S → build/efectos.wav (48 kHz, estéreo).

La música la añade el autor del canal en su editor; aquí solo suena cada acción visible de la imagen
(tiempos = fases de render.py × duración):
  1,7 s  la gota toca el agua (tink + golpe húmedo) y abre anillos
  1,8–5,4 s  la tinta se extiende por el papel mojado (siseo granulado que crece)
  8,4–10,9 s  la tinta se retira y se recoge (el mismo siseo, al revés)
  10,9 s la gota se despega (gota inversa) · 11,6 s la gota llega a su sitio (plic mínimo)
Se tocan tres ciclos y se queda el central: colas y reverberación cruzan la costura, el loop no tiene salto.
Todo el ruido se genera una vez y se repite igual en cada ciclo, así el resultado es periódico.
"""
import json, os, sys
import numpy as np
from scipy.io import wavfile
from scipy.signal import fftconvolve

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.environ.get('LIB', '/home/user/juliancardona0516-del/lemo-opuscar')
sys.path.insert(0, os.path.join(LIB, 'core', 'audio'))
from sfx import SR, bp, lp, hp, add   # noqa: E402

CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
T = float(CFG['DURACION_S']); n1 = int(round(T * SR))
rng = np.random.default_rng(7)
f = lambda phi: phi * T     # fase de la imagen → segundos


def tt(d): return np.arange(int(round(d * SR))) / SR


def drop_tink(v=1.0, pitch=1.0):
    t = tt(.35)
    tink = np.sin(2 * np.pi * (2600 * pitch - 900 * t) * t) * np.exp(-t / .035)
    tink += .4 * np.sin(2 * np.pi * 4100 * pitch * t) * np.exp(-t / .02)
    thud = lp(rng.standard_normal(len(t)), 260) * np.exp(-t / .07) * 1.6
    wet = bp(rng.standard_normal(len(t)), 900, 3200) * np.exp(-t / .05) * .25
    x = .55 * tink + thud + wet
    return v * x / np.abs(x).max()


def plic(v=1.0):
    t = tt(.12)
    x = np.sin(2 * np.pi * (3400 - 6000 * t) * t) * np.exp(-t / .012) + .3 * bp(rng.standard_normal(len(t)), 2000, 6000) * np.exp(-t / .008)
    return v * x / np.abs(x).max()


def rings(d=2.2, v=1.0):
    """Anillos en el agua: chapoteo fino que se aleja (ruido agudo con pulsos que se espacian)."""
    t = tt(d); x = np.zeros(len(t))
    for k, t0 in enumerate([.05, .22, .45, .75, 1.1]):
        s = int(t0 * SR); n = int(.18 * SR)
        g = bp(rng.standard_normal(n), 1500 - 180 * k, 4500 - 500 * k) * np.hanning(n) * (.8 ** k)
        x[s:s + n] += g[:len(x) - s]
    return v * x / np.abs(x).max()


def ink_spread(d, v=1.0):
    """Tinta que se extiende en papel mojado: siseo de banda media con granos (fibras que beben la tinta)."""
    t = tt(d); n = len(t)
    hiss = bp(rng.standard_normal(n), 700, 2600)
    grains = np.zeros(n); idx = rng.integers(0, n - 400, int(55 * d))
    for i in idx: grains[i:i + 300] += np.hanning(300) * rng.uniform(-1, 1)
    grains = bp(grains, 1500, 6000)
    env = np.sin(np.pi * np.clip(t / d, 0, 1)) ** 1.5 * (.4 + .6 * np.clip(t / (d * .4), 0, 1))
    x = (.7 * hiss / np.abs(hiss).max() + .5 * grains / (np.abs(grains).max() + 1e-9)) * env
    return v * x / np.abs(x).max()


def reverb_ir(sec=1.6):
    t = tt(sec)
    ir = np.stack([rng.standard_normal(len(t)), rng.standard_normal(len(t))], 1) * np.exp(-t / (sec / 6.9))[:, None]
    ir[:, 0] = lp(ir[:, 0], 6000); ir[:, 1] = lp(ir[:, 1], 6000)
    return ir / np.sqrt((ir ** 2).sum(0))


# (fase, sonido, ganancia, pan)
def cues():
    spread = ink_spread(f(.45) - f(.15))
    gather = ink_spread(f(.905) - f(.70))[::-1].copy()
    return [
        (.142, drop_tink(), .60, 0.0),          # la gota toca el agua
        (.145, rings(), .16, .15),              # anillos
        (.15, spread, .22, -.10),               # la tinta florece en montaña
        (.70, gather, .20, .10),                # la tinta se retira y se recoge
        (.905, drop_tink(.6, 1.15)[::-1].copy(), .40, 0.0),   # la gota se despega (gota inversa; termina en el despegue)
        (.97, plic(), .14, 0.0),                # la gota llega a su sitio
    ]


def main():
    cycles = 3; buf = np.zeros((n1 * cycles, 2)); C = cues()
    for c in range(cycles):
        for phi, x, g, pan in C:
            at = c * T + f(phi) - (len(x) / SR if phi == .905 else 0)
            add(buf, x, at, gain=g, pan=pan)
    ir = reverb_ir()
    wet = np.stack([fftconvolve(buf[:, k], ir[:, k])[:len(buf)] for k in range(2)], 1)
    mix = hp((buf + .22 * wet).T, 40).T
    seg = mix[n1:2 * n1]                                    # ciclo central: loop sin costura
    seg = seg / np.abs(seg).max() * .5                      # nivel provisional; mix.py fija el nivel final
    os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
    wavfile.write(os.path.join(HERE, 'build', 'efectos.wav'), SR, seg.astype(np.float32))
    print(f'✓ build/efectos.wav  {len(seg) / SR:.3f} s  {len(C)} efectos (sin música)')


if __name__ == '__main__':
    main()
