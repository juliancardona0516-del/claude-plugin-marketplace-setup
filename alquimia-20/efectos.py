#!/usr/bin/env python3
"""Efectos de sonido sincronizados con los letreros, loop exacto → build/efectos.wav (48 kHz, estéreo).
Sin voz, sin música.
  todo el loop   zumbido de los transformadores del neón (100 Hz y armónicos con algo de áspero); el de «examen»
                 sube y baja con su tubo y se agrieta mientras falla
  todo el loop   lluvia fina sobre la calle y el metal del cierre, y goteos sueltos
  0,3–1,4 s      la corriente recorre las letras (legibles desde el cuadro 0): un siseo eléctrico suave que cruza
  1,62–2,0 s     la gota grande cae y rompe el reflejo del gato: «plop» de burbuja y salpicadura
  2,2–9,4 s      gotas pequeñas en el charco, cada una con su onda
  2,7–4,45 s     «examen» falla: chasquidos y chisporroteo en cada salto de luz
  4,45 s         arranca: clac del relé, destello y el zumbido que se asienta
  ojo            el letrero colgante alterna circuito: clic de relé en cada cambio
Los lechos son periódicos; los golpes se colocan igual en tres ciclos y se queda el central.
"""
import json, math, os, sys
import numpy as np
from scipy.io import wavfile

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.environ.get('LIB', '/home/user/juliancardona0516-del/lemo-opuscar')
sys.path.insert(0, os.path.join(LIB, 'core', 'audio')); sys.path.insert(0, HERE)
import sampler as S                                  # noqa: E402,F401
from sfx import SR, add, bp, lp, hp                  # noqa: E402
from render import EVENTOS, W, DUR, RINGS, DROP, FLICK_STEPS, STRIKE, EYE_C, examen_state   # noqa: E402

CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
T = float(CFG['DURACION_S']); n1 = int(round(T * SR)); TAU = 2 * math.pi
tt = lambda d: np.arange(int(round(d * SR))) / SR
pan_of = lambda x: float(np.clip((x - W / 2) / (W / 2), -1, 1)) * .75


def norm(x, p=1.0): m = np.abs(x).max(); return x * (p / m) if m > 0 else x


def periodic_noise(n, shape, seed):
    r = np.random.default_rng(seed); X = np.fft.rfft(r.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR)
    return norm(np.fft.irfft(X * shape(f), n))


def lognorm(fc, w): return lambda f: np.exp(-((np.log(np.maximum(f, 1) / fc)) / w) ** 2)


def track(fn, rate=480):
    """Una función del tiempo muestreada y llevada a la tasa de audio, periódica."""
    K = int(T * rate); ts = np.arange(K) / rate; v = np.array([fn(t) for t in ts])
    ta = np.arange(n1) / SR
    return np.interp(ta, np.append(ts, T), np.append(v, v[0]))


# ── lechos periódicos ──
def hum_tone(seed, f0=100., bright=1.0):
    """Zumbido de transformador: 100 Hz con armónicos (los impares más fuertes), un poco saturado. Periódico: 100·12 ciclos."""
    t = np.arange(n1) / SR; r = np.random.default_rng(seed); x = np.zeros(n1)
    for k in range(1, 18):
        a = (1.0 / k ** 1.1) * (1.4 if k % 2 else .7) * (bright ** (k / 6)); x += a * np.sin(TAU * f0 * k * t + r.uniform(0, TAU))
    return norm(np.tanh(1.6 * norm(x)))


