#!/usr/bin/env python3
"""Efectos de sonido sincronizados con el barrio, loop exacto → build/efectos.wav (48 kHz, estéreo). Sin voz, sin música.
  todo el loop   noche de barrio: aire (ruido periódico) y tres grillos con periodos que caben enteros en 12 s
  todo el loop   zumbido eléctrico del farol de la derecha (120 Hz, entero en 12 s); se entrecorta cuando parpadea
  2,1·6,9·10,2 s chisporroteo del farol: chispas que saltan y se apagan
  2,5 s          la familia se separa: silla que se arrastra, tela (amortiguado por la ventana)
  3,9 s          brindis: choque de vasos
  5,2–7,8 s      risas lejanas de la familia, apagadas por el vidrio
  8,6 s          vuelven al abrazo: tela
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
from render import EVENTOS, Film                     # noqa: E402  (mismo calendario y mismo parpadeo que la imagen)

CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
T = float(CFG['DURACION_S']); n1 = int(round(T * SR))
rng = np.random.default_rng(12)
tt = lambda d: np.arange(int(round(d * SR))) / SR


def norm(x, p=1.0): m = np.abs(x).max(); return x * (p / m) if m > 0 else x


def periodic_noise(n, shape, seed):
    r = np.random.default_rng(seed); X = np.fft.rfft(r.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR)
    return norm(np.fft.irfft(X * shape(f), n))


# ── lechos periódicos (exactamente un ciclo de 12 s) ──
def night_air():
    st = np.zeros((n1, 2))
    for c in range(2):
        st[:, c] = periodic_noise(n1, lambda f: 1 / np.sqrt(np.maximum(f, 25)) * np.exp(-f / 1800), 70 + c)
    return st


def cricket_chirp(fc, pulses, prate):
    d = pulses / prate + .02; t = tt(d)
    gate = np.clip(np.sin(np.pi * ((t * prate) % 1)) ** 2 * (t < pulses / prate), 0, 1)
    x = np.sin(2 * np.pi * fc * t + .3 * np.sin(2 * np.pi * prate * t)) * gate
    x += .25 * np.sin(2 * np.pi * 2 * fc * t) * gate
    return x


def crickets():
    """Tres grillos (izquierda, centro lejos, derecha): periodos T/k, así el ciclo cierra igual que abre."""
    st = np.zeros((n1, 2))
    for fc, k, pulses, prate, pan, g, ph in [(4300, 15, 3, 28, -.55, .9, .05), (4720, 11, 4, 24, .6, .7, .37), (5050, 19, 2, 31, .1, .45, .71)]:
        ch = cricket_chirp(fc, pulses, prate); per = n1 / k
        l, r = math.cos((pan + 1) * math.pi / 4), math.sin((pan + 1) * math.pi / 4)
        for i in range(k):
            s = int(round((i + ph) * per)) % n1
            jit = 1 + .08 * math.sin(2 * math.pi * i / k * 3)
            idx = (s + np.arange(len(ch))) % n1                                    # envuelve: periódico
            st[idx, 0] += ch * g * jit * l; st[idx, 1] += ch * g * jit * r
    return st


def lamp_hum():
    """Zumbido de 120 Hz del farol de la derecha, siguiendo su nivel de luz (se entrecorta cuando parpadea)."""
    t = np.arange(n1) / SR
    hum = sum(a * np.sin(2 * np.pi * f * t) for f, a in [(120, 1), (240, .5), (360, .3), (480, .15)])
    buzz = bp(np.sign(np.sin(2 * np.pi * 120 * t)) * .3, 900, 3000)               # el balasto
    lv = np.array([Film.flick_b(x) for x in np.arange(0, T, 1 / 300)])
    env = np.interp(t, np.arange(len(lv)) / 300, lv)
    return (hum * .6 + buzz) * env ** 1.5


# ── eventos ──
def crackle(d=.7):
    """Chisporroteo: chasquidos eléctricos y chispas que caen."""
    n = int(d * SR); t = np.arange(n) / SR; x = np.zeros(n)
    for _ in range(26):
        s = int(rng.uniform(0, d * .75) ** 1.3 / (d * .75) ** .3 * SR)
        L = int(rng.uniform(.002, .012) * SR)
        if s + L < n: x[s:s + L] += rng.uniform(-1, 1) * np.hanning(L) * rng.uniform(.3, 1)
    zap = bp(rng.standard_normal(n), 2500, 9000) * np.exp(-t / .05) * .5
    return norm(hp(x, 1200) + zap)


def clink():
    t = tt(1.0); x = np.zeros(len(t))
    for dt, f0 in [(0, 2950), (.055, 3320)]:
        s = int(dt * SR); tt_ = t[:len(t) - s]
        y = sum(a * np.sin(2 * np.pi * f0 * m * tt_ + rng.random()) * np.exp(-tt_ / tau) for m, a, tau in [(1, 1, .35), (2.32, .4, .18), (3.9, .2, .08)])
        y += hp(rng.standard_normal(len(tt_)), 4000) * np.exp(-tt_ / .002) * .6
        x[s:] += y
    return norm(lp(x, 6000))


def laugh(f0, nsyl, rate, seed):
    """Una risa sintetizada (no es voz de TTS): sílabas «ja» con pulsos glotales, aspiración y formantes de /a/."""
    r = np.random.default_rng(seed); per = 1 / rate; d = nsyl * per + .3; n = int(d * SR); out = np.zeros(n)
    for i in range(nsyl):
        s = max(int((i * per + r.uniform(-.015, .015)) * SR), 0); L = int(r.uniform(.09, .13) * SR)
        if s + L >= n: break
        t = np.arange(L) / SR
        f = f0 * (1 + .18 * (1 - i / nsyl)) * (1 - .12 * t / t[-1]) * (1 + .01 * r.standard_normal())
        ph = np.cumsum(f) / SR
        src = 2 * (ph % 1) - 1
        h = r.standard_normal(L) * np.exp(-t / .02) * .6                         # la «j» aspirada
        env = np.minimum(1, t / .012) * np.exp(-t / .07) * (1 - .55 * i / nsyl)
        out[s:s + L] += (src + h) * env
    vow = bp(out, 650, 950) + .6 * bp(out, 1100, 1400) + .25 * bp(out, 2400, 2800)
    return norm(vow)


def family_laughter():
    d = 2.8; x = np.zeros(int(d * SR))
    for at, f0, ns, rate, g, seed in [(0, 210, 7, 5.6, .8, 1), (.25, 128, 6, 4.4, 1.0, 2), (.6, 300, 9, 6.5, .6, 3), (1.3, 190, 5, 5.0, .7, 4), (1.6, 135, 4, 4.0, .6, 5)]:
        y = laugh(f0, ns, rate, seed); s = int(at * SR); e = min(len(x), s + len(y)); x[s:e] += y[:e - s] * g
    return norm(lp(x, 2200))                                                      # apagada por el vidrio


def chair():
    t = tt(.45); f = 160 + 80 * np.sin(np.pi * t / .45)
    x = bp(np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) + .4 * rng.standard_normal(len(t)), 300, 1800)
    return norm(lp(x * np.sin(np.pi * t / .45) ** 2, 1500))


def cloth(d=.6):
    t = tt(d); return norm(lp(bp(rng.standard_normal(len(t)), 500, 4000), 2500) * np.sin(np.pi * t / d) ** 2)


def cues():
    ev = []   # (t, x, gain, pan)
    for te in EVENTOS['chispas']: ev.append((te, crackle(), .30, .45))
    s0, s1 = EVENTOS['separarse']; ev.append((s0 + .05, chair(), .12, -.05)); ev.append((s0, cloth(.7), .07, .0))
    ev.append((EVENTOS['brindis'][0] - .02, clink(), .16, -.05))
    l0, l1 = EVENTOS['risa']; ev.append((l0 - .2, family_laughter(), .17, -.05))
    a0, a1 = EVENTOS['acercarse']; ev.append((a1 - .15, cloth(.8), .09, .0))
    return ev


def main():
    ev = cues(); buf = np.zeros((n1 * 3, 2))
    for c in range(3):
        for t, x, g, pan in ev: add(buf, x, c * T + t, gain=g, pan=pan)
    hum = lamp_hum(); bed = crickets()
    for c in range(3):
        buf[c * n1:(c + 1) * n1, 0] += hum * .028 * .55; buf[c * n1:(c + 1) * n1, 1] += hum * .028 * 1.25
        buf[c * n1:(c + 1) * n1] += bed * .08
    buf = S.room(buf, size=.35, mix=.22)
    seg = buf[n1:2 * n1] + night_air() * .03
    seg = seg / np.abs(seg).max() * .5
    os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
    wavfile.write(os.path.join(HERE, 'build', 'efectos.wav'), SR, seg.astype(np.float32))
    print(f'✓ build/efectos.wav  {len(seg) / SR:.3f} s  {len(ev)} efectos + grillos, aire y zumbido del farol')
    j = np.abs(seg[0] - seg[-1]); print(f'  salto en la costura del loop: {j.max():.4f}')


if __name__ == '__main__':
    main()
