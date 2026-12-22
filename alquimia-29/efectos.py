#!/usr/bin/env python3
"""Efectos de sonido del Short 29, loop exacto → build/efectos.wav (48 kHz, estéreo). Sin voz, sin música.

  · viento en la hierba: un soplo bajo y el siseo de las hojas de hierba, con las mismas ráfagas que mueven la
    hierba en la imagen (ruido periódico: el loop cierra igual que abre);
  · la tierra que se abre (0,8 s): un crujido granular de terrones con un golpe sordo; al final se cierra, más suave;
  · la gubia en la madera: un corte corto por cada rama que nace, al ritmo del crecimiento, más fino en las ramitas;
  · pájaros al amanecer: un coro lejano que crece con la luz y se apaga con ella; cerca, aleteos al llegar y al irse
    los tres pájaros, y piídos sueltos cuando están posados;
  · la semilla: cae del árbol con un soplo mínimo y toca la tierra con un toc (10,85 s);
  · las letras: el rodillo de tinta pasa sobre el gancho tallado (2,55 s), un rodar pegajoso y suave; el mismo
    rodar, muy bajo, cuando el árbol se vuelve a entintar.
Todo se genera en tres ciclos idénticos (mismo ruido en cada uno) y se queda el central.
"""
import json, math, os, sys
import numpy as np
from scipy.io import wavfile

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.environ.get('LIB', '/home/user/juliancardona0516-del/lemo-opuscar')
sys.path.insert(0, os.path.join(LIB, 'core', 'audio')); sys.path.insert(0, HERE)
import sampler as S                                  # noqa: E402
from sfx import SR, add, bp, lp, hp                  # noqa: E402
import linea as LN                                   # noqa: E402  (mismo reloj que la imagen)
import render as R                                   # noqa: E402  (el árbol: cuándo nace cada rama)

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


# ───────────── viento en la hierba ─────────────
def wind():
    t = np.arange(n1) / SR; st = np.zeros((n1, 2))
    for c in range(2):
        xg = (-300, 300)[c]                                   # izquierda / derecha de la hierba
        gust = .62 + .26 * np.sin(TAU * 2 * t / T - xg / 140 + .3) + .12 * np.sin(TAU * 5 * t / T - xg / 60 + 1.1)
        low = periodic_noise(n1, logband(220, .7), 11 + c)
        grass = periodic_noise(n1, logband(3400, .55), 21 + c)
        flick = periodic_noise(n1, logband(7000, .4), 31 + c) * (.5 + .5 * np.sin(TAU * 23 * t / T + c) ** 2)
        st[:, c] = low * .8 * gust + grass * .3 * gust ** 2 + flick * .06 * gust ** 3
    return st


# ───────────── la tierra ─────────────
def soil(d, seed, dens=320, thump=True):
    """Terrones que se rompen: granos cortos en medios y graves, densidad que sube y baja; un golpe sordo al comienzo."""
    r = np.random.default_rng(seed); t = tt(d); x = np.zeros(len(t))
    env = np.sin(np.pi * np.clip(t / d, 0, 1) ** .55) ** 1.3
    k = int(dens * d)
    for _ in range(k):
        t0 = r.uniform(0, d); i0 = int(t0 * SR); L = int(r.uniform(.003, .014) * SR)
        if i0 + L >= len(x): continue
        g = r.standard_normal(L) * np.exp(-np.arange(L) / (L / 3)) * r.uniform(.2, 1) * env[i0]
        x[i0:i0 + L] += g
    x = bp(x, 180, 3200) + .35 * hp(x, 3000)
    if thump:
        th = np.sin(TAU * 62 * t) * np.exp(-t / .07) * 1.6
        x = x / (np.abs(x).max() + 1e-9) + th
    return norm(fade_edges(x, .002, .05))


