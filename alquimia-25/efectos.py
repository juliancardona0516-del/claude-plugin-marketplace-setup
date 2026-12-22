#!/usr/bin/env python3
"""Efectos de sonido del Short 25, loop exacto → build/efectos.wav (48 kHz, estéreo). Sin voz, sin música.

  · olas suaves: un lecho de mar continuo y tres olas que lamen la orilla de la colina (las mismas que se ven
    brillar en render.WAVES_T);
  · viento leve, con ráfagas que vuelven igual en cada ciclo;
  · grillos al anochecer: un grillo lejano suena todo el tiempo y el coro crece con la noche (render.sky_phase),
    así que el ambiente cierra igual que abre;
  · un destello suave (cristal, sin melodía) cuando «estrellas» se enciende con las estrellas del cielo.
Todo se genera en tres ciclos idénticos (mismo ruido en cada uno) y se queda el central: colas y reverberación
pasan del final al comienzo sin costura.
"""
import json, math, os, sys
import numpy as np
from scipy.io import wavfile

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.environ.get('LIB', '/home/user/juliancardona0516-del/lemo-opuscar')
sys.path.insert(0, os.path.join(LIB, 'core', 'audio')); sys.path.insert(0, HERE)
import sampler as S                                  # noqa: E402
from sfx import SR, add, bp, lp, hp                  # noqa: E402
import render as R                                   # noqa: E402  (mismo reloj que la imagen)

CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
T = float(CFG['DURACION_S']); n1 = int(round(T * SR)); n3 = 3 * n1
TAU = 2 * math.pi
tt = lambda d: np.arange(int(round(d * SR))) / SR


def norm(x, p=1.0): m = np.abs(x).max(); return x * (p / m) if m > 0 else x


def periodic_noise(n, shape, seed):
    r = np.random.default_rng(seed); X = np.fft.rfft(r.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR)
    return norm(np.fft.irfft(X * shape(f), n))


def logband(fc, wd): return lambda f: np.exp(-((np.log(np.maximum(f, 1) / fc)) / wd) ** 2)


# ───────────── mar ─────────────
def sea_bed():
    t = np.arange(n1) / SR; st = np.zeros((n1, 2))
    for c in range(2):
        x = periodic_noise(n1, logband(380, .9), 30 + c); hs = periodic_noise(n1, logband(2400, .55), 40 + c)
        sw = (.6 + .2 * np.sin(TAU * 5 * t / T + c) + .2 * np.sin(TAU * 9 * t / T + 1.3 + c))
        st[:, c] = x * sw + .18 * hs * sw ** 2
    return st


def wave_wash(seed):
    """Una ola pequeña que lame la orilla: sube, rompe suave, la espuma se retira."""
    r = np.random.default_rng(seed); t = tt(3.6)
    env = (1 - np.exp(-t / .45)) * np.exp(-np.maximum(t - .55, 0) / 1.1)
    body = lp(r.standard_normal(len(t)), 900) * env
    fizz = bp(r.standard_normal(len(t)), 1500, 7000) * env ** 1.5 * (.6 + .4 * np.exp(-np.maximum(t - .6, 0) / .5))
    return norm(body + .55 * fizz)


# ───────────── viento ─────────────
def wind():
    t = np.arange(n1) / SR; st = np.zeros((n1, 2))
    g = .55 + .25 * np.sin(TAU * 2 * t / T + .7) + .2 * np.sin(TAU * 3 * t / T + 2.2)
    for c in range(2):
        x = periodic_noise(n1, logband(560, .5), 50 + c); wh = periodic_noise(n1, lambda f: np.exp(-((f - 820) / 60) ** 2), 60 + c)
        st[:, c] = (x + .1 * wh * g) * g
    return st


