#!/usr/bin/env python3
"""Efectos de sonido del Short 38 → build/efectos.wav (48 kHz estéreo, 28 s exactos). Sin voz, sin música.

Solo lo que pide el guion:
  · crujido rítmico de la mecedora (escenas 1–3), sincronizado con rock(t) de render.py: un crujido en cada extremo;
  · risas suaves de los nietos en el patio (lejanas en la escena 1, en las atrapadas de la escena 2, tenues en la 3);
  · la cuerda del columpio y la risa de la niña en el recuerdo (escena 4), más lejanas y con eco;
  · a los 21,000 s TODO se corta: ceros exactos desde la muestra 1 008 000 hasta el final.

Todo se sintetiza aquí (fricción por impulsos + resonadores de madera; risas por síntesis aditiva de formantes).
"""
import json, os, sys
import numpy as np
from scipy.io import wavfile
from scipy.signal import lfilter

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.environ.get('LIB', '/home/user/juliancardona0516-del/lemo-opuscar')
sys.path.insert(0, LIB)
from core.audio.sfx import SR, bp, lp, hp, add          # noqa: E402
from core.audio.sampler import room                      # noqa: E402

CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
T = float(CFG['DURACION_S']); N = int(round(T * SR))
CUT_S = float(CFG['audio']['silencio_desde_s']); CUT = int(round(CUT_S * SR))      # 1 008 000
TAU = 2 * np.pi

# tiempos compartidos con render.py
ROCK_P = 2.4                                    # mecedora: extremos en 0,6 + 1,2·k s
SW_P = 2.8                                      # columpio del recuerdo: extremos en 14 + 1,4·k s
CATCH = [7.55, 10.10]                           # atrapadas del peluche en la escena 2 (6 + 1,55 / 6 + 4,10)


# ───────────────────────────── madera: fricción + resonadores ─────────────────────────────
def resonator(x, f, tau):
    r = np.exp(-1.0 / (tau * SR)); w = TAU * f / SR
    return lfilter([np.sin(w)], [1, -2 * r * np.cos(w), r * r], x)          # respuesta: senoide de amplitud 1 que decae


def friction(d, r0, r1, rng, jit=.25, shape=.7):
    """Tren de impulsos de 'pegar-deslizar': la frecuencia sube y baja con el esfuerzo (r0 → r1 → r0)."""
    n = int(d * SR); t = np.arange(n) / SR
    arc = np.sin(np.pi * t / d) ** shape
    rate = r0 + (r1 - r0) * arc
    rate *= 1 + jit * np.convolve(rng.standard_normal(n), np.ones(240) / 240, 'same') * 6
    ph = np.cumsum(np.maximum(rate, 5) / SR)
    k = np.where(np.diff(np.floor(ph)) > 0)[0]
    x = np.zeros(n); x[k] = arc[k] * (1 + .35 * rng.standard_normal(len(k)))
    return x, arc


def creak_wood(d, r0, r1, modes, seed, grit=.15):
    rng = np.random.default_rng(seed)
    x, arc = friction(d, r0, r1, rng)
    y = sum(g * resonator(x, f * (1 + .02 * rng.standard_normal()), tau) for f, tau, g in modes)
    y += grit * bp(rng.standard_normal(len(x)), 1500, 5000) * arc ** 2
    fade = np.minimum(1, np.minimum(np.arange(len(y)), len(y) - np.arange(len(y))) / (.004 * SR))
    y *= fade
    return y / (np.abs(y).max() + 1e-9)


CHAIR_BACK = [(340, .030, 1.0), (790, .022, .8), (1630, .016, .55), (2850, .010, .3)]
CHAIR_FWD = [(420, .028, .9), (1050, .020, .9), (2250, .012, .5), (3400, .008, .25)]


def chair_creak(k):
    """Extremo k de la mecedora: alterna atrás (más grave y largo) y adelante (más agudo y corto)."""
    if k % 2 == 0: return creak_wood(.34 + .03 * (k % 3), 28, 74, CHAIR_BACK, 100 + k, grit=.06)
    return creak_wood(.24 + .02 * (k % 4), 42, 112, CHAIR_FWD, 200 + k, grit=.05)


ROPE = [(210, .045, 1.0), (520, .03, .7), (1120, .02, .45), (2100, .012, .2)]


def rope_creak(k):
    """Cuerda que roza la rama: más grave, más larga y con fibra (ruido)."""
    rng = np.random.default_rng(300 + k)
    y = creak_wood(.46 + .04 * (k % 3), 16, 48, ROPE, 300 + k, grit=.05)
    n = len(y); t = np.arange(n) / SR
    fib = bp(rng.standard_normal(n), 700, 2600) * np.sin(np.pi * t / t[-1]) ** 1.5 * (.5 + .5 * np.sin(TAU * 31 * t) ** 2)
    y = y + .18 * fib / (np.abs(fib).max() + 1e-9)
    return y / (np.abs(y).max() + 1e-9)