# ───────────── la gubia ─────────────
def gouge(d, seed, size=1.0):
    """Un corte de gubia en madera: entrada con un golpecito, raspado fibroso que sube y se suelta (la viruta)."""
    r = np.random.default_rng(seed); t = tt(d); u = t / d
    n = r.standard_normal(len(t))
    fib = 1 + .6 * np.sin(TAU * r.uniform(55, 90) * t + np.cumsum(r.standard_normal(len(t))) * .002)
    body = bp(n, 900 * size ** -.3, 5200) * fib * (u ** .25) * (1 - u) ** .6
    tick = bp(r.standard_normal(len(t)), 1800, 7000) * np.exp(-t / .004) * 1.4
    chip = np.zeros(len(t)); ic = int(len(t) * .82)
    chip[ic:] = bp(r.standard_normal(len(t) - ic), 2500, 8000) * np.exp(-np.arange(len(t) - ic) / (.006 * SR))
    return norm(fade_edges(body + tick + chip * .7, .001, .02))


# ───────────── los pájaros ─────────────
def flap(seed, size=.4):
    r = np.random.default_rng(seed); d = .05 + .05 * size
    x = r.standard_normal(int(d * SR)); tq = np.arange(len(x)) / len(x)
    env = np.sin(np.pi * tq ** .6) ** 1.6
    return norm(bp(x, 450, 2200) * env + bp(r.standard_normal(len(x)), 3000, 9000) * env ** 2 * .3)


def chirp(seed, lo=3200, hi=6000, notes=(2, 5)):
    """Un canto corto del amanecer: de dos a cuatro notas que suben y bajan, con un poco de trino."""
    r = np.random.default_rng(seed); out = []
    for k in range(int(r.integers(*notes))):
        d = r.uniform(.04, .11); t = tt(d); f0 = r.uniform(lo, hi); f1 = f0 * r.uniform(.72, 1.25)
        f = f0 + (f1 - f0) * t / d + r.uniform(0, 260) * np.sin(TAU * r.uniform(28, 60) * t)
        ph = TAU * np.cumsum(f) / SR
        out.append((np.sin(ph) + .18 * np.sin(2 * ph)) * np.sin(np.pi * t / d) ** 1.4)
        out.append(np.zeros(int(r.uniform(.025, .08) * SR)))
    return norm(np.concatenate(out))


def chorus():
    """Coro de pájaros lejanos: cantos al azar cuya densidad sigue a la luz (0 en los extremos: cierra igual)."""
    r = np.random.default_rng(909); x = np.zeros((n1, 2))
    t0 = 0.0
    while True:
        t0 += r.exponential(.09)
        if t0 >= T - .5: break
        lv = LN.light(t0)
        if r.uniform() > lv ** 1.2: continue
        c = chirp(int(r.integers(1e6)), 2600, 6800, (1, 4)) * r.uniform(.25, 1) * lv
        add(x, c, t0, gain=1.0, pan=r.uniform(-.85, .85))
    return x


# ───────────── semilla, rodillo ─────────────
def tock(seed):
    r = np.random.default_rng(seed); t = tt(.12)
    x = np.sin(TAU * 310 * t) * np.exp(-t / .012) + .5 * bp(r.standard_normal(len(t)), 900, 4000) * np.exp(-t / .005)
    return norm(fade_edges(x, .0005, .03))


def whoosh(d, seed):
    r = np.random.default_rng(seed); t = tt(d); u = t / d
    return norm(fade_edges(bp(r.standard_normal(len(t)), 700, 3500) * np.sin(np.pi * u) ** 2, .01, .05))


def brayer(d, seed):
    """Rodillo de tinta: rodar sordo y pegajoso (el tac-tac de la tinta que se despega), con aire de papel."""
    r = np.random.default_rng(seed); t = tt(d); u = t / d
    env = np.sin(np.pi * np.clip(u, 0, 1)) ** .8
    roll = lp(r.standard_normal(len(t)), 500) * (1 + .5 * np.sin(TAU * 31 * t))
    tack = np.zeros(len(t))
    for k in range(int(d * 70)):
        i0 = int(r.uniform(0, len(t) - 400)); L = int(r.uniform(.002, .006) * SR)
        tack[i0:i0 + L] += bp(r.standard_normal(L), 1200, 6000) * np.hanning(L) * r.uniform(.2, 1)
    air = bp(r.standard_normal(len(t)), 4000, 11000) * .15
    return norm(fade_edges((norm(roll) * .9 + norm(tack) * .55 + air) * env, .03, .1))


