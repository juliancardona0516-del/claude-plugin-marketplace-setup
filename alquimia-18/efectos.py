#!/usr/bin/env python3
"""Efectos de sonido sincronizados con el teatro de sombras, loop exacto → build/efectos.wav (48 kHz, estéreo).
Sin voz, sin música.
  todo el loop   la lámpara de aceite: un soplo grave que sigue el titileo de la llama (render.flicker) y chisporroteos
  0,3–1,4 s      la lámpara de arriba se aviva y las letras caladas brillan más: un «fwoomp» suave de llama
  cada paso      el viajero pisa (render.EVENTOS['pasos'], 12 por ciclo): toque de varilla de madera + crujido de cuero
  0,9 · 3,9 ·    pasa una página (papel que se arrastra) y sale un pájaro de papel: aleteo de papel que se aleja
  6,9 · 9,9 s    hacia la derecha y arriba (el paneo sigue su vuelo)
  al entrar      cada pieza del camino (casa, molinos, montañas, ciudad) entra por la derecha: crujido de cuero y papel
  molinos        mientras se ven, la madera de las aspas cruje a cada cuarto de vuelta
Cada sonido se genera una vez y se coloca igual en tres ciclos; se queda el central: las colas pasan al comienzo sin costura.
Las letras están quietas desde el cuadro 0 (ALQUIMIA.md §3): su efecto es el brillo de la llama, no una aparición.
"""
import json, math, os, sys
import numpy as np
from scipy.io import wavfile

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.environ.get('LIB', '/home/user/juliancardona0516-del/lemo-opuscar')
sys.path.insert(0, os.path.join(LIB, 'core', 'audio')); sys.path.insert(0, HERE)
import sampler as S                                  # noqa: E402
from sfx import SR, add, bp, lp, hp                  # noqa: E402
from render import EVENTOS, BIRDS_T, BIRD_LIFE, MIDS, V_MID, BELT, W, TX, belt_x, flicker, e_io, bird_path   # noqa: E402

CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
T = float(CFG['DURACION_S']); n1 = int(round(T * SR)); TAU = 2 * math.pi
tt = lambda d: np.arange(int(round(d * SR))) / SR
pan_of = lambda x: float(np.clip((x - W / 2) / (W / 2), -1, 1)) * .8


def norm(x, p=1.0): m = np.abs(x).max(); return x * (p / m) if m > 0 else x


def periodic_noise(n, shape, seed):
    r = np.random.default_rng(seed); X = np.fft.rfft(r.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR)
    return norm(np.fft.irfft(X * shape(f), n))


def lognorm(fc, w): return lambda f: np.exp(-((np.log(np.maximum(f, 1) / fc)) / w) ** 2)


# ── la lámpara ──
def lamp_bed():
    """Soplo de la llama (grave, sigue el titileo) + siseo muy bajo; periódico exacto."""
    t = np.arange(n1) / SR
    fl = np.array([flicker(x, 1) for x in t[::480]]); fl = np.interp(t, t[::480], fl)
    st = np.zeros((n1, 2))
    for c in range(2):
        roar = periodic_noise(n1, lognorm(180, .7), 30 + c)
        hiss = periodic_noise(n1, lognorm(5200, .5), 40 + c)
        st[:, c] = roar * (.5 + 9 * (fl - 1)).clip(.15, 1.2) + .18 * hiss
    return st


def sizzle(seed):
    """Un chisporroteo: 3–7 chasquidos muy cortos y agudos."""
    r = np.random.default_rng(seed); x = np.zeros(int(.12 * SR))
    for _ in range(r.integers(3, 8)):
        s = r.integers(0, len(x) - 400); d = r.integers(40, 160)
        x[s:s + d] += r.uniform(.3, 1) * r.standard_normal(d) * np.exp(-np.arange(d) / (d / 4))
    return hp(x, 2500)


def fwoomp():
    """La llama se aviva: aire grave que sube y un poco de siseo."""
    t = tt(1.4); env = (1 - np.exp(-t / .12)) * np.exp(-t / .45)
    r = np.random.default_rng(3)
    body = lp(r.standard_normal(len(t)), 320) * env
    sub = np.sin(TAU * np.cumsum(55 + 35 * (t / 1.4)) / SR) * env * .35
    air = bp(r.standard_normal(len(t)), 900, 3200) * env ** 2 * .25
    return norm(body) + sub + air


# ── madera, cuero y papel ──
def tap(seed, pitch=1.0):
    """Toque de una varilla de madera: modos resonantes que se apagan en ~40 ms."""
    r = np.random.default_rng(seed); t = tt(.09); x = np.zeros(len(t))
    for f, a, tau in [(820, 1, .02), (1760, .6, .012), (2950, .35, .008), (430, .4, .03)]:
        f = f * pitch * r.uniform(.96, 1.04); x += a * np.sin(TAU * f * t + r.uniform(0, TAU)) * np.exp(-t / tau)
    x[:60] += r.standard_normal(60) * .5
    return x


def creak(d, seed, f0=60, lo=380, hi=1700):
    """Cuero o madera que cruje: tren de pulsos irregular (stick-slip) filtrado."""
    r = np.random.default_rng(seed); n = int(d * SR); x = np.zeros(n); pos = 0.
    while pos < n:
        f = f0 * r.uniform(.7, 1.4) * (1 + .5 * math.sin(pos / n * math.pi)); x[int(pos)] = r.uniform(.4, 1)
        pos += SR / f
    x = bp(x, lo, hi, 2); env = np.sin(np.pi * np.arange(n) / n) ** .8
    return x * env


