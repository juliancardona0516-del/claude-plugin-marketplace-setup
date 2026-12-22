#!/usr/bin/env python3
"""Efectos de sonido sincronizados con el reloj de arena, loop exacto → build/efectos.wav (48 kHz, estéreo). Sin música.
  todo el loop    tono de sala del taller: ruido periódico (cierra exactamente igual que abre)
  0,14–9,6 s      la arena cae: siseo de granos que se apaga al vaciarse el bulbo de arriba
  0,14–9,6 s      el buril raspa el cobre cada vez que el montón sube una línea de rayado (con chirrido, anillo de plancha y golpecito al levantar)
  10,1–11,5 s     el reloj se voltea: crujido de madera, aire, la arena se desliza
  11,5 s          apoyo suave de madera; la arena se asienta hasta 11,9 s
Cada sonido se genera una vez y se coloca igual en tres ciclos; se queda el central: las colas pasan al comienzo sin costura.
"""
import json, os, sys
import numpy as np
from scipy.io import wavfile

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.environ.get('LIB', '/home/user/juliancardona0516-del/lemo-opuscar')
sys.path.insert(0, os.path.join(LIB, 'core', 'audio')); sys.path.insert(0, HERE)
import sampler as S                                  # noqa: E402
from sfx import SR, add, bp, lp, hp, creak, whoosh   # noqa: E402
from render import RelojDeArena                      # noqa: E402  (mismo calendario que la imagen)

CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
T = float(CFG['DURACION_S']); n1 = int(round(T * SR))
R = RelojDeArena
rng = np.random.default_rng(3)
tt = lambda d: np.arange(int(round(d * SR))) / SR


def norm(x, p=1.0): m = np.abs(x).max(); return x * (p / m) if m > 0 else x


def periodic_noise(n, shape, seed):
    """Ruido de n muestras exactamente periódico (filtrado en frecuencia sobre un ciclo)."""
    r = np.random.default_rng(seed); X = np.fft.rfft(r.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR)
    return norm(np.fft.irfft(X * shape(f), n))


def room_tone():
    """Taller en silencio: aire grave, un leve zumbido de la calle, nada que cambie."""
    st = np.zeros((n1, 2))
    for c in range(2):
        air = periodic_noise(n1, lambda f: 1 / np.sqrt(np.maximum(f, 20)) * np.exp(-f / 2500), 40 + c)
        st[:, c] = air
    return st


def sand(d):
    """Arena fina cayendo sobre arena: granos sueltos (impulsos) + siseo; se vuelve más sorda al llenarse el bulbo."""
    n = int(d * SR); t = np.arange(n) / SR
    rate = 2600; imp = np.zeros(n); k = rng.random(n) < rate / SR
    imp[k] = rng.uniform(.3, 1, k.sum()) * rng.choice([-1, 1], k.sum())
    bright = bp(imp, 2500, 9500); dull = bp(imp, 900, 3500)
    mixk = np.clip(t / d, 0, 1)                                                  # al subir el montón, el golpe es más sordo
    grains = bright * (1 - .5 * mixk) + dull * .6 * mixk
    hiss = bp(rng.standard_normal(n), 3000, 8000) * .25
    flutter = 1 + .15 * np.sin(2 * np.pi * 3.1 * t) * np.sin(2 * np.pi * .37 * t)
    env = np.minimum(1, t / .25) * np.minimum(1, (d - t) / .35) * (1 - .35 * mixk)   # se acaba al vaciarse arriba
    return norm((grains + hiss) * flutter * env)


def burin(d=.55):
    """Buril empujado sobre cobre: raspado con chirrido irregular, un anillo de plancha y el golpecito al levantar."""
    n = int(d * SR); t = np.arange(n) / SR
    rasp = bp(rng.standard_normal(n), 1800, 6500)
    jit = lp(rng.standard_normal(n), 8) * 60                                     # el buril vibra de forma irregular
    chat = .55 + .45 * np.abs(np.sin(2 * np.pi * np.cumsum(38 + jit + 10 * np.sin(2 * np.pi * 1.3 * t)) / SR))
    sweep = np.sin(np.pi * t / d) ** .6
    x = rasp * chat * sweep
    f0 = rng.uniform(2600, 3400)
    ring = sum(a * np.sin(2 * np.pi * f0 * m * t + rng.random() * 6) for m, a in [(1, 1), (1.47, .5), (2.31, .25)]) * np.minimum(1, t / .05) * .05 * sweep
    tick = np.zeros(n + int(.08 * SR)); s = n
    tt_ = np.arange(int(.08 * SR)) / SR
    tick[s:] = (hp(rng.standard_normal(len(tt_)), 3000) * np.exp(-tt_ / .004) * .8 + np.sin(2 * np.pi * f0 * 1.9 * tt_) * np.exp(-tt_ / .03) * .3)
    out = np.zeros(len(tick)); out[:n] = x + ring; out += tick
    return norm(out)