def main():
    buf = np.zeros((n3, 2)); far = np.zeros((n3, 2))
    air = wind()
    for c in range(3): buf[c * n1:(c + 1) * n1] += air * .06
    ch = chorus()
    for c in range(3): far[c * n1:(c + 1) * n1] += ch * .05
    tree = R.Tree()
    cuts = [(sg['t0'], sg['depth'], sg['p0'][0]) for sg in tree.segs if sg['depth'] <= 3]
    cuts.sort()
    for c in range(3):
        o = c * T
        # la tierra que se abre y se cierra
        a, b = LN.CRACK; add(buf, soil(b - a + .25, 5), o + a - .05, gain=.075, pan=-.05)
        a, b = LN.CRACK_CLOSE; add(buf, soil(b - a + .1, 6, 220, thump=False), o + a, gain=.07, pan=-.05)
        # la gubia: una rama, un corte
        for i, (t0, dep, x) in enumerate(cuts):
            add(buf, gouge(.16 - .025 * dep, 100 + i, 1 + dep * .4), o + t0 + .02, gain=.085 - .015 * dep,
                pan=max(-.8, min(.8, (x - 450) / 500)))
        # pájaros: aleteos al llegar y al irse
        for j, B in enumerate(LN.BIRDS):
            for (a, b), k in ((B['arrive'], 0), (B['leave'], 1)):
                tf = a; m = 0
                while tf < b - .05 * (1 - k):
                    fx = B['frm'][0] if k == 0 else B['to'][0]
                    u = (tf - a) / (b - a); x = fx + (500 - fx) * (1 - u) if k == 0 else 500 + (fx - 500) * u
                    add(buf, flap(200 + 20 * j + 7 * k + m), o + tf, gain=.03, pan=max(-.9, min(.9, (x - 500) / 600)))
                    tf += 1 / 11; m += 1
            if B['hop']: add(buf, flap(260 + j, .2), o + B['hop'], gain=.022, pan=.0)
        for i, tc in enumerate(LN.CHIRPS_NEAR):
            add(buf, hp(chirp(300 + i), 2200), o + tc, gain=.03, pan=(-.35, .3, -.15)[i % 3])
        # la semilla cae y toca la tierra
        f0, f1 = LN.SEED_FALL
        add(buf, whoosh(f1 - f0, 41), o + f0, gain=.012, pan=-.05)
        add(buf, tock(42), o + f1, gain=.05, pan=-.05)
        # el rodillo sobre el gancho (las letras) y, muy bajo, al volver a entintar el árbol
        b0, b1 = LN.BRAYER
        add(buf, brayer(b1 - b0 + .1, 77), o + b0 - .05, gain=.06, pan=0.)
        add(buf, brayer(1.3, 78), o + LN.RETRACT_T0, gain=.025, pan=-.05)
    far = np.stack([lp(far[:, 0], 7000, 2), lp(far[:, 1], 7000, 2)], 1)
    far = far * .5 + S.room(far, size=.8, mix=1.0) * .8                       # lejos, en la ladera
    mixb = buf + far
    wet = S.room(mixb, size=.35, mix=1.0)                                      # aire libre: poca sala
    seg = (mixb + wet * .08)[n1:2 * n1]
    seg = seg / np.abs(seg).max() * .5
    os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
    wavfile.write(os.path.join(HERE, 'build', 'efectos.wav'), SR, seg.astype(np.float32))
    print(f'✓ build/efectos.wav  {len(seg) / SR:.3f} s · tierra {LN.CRACK[0]} s (cierra {LN.CRACK_CLOSE[0]} s) · '
          f'{len(cuts)} cortes de gubia ({cuts[0][0]:.2f}–{cuts[-1][0]:.2f} s) · coro de pájaros con la luz · '
          f'{len(LN.CHIRPS_NEAR)} piídos cerca · semilla {LN.SEED_FALL[1]} s · rodillo del gancho {LN.BRAYER[0]} s · viento continuo')
    j = np.abs(seg[0] - seg[-1]).max(); dd = np.abs(np.diff(seg, axis=0)).mean()
    print(f'  salto en la costura del loop: {j:.4f} (diferencia típica entre muestras vecinas: {dd:.4f})')


if __name__ == '__main__':
    main()
