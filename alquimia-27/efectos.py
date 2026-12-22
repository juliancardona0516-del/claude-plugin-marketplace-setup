#!/usr/bin/env python3
"""Efectos de sonido del Short 27, loop exacto → build/efectos.wav (48 kHz, estéreo). Sin voz, sin música.

  · aire de la noche: un soplo muy bajo y continuo (ruido periódico: cierra igual que abre);
  · una campanita por cada silla que se llena de luz (render.CHAIR_T / CHAIR_ORDER): campana pequeña de parciales
    inarmónicos con un cascabeleo breve, cada una a su altura y en su lugar de la mesa (sin melodía);
  · la familia, lejos y tras el vidrio: un murmullo de voces y risas (síntesis de formantes, sin palabras), que
    crece con las sillas ocupadas y se apaga con la aguada; no hay voces al principio ni al final del ciclo;
  · «quién» se aviva con la mesa completa: un brillo suave, apenas un roce de campanas;
  · pincel húmedo sobre papel: la aguada que sube y borra (un barrido largo y mojado), una pincelada por cada
    banda del repintado (render.STROKES, con su sentido de izquierda a derecha o al revés) y la aguada que florece
    en el interior; al final, unos destellos mínimos cuando las luces se vuelven a encender.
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


def fade_edges(x, a=.005, b=.02):
    n = len(x); i = np.arange(n)
    return x * np.minimum(1, i / max(1, a * SR)) * np.minimum(1, (n - i) / max(1, b * SR))


# ───────────── el aire de la noche ─────────────
def night_air():
    t = np.arange(n1) / SR; st = np.zeros((n1, 2))
    sw = .8 + .12 * np.sin(TAU * 2 * t / T + .3) + .08 * np.sin(TAU * 3 * t / T + 2.1)
    for c in range(2):
        st[:, c] = periodic_noise(n1, lambda f: logband(380, .8)(f) + .35 * logband(1400, .6)(f), 7 + c) * sw
    return st


# ───────────── campanitas ─────────────
BELL = [(1.0, 1.0, .9), (2.76, .45, .45), (5.40, .25, .25), (8.93, .12, .14), (1.003, .6, .9)]


def bell(f0, seed, d=2.4):
    """Campana pequeña: parciales inarmónicos que decaen a distinto ritmo, golpe metálico y un leve cascabeleo."""
    r = np.random.default_rng(seed); t = tt(d); x = np.zeros(len(t))
    for ratio, a, tau in BELL:
        f = f0 * ratio * (1 + .002 * r.standard_normal())
        x += a * np.sin(TAU * f * t + r.uniform(0, TAU)) * np.exp(-t / (tau * 1.4))
    strike = bp(r.standard_normal(len(t)), 3000, 9000) * np.exp(-t / .004) * .5
    jingle = np.zeros(len(t))
    for k in range(5):                                       # tres o cuatro golpecitos de cascabel, rápidos y bajos
        t0 = .05 + .045 * k + .01 * r.standard_normal()
        if t0 < 0: continue
        m = t >= t0; u = t[m] - t0
        jingle[m] += (.5 ** k) * np.sin(TAU * f0 * 1.52 * u) * np.exp(-u / .03)
    y = x + strike + .35 * jingle
    return norm(fade_edges(hp(y, 400), .001, .05))


CHAIR_F = [2350., 2790., 2093., 3136., 2637., 1976.]            # una altura por silla (por su lugar en la mesa)
CHAIR_PAN = [-.05, .05, .15, .25, .35, .45]                       # la ventana está a la derecha del cuadro


# ───────────── la familia: murmullo y risas tras el vidrio ─────────────
ADULT = {'a': [(730, 90, 1.0), (1090, 110, .5), (2440, 170, .2)],
         'e': [(530, 80, 1.0), (1840, 120, .45), (2480, 170, .2)],
         'o': [(570, 80, 1.0), (840, 90, .6), (2410, 170, .15)],
         'i': [(300, 60, .9), (2290, 140, .4), (3010, 200, .18)]}


def fgain(f, fm): return sum(a / (1 + ((f - F) / B) ** 2) for F, B, a in fm)


def voiced(f0, amp, vowels_t, seed):
    """Fuente sonora con formantes que cambian de vocal por tramos (f0 y amp: curvas por muestra)."""
    r = np.random.default_rng(seed); n = len(f0); ph = np.cumsum(TAU * f0 / SR); y = np.zeros(n)
    for k in range(1, int(3600 / max(f0.min(), 60)) + 1):
        fk = k * f0
        g = np.zeros(n)
        for (i0, i1, v) in vowels_t: g[i0:i1] = fgain(fk[i0:i1], ADULT[v])
        g = np.convolve(g, np.ones(480) / 480, 'same') * k ** -.6 * (fk < 4000)
        y += g * np.sin(k * ph + r.uniform(0, TAU))
    return y * amp


def speech(d, f0m, seed):
    """Un hablante a lo lejos: sílabas con entonación, sin palabras."""
    r = np.random.default_rng(seed); n = int(d * SR); t = np.arange(n) / SR
    f0 = np.full(n, f0m); amp = np.zeros(n); vt = []; x = r.uniform(0, .2)
    while x < d - .2:
        L = r.uniform(.09, .22); v = r.choice(list(ADULT)); i0, i1 = int(x * SR), int(min(x + L, d) * SR)
        s = (t[i0:i1] - x) / L
        amp[i0:i1] += np.sin(np.pi * np.clip(s, 0, 1)) ** .7 * r.uniform(.6, 1)
        f0[i0:i1] = f0m * (1 + .12 * math.sin(x * 2.3 + seed) + .06 * (1 - s))
        vt.append((i0, i1, v)); x += L + (r.uniform(.02, .07) if r.uniform() < .82 else r.uniform(.25, .5))
    y = voiced(f0, amp, vt, seed)
    br = bp(r.standard_normal(n), 400, 3000) * amp * .06
    return norm(fade_edges(y + br, .02, .05))


def laugh(n_syl, f0a, f0b, rate=5.0, syl=.12, breath=.4, vowel='a', seed=0, decay=.13):
    """Una risa 'ja-ja-ja' de adulto (o de niño, con f0 alto): sílabas aspiradas con f0 que baja."""
    r = np.random.default_rng(seed)
    on = np.cumsum(np.r_[0, (1 / rate) * (1 + .12 * r.standard_normal(n_syl - 1))])
    d = on[-1] + syl * 1.6 + .05; n = int(d * SR); t = np.arange(n) / SR
    f0 = np.full(n, f0b, float); amp = np.zeros(n); asp = np.zeros(n)
    for i, o in enumerate(on):
        L = syl * (1 + .15 * r.standard_normal()); a0 = (1 - decay) ** i
        s = (t - o) / L; m = (s >= -.35) & (s <= 1.2)
        fi = f0a + (f0b - f0a) * i / max(1, n_syl - 1)
        f0[m] = fi * (1 + .05 * np.sin(np.pi * np.clip(s[m], 0, 1)))
        amp += a0 * np.where((s >= 0) & (s <= 1.2), np.clip(s, 0, 1) ** .5 * np.clip(1.2 - s, 0, 1) ** 1.6, 0)
        asp += a0 * np.exp(-((s + .12) / .12) ** 2)
    y = voiced(f0, amp, [(0, n, vowel)], seed)
    nz = r.standard_normal(n); bz = bp(nz, 500, 3500)
    y = norm(y) + breath * norm(bz) * (amp * .4 + asp * 1.3)
    return norm(fade_edges(hp(y, 120), .01, .03))


def through_glass(x, f=1150): return lp(lp(x, f, 2), f * 1.6, 2)


# ───────────── pincel húmedo sobre papel ─────────────
def brush(d, seed, wet=.6, f_lo=900, f_hi=6500, grain=.5):
    """Una pincelada: soplo de fibras sobre el grano del papel, con algo de agua (graves húmedos)."""
    r = np.random.default_rng(seed); t = tt(d); n = len(t); u = t / d
    env = np.sin(np.pi * np.clip(u, 0, 1)) ** .8 * (1 - .4 * u)
    nz = r.standard_normal(n)
    hiss = bp(nz, f_lo, f_hi)
    gr = np.abs(bp(r.standard_normal(n), 30, 160)); gr = gr / (gr.max() + 1e-9)    # el diente del papel: rugosidad
    hiss = hiss * (1 - grain + grain * gr * 2)
    water = lp(bp(r.standard_normal(n), 120, 700), 500) * (np.sin(TAU * r.uniform(5, 9) * t) * .3 + .7)
    y = norm(hiss) * env + wet * norm(water) * env ** 1.5
    return norm(fade_edges(y, .01, .04))


def wash_long(d, seed):
    """La aguada que sube y borra: un barrido mojado, largo, que se abre y se cierra."""
    r = np.random.default_rng(seed); t = tt(d); u = t / d
    env = np.clip(u / .12, 0, 1) ** 1.5 * (1 - np.clip((u - .7) / .3, 0, 1)) ** 1.5
    x = np.zeros(len(t))
    for lo, hi, a in ((150, 700, .8), (700, 2500, .55), (2500, 7000, .25)):
        x += a * norm(bp(r.standard_normal(len(t)), lo, hi))
    trickle = np.zeros(len(t))
    for k in range(26):                                      # gotitas de agua que se juntan en el borde
        t0 = r.uniform(.05, d - .1); m = t >= t0; v = t[m] - t0; f = r.uniform(900, 1900)
        trickle[m] += np.sin(TAU * f * v * (1 + 1.5 * v)) * np.exp(-v / .012) * r.uniform(.3, 1)
    return norm(fade_edges(x * env * (.85 + .15 * np.sin(TAU * 3 * t)) + .18 * trickle * env, .02, .08))


def sparkle(seed):
    r = np.random.default_rng(seed); t = tt(.35); f = r.uniform(4200, 6800)
    return norm(np.sin(TAU * f * t) * np.exp(-t / .05) + .4 * np.sin(TAU * f * 1.5 * t) * np.exp(-t / .03))


def main():
    buf = np.zeros((n3, 2)); fam = np.zeros((n3, 2))
    air = night_air()
    for c in range(3): buf[c * n1:(c + 1) * n1] += air * .05
    nbells = 0; nlaugh = 0
    for c in range(3):
        o = c * T
        # campanitas: una por silla
        for k, ci in enumerate(R.CHAIR_ORDER):
            add(buf, bell(CHAIR_F[ci], 40 + ci), o + R.CHAIR_T[k] + .05, gain=.085, pan=CHAIR_PAN[ci]); nbells += c == 0
        # «quién» se aviva
        sh = sum(bell(f, 90 + i, 2.0) * a for i, (f, a) in enumerate(((3520., .5), (4186., .35), (2637., .4))))
        add(buf, lp(norm(sh), 7000) * np.r_[np.linspace(0, 1, int(.12 * SR)), np.ones(len(sh) - int(.12 * SR))],
            o + R.KEY_T, gain=.035, pan=-.25)
        # la familia: murmullo (cada voz entra con su silla) y risas
        r = np.random.default_rng(5)
        f0s = [118, 205, 165, 230, 140, 260]
        for k, ci in enumerate(R.CHAIR_ORDER):
            t0 = R.CHAIR_T[k] + .35; d = R.ERASE[0] + .5 - t0
            v = speech(d, f0s[k], 300 + k)
            e = np.minimum(1, np.arange(len(v)) / (.5 * SR)) * np.clip((len(v) - np.arange(len(v))) / (.9 * SR), 0, 1)
            add(fam, v * e, o + t0, gain=.055, pan=CHAIR_PAN[ci] * .8)
        LAUGHS = [(2.35, [(1, 6, 260, 210, 'a')]), (3.70, [(2, 5, 150, 120, 'a'), (3, 4, 300, 250, 'e')]),
                  (5.30, [(4, 7, 230, 180, 'a'), (5, 6, 140, 110, 'o'), (6, 5, 290, 240, 'e'), (7, 6, 420, 380, 'i')]),
                  (6.55, [(8, 5, 210, 170, 'a')]), (7.35, [(9, 6, 160, 120, 'o'), (10, 4, 270, 230, 'a')])]
        for t0, group in LAUGHS:
            for j, (sd, ns, fa, fb, v) in enumerate(group):
                x = laugh(ns, fa, fb, rate=4.8 + .6 * j, vowel=v, seed=700 + sd, decay=.12)
                add(fam, x, o + t0 + .07 * j, gain=.08 * (1.0 if fa < 400 else .7), pan=.1 + .12 * j); nlaugh += c == 0
        # pincel húmedo: la aguada que borra, las pinceladas del repintado, la aguada del interior
        add(buf, wash_long(R.ERASE[1] - R.ERASE[0] + .25, 11), o + R.ERASE[0] - .05, gain=.20, pan=0.)
        for i, (ln, t0, du, y0, y1, x0, x1, d) in enumerate(R.STROKES):
            b = brush(du + .06, 200 + i, wet=.5 if ln in ('cielo', 'montanas') else .35)
            pan = np.linspace(-.6, .6, len(b)) * d * ((x1 - x0) / R.W) + ((x0 + x1) / R.W - 1) * .6
            st = np.stack([b * np.sqrt(.5 * (1 - pan)), b * np.sqrt(.5 * (1 + pan))], 1)
            i0 = int(round((o + t0) * SR)); buf[i0:i0 + len(st)] += st * .11
        add(buf, brush(R.INT_PAINT[1] - R.INT_PAINT[0] + .1, 260, wet=.9, f_lo=500, f_hi=3500, grain=.2),
            o + R.INT_PAINT[0], gain=.10, pan=.3)
        rr = np.random.default_rng(9)
        for k in range(9):
            add(buf, sparkle(500 + k), o + R.LIGHT_POP[0] + (R.LIGHT_POP[1] - R.LIGHT_POP[0]) * k / 8 + .01 * rr.standard_normal(),
                gain=.010, pan=float(rr.uniform(-.6, .6)))
    fam = np.stack([through_glass(fam[:, 0]), through_glass(fam[:, 1])], 1)
    fam = fam + S.room(fam, size=.25, mix=1.0) * .35                # una sala pequeña, detrás de la ventana
    mixb = buf + fam
    wet = S.room(mixb, size=.55, mix=1.0)                          # la plaza de noche
    seg = (mixb + wet * .14)[n1:2 * n1]
    seg = seg / np.abs(seg).max() * .5
    os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
    wavfile.write(os.path.join(HERE, 'build', 'efectos.wav'), SR, seg.astype(np.float32))
    print(f'✓ build/efectos.wav  {len(seg) / SR:.3f} s · {nbells} campanitas · {nlaugh} risas · {len(R.STROKES)} pinceladas · '
          f'aguada {R.ERASE[0]}–{R.ERASE[1]} s · aire de noche continuo')
    j = np.abs(seg[0] - seg[-1]).max(); dd = np.abs(np.diff(seg, axis=0)).mean()
    print(f'  salto en la costura del loop: {j:.4f} (diferencia típica entre muestras vecinas: {dd:.4f})')
    fam_seg = (fam[n1:2 * n1] ** 2).sum(1)
    for a, b in ((0, 1.0), (9.6, 12)):
        rms = math.sqrt(fam_seg[int(a * SR):int(b * SR)].mean()) / (np.abs(mixb).max() + 1e-9)
        print(f'  familia entre {a} y {b} s: {20 * math.log10(rms + 1e-12):.1f} dB (relativo)')


if __name__ == '__main__':
    main()