def crinkle(d, seed, dens=260):
    """Papel que se arruga: muchos chasquidos diminutos de ruido agudo."""
    r = np.random.default_rng(seed); n = int(d * SR); x = np.zeros(n)
    for _ in range(int(dens * d)):
        s = r.integers(0, n - 300); k = r.integers(20, 200)
        x[s:s + k] += r.uniform(.1, 1) ** 2 * r.standard_normal(k) * np.exp(-np.arange(k) / (k / 3))
    return bp(x, 1800, 9000) * np.sin(np.pi * np.arange(n) / n) ** .5


def page_turn(seed):
    """Una página que pasa: arrastre de papel que sube de brillo, con su crujido."""
    t = tt(.45); r = np.random.default_rng(seed); env = np.sin(np.pi * t / .45) ** 1.6
    sw = np.zeros(len(t)); w = r.standard_normal(len(t))
    for k in range(6):                                                         # barrido 1,2 → 4,5 kHz
        a, b = int(k * len(t) / 6), int((k + 1) * len(t) / 6); fc = 1200 * (4.5 / 1.2) ** (k / 5)
        sw[a:b] = bp(w, fc * .6, fc * 1.6)[a:b]
    return norm(sw * env) + .6 * norm(crinkle(.45, seed + 1, 140))


def flap(seed):
    """Un aletazo de papel."""
    r = np.random.default_rng(seed); t = tt(.06)
    return bp(r.standard_normal(len(t)), 700, 3800) * np.sin(np.pi * t / .06) ** 2


def step(seed):
    """Un paso del títere: la varilla golpea el marco y el cuero de la pierna cruje."""
    c = .5 * norm(creak(.16, seed + 7, 90, 300, 1400)); x = tap(seed, .9)
    c[:len(x)] += x
    return c


def cues():
    E = EVENTOS; ev = []
    # pasos
    for k, t in enumerate(E['pasos']):
        ev.append((t - .01, step(100 + k), .07, pan_of(TX) + (.04 if k % 2 else -.04)))
    # la llama de arriba se aviva sobre las letras
    a, b = E['llama_aviva']
    ev.append((a - .05, fwoomp(), .16, -.25))
    ev.append((a + .35, sizzle(7), .05, -.3))
    # chisporroteos de la lámpara (siempre en los mismos tiempos)
    r = np.random.default_rng(11)
    for k, t in enumerate(np.sort(r.uniform(0, T, 14))):
        ev.append((float(t), sizzle(200 + k), r.uniform(.025, .05), r.uniform(-.3, .3)))
    # páginas y pájaros de papel
    for i, tb in enumerate(BIRDS_T):
        ev.append((tb - .38, page_turn(300 + i), .11, pan_of(TX + 200)))
        bk = (TX + 240, 1290)
        for j in range(int(BIRD_LIFE * 3.2)):                                  # un aletazo por ciclo de alas (3,2 Hz)
            age = (j + .25) / 3.2
            if age > BIRD_LIFE - .3: break
            u = age / BIRD_LIFE; q, _ = bird_path(e_io(u) * .85 + u * .15, bk)
            ev.append((tb + age, flap(400 + 10 * i + j), .05 * (1 - .8 * u), pan_of(q[0])))
    # piezas del camino que entran por la derecha: crujido de cuero y papel
    for k, (nm, x0, sc) in enumerate(MIDS):
        te = ((x0 - 220 - (W + 120)) / V_MID) % T                              # x(t) = W + 120 → empieza a asomar
        ev.append((te, creak(.5, 500 + k, 45, 250, 1200), .05, .75))
        ev.append((te + .1, crinkle(.5, 510 + k, 180), .045, .7))
        if nm == 'molino':                                                     # aspas: 2 vueltas por ciclo → crujido cada cuarto
            for q in range(8):
                tq = q * T / 8 + .3 * k
                x = belt_x(x0, tq, V_MID, BELT, 220)
                if 40 < x < W - 40: ev.append((tq, creak(.32, 600 + 10 * k + q, 32, 300, 1100), .03, pan_of(x)))
    return ev


def main():
    ev = cues(); buf = np.zeros((n1 * 3, 2))
    for c in range(3):
        for t, x, g, pan in ev: add(buf, x, c * T + t, gain=g, pan=pan)
    buf = S.room(buf, size=.35, mix=.14)
    seg = buf[n1:2 * n1] + lamp_bed() * .02
    seg = seg / np.abs(seg).max() * .5
    os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
    wavfile.write(os.path.join(HERE, 'build', 'efectos.wav'), SR, seg.astype(np.float32))
    print(f'✓ build/efectos.wav  {len(seg) / SR:.3f} s  {len(ev)} efectos + la lámpara de aceite')
    j = np.abs(seg[0] - seg[-1]); d = np.abs(np.diff(seg, axis=0)).max(1)
    print(f'  salto en la costura del loop: {j.max():.4f} (p99 de saltos entre muestras {np.percentile(d, 99):.4f})')


if __name__ == '__main__':
    main()
