#!/usr/bin/env python3
"""Efectos de sonido sincronizados con el taller, loop exacto → build/efectos.wav (48 kHz, estéreo).
Sin voz, sin música.
  todo el loop   la vela: chisporroteo suave y el soplo de la llama (periódicos)
  0,3–1,4 s      una banda de luz de oro recorre la filacteria (las letras ya se leen): pluma que raspa el pergamino
                 y un brillo leve de campanita
  engranaje      se estremece (crujido de hierro oxidado), arranca rechinando mientras el óxido salta, gira con un
                 clic metálico por diente (engranaje y piñón) y frena hasta pararse en su sitio
  óxido          las escamas caen sobre la mesa (granitos); al volver, un crepitar muy leve
  anillos        el oro se enciende: dos campanitas (glockenspiel y hand chimes, Versilian CC0)
  cuerda         roce de la cuerda en las poleas mientras gira
  alas           crujido de madera y tela al desplegarse y al plegarse; un soplo en cada aleteo
  palomas        aleteo que cruza de izquierda a derecha
Los lechos son periódicos; los golpes se colocan igual en tres ciclos y se queda el central.
"""
import json, math, os, sys
import numpy as np
from scipy.io import wavfile
from scipy.ndimage import gaussian_filter1d

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.environ.get('LIB', '/home/user/juliancardona0516-del/lemo-opuscar')
sys.path.insert(0, os.path.join(LIB, 'core', 'audio')); sys.path.insert(0, HERE)
import sampler as S                                  # noqa: E402
from sfx import SR, add, bp, lp, hp                  # noqa: E402
from render import (EVENTOS, W, DUR, TAU0, GEAR_C, FLAME_C, FLAKES, gear_angle, gear_speed, rust_cov, dove_path,   # noqa: E402
                    WINGS, FLAP, FLAP_P, DOVES, vt)

CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
T = float(CFG['DURACION_S']); n1 = int(round(T * SR)); TAU = 2 * math.pi
tt = lambda d: np.arange(int(round(d * SR))) / SR
pan_of = lambda x: float(np.clip((x - W / 2) / (W / 2), -1, 1)) * .75
tau_of = lambda t: (t + TAU0) % DUR


def norm(x, p=1.0): m = np.abs(x).max(); return x * (p / m) if m > 0 else x


def periodic_noise(n, shape, seed):
    r = np.random.default_rng(seed); X = np.fft.rfft(r.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR)
    return norm(np.fft.irfft(X * shape(f), n))


def lognorm(fc, w): return lambda f: np.exp(-((np.log(np.maximum(f, 1) / fc)) / w) ** 2)


def track(fn, rate=480):
    K = int(T * rate); ts = np.arange(K) / rate; v = np.array([fn(t) for t in ts]); ta = np.arange(n1) / SR
    return np.interp(ta, np.append(ts, T), np.append(v, v[0]))


# ── lechos periódicos ──
def candle():
    """Chisporroteo de la vela y el soplo de la llama."""
    st = np.zeros((n1, 2)); r = np.random.default_rng(3)
    breath = periodic_noise(n1, lognorm(400, .7), 4) * .5
    cr = np.zeros(n1); hit = r.uniform(0, 1, n1) < 5 / SR
    for s in np.flatnonzero(hit):
        k = min(int(r.uniform(.002, .006) * SR), n1 - s); cr[s:s + k] += r.uniform(.3, 1) * r.standard_normal(k) * np.exp(-np.arange(k) / (k / 3))
    cr = bp(cr, 1500, 9000)
    mono = breath + cr * 1.4; p = pan_of(FLAME_C[0])
    st[:, 0], st[:, 1] = mono * (1 - p) * .7, mono * (1 + p) * .7
    return st


def rope():
    """Roce de la cuerda: ruido que sigue a la velocidad del engranaje."""
    v = track(lambda t: gear_speed(tau_of(t)))
    x = periodic_noise(n1, lognorm(900, .6), 11) * .6 + periodic_noise(n1, lognorm(2600, .4), 12) * .3
    st = np.zeros((n1, 2)); st[:, 0] = x * v * .35; st[:, 1] = x * v * .7
    return st