# ───────────── grillos ─────────────
def chirp(f0, seed, pulses=3):
    r = np.random.default_rng(seed); out = np.zeros(int(.14 * SR))
    for k in range(pulses):
        d = .016 + .004 * r.uniform(); t = tt(d); f = f0 * (1 + .01 * r.normal())
        e = np.sin(np.pi * t / d) ** 2
        p = (np.sin(TAU * f * t) + .18 * np.sin(TAU * 2 * f * t)) * e * (1 - .12 * k)
        s = int(k * .026 * SR); out[s:s + len(p)] += p
    return out


CRICKETS = [  # (frecuencia, chirridos por ciclo, paneo, nivel, distancia: 0 cerca → 1 lejos, siempre?)
    (4650, 16, -.55, 1.0, .9, True), (4300, 20, .45, .8, .5, False), (4900, 14, -.15, .7, .3, False),
    (4450, 18, .75, .6, .7, False), (5050, 22, -.8, .5, .6, False)]


def crickets_track():
    buf = np.zeros((n3, 2))
    for j, (f0, k, pan, lvl, dist, always) in enumerate(CRICKETS):
        per = T / k; off = (j * .137) % per
        for c in range(3):
            for i in range(k):
                ts = c * T + off + i * per
                ph = R.sky_phase(ts % T)
                g = lvl * ((.35 + .25 * ph) if always else ss_(ph)) * (1 - .55 * dist)
                if g < 1e-3: continue
                x = chirp(f0, 1000 * j + i, 3 + (i % 2))
                if dist > .5: x = lp(x, 5200)
                add(buf, x, ts, gain=g * .16, pan=pan)
    return buf


def ss_(x): x = min(max((x - .15) / .7, 0), 1); return x * x * (3 - 2 * x)


# ───────────── «estrellas» se enciende ─────────────
def shimmer():
    """Destello de cristal: parciales inarmónicos que entran escalonados, sin melodía."""
    t = tt(2.6); out = np.zeros(len(t)); r = np.random.default_rng(5)
    for i, f in enumerate([2349, 3122, 3770, 4693, 5587, 6890]):
        s = int(i * .045 * SR); tl = t[:len(t) - s]
        e = (1 - np.exp(-tl / .05)) * np.exp(-tl / (1.1 - .1 * i)) * (1 + .15 * np.sin(TAU * (5 + i) * tl))
        out[s:] += np.sin(TAU * f * tl + r.uniform(0, TAU)) * e / (1 + .35 * i)
    air = bp(r.standard_normal(len(t)), 5000, 11000) * np.exp(-t / .5) * (1 - np.exp(-t / .03)) * .15
    return norm(out + air)


def shimmer_time():
    ts = np.arange(0, T, 1 / 240)
    k = np.array([R.keyword_night(x) for x in ts])
    return float(ts[np.argmax(k >= .5)])


def main():
    buf = np.zeros((n3, 2))
    bed, wd = sea_bed(), wind()
    for c in range(3): buf[c * n1:(c + 1) * n1] += bed * .14 + wd * .045
    for c in range(3):
        for i, w0 in enumerate(R.WAVES_T):
            add(buf, wave_wash(70 + i), c * T + w0 - .35, gain=.22, pan=.35)
    st = shimmer_time(); shm = shimmer()
    for c in range(3): add(buf, shm, c * T + st - .02, gain=.11, pan=-.25)
    cr = crickets_track()
    wet = S.room(buf + cr, size=.45, mix=1.0)
    seg = (buf + cr * .9) + wet * .22
    seg = seg[n1:2 * n1]
    seg = seg / np.abs(seg).max() * .5
    os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
    wavfile.write(os.path.join(HERE, 'build', 'efectos.wav'), SR, seg.astype(np.float32))
    print(f'✓ build/efectos.wav  {len(seg) / SR:.3f} s · olas en {R.WAVES_T} s · destello de «estrellas» en {st:.2f} s · '
          f'{len(CRICKETS)} grillos (el coro sigue a la noche) · viento')
    j = np.abs(seg[0] - seg[-1]).max(); print(f'  salto en la costura del loop: {j:.4f}')


if __name__ == '__main__':
    main()