# ───────────────────────────── risas de niño: síntesis aditiva de formantes ─────────────────────────────
VOWELS = {'a': [(1050, 140, 1.0), (1650, 170, .55), (3300, 260, .22)],
          'e': [(700, 120, 1.0), (2450, 200, .45), (3500, 260, .2)],
          'i': [(420, 100, .9), (2900, 220, .45), (3800, 280, .2)]}


def formant_gain(f, fm):
    return sum(a / (1 + ((f - F) / B) ** 2) for F, B, a in fm)


def laugh(n_syl, f0a, f0b, rate=5.2, syl=.13, breath=.35, vowel='a', seed=0, decay=.12):
    """Una tanda de risa 'ja-ja-ja': n sílabas; f0 baja de f0a a f0b; aspiración al inicio de cada sílaba."""
    rng = np.random.default_rng(seed)
    onsets = np.cumsum(np.r_[0, (1 / rate) * (1 + .12 * rng.standard_normal(n_syl - 1))])
    d = onsets[-1] + syl * 1.6 + .05; n = int(d * SR); t = np.arange(n) / SR
    f0 = np.full(n, f0b, float); amp = np.zeros(n); asp = np.zeros(n)
    for i, o in enumerate(onsets):
        L = syl * (1 + .15 * rng.standard_normal()); a0 = (1 - decay) ** i * (1 + .1 * rng.standard_normal())
        s = (t - o) / L; m = (s >= -.35) & (s <= 1.2)
        fi = f0a + (f0b - f0a) * i / max(1, n_syl - 1)
        f0[m] = fi * (1 + .06 * np.sin(np.pi * np.clip(s[m], 0, 1)) - .05 * np.clip(s[m], 0, 1))
        env = np.clip(s, 0, 1) ** .5 * np.clip(1.2 - s, 0, 1) ** 1.6
        amp += a0 * np.where((s >= 0) & (s <= 1.2), env, 0)
        h = np.exp(-((s + .12) / .12) ** 2)                                   # 'j' aspirada justo antes
        asp += a0 * h
    f0 *= 1 + .012 * rng.standard_normal(n).cumsum() / np.sqrt(np.arange(1, n + 1))   # jitter lento
    ph = np.cumsum(TAU * f0 / SR)
    fm = VOWELS[vowel]
    v = np.zeros(n)
    for k in range(1, int(5500 / f0.min()) + 1):
        fk = k * f0; g = formant_gain(fk, fm) * k ** -.7 * (fk < 6000)
        v += g * np.sin(k * ph + rng.uniform(0, TAU))
    v *= amp
    nz = rng.standard_normal(n)
    br = sum(a * bp(nz, max(150, F - B), F + B) for F, B, a in fm) + .3 * hp(nz, 3500)
    br = br / (np.abs(br).max() + 1e-9)
    y = v / (np.abs(v).max() + 1e-9) + breath * br * (amp * .5 + asp * 1.4)
    y = hp(y, 180)
    fade = np.minimum(1, np.minimum(np.arange(n), n - np.arange(n)) / (.01 * SR))
    return y * fade / (np.abs(y).max() + 1e-9)


def giggle(seed, f0=520):
    return laugh(4, f0, f0 * .9, rate=7.5, syl=.08, breath=.6, vowel='i', seed=seed, decay=.2)


# ───────────────────────────── distancia / espacio ─────────────────────────────
def place(x, dist=0.0, lpf=None):
    """Mono → aleja con paso bajo y algo de pre-retardo (sin reverb aquí; la reverb va por bus)."""
    if lpf: x = lp(x, lpf, 2)
    return x * (1 - .6 * dist)


def echo(st, delay=.27, fb=.32, n=3, lpf=2600):
    out = st.copy(); dly = int(delay * SR); tap = st.copy()
    for i in range(n):
        tap = np.vstack([np.zeros((dly, 2)), tap[:-dly]])
        tap = np.stack([lp(tap[:, 0], lpf), lp(tap[:, 1], lpf)], 1) * fb
        out += tap[:, ::-1] if i % 2 == 0 else tap                         # rebote alterno L/R
    return out