def grind():
    """El engranaje rechina mientras gira con óxido: chirrido áspero que sigue a la velocidad y al óxido."""
    v = track(lambda t: gear_speed(tau_of(t))); rc = track(lambda t: rust_cov(tau_of(t)))
    amt = gaussian_filter1d(v * rc ** 1.5, 200, mode='wrap')
    t = np.arange(n1) / SR; ph = TAU * np.cumsum(380 + 160 * v + 40 * np.sin(TAU * 3 * t)) / SR
    sq = np.tanh(3 * np.sin(ph)) * (.5 + .5 * periodic_noise(n1, lognorm(30, .8), 13))
    sq = bp(sq, 600, 4000) + periodic_noise(n1, lognorm(2200, .5), 14) * .6
    mono = sq * amt; p = pan_of(GEAR_C[0])
    return np.stack([mono * (1 - p), mono * (1 + p)], 1) * .5


# ── golpes ──
def tick(seed, bright=1.0):
    """Clic metálico de un diente (hierro / oro): impulso + dos resonancias breves."""
    r = np.random.default_rng(seed); t = tt(.05)
    x = hp(r.standard_normal(len(t)), 2000) * np.exp(-t / .0025)
    for f, a in [(2900 * bright, .5), (5200 * bright, .3), (1300, .2)]: x += a * np.sin(TAU * f * r.uniform(.97, 1.03) * t) * np.exp(-t / .012)
    return x


def creak(d, seed, f0=180):
    """Crujido de madera/hierro: fricción a impulsos (stick-slip)."""
    r = np.random.default_rng(seed); n = int(d * SR); x = np.zeros(n); pos = 0
    while pos < n - 200:
        per = int(SR / (f0 * r.uniform(.8, 1.25))); k = min(int(.004 * SR), n - pos)
        x[pos:pos + k] += r.uniform(.4, 1) * np.exp(-np.arange(k) / (k / 4)); pos += per
    x = bp(x, 300, 3500)
    env = np.sin(np.pi * np.arange(n) / n) ** .7 * (.6 + .4 * np.sin(TAU * 3 * np.arange(n) / n + seed))
    return x * env


def cloth(d, seed):
    """Tela que se tensa: soplo que sube y baja."""
    r = np.random.default_rng(seed); t = tt(d)
    return bp(r.standard_normal(len(t)), 400, 2500) * np.sin(np.pi * t / d) ** 1.5


def whoosh(seed, d=.45):
    r = np.random.default_rng(seed); t = tt(d); w = r.standard_normal(len(t)); out = np.zeros(len(t))
    for k in range(6):
        a, b = int(k * len(t) / 6), int((k + 1) * len(t) / 6); fc = 500 + 900 * math.sin(math.pi * (k + .5) / 6)
        out[a:b] = bp(w, fc * .6, fc * 1.6)[a:b]
    return out * np.sin(np.pi * t / d) ** 2


def flutter(seed, d=.7):
    """Aleteo de paloma: ráfaga de batidos rápidos."""
    r = np.random.default_rng(seed); t = tt(d); x = np.zeros(len(t))
    for k in range(int(d * 11)):
        s = int((k / 11 + r.uniform(0, .01)) * SR); m = int(.05 * SR)
        if s + m > len(t): break
        x[s:s + m] += bp(r.standard_normal(m), 700, 4000) * np.sin(np.pi * np.arange(m) / m) ** 2 * r.uniform(.6, 1)
    return x * np.sin(np.pi * t / d) ** .6


def grit(seed):
    """Escama de óxido que cae en la madera."""
    r = np.random.default_rng(seed); t = tt(.03)
    return hp(r.standard_normal(len(t)), 2500) * np.exp(-t / .004) + .4 * np.sin(TAU * r.uniform(1800, 3200) * t) * np.exp(-t / .006)


def quill(d, seed):
    """Pluma que raspa el pergamino: trazos con chasquidos de fibra."""
    r = np.random.default_rng(seed); n = int(d * SR); x = np.zeros(n); pos = 0
    hiss = bp(r.standard_normal(n), 3000, 9000); env = np.zeros(n)
    while pos < n:
        L = int(r.uniform(.08, .2) * SR); g = int(r.uniform(.02, .06) * SR)
        e = np.sin(np.pi * np.arange(min(L, n - pos)) / L) ** .8; env[pos:pos + len(e)] = e * r.uniform(.6, 1); pos += L + g
    ticks = np.zeros(n); h = r.uniform(0, 1, n) < 220 / SR; ticks[h] = r.uniform(-1, 1, h.sum())
    return (hiss * .6 + hp(ticks, 3000) * 1.2) * env * np.sin(np.pi * np.arange(n) / n) ** .5