def neon_hum():
    st = np.zeros((n1, 2))
    base = hum_tone(1, bright=.8)                                            # la frase y el letrero: siempre encendidos
    ex = hum_tone(2, 120., bright=1.3)                                       # «examen» (otro transformador, 120 Hz)
    I = track(lambda t: examen_state(t)[0])
    fail = track(lambda t: 1.0 if EVENTOS['parpadeo_ventana'][0] <= t < STRIKE else 0., 240)
    from scipy.ndimage import gaussian_filter1d
    I = gaussian_filter1d(I, 60, mode='wrap'); fail = gaussian_filter1d(fail, 900, mode='wrap')
    r = np.random.default_rng(5)                                             # chisporroteo continuo del tubo que falla
    crack = np.zeros(n1); hit = r.uniform(0, 1, n1) < 900 / SR; crack[hit] = r.uniform(-1, 1, hit.sum())
    crack = bp(crack, 1800, 9000) * fail
    sizzle = periodic_noise(n1, lognorm(5200, .5), 6) * fail * .5
    eye_pan = pan_of(EYE_C[0])
    l = base * .55 + ex * .45 * np.clip(I, 0, 1.3) + .5 * crack + .25 * sizzle
    rr = base * .55 + ex * .38 * np.clip(I, 0, 1.3) + .45 * crack + .25 * sizzle
    st[:, 0], st[:, 1] = l, rr
    # el ojo colgante, a la derecha: su propio zumbido leve
    eye = hum_tone(3, 100., bright=1.1) * .25
    st[:, 0] += eye * (1 - eye_pan) * .5; st[:, 1] += eye * (1 + eye_pan) * .5
    return st


def rain():
    """Lluvia fina: ruido ancho (calle) + un tamborileo agudo en el cierre metálico + goteos sueltos. Periódico."""
    st = np.zeros((n1, 2))
    for c in range(2):
        bed = periodic_noise(n1, lambda f: lognorm(3500, 1.0)(f) + .4 * lognorm(800, .7)(f), 40 + c)
        r = np.random.default_rng(50 + c); ticks = np.zeros(n1)
        hit = r.uniform(0, 1, n1) < 1400 / SR; ticks[hit] = r.uniform(.2, 1, hit.sum()) * r.choice([-1, 1], hit.sum())
        ticks = bp(ticks, 3000, 11000)
        tin = np.zeros(n1); hit = r.uniform(0, 1, n1) < 60 / SR
        for s in np.flatnonzero(hit):                                        # gotas en el metal del cierre
            k = min(900, n1 - s); tk = np.arange(k) / SR; f = r.uniform(2400, 4200)
            tin[s:s + k] += r.uniform(.2, 1) * np.sin(TAU * f * tk) * np.exp(-tk / .012)
        st[:, c] = bed * .8 + ticks * .35 + tin * .12
    return st


# ── golpes ──
def plop(seed, big=False):
    """Gota en agua: la burbuja suena con un tono que sube rápido, más la salpicadura."""
    r = np.random.default_rng(seed); d = .5 if big else .22; t = tt(d)
    f0 = r.uniform(620, 760) if big else r.uniform(900, 1500)
    f = f0 * (1 + (1.9 if big else 1.3) * (1 - np.exp(-t / (.035 if big else .02))))
    ph = TAU * np.cumsum(f) / SR
    bub = np.sin(ph) * np.exp(-t / (.07 if big else .035))
    spl = bp(r.standard_normal(len(t)), 1500, 9000) * np.exp(-t / (.05 if big else .02)) * (.5 if big else .25)
    thud = lp(r.standard_normal(len(t)), 300) * np.exp(-t / .03) * (.6 if big else 0)
    out = bub + spl + norm(thud) * (.5 if big else 0)
    if big:                                                                  # salpicadura secundaria: gotitas que vuelven a caer
        for k in range(6):
            s = int(r.uniform(.09, .3) * SR); k2 = int(.05 * SR); tk = np.arange(k2) / SR; ff = r.uniform(1600, 2600) * (1 + .8 * (1 - np.exp(-tk / .01)))
            out[s:s + k2] += .2 * np.sin(TAU * np.cumsum(ff) / SR) * np.exp(-tk / .012)
    return out


def fall_whisk():
    """La gota grande cae: un roce de aire casi inaudible."""
    d = DROP['golpe'] - DROP['cae']; t = tt(d); r = np.random.default_rng(70)
    return bp(r.standard_normal(len(t)), 2500, 7000) * (t / d) ** 2


def click(seed, strength=1.0):
    """Chasquido eléctrico: pulso corto más chispa."""
    r = np.random.default_rng(seed); t = tt(.06)
    x = hp(r.standard_normal(len(t)), 1500) * np.exp(-t / .004)
    x += .4 * np.sin(TAU * 220 * t) * np.exp(-t / .01)
    return x * strength


