#!/usr/bin/env python3
"""Efectos de sonido sincronizados con la noche de velitas, loop exacto → build/efectos.wav (48 kHz, estéreo). Sin voz, sin música.
  todo el loop   grillos lejanos (pulsos de 4-5 kHz; cada grillo canta con un periodo que cabe entero en 12 s)
  todo el loop   aire de noche muy suave (ruido periódico) y el soplo de las velas
  todo el loop   chisporroteo de las velas: un chasquido por cada chispa que se ve (render.chispas()), más fuerte el farol del niño
  1,3 s          el fósforo se apaga: un soplo corto
  1,5–4,6 s      el farol se deshace en luciérnagas: destellos de glockenspiel y campanitas que suben
  1,6 · 6,0 · 7,4 · 8,6 s   el niño se levanta, alza la mano, la baja, se agacha: roce de ropa
  6,4 s          destello sincronizado de luciérnagas y estrellas: un acorde suave de campanitas
  9,55 s         enciende un fósforo nuevo: raspado + llama
  11,25 s        las luciérnagas vuelven a ser la llama: un "fuf" suave y un brillo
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
from render import EVENTOS, chispas, Lanterns, proj, hero_lit, W   # noqa: E402  (mismo calendario que la imagen)

CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
T = float(CFG['DURACION_S']); n1 = int(round(T * SR))
TAU = 2 * math.pi
tt = lambda d: np.arange(int(round(d * SR))) / SR


def norm(x, p=1.0): m = np.abs(x).max(); return x * (p / m) if m > 0 else x


def periodic_noise(n, shape, seed):
    r = np.random.default_rng(seed); X = np.fft.rfft(r.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR)
    return norm(np.fft.irfft(X * shape(f), n))


# ── lechos periódicos (exactamente un ciclo de 12 s) ──
def night_air():
    t = np.arange(n1) / SR; st = np.zeros((n1, 2))
    for c in range(2):
        low = periodic_noise(n1, lambda f: np.exp(-((np.log(np.maximum(f, 1) / 300)) / .9) ** 2), 60 + c)
        st[:, c] = low * (1 + .25 * np.sin(TAU * 2 * t / T + c))
    return st


def candle_breath():
    """El soplo de las llamas: ruido grave casi inaudible, más presente cuando el farol del niño está encendido."""
    t = np.arange(n1) / SR; on = np.array([1. if hero_lit(x) else .35 for x in t[::480]])
    on = np.interp(t, t[::480], on)
    st = np.zeros((n1, 2))
    for c in range(2):
        x = periodic_noise(n1, lambda f: np.exp(-((np.log(np.maximum(f, 1) / 520)) / .5) ** 2), 70 + c)
        st[:, c] = x * on * (1 + .2 * np.sin(TAU * 47 * t / T + c))
    return st


# ── sonidos sueltos ──
def cricket_chirp(f0, pulses, seed):
    r = np.random.default_rng(seed); pl, gap = .018, .032; n = int((pulses * (pl + gap) + .05) * SR); x = np.zeros(n)
    for k in range(pulses):
        s = int(k * (pl + gap) * SR); tp = np.arange(int(pl * SR)) / SR
        x[s:s + len(tp)] += np.sin(TAU * (f0 + r.normal(0, 15)) * tp) * np.sin(np.pi * tp / pl) ** 2 * (1 - .15 * k / pulses)
    return x


def crickets():
    out = []
    spec = [(4350, 20, 3, -.7, .06), (4720, 16, 4, .65, .05), (4100, 24, 2, -.2, .035), (4900, 15, 3, .3, .03), (4550, 12, 5, .9, .025)]
    for i, (f0, per_cycle, pulses, pan, g) in enumerate(spec):
        ch = lp(cricket_chirp(f0, pulses, 100 + i), 7000); off = (i * .137) % (T / per_cycle)
        for k in range(per_cycle):
            out.append((off + k * T / per_cycle, ch, g * (1 - .25 * (k % 3 == 2)), pan))
    return out


def crackle(seed, big=1.):
    """Chasquido de vela: un clic seco con una pizca de soplo."""
    r = np.random.default_rng(seed); n = int(.05 * SR); x = np.zeros(n)
    for _ in range(r.integers(1, 4)):
        s = int(r.uniform(0, .02) * SR); L = int(r.uniform(.0006, .0025) * SR)
        x[s:s + L] += r.uniform(-1, 1, L) * np.hanning(L) * r.uniform(.5, 1)
    x = bp(x, 1200, 8000) + bp(r.standard_normal(n), 400, 2500) * np.exp(-np.arange(n) / SR / .008) * .25 * big
    return norm(x)


def chisporroteo():
    out = []
    for i, (t, li, X, Z) in enumerate(chispas()):
        x, _ = proj(X, 0, Z, t); pan = float(np.clip((x / W) * 2 - 1, -.9, .9))
        g = (.22 if li == Lanterns.HERO else .55 / Z) * 1.0
        out.append((t, crackle(300 + i, 1.5 if li == Lanterns.HERO else 1.), g, pan))
    r = np.random.default_rng(7)                                                   # chasquidos menudos del farol del niño
    for k in range(40):
        t = r.uniform(0, T)
        if hero_lit(t): out.append((t, crackle(500 + k), .06, -.05))
    return out


def rustle(d, seed):
    r = np.random.default_rng(seed); t = tt(d)
    x = bp(r.standard_normal(len(t)), 500, 3800) * np.sin(np.pi * t / d) ** 1.6 * (1 + .4 * np.sin(TAU * 9 * t))
    return norm(lp(x, 3000))


def match_strike():
    r = np.random.default_rng(9); d = 1.4; n = int(d * SR); t = np.arange(n) / SR; x = np.zeros(n)
    sc = int(.11 * SR); g = r.standard_normal(sc) * (r.uniform(0, 1, sc) > .6)                 # raspado
    x[:sc] += bp(g, 1800, 7000) * np.hanning(sc) * 1.2
    ig = (t > .09) * np.exp(-np.maximum(t - .09, 0) / .07) * (1 - np.exp(-np.maximum(t - .09, 0) / .006))
    x += bp(r.standard_normal(n), 300, 3200) * ig * 1.3                                         # se prende la cabeza
    x += lp(r.standard_normal(n), 700) * (t > .12) * np.exp(-np.maximum(t - .12, 0) / .5) * .35  # llama
    return norm(x)


def blow_out():
    r = np.random.default_rng(10); t = tt(.5); x = bp(r.standard_normal(len(t)), 250, 1800) * np.sin(np.pi * t / .5) ** 2 * np.exp(-t / .25)
    return norm(x)


def ignite():
    r = np.random.default_rng(11); t = tt(1.2)
    x = lp(r.standard_normal(len(t)), 600) * (1 - np.exp(-t / .03)) * np.exp(-t / .35)
    return norm(x + .3 * bp(r.standard_normal(len(t)), 900, 3000) * np.exp(-t / .08))


def glints():
    """Destellos: notas sueltas de glockenspiel y campanitas (re mayor pentatónico) muy suaves."""
    E = EVENTOS; out = []; r = np.random.default_rng(12)
    notes = ['D6', 'E6', 'F#6', 'A6', 'B6', 'D7', 'E7']
    a, b = E['farol_se_deshace']
    for k in range(9):                                                             # suben: una escalera de destellos
        t = a + .15 + k * (b - a - .6) / 9 + r.uniform(-.05, .05)
        out.append((t, lp(S.note('glockenspiel', notes[min(k // 1, 6) if k < 7 else 6 - (k - 7)], .3, vel=.3), 7500), .09 - .004 * k, r.uniform(-.5, .5)))
    for k in range(6):                                                             # parpadeos del enjambre en el cielo
        t = 4.8 + k * .42 + r.uniform(-.1, .1)
        out.append((t, lp(S.note('glockenspiel', notes[r.integers(2, 7)], .25, vel=.22), 7000), .045, r.uniform(-.7, .7)))
    for j, p in enumerate(['D6', 'F#6', 'A6', 'D7']):                              # el destello sincronizado
        out.append((E['destello'] - .04 + j * .03, lp(S.note('hand_chimes', p, .9, vel=.4), 6000), .16 - .02 * j, -.3 + .2 * j))
    b0, b1 = E['bajan']
    for k in range(6):                                                             # bajan: destellos que descienden
        t = b0 + .6 + k * (b1 - b0 - 1.2) / 6
        out.append((t, lp(S.note('glockenspiel', notes[6 - k], .3, vel=.25), 7000), .06, r.uniform(-.4, .4)))
    for j, p in enumerate(['A5', 'D6']):                                           # se posan: la llama vuelve
        out.append((E['llama'] + .02 + j * .05, lp(S.note('hand_chimes', p, .8, vel=.38), 5500), .12, -.1))
    return out


def cues():
    E = EVENTOS; ev = crickets() + chisporroteo() + glints()
    ev.append((E['fosforo_se_apaga'], blow_out(), .07, -.05))
    ev.append((E['nino_se_levanta'][0], rustle(.9, 1), .06, .3))
    ev.append((E['nino_alza_la_mano'][0], rustle(.8, 2), .05, .3))
    ev.append((E['baja_la_mano'][0], rustle(.8, 3), .045, .3))
    ev.append((E['nino_se_agacha'][0], rustle(1.0, 4), .06, .3))
    ev.append((E['fosforo'] - .1, match_strike(), .20, .05))
    ev.append((E['llama'] - .03, ignite(), .16, -.05))
    return ev


def main():
    ev = cues(); buf = np.zeros((n1 * 3, 2))
    for c in range(3):
        for t, x, g, pan in ev: add(buf, x, c * T + t, gain=g, pan=pan)
    buf = S.room(buf, size=.6, mix=.22)
    seg = buf[n1:2 * n1] + night_air() * .012 + candle_breath() * .010
    seg = seg / np.abs(seg).max() * .5
    os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
    wavfile.write(os.path.join(HERE, 'build', 'efectos.wav'), SR, seg.astype(np.float32))
    print(f'✓ build/efectos.wav  {len(seg) / SR:.3f} s  {len(ev)} efectos + aire de noche y soplo de velas')
    j = np.abs(seg[0] - seg[-1]); print(f'  salto en la costura del loop: {j.max():.4f}')


if __name__ == '__main__':
    main()