def cues():
    E = EVENTOS; ev = []
    a, b = E['brillo_letras']
    ev.append((a, quill(b - a + .1, 20), .05, -.25))
    for k, m in enumerate([88, 91, 95]): ev.append((a + .2 + k * .35, S.note('glockenspiel', m, 1.0, 25), .010, -.5 + .4 * k))
    # dientes: un clic cada vez que pasa un diente (12 por vuelta del engranaje; el piñón suena igual, más agudo)
    K = 4800; ts = np.arange(K) / K * DUR; ang = np.array([gear_angle(tau_of(t)) for t in ts])
    teeth = np.floor(ang / (TAU / 12)); idx = np.flatnonzero(np.diff(teeth) != 0)
    for j, i in enumerate(idx):
        t = ts[i + 1]; tau = tau_of(t); rc = rust_cov(tau); v = gear_speed(tau)
        g = .05 * (.35 + .65 * v)
        ev.append((t, tick(100 + j % 17, .7 if rc > .5 else 1.0), g * (1 - .5 * rc), pan_of(GEAR_C[0] + 100)))
        ev.append((t + .012, tick(200 + j % 13, 1.3), g * .6 * (1 - .5 * rc), pan_of(GEAR_C[0] + 200)))
    ev.append((E['estremece'], creak(.35, 1, 120), .08, pan_of(GEAR_C[0])))
    ev.append((E['arranca'], creak(1.6, 2, 150), .06, pan_of(GEAR_C[0])))
    ev.append((E['para'] - .5, creak(.6, 3, 110), .05, pan_of(GEAR_C[0])))
    for k, (t0, rr, aa, vx, sz, sp) in enumerate(FLAKES):                 # escamas: caen y tocan la mesa
        a2 = aa + gear_angle(t0); y0 = GEAR_C[1] + rr * math.sin(a2); land = math.sqrt(max(1850 - y0, 0) / 600)
        ev.append((vt(t0 + land), grit(300 + k), .03 * sz / 7, pan_of(GEAR_C[0] + rr * math.cos(a2))))
    r0, r1 = E['oxido_vuelve']; ev.append((r0, creak(r1 - r0 if r1 > r0 else r1 - r0 + DUR, 4, 60) * .5, .025, pan_of(GEAR_C[0])))
    for k, t0 in enumerate(E['anillos']):                                 # el oro se enciende: campanitas
        ev.append((t0, S.note('glockenspiel', 91 + 4 * k, 1.6, 40), .05, pan_of(GEAR_C[0])))
        ev.append((t0 + .02, S.note('hand_chimes', 84 + 3 * k, 2.2, 45), .05, pan_of(GEAR_C[0])))
    for (k0, k1), sd in [(E['alas_abren'], 30), (E['alas_cierran'], 31)]:
        d = (k1 - k0) % DUR
        ev.append((k0, creak(d, sd, 210), .05, 0.)); ev.append((k0, cloth(d, sd + 5), .05, 0.))
    for k, t0 in enumerate(E['aleteo']): ev.append((t0 - .15, whoosh(40 + k), .06, 0.))
    for k, t0 in enumerate(E['palomas']):
        tau0 = DOVES[0] + .35 * k; d = DOVES[1] - DOVES[0]
        for j in range(5):                                                # cinco ráfagas a lo largo del cruce
            u = (j + .5) / 5; p = dove_path(tau0 + u * d, k)
            if p: ev.append((vt(tau0 + u * d), flutter(60 + 5 * k + j, .5), .02, pan_of(p[0])))
    return ev


def main():
    ev = cues(); buf = np.zeros((n1 * 3, 2))
    for c in range(3):
        for t, x, g, pan in ev: add(buf, x, c * T + t, gain=g, pan=pan)
    buf = S.room(buf, size=.5, mix=.22)                                   # taller de piedra
    seg = buf[n1:2 * n1] + candle() * .03 + rope() * .02 + grind() * .05
    seg = seg / np.abs(seg).max() * .5
    os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
    wavfile.write(os.path.join(HERE, 'build', 'efectos.wav'), SR, seg.astype(np.float32))
    print(f'✓ build/efectos.wav  {len(seg) / SR:.3f} s  {len(ev)} efectos + vela + cuerda + chirrido')
    j = np.abs(seg[0] - seg[-1]); d = np.abs(np.diff(seg, axis=0)).max(1)
    print(f'  salto en la costura del loop: {j.max():.4f} (p99 de saltos entre muestras {np.percentile(d, 99):.4f})')


if __name__ == '__main__':
    main()
