#!/usr/bin/env python3
"""Efectos de sonido sincronizados con el vitral, loop exacto → build/efectos.wav (48 kHz, estéreo).
Sin voz, sin música.
  todo el loop   el aire de una nave vacía (lecho periódico, muy bajo) y un soplo lejano de viento afuera
  0,3–1,4 s      la luz recorre la filacteria (las letras ya se leen): un brillo de vidrio, tres toques que suben
  lancetas       el rayo de sol enciende cada lanceta: un toque de vidrio (parciales de vidrio golpeado
                 1 : 2,32 : 4,25 : 6,63 : 9,38) con el eco largo de la nave
  golondrinas    aleteo al saltar de lanceta en lanceta; cada compañera que nace con la luz suena con un vidrio
                 pequeño y un aleteo; la bandada aletea en la lanceta de primavera; al juntarse, un aleteo mayor;
                 la golondrina sale por la derecha y vuelve a entrar por la izquierda
  nube           el sol se tapa: el viento de afuera crece y se va
Los lechos son periódicos; los golpes se colocan igual en tres ciclos y se queda el central.
"""
import json, math, os, sys
import numpy as np
from scipy.io import wavfile

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.environ.get('LIB', '/home/user/juliancardona0516-del/lemo-opuscar')
sys.path.insert(0, os.path.join(LIB, 'core', 'audio')); sys.path.insert(0, HERE)
import sampler as S                                  # noqa: E402
from sfx import SR, add, bp, lp, hp                  # noqa: E402
from render import EVENTOS, W, DUR, TAU0, LANCETS, WAKE, COMP, CLOUD, MERGE, HERO, EXIT, hero_pos, vt   # noqa: E402

CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
T = float(CFG['DURACION_S']); n1 = int(round(T * SR)); TAU = 2 * math.pi
tt = lambda d: np.arange(int(round(d * SR))) / SR
pan_of = lambda x: float(np.clip((x - W / 2) / (W / 2), -1, 1)) * .75
tau_of = lambda t: (t + TAU0) % DUR
lx = lambda k: (LANCETS[k][0] + LANCETS[k][1]) / 2


def norm(x, p=1.0): m = np.abs(x).max(); return x * (p / m) if m > 0 else x


def periodic_noise(n, shape, seed):
    r = np.random.default_rng(seed); X = np.fft.rfft(r.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR)
    return norm(np.fft.irfft(X * shape(f), n))


def lognorm(fc, w): return lambda f: np.exp(-((np.log(np.maximum(f, 1) / fc)) / w) ** 2)


def track(fn, rate=240):
    K = int(T * rate); ts = np.arange(K) / rate; v = np.array([fn(t) for t in ts]); ta = np.arange(n1) / SR
    return np.interp(ta, np.append(ts, T), np.append(v, v[0]))


def ss(a, b, x): u = min(max((x - a) / (b - a), 0.), 1.); return u * u * (3 - 2 * u)


# ── lechos periódicos ──
def nave():
    """Aire de una nave de piedra vacía: grave, ancho, que respira muy despacio."""
    st = np.zeros((n1, 2))
    for c, sd in enumerate((1, 2)):
        x = periodic_noise(n1, lognorm(140, .8), sd) * .8 + periodic_noise(n1, lognorm(700, .5), sd + 10) * .15
        st[:, c] = x
    t = np.arange(n1) / SR; st *= (.8 + .2 * np.sin(TAU * t / T))[:, None]
    return st


def wind():
    """Viento afuera, detrás del vidrio: crece cuando la nube tapa el sol."""
    a, b = CLOUD
    env = track(lambda t: .25 + .75 * (ss(a - .6, a + .6, tau_of(t)) * (1 - ss(b, b + 1.0, tau_of(t)))))
    x = periodic_noise(n1, lognorm(500, .6), 21) * .7 + periodic_noise(n1, lognorm(1400, .4), 22) * .3
    st = np.zeros((n1, 2)); st[:, 0] = x * env * .8; st[:, 1] = np.roll(x, 2400) * env
    return st


# ── golpes ──
def glass(f0, d=2.2, seed=0, vel=1.0):
    """Vidrio golpeado: parciales inarmónicos 1 : 2,32 : 4,25 : 6,63 : 9,38, los agudos se apagan antes."""
    r = np.random.default_rng(seed); t = tt(d); x = np.zeros(len(t))
    for k, (m, a, tau) in enumerate([(1, 1., .9), (2.32, .55, .45), (4.25, .35, .22), (6.63, .2, .12), (9.38, .12, .07)]):
        f = f0 * m * r.uniform(.997, 1.003)
        if f > SR / 2 - 1000: break
        x += a * np.sin(TAU * f * t + r.uniform(0, TAU)) * np.exp(-t / (tau * d / 2.2))
    click = hp(r.standard_normal(len(t)), 4000) * np.exp(-t / .0015) * .3
    return (x + click) * vel


