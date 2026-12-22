#!/usr/bin/env python3
"""Efectos de sonido del Short 26, loop exacto → build/efectos.wav (48 kHz, estéreo). Sin voz, sin música.

  · zumbido del monitor CRT: red eléctrica y armónicos, un silbido de barrido muy bajo y un soplo eléctrico;
  · lluvia en la ventana (a la derecha): un lecho continuo y el golpeteo de gotas sobre el vidrio;
  · truenos lejanos, apagados, un momento después de cada relámpago (render.LIGHTNING);
  · tecleo suave: una tecla por cada carácter que la máquina escribe en la línea de estado (render.typed_events),
    que es como aparecen las letras en la pantalla; los pasos del robot, como ticks de teletipo muy bajos;
  · el muro: una ráfaga de ticks mientras se dibuja, un golpe sordo al chocar y un aviso grave y corto;
  · la búsqueda: un racimo de ticks diminutos que se abre y se apaga; la ruta nueva: ticks que suben y un tono
    cálido y suave cuando se enciende el ámbar; la llegada: un pitido corto y bajo;
  · el redibujado del final: un relé, un breve zumbido de desmagnetizado y un tick por fila.
El ambiente (zumbido y lluvia) es continuo y cierra igual que abre. Todo se genera en tres ciclos idénticos (mismo
ruido en cada uno) y se queda el central: colas y reverberación pasan del final al comienzo sin costura.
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


# ───────────── el monitor ─────────────
def crt_hum():
    """60 Hz y armónicos (frecuencias con un número entero de ciclos en T), silbido de barrido y soplo eléctrico."""
    t = np.arange(n1) / SR; x = np.zeros(n1)
    for k, a in ((1, .55), (2, 1.), (3, .45), (4, .3), (5, .12), (6, .1)):
        x += a * np.sin(TAU * 60 * k * t + k * .7)
    x *= .85 + .15 * np.sin(TAU * 3 * t / T)
    whine = np.sin(TAU * 15734 * t) * .06
    fizz = periodic_noise(n1, logband(3200, .5), 11) * .18
    return norm(x) * .5 + whine + fizz


# ───────────── la lluvia ─────────────
def rain_bed():
    st = np.zeros((n1, 2)); t = np.arange(n1) / SR
    sw = .8 + .12 * np.sin(TAU * 2 * t / T + .4) + .08 * np.sin(TAU * 5 * t / T + 1.9)
    for c in range(2):
        hiss = periodic_noise(n1, lambda f: logband(2600, .9)(f) + .5 * logband(700, .7)(f), 20 + c)
        st[:, c] = hiss * sw
    return st


def patter():
    """Gotas que golpean el vidrio: miles de ticks cortos, iguales en cada ciclo."""
    r = np.random.default_rng(31); buf = np.zeros((n1 + SR, 2))
    for i in range(int(T * 75)):
        ts = r.uniform(0, T); f = r.uniform(2500, 7000); d = r.uniform(.003, .009); t = tt(d * 4)
        x = np.sin(TAU * f * t + r.uniform(0, TAU)) * np.exp(-t / d) * r.uniform(.2, 1.) ** 2
        add(buf, x, ts, gain=1., pan=float(np.clip(.45 + r.normal(0, .3), -1, 1)))
    for i in range(int(T * 3)):                                         # gotas gordas, más graves
        ts = r.uniform(0, T); t = tt(.05); f = r.uniform(700, 1400)
        x = np.sin(TAU * f * t * (1 - .5 * t / .05)) * np.exp(-t / .012) * .8
        add(buf, x, ts, gain=1., pan=float(np.clip(.5 + r.normal(0, .25), -1, 1)))
    out = buf[:n1].copy(); out[:SR] += buf[n1:n1 + SR]               # la cola del final vuelve al comienzo
    return out


def thunder(seed, d=4.2):
    r = np.random.default_rng(seed); t = tt(d)
    env = (1 - np.exp(-t / .35)) * np.exp(-t / 1.3) * (1 + .5 * np.sin(TAU * 1.7 * t + 1) * np.exp(-t / .8))
    x = lp(np.cumsum(r.standard_normal(len(t))), 160, 3) * env
    return norm(hp(x, 28))


# ───────────── la máquina ─────────────
def key(seed, kind='key'):
    """Una tecla suave: clic plástico corto y el golpe apagado del capuchón."""
    r = np.random.default_rng(seed); t = tt(.07)
    clk = bp(r.standard_normal(len(t)), 1800, 5200) * np.exp(-t / .0025)
    f = r.uniform(240, 330) * (.75 if kind == 'space' else 1)
    thock = (np.sin(TAU * f * t) + .4 * np.sin(TAU * 2.1 * f * t)) * np.exp(-t / (.016 if kind != 'space' else .024))
    return norm(.55 * clk * (.6 if kind == 'space' else 1) + thock)


def tick(f=4200, d=.004, seed=0):
    r = np.random.default_rng(seed); t = tt(d * 5)
    return norm(np.sin(TAU * f * t) * np.exp(-t / d) + .3 * bp(r.standard_normal(len(t)), 3000, 9000) * np.exp(-t / (d / 2)))


def beep(f=330, d=.11):
    """Aviso grave y corto: cuadrada suavizada."""
    t = tt(d + .05); sq = np.sign(np.sin(TAU * f * t)) * .6 + np.sin(TAU * f * t) * .4
    e = np.clip(t / .006, 0, 1) * np.exp(-np.maximum(t - d, 0) / .015)
    return norm(lp(sq * e, 1800))


def warm_tone():
    """Tono cálido y suave cuando la ruta nueva se enciende en ámbar (una díada, sin melodía)."""
    t = tt(2.2); out = np.zeros(len(t))
    for f, a in ((392., 1.), (587.3, .6), (784., .25)):
        out += a * np.sin(TAU * f * t) * (1 + .002 * np.sin(TAU * 4 * t))
    e = (1 - np.exp(-t / .09)) * np.exp(-t / .7)
    return norm(lp(out * e, 2500))


def degauss():
    t = tt(.55); e = (1 - np.exp(-t / .02)) * np.exp(-t / .16)
    x = sum(a * np.sin(TAU * 60 * k * t) for k, a in ((1, 1.), (2, .7), (3, .4)))
    return norm(x * e * (1 + .3 * np.sin(TAU * 9 * t)))


def main():
    buf = np.zeros((n3, 2))
    hum, rb, pt = crt_hum(), rain_bed(), patter()
    for c in range(3):
        s = slice(c * n1, (c + 1) * n1)
        buf[s, 0] += hum * .050; buf[s, 1] += hum * .036
        buf[s] += rb * np.array([.022, .040]) + pt * .060
    ev = []
    for c in range(3):
        o = c * T
        for (t0, a), sd in zip(R.LIGHTNING, (1, 2)):                                  # truenos lejanos
            add(buf, thunder(90 + sd), o + t0 + 1.25 + .3 * sd, gain=.10 * a, pan=.35)
        for i, (tc, ch) in enumerate(R.typed_events()):                               # tecleo
            if ch == ' ': add(buf, key(500 + i, 'space'), o + tc, gain=.075, pan=-.15)
            else: add(buf, key(500 + i), o + tc, gain=.085 * (.85 + .3 * ((i * 7) % 5) / 5), pan=-.15)
        for i, s in enumerate(R.STEP1 + R.STEP2):                                     # pasos del robot
            add(buf, tick(2600 + 180 * (i % 2), .003, i), o + s, gain=.030, pan=-.25)
        for k in range(len(R.WALL_CELLS)):                                            # el muro se dibuja
            add(buf, tick(5200, .0018, 40 + k), o + R.WALL_T0 + R.WALL_DT * k, gain=.022, pan=-.2)
        add(buf, lp(tick(140, .03, 9), 600), o + R.BUMP[0], gain=.09, pan=-.25)       # choca
        add(buf, beep(330), o + 2.97, gain=.035, pan=-.25); add(buf, beep(262), o + 3.13, gain=.03, pan=-.25)
        r = np.random.default_rng(77)                                                 # la búsqueda
        for k in range(70):
            u = r.uniform() ** .8; ts = R.FLOOD[0] + u * (R.FLOOD[1] - R.FLOOD[0] + .25)
            add(buf, tick(r.uniform(5000, 8500), .0012, 100 + k), o + ts, gain=.016 * (1 - .6 * u), pan=float(r.uniform(-.5, .1)))
        for j in range(len(R.NEWP)):                                                  # la ruta nueva se traza
            tj = R.NEWPATH[0] + (R.NEWPATH[1] - R.NEWPATH[0]) * j / len(R.NEWP)
            add(buf, tick(3000 + 90 * j, .002, 200 + j), o + tj, gain=.018, pan=-.2)
        add(buf, warm_tone(), o + R.AMBER_ON, gain=.02, pan=-.2)
        add(buf, beep(523.3, .07) * .6 + 0, o + R.ARRIVE + .04, gain=.03, pan=-.2)   # llega
        add(buf, lp(tick(900, .006, 300), 2500), o + R.CLEAR0 - .03, gain=.05, pan=-.25)  # relé
        add(buf, degauss(), o + R.CLEAR0, gain=.03, pan=-.2)
        for rr in range(R.MROWS):                                                     # una fila redibujada
            add(buf, tick(4600, .0015, 400 + rr), o + R.DRAW0 + .02 * rr, gain=.014, pan=-.2)
    wet = S.room(buf, size=.3, mix=1.0)
    seg = buf + wet * .16
    seg = seg[n1:2 * n1]
    seg = seg / np.abs(seg).max() * .5
    os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
    wavfile.write(os.path.join(HERE, 'build', 'efectos.wav'), SR, seg.astype(np.float32))
    print(f'✓ build/efectos.wav  {len(seg) / SR:.3f} s · {len(R.typed_events())} teclas · relámpagos {[l[0] for l in R.LIGHTNING]} s · '
          f'ámbar en {R.AMBER_ON} s · zumbido CRT + lluvia continuos')
    j = np.abs(seg[0] - seg[-1]).max(); d = np.abs(np.diff(seg, axis=0)).mean()
    print(f'  salto en la costura del loop: {j:.4f} (diferencia típica entre muestras vecinas: {d:.4f})')


if __name__ == '__main__':
    main()