def swarf():
    """Viruta que cae: un ping metálico diminuto."""
    t = tt(.15); f = rng.uniform(5000, 7500)
    return norm(np.sin(2 * np.pi * f * t) * np.exp(-t / .02) + hp(rng.standard_normal(len(t)), 5000) * np.exp(-t / .003) * .5)


def sand_shift(d):
    """La arena se desliza dentro del vidrio al voltearse."""
    n = int(d * SR); t = np.arange(n) / SR
    x = lp(bp(rng.standard_normal(n), 400, 4000), 3000) * np.sin(np.pi * t / d) ** 2
    return norm(x)


def wood_thump():
    t = tt(.4)
    body = np.sin(2 * np.pi * 140 * t * (1 - .15 * t)) * np.exp(-t / .05) + .5 * np.sin(2 * np.pi * 310 * t) * np.exp(-t / .025)
    knock = bp(rng.standard_normal(len(t)), 600, 3000) * np.exp(-t / .006)
    return norm(body + knock * .8)


def cues():
    ev = []   # (t, x, gain, pan)
    f0, f1 = R.T_FLOW0 * T, R.T_FLOW1 * T
    ev.append((f0, sand(f1 - f0 + .15), .55, .0))
    # buril: una línea de rayado cada vez que el montón sube ~24 px (el montón sube rápido al principio, despacio al final)
    reloj = R(); last = None; k = 0
    for i in range(0, 1001):
        ph = R.T_FLOW0 + (R.T_FLOW1 - R.T_FLOW0) * i / 1000
        h = reloj.h_for(reloj.full * (i / 1000)) if i else R.GLASS_H
        step = int((R.GLASS_H - h) // 24)
        if last is not None and step > last and ph * T < f1 - .5:
            d = rng.uniform(.45, .75)
            ev.append((ph * T, burin(d), .42 * rng.uniform(.8, 1), rng.uniform(-.35, .35)))
            if k % 2 == 1: ev.append((ph * T + d + .1, swarf(), .12, rng.uniform(-.5, .5)))
            k += 1
        last = step
    # volteo
    a, b = R.T_FLIP0 * T, R.T_FLIP1 * T
    ev.append((a - .05, creak(1.0), .30, -.2))
    ev.append((a + .1, whoosh(b - a - .1, 1.0), .16, .0))
    ev.append((a + .35, sand_shift(b - a - .2), .30, .15))
    ev.append((b, wood_thump(), .55, .0))
    ev.append((b + .02, sand(.48 * 1.0 + .1) * .5, .45, -.05))            # la arena se asienta
    return ev, k


def main():
    ev, nb = cues(); buf = np.zeros((n1 * 3, 2))
    for c in range(3):
        for t, x, g, pan in ev: add(buf, x, c * T + t, gain=g, pan=pan)
    buf = S.room(buf, size=.3, mix=.18)
    seg = buf[n1:2 * n1] + room_tone() * .025                                    # el tono de sala es periódico: no lleva reverb aparte
    seg = seg / np.abs(seg).max() * .5
    os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
    wavfile.write(os.path.join(HERE, 'build', 'efectos.wav'), SR, seg.astype(np.float32))
    print(f'✓ build/efectos.wav  {len(seg) / SR:.3f} s  {len(ev)} efectos ({nb} trazos de buril)')
    e = np.abs(seg[:2400]).mean(), np.abs(seg[-2400:]).mean()
    print(f'  nivel medio al abrir {e[0]:.4f} · al cerrar {e[1]:.4f}')


if __name__ == '__main__':
    main()