def flutter(seed, d=.6, rate=13):
    """Aleteo de golondrina: batidos rápidos y secos."""
    r = np.random.default_rng(seed); t = tt(d); x = np.zeros(len(t))
    for k in range(int(d * rate)):
        s = int((k / rate + r.uniform(0, .008)) * SR); m = int(.04 * SR)
        if s + m > len(t): break
        x[s:s + m] += bp(r.standard_normal(m), 900, 5000) * np.sin(np.pi * np.arange(m) / m) ** 2 * r.uniform(.6, 1)
    return x * np.sin(np.pi * t / d) ** .6


def cues():
    E = EVENTOS; ev = []
    a, b = E['brillo_letras']                                               # brillo en la filacteria
    for k, f in enumerate([1568, 1976, 2349]): ev.append((a + .15 + k * .3, glass(f, 1.6, 10 + k, .8), .010, -.45 + .45 * k))
    for k, t0 in enumerate(E['lancetas']):                                  # cada lanceta se enciende
        f0 = [784, 988, 1175][k]
        ev.append((t0, glass(f0, 2.6, 30 + k), .045, pan_of(lx(k))))
        ev.append((t0 + .03, S.note('hand_chimes', [79, 83, 86][k], 2.4, 35), .018, pan_of(lx(k))))
    for j, t0 in enumerate(E['nace']):                                      # nace una compañera
        k = COMP[j][0]; x = LANCETS[k][0] + 66 + (LANCETS[k][1] - LANCETS[k][0] - 132) * COMP[j][1][0]
        ev.append((t0 + .05, glass(1760 + 220 * j, 1.0, 50 + j, .6), .012, pan_of(x)))
        ev.append((t0 + .2, flutter(70 + j, .45), .014, pan_of(x)))
    for k, t0 in enumerate(E['salta']):                                     # la golondrina salta de lanceta
        ev.append((t0 - .25, flutter(80 + k, .6), .03, pan_of(lx(k) + 120)))
    ev.append((E['entra'], flutter(90, .55), .026, pan_of(lx(0) - 60)))   # entra por la izquierda (t = 0 del relato)
    ev.append((E['sale'] + .2, flutter(91, .55), .026, pan_of(lx(2) + 80)))
    for j, tau in enumerate(np.arange(.6, HERO[2][0], 1.1)):              # la golondrina sola, en invierno y deshielo
        ev.append((vt(tau), flutter(140 + j, .4), .008 + .008 * (tau > WAKE[0]), pan_of(hero_pos(tau)[1])))
    # la bandada aletea en la lanceta de primavera: ráfagas que crecen con el número de golondrinas
    tau = HERO[2][0] + .9
    j = 0
    while tau < MERGE[0]:
        nb = 1 + sum(1 for c in COMP if WAKE[c[0]] < tau)
        ev.append((vt(tau), flutter(100 + j, .5), .006 + .0035 * nb, pan_of(hero_pos(tau)[1])))
        tau += .85; j += 1
    a, b = E['se_une']
    ev.append((a + .3, flutter(130, b - a, 16), .03, pan_of(lx(2))))       # la bandada vuelve a ser una
    ev.append((b - .1, glass(1319, 1.8, 131, .7), .02, pan_of(lx(2))))
    return ev


def main():
    ev = cues(); buf = np.zeros((n1 * 3, 2))
    for c in range(3):
        for t, x, g, pan in ev: add(buf, x, c * T + t, gain=g, pan=pan)
    buf = S.room(buf, size=.92, mix=.42)                                   # eco largo de la nave
    seg = buf[n1:2 * n1] + nave() * .012 + wind() * .010
    seg = seg / np.abs(seg).max() * .5
    os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
    wavfile.write(os.path.join(HERE, 'build', 'efectos.wav'), SR, seg.astype(np.float32))
    print(f'✓ build/efectos.wav  {len(seg) / SR:.3f} s  {len(ev)} efectos + nave + viento')
    j = np.abs(seg[0] - seg[-1]); d = np.abs(np.diff(seg, axis=0)).max(1)
    print(f'  salto en la costura del loop: {j.max():.4f} (p99 de saltos entre muestras {np.percentile(d, 99):.4f})')
    q = int(SR / 4); rms = [20 * math.log10(np.sqrt((seg[i:i + q] ** 2).mean()) + 1e-9) for i in range(0, n1, q)]
    print('  RMS por ¼ s (dB):', ' '.join(f'{v:.0f}' for v in rms))


if __name__ == '__main__':
    main()