def main():
    dry = np.zeros((N, 2))        # mecedora + nietos (presente)
    patio = np.zeros((N, 2))      # nietos: bus con reverb de patio
    mem = np.zeros((N, 2))        # recuerdo: bus con reverb grande + eco
    log = []

    # 1 · mecedora, escenas 1–3 (0–14 s): extremos de rock(t) en 0,6 + 1,2·k
    k = 0
    while True:
        tk = .6 + 1.2 * k - .08                                             # el crujido arranca un poco antes del extremo
        if tk >= 14.0: break
        c = chair_creak(k)
        if tk < 6:            g, pan, x = .55, .22, c                                     # escena 1: cerca, a la derecha
        elif tk < 11:         g, pan, x = .16, .0, lp(c, 1600)                             # escena 2: contraplano, lejos
        else:                 g, pan, x = .85, .12, c                                      # escena 3: primer plano
        if 11 <= tk < 14:     g *= 1 - .35 * np.clip((tk - 12.0) / 2, 0, 1)                # se va lavando hacia el recuerdo
        add(dry, x, tk, g, pan); log.append(('mecedora', round(tk + .08, 2)))
        k += 1

    # 2 · nietos en el patio
    ev = [(2.3, laugh(5, 470, 400, seed=11), .22, -.35, 2400),                 # escena 1: lejanos, por el arco
          (4.7, giggle(12, 540), .16, -.25, 2400),
          (6.35, giggle(13, 560), .45, .45, 5000),                              # escena 2: la niña ríe al lanzar el niño
          (7.62, laugh(6, 480, 410, seed=14), .7, .48, 6000),                   # atrapa la niña (7,55 s)
          (8.55, giggle(15, 500), .4, -.5, 5000),                               # el niño
          (9.15, giggle(19, 510), .35, -.5, 5000),                               # el niño, al lanzar
          (10.17, laugh(6, 430, 370, rate=4.8, vowel='a', seed=16), .7, -.48, 6000),   # atrapa el niño (10,10 s)
          (10.75, giggle(17, 560), .35, .45, 5000),
          (11.6, laugh(4, 460, 400, seed=18), .2, -.2, 2000)]                   # escena 3: tenue, ella aún sonríe
    for at, x, g, pan, f in ev:
        add(patio, place(x, lpf=f), at, g, pan); log.append(('risa nietos', at))

    # 3 · recuerdo (escena 4, 14–21 s): cuerda en cada extremo + risa de la niña (lejos, en eco)
    j = 0
    while True:
        tk = 14.0 + 1.4 * j - .18
        if tk >= CUT_S: break
        add(mem, place(rope_creak(j), lpf=2400), tk, .5, .15 if j % 2 else -.1); log.append(('cuerda', round(tk + .18, 2)))
        j += 1
    gl = [(13.45, laugh(4, 500, 440, seed=21), .25),                            # entra en el lavado, como un recuerdo que llega
          (15.35, laugh(6, 520, 430, seed=22), .6),
          (17.0, giggle(23, 560), .35),
          (18.2, laugh(7, 510, 420, rate=5.0, seed=24), .62),
          (20.15, laugh(6, 530, 440, seed=25), .55)]                            # sigue riendo cuando todo se corta
    for at, x, g in gl:
        add(mem, place(x, lpf=3000), at, g, .05); log.append(('risa niña (recuerdo)', at))

    patio = room(patio, size=.28, mix=.22, predelay=.02, damp=.45, seed_=5).astype(np.float64)
    dry = room(dry, size=.18, mix=.12, predelay=.008, damp=.4, seed_=6).astype(np.float64)
    mem = echo(room(mem, size=.72, mix=.5, predelay=.04, damp=.65, seed_=7).astype(np.float64))
    out = dry + patio + mem

    # 4 · el corte: ceros exactos desde la muestra CUT. Un coseno de 2 ms que TERMINA en CUT evita el clic digital
    #     (inaudible como fundido: el corte se oye de golpe).
    nf = int(.002 * SR)
    out[CUT - nf:CUT] *= (0.5 + 0.5 * np.cos(np.pi * np.arange(1, nf + 1) / (nf + 1)))[:, None]
    out[CUT:] = 0.0
    out /= np.abs(out).max() / .7
    out[CUT:] = 0.0
    assert out.shape == (N, 2)

    os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
    wavfile.write(os.path.join(HERE, 'build', 'efectos.wav'), SR, out.astype(np.float32))
    nz = np.where(np.abs(out).max(1) > 0)[0]
    info = dict(muestras=N, duracion_s=N / SR, corte_muestra=CUT, corte_s=CUT / SR,
                ultima_muestra_no_cero=int(nz[-1]), ceros_desde=int(nz[-1]) + 1, eventos=log)
    json.dump(info, open(os.path.join(HERE, 'build', 'efectos.json'), 'w'), indent=1, ensure_ascii=False)
    print(f'✓ build/efectos.wav  {N} muestras  · último no-cero {nz[-1]} → silencio desde {nz[-1] + 1} '
          f'({(nz[-1] + 1) / SR:.6f} s) · {len(log)} eventos')


if __name__ == '__main__':
    main()