def relay(seed):
    """Clac de relé: golpe metálico seco con dos rebotes."""
    r = np.random.default_rng(seed); t = tt(.14); x = np.zeros(len(t))
    for d, a in [(0, 1), (.012, .45), (.021, .2)]:
        s = int(d * SR); k = len(t) - s; tk = np.arange(k) / SR
        x[s:] += a * (hp(r.standard_normal(k), 900) * np.exp(-tk / .005) + .6 * np.sin(TAU * 1450 * tk) * np.exp(-tk / .012)
                      + .5 * np.sin(TAU * 160 * tk) * np.exp(-tk / .02))
    return x


def strike():
    """Arranque del tubo: destello (zap brillante) y un zumbido que sube y se asienta."""
    t = tt(.6); r = np.random.default_rng(80)
    zap = bp(r.standard_normal(len(t)), 2500, 12000) * np.exp(-t / .03)
    tone = np.sin(TAU * 120 * t + 2.5 * np.sin(TAU * 240 * t)) * np.clip(t / .12, 0, 1) * np.exp(-t / .25)
    return zap + .5 * tone


def sweep():
    """La corriente recorre las letras: siseo eléctrico suave con el brillo que sube y baja."""
    a, b = EVENTOS['brillo_letras']; d = b - a + .2; t = tt(d); r = np.random.default_rng(90)
    w = r.standard_normal(len(t)); out = np.zeros(len(t)); seg = 10
    for k in range(seg):
        s0, s1 = int(k * len(t) / seg), int((k + 1) * len(t) / seg); fc = 2200 + 3000 * math.sin(math.pi * (k + .5) / seg)
        out[s0:s1] = bp(w, fc * .7, fc * 1.4)[s0:s1]
    tone = np.sin(TAU * 600 * t + 3 * np.sin(TAU * 100 * t)) * .15
    return (out + tone) * np.sin(np.pi * t / d) ** 1.5


def cues():
    E = EVENTOS; ev = []
    a, b = E['brillo_letras']
    ev.append((a, sweep(), .05, -.25))
    ev.append((DROP['cae'], fall_whisk(), .01, pan_of(DROP['xy'][0])))
    ev.append((DROP['golpe'], plop(1, big=True), .16, pan_of(DROP['xy'][0])))
    for k, (t0, x, y, amp) in enumerate(RINGS[1:]):
        ev.append((t0, plop(100 + k), .045 * amp, pan_of(x)))
    prev = 1.0
    for k, (t0, lvl) in enumerate(FLICK_STEPS):                               # cada salto de luz de «examen»
        ev.append((t0, click(200 + k, .4 + abs(lvl - prev)), .1, -.15)); prev = lvl
    ev.append((STRIKE - .01, relay(300), .13, -.15))
    ev.append((STRIKE, strike(), .09, -.15))
    for k, t0 in enumerate(E['ojo']):
        ev.append((t0, relay(400 + k), .07, pan_of(EYE_C[0])))
    return ev


def main():
    ev = cues(); buf = np.zeros((n1 * 3, 2))
    for c in range(3):
        for t, x, g, pan in ev: add(buf, x, c * T + t, gain=g, pan=pan)
    buf = S.room(buf, size=.45, mix=.2)                                      # una calle estrecha: rebote corto
    seg = buf[n1:2 * n1] + neon_hum() * .03 + rain() * .05
    seg = seg / np.abs(seg).max() * .5
    os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
    wavfile.write(os.path.join(HERE, 'build', 'efectos.wav'), SR, seg.astype(np.float32))
    print(f'✓ build/efectos.wav  {len(seg) / SR:.3f} s  {len(ev)} efectos + zumbido de neón + lluvia')
    j = np.abs(seg[0] - seg[-1]); d = np.abs(np.diff(seg, axis=0)).max(1)
    print(f'  salto en la costura del loop: {j.max():.4f} (p99 de saltos entre muestras {np.percentile(d, 99):.4f})')


if __name__ == '__main__':
    main()
