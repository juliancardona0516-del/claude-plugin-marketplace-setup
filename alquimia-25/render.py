#!/usr/bin/env python3
"""Alquimia Visual — Short 25 en estilo Silhouette Rhythm: un perro en la colina frente al mar, después del atardecer.

Lee config.json y:
  * valida las reglas de ALQUIMIA.md (palabras, líneas, tamaño, zona segura, contraste ≥ 7:1 en cada cuadro);
  * capas con profundidad y paralaje (la cámara deriva en un ciclo): cielo (+ estrellas y vía láctea) → islas lejanas
    → mar → colina con el perro y su pasto → pasto del primer plano, desenfocado;
  * el ciclo de 12 s: el sol se va (0–1,5 s) y el perro baja la cabeza (en el pulso de 2,0 y 2,5 s); al levantarla
    (4,0–5,0 s) el cielo ya pasó del naranja al violeta y se llena de estrellas y de la vía láctea; suben luciérnagas
    del pasto, una estrella fugaz cruza (6,3 s) y el perro la sigue con la cabeza; mueve la cola en el pulso; el cielo
    vuelve al naranja y el sol asoma otra vez en el borde del mar, exactamente como en el cuadro 0;
  * las poses caen en el pulso (0,5 s) con un pequeño rebote (ease-out-back) y se sostienen entre pulsos;
  * todo es cíclico: φ = (n mod (N-1)) / (N-1); el último cuadro es, bit a bit, el primero;
  * codifica en H.264 (-qp 14) y guarda la miniatura PNG del cuadro 0.
Las funciones de tiempo (sky_phase, OLAS, keyword_night…) las usa también efectos.py.
"""
import argparse, hashlib, json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, maximum_filter, minimum_filter, map_coordinates

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
W, H, FPS, DUR = CFG['ANCHO'], CFG['ALTO'], CFG['FPS'], CFG['DURACION_S']
N = int(round(FPS * DUR))
BUILD = os.path.join(HERE, 'build'); os.makedirs(BUILD, exist_ok=True)
SAFE_TOP, SAFE_BOTTOM, SAFE_RIGHT = round(.12 * H), round(.80 * H), round(.85 * W)
TAU = 2 * math.pi
FONTS = os.path.join(HERE, 'fonts')
F_TIT, F_SMALL, F_IT = (os.path.join(FONTS, f) for f in ('Anton-Regular.ttf', 'BarlowCondensed-SemiBold.ttf', 'BarlowCondensed-MediumItalic.ttf'))
MARGIN_L = 78
f32 = np.float32


def hx(h): h = h.lstrip('#'); return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], f32) / 255


def lum(rgb):
    c = np.asarray(rgb, np.float64); c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    return c[..., 0] * .2126 + c[..., 1] * .7152 + c[..., 2] * .0722


def cratio(a, b): return (max(a, b) + .05) / (min(a, b) + .05)
def sst(e0, e1, x): t = np.clip((np.asarray(x, np.float64) - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)
def ss(e0, e1, x): return float(sst(e0, e1, x))
def ero(m, r): return minimum_filter(m, size=2 * r + 1)
def dil(m, r): return maximum_filter(m, size=2 * r + 1)


# ═══════════════════ el reloj: fase del cielo, sol, pulso ═══════════════════
BEAT = .5


def sky_phase(t):
    """0 = naranja del atardecer · 1 = noche violeta con estrellas. Vale 0 en t = 0 y en t = 12."""
    return ss(1.3, 4.6, t) if t < 6 else 1 - ss(8.8, 11.3, t)


def sun_cap(t):
    """Píxeles del disco solar sobre el horizonte: una tajada en el cuadro 0, se hunde, y vuelve al cerrar el ciclo."""
    return -24 + 50 * ((1 - ss(0, 1.5, t)) if t < 6 else ss(10.3, 12.0, t))


def stars_on(t): return ss(.4, .95, sky_phase(t))
def keyword_night(t): return ss(.5, .9, sky_phase(t))            # «estrellas» se enciende con las estrellas
def drift(t, k=1.0): return k * (34 * math.sin(TAU * t / DUR) + 7 * math.sin(2 * TAU * t / DUR + 1.1))


def ease_back(u, c=1.5):
    u = min(max(u, 0.), 1.); return 1 + (c + 1) * (u - 1) ** 3 + c * (u - 1) ** 2


def snap(keys, t, dur=.14):
    """Pose por pulsos: cada clave (tiempo, valor) entra con rebote en ~0,14 s y se sostiene. Cíclico en DUR."""
    ks = sorted(keys); idx = [i for i, (tk, _) in enumerate(ks) if tk <= t]
    i = idx[-1] if idx else len(ks) - 1
    tk, v = ks[i]; v0 = ks[i - 1][1]
    if not idx: tk -= DUR
    return v0 + (v - v0) * ease_back((t - tk) / dur)


HEAD_KEYS = [(2.0, -20), (2.5, -38), (4.0, 0), (4.5, 28), (5.0, 44), (7.5, 24), (9.5, 40), (10.5, 12), (11.0, -4)]
TAIL_KEYS = [(7.5, 38), (8.0, 4), (8.5, 38), (9.0, 0)]
STAR_T0, STAR_T1 = 6.3, 6.95                                         # estrella fugaz
STAR_A, STAR_B = np.array([610., 905.]), np.array([1045., 1075.])
WAVES_T = [.9, 4.9, 8.9]                                             # olas que lamen la orilla (efectos.py)


def star_pos(t):
    u = ss(0, 1, (t - STAR_T0) / (STAR_T1 - STAR_T0)) * .85 + .15 * min(max((t - STAR_T0) / (STAR_T1 - STAR_T0), 0), 1)
    return STAR_A + (STAR_B - STAR_A) * u


# ═══════════════════ escenario ═══════════════════
HOR = 1300.0
SUN_X, SUN_R = 785.0, 62.0
DOG_X, DOG_Y, DOG_S = 286.0, 1593.0, 600.0
PAD = 60                                                             # margen lateral de las texturas (paralaje)
PAR = dict(sky=.06, far=.16, sea=.22, hill=.5, fg=1.15)


def catmull(pts, k=8, closed=False):
    P = np.array(pts, np.float64); n = len(P); out = []
    for i in (range(n) if closed else range(n - 1)):
        p0, p1, p2, p3 = P[(i - 1) % n], P[i], P[(i + 1) % n], P[(i + 2) % n]
        if not closed: p0 = P[max(i - 1, 0)]; p3 = P[min(i + 2, n - 1)]
        for j in range(k):
            t = j / k; t2, t3 = t * t, t * t * t
            out.append(tuple(.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3)))
    if not closed: out.append(tuple(P[-1]))
    return out


HILL = catmull([(-140, 1712), (0, 1650), (120, 1614), (230, 1597), (330, 1592), (430, 1597), (540, 1620), (680, 1660),
                (840, 1702), (1000, 1734), (1220, 1758)], 10)
_HX = np.array([p[0] for p in HILL]); _HY = np.array([p[1] for p in HILL])


def hill_y(x): return np.interp(x, _HX, _HY)


ISL_L = catmull([(-90, 1301), (-20, 1276), (60, 1258), (130, 1252), (190, 1266), (250, 1288), (300, 1301)], 6)
ISL_R = catmull([(905, 1301), (950, 1288), (1000, 1281), (1050, 1286), (1110, 1296), (1140, 1301)], 6)


def _cap(p, q, w, n=10):
    dx, dy = q[0] - p[0], q[1] - p[1]; L = math.hypot(dx, dy) + 1e-9; nx, ny = -dy / L, dx / L
    a0 = math.atan2(ny, nx); pts = []
    for i in range(n + 1):                                           # media vuelta alrededor de q pasando por la punta
        a = a0 - math.pi * i / n; pts.append((q[0] + w / 2 * math.cos(a), q[1] + w / 2 * math.sin(a)))
    for i in range(n + 1):
        a = a0 - math.pi - math.pi * i / n; pts.append((p[0] + w / 2 * math.cos(a), p[1] + w / 2 * math.sin(a)))
    return pts


def _ell(cx, cy, rx, ry, n=32, rot=0.):
    c, s = math.cos(rot), math.sin(rot)
    return [(cx + rx * math.cos(TAU * i / n) * c - ry * math.sin(TAU * i / n) * s,
             cy + rx * math.cos(TAU * i / n) * s + ry * math.sin(TAU * i / n) * c) for i in range(n)]


def rot(pts, piv, a):
    c, s = math.cos(a), math.sin(a)
    return [(piv[0] + (x - piv[0]) * c - (y - piv[1]) * s, piv[1] + (x - piv[0]) * s + (y - piv[1]) * c) for x, y in pts]


# ═══════════════════ el perro (unidades: alto sentado ≈ 1, y hacia arriba, mira a la derecha) ═══════════════════
TORSO = catmull([(-.28, .10), (-.305, .21), (-.255, .32), (-.15, .43), (-.04, .53), (.04, .62), (.095, .70), (.125, .78),
                 (.20, .815), (.255, .75), (.278, .63), (.288, .51), (.272, .42), (.24, .36), (.19, .31), (.10, .275), (.035, .225),
                 (.005, .11), (-.05, .03), (-.18, .0)], 5, closed=True)
HAUNCH = _ell(-.12, .18, .175, .168)
HIND = [(-.04, 0.), (.115, 0.), (.12, .032), (.085, .05), (-.02, .052)]
LEG_N = [(.214, .40), (.276, .40), (.27, .045), (.31, .022), (.305, 0.), (.205, 0.), (.21, .05)]
LEG_F = [(.138, .34), (.19, .34), (.186, .042), (.218, .016), (.212, 0.), (.132, 0.)]
PIVOT = (.18, .80)
SKULL = _ell(.215, .885, .108, .088, rot=.05)
MUZZLE = catmull([(.265, .92), (.33, .907), (.40, .887), (.433, .872), (.438, .846), (.424, .828), (.37, .815), (.31, .80),
                  (.255, .80)], 4, closed=True)
NOSE = _ell(.428, .858, .022, .021)
OCCIPUT = _ell(.155, .835, .075, .07)
EAR = [(-.03, 0.), (.04, 0.), (.056, -.06), (.047, -.13), (.016, -.165), (-.02, -.152), (-.042, -.08)]


def head_theta(t):
    th = snap(HEAD_KEYS, t)
    if STAR_T0 - .2 <= t < 7.5 + .14:                                 # sigue a la estrella fugaz (fuera del pulso, a propósito)
        hx_, hy_ = DOG_X + .30 * DOG_S, DOG_Y - .90 * DOG_S
        def aim(tt):
            p = star_pos(min(tt, STAR_T1)); return min(max(math.degrees(math.atan2(hy_ - p[1], p[0] - hx_)) - 8, 6), 62)
        if t < 7.5:
            w = ss(STAR_T0 - .2, STAR_T0 + .05, t); return th * (1 - w) + aim(t) * w
        return aim(7.5) + (24 - aim(7.5)) * ease_back((t - 7.5) / .14)
    return th


def dog_shapes(t, ox):
    """Polígonos del perro en pantalla (x desplazada por el paralaje de la colina)."""
    S = DOG_S
    def scr(pts): return [(DOG_X + ox + x * S, DOG_Y - y * S) for x, y in pts]
    br = 1 + .010 * math.sin(TAU * 4 * t / DUR)                      # respira (4 veces por ciclo)
    torso = [(x, y * br if y > .3 else y) for x, y in TORSO]
    out = [torso, HAUNCH, HIND, LEG_N, LEG_F]
    th = math.radians(head_theta(t)); dth = head_theta(t) - head_theta((t - .1) % DUR)
    head = [SKULL, MUZZLE, NOSE, OCCIPUT]
    ear_a = -.62 * th + math.radians(np.clip(-.9 * dth, -14, 14)) + .04 * math.sin(TAU * 3 * t / DUR)
    ear = rot([(.175 + x, .915 + y) for x, y in EAR], (.175, .915), ear_a)
    head = [rot(p, PIVOT, th) for p in head + [ear]]
    out += [_ell(PIVOT[0] - .01, PIVOT[1] - .03, .085, .075)] + head
    # cola: en reposo sobre el pasto, hacia atrás; en el pulso se levanta y cae
    lift = math.radians(snap(TAIL_KEYS, t, .16)); a = math.radians(192) - lift
    base = (-.285, .12); pts = [base]; ws = []
    for i in range(1, 11):
        l = i / 10; a_i = a - lift * .9 * l - math.radians(6) * l
        x, y = pts[-1]; pts.append((x + .045 * math.cos(a_i), y + .045 * math.sin(a_i)))
    top, bot = [], []
    for i, (x, y) in enumerate(pts):
        p, q = pts[max(i - 1, 0)], pts[min(i + 1, 10)]; dx, dy = q[0] - p[0], q[1] - p[1]; d = math.hypot(dx, dy) + 1e-9
        w = .036 * (1 - i / 10) ** .7 + .008 + .006 * math.sin(i * 2.3)
        top.append((x - dy / d * w, y + dx / d * w)); bot.append((x + dy / d * w, y - dx / d * w))
    out.append(top + bot[::-1])
    return [scr(p) for p in out]


# ═══════════════════ pasto, luciérnagas, polvo ═══════════════════
_r = np.random.default_rng(25)
TUFT_X = np.sort(np.concatenate([np.arange(-60, 1150, 6.5) + _r.uniform(-2.5, 2.5, len(np.arange(-60, 1150, 6.5)))]))
TUFT_H = _r.uniform(9, 30, len(TUFT_X)) * (1 + .7 * (_r.uniform(0, 1, len(TUFT_X)) < .12))
TUFT_L = _r.normal(.15, .25, len(TUFT_X))
TUFT_H[(TUFT_X > DOG_X - 140) & (TUFT_X < DOG_X + 190)] *= .55       # el pasto no tapa las patas

FG_N = 70
FG_X = np.sort(_r.uniform(-120, 1200, FG_N)); FG_H = _r.uniform(150, 330, FG_N); FG_W = _r.uniform(8, 18, FG_N)
FG_L = _r.normal(.12, .3, FG_N); FG_PH = _r.uniform(0, TAU, FG_N)

FF_N = 56
FF = dict(t0=_r.uniform(4.3, 8.3, FF_N), life=_r.uniform(1.9, 2.8, FF_N), x=_r.uniform(10, 1070, FF_N),
          dy=_r.uniform(15, 150, FF_N), vy=_r.uniform(50, 105, FF_N), sw=_r.uniform(10, 32, FF_N), fs=_r.uniform(.5, 1.1, FF_N),
          fb=_r.uniform(.8, 1.7, FF_N), ph=_r.uniform(0, TAU, FF_N), ph2=_r.uniform(0, TAU, FF_N), r=_r.uniform(.7, 1.25, FF_N))
DUST_N = 80
DUST = dict(x=_r.uniform(0, W, DUST_N), y=_r.uniform(1060, 1480, DUST_N), kx=_r.integers(1, 3, DUST_N), ky=_r.integers(1, 4, DUST_N),
            ax=_r.uniform(15, 45, DUST_N), ay=_r.uniform(8, 25, DUST_N), p1=_r.uniform(0, TAU, DUST_N), p2=_r.uniform(0, TAU, DUST_N),
            b=_r.uniform(.3, 1, DUST_N), kt=_r.integers(2, 6, DUST_N))


def fireflies(t):
    """(x, y, intensidad) de cada luciérnaga viva: suben del pasto, se mecen y parpadean."""
    out = []
    for i in range(FF_N):
        age = t - FF['t0'][i]; L = FF['life'][i]
        if not 0 < age < L: continue
        x = FF['x'][i] + FF['sw'][i] * math.sin(TAU * FF['fs'][i] * age + FF['ph'][i])
        y = hill_y(FF['x'][i]) + FF['dy'][i] - FF['vy'][i] * age - 6 * math.sin(TAU * 1.3 * FF['fs'][i] * age)
        blink = .3 + .7 * max(0., math.sin(TAU * FF['fb'][i] * age + FF['ph2'][i])) ** 1.5
        env = ss(0, .45, age) * (1 - ss(L - .7, L, age))
        out.append((x, y, blink * env * FF['r'][i]))
    return out


# ═══════════════════ texturas fijas ═══════════════════
def fft_noise(h, w, fx0, fy0, p, seed):
    r = np.random.default_rng(seed)
    fy = np.fft.fftfreq(h)[:, None]; fx = np.fft.fftfreq(w)[None, :]
    amp = 1 / (1 + (fx / fx0) ** 2 + (fy / fy0) ** 2) ** p; amp[0, 0] = 0
    x = np.real(np.fft.ifft2(np.fft.fft2(r.standard_normal((h, w))) * amp))
    return ((x - x.mean()) / x.std()).astype(f32)


def splat(img, xs, ys, vals):
    xi = np.floor(xs).astype(int); yi = np.floor(ys).astype(int); fx = xs - xi; fy = ys - yi
    h, w = img.shape
    for dx, dy, wt in ((0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)), (0, 1, (1 - fx) * fy), (1, 1, fx * fy)):
        X, Y = xi + dx, yi + dy; ok = (X >= 0) & (X < w) & (Y >= 0) & (Y < h)
        np.add.at(img, (Y[ok], X[ok]), (vals * wt)[ok])


def make_stars():
    """Tres grupos de estrellas (parpadean con fases distintas) y la vía láctea, con margen lateral para el paralaje."""
    r = np.random.default_rng(7); w = W + 2 * PAD; hh = int(HOR)
    groups = []
    for g in range(3):
        n = 700; xs = r.uniform(0, w, n); ys = r.uniform(0, hh - 6, n)
        mag = r.pareto(2.4, n) * .25 + .12
        im = np.zeros((hh, w), f32); splat(im, xs, ys, np.minimum(mag, 3.2))
        big = mag > 1.1
        im2 = np.zeros((hh, w), f32); splat(im2, xs[big], ys[big], mag[big] * 2.2)
        groups.append(gaussian_filter(im, .55) * 2.6 + gaussian_filter(im2, 2.2) * .9)
    # vía láctea: una banda que sube desde el horizonte, a la izquierda, hacia la derecha, por detrás del perro
    yy, xx = np.mgrid[0:hh, 0:w].astype(f32)
    a = np.array([-160., 1250.]); b = np.array([w + 60., 640.]); d = b - a; d /= np.linalg.norm(d); nrm = np.array([-d[1], d[0]])
    s = (xx - a[0]) * nrm[0] + (yy - a[1]) * nrm[1]
    along = (xx - a[0]) * d[0] + (yy - a[1]) * d[1]
    cl = fft_noise(hh, w, .02, .02, 1.1, 11); cl2 = fft_noise(hh, w, .006, .006, 1.2, 12)
    width = 175 * (1 + .25 * cl2)
    band = np.exp(-(s / width) ** 2) * (.55 + .45 * np.clip(.5 + .45 * cl, 0, 1.4))
    lane = np.exp(-((s - 25 - 30 * cl2) / 34) ** 2) * (.5 + .5 * np.clip(.5 + .5 * fft_noise(hh, w, .03, .03, 1., 13), 0, 1))
    mw = np.clip(band - .75 * lane * np.exp(-(s / width) ** 2), 0, None) * (.6 + .4 * sst(0, 1400, along))
    ns = 9000; px = r.uniform(0, w, ns); py = r.uniform(0, hh, ns)
    keep = r.uniform(0, 1, ns) < np.interp(np.abs((px - a[0]) * nrm[0] + (py - a[1]) * nrm[1]), [0, 160, 320], [1, .35, 0])
    sim = np.zeros((hh, w), f32); splat(sim, px[keep], py[keep], r.uniform(.15, .7, keep.sum()).astype(f32))
    core = np.exp(-(s / (width * .45)) ** 2)[..., None]
    col = np.array([.78, .52, .92], f32) * (1 - core) + np.array([1., .86, .74], f32) * core
    MW = (mw[..., None] * col * .42 + gaussian_filter(sim, .5)[..., None] * np.array([1., .92, .86], f32) * 1.3).astype(f32)
    return groups, MW


SEA_W = 1536


def make_sea():
    h = H - int(HOR)
    a = fft_noise(h, SEA_W, .04, .9, 1.0, 21)                        # vetas largas (rizos del agua)
    b = fft_noise(h, SEA_W, .12, 1.4, .9, 22)
    return a, b


# ═══════════════════ texto ═══════════════════
def layout_text():
    T = CFG['tipografia']; kw = (CFG.get('PALABRA_CLAVE') or '').lower()
    f_ph = ImageFont.truetype(F_TIT, T['frase_px']); f_hook = ImageFont.truetype(F_SMALL, T['gancho_px']); f_sig = ImageFont.truetype(F_IT, T['firma_px'])
    lines = [l.strip() for l in CFG['FRASE'].split('|')]
    base = Image.new('L', (W, H), 0); acc = Image.new('L', (W, H), 0)
    db, da = ImageDraw.Draw(base), ImageDraw.Draw(acc); items = []
    y = SAFE_TOP + 52; x = MARGIN_L; tr = .16 * T['gancho_px']
    for ch in CFG['GANCHO'].upper():
        db.text((x, y), ch, font=f_hook, fill=255, anchor='ls'); x += f_hook.getlength(ch) + tr
    items.append(((MARGIN_L, y - int(T['gancho_px'] * .72), int(x - tr), y + 4), 'gancho'))
    lh = int(T['frase_px'] * 1.04); y += 22 + lh
    for ln in lines:
        x = MARGIN_L
        for w in ln.split(' '):
            core = ''.join(c for c in w.lower() if c.isalpha())
            d = da if (kw and core == kw) else db
            d.text((x, y), w, font=f_ph, fill=255, anchor='ls')
            items.append((d.textbbox((x, y), w, font=f_ph, anchor='ls'), f'frase:{w}'))
            x += f_ph.getlength(w + ' ')
        y += lh
    y += int(T['firma_px'] * .1) - int(lh * .35)
    db.text((MARGIN_L, y), CFG['AUTOR'], font=f_sig, fill=255, anchor='ls')
    items.append((db.textbbox((MARGIN_L, y), CFG['AUTOR'], font=f_sig, anchor='ls'), 'firma'))
    return np.asarray(base, f32) / 255, np.asarray(acc, f32) / 255, items, lines


def validate_static(items, lines):
    errs = []
    words = [w for w in CFG['FRASE'].replace('|', ' ').split() if any(c.isalnum() for c in w)]
    if len(words) > 20: errs.append(f'la frase tiene {len(words)} palabras (máx. 20)')
    if not 3 <= len(lines) <= 4: errs.append(f'la frase ocupa {len(lines)} líneas (deben ser 3-4)')
    if CFG['tipografia']['frase_px'] < 64: errs.append('cuerpo de la frase < 64 px')
    for (x0, y0, x1, y1), name in items:
        if y0 < SAFE_TOP or y1 > SAFE_BOTTOM or x1 > SAFE_RIGHT or x0 < 0: errs.append(f'{name} fuera de la zona segura: {(x0, y0, x1, y1)}')
    return errs, len(words)


# ═══════════════════ cielo ═══════════════════
def _ramp(v, stops):
    xs = np.array([s[0] for s in stops]); cs = np.array([s[1] for s in stops])
    return np.stack([np.interp(v, xs, cs[:, i]) for i in range(3)], -1).astype(f32)


DUSK = [(0, (1., .80, .46)), (.035, (1., .58, .20)), (.10, (.98, .36, .16)), (.19, (.86, .20, .30)), (.30, (.56, .11, .38)),
        (.44, (.27, .065, .33)), (.62, (.13, .035, .22)), (1.2, (.065, .022, .14))]
NIGHT = [(0, (.62, .24, .42)), (.05, (.44, .15, .40)), (.15, (.26, .085, .36)), (.30, (.15, .05, .28)), (.5, (.085, .03, .19)),
         (1.2, (.04, .016, .10))]


def sky_rows(ph):
    v = (HOR - np.arange(int(HOR))) / 1000.
    return _ramp(v, DUSK) * (1 - ph) + _ramp(v, NIGHT) * ph


SUP = 2
FIG = hx(CFG['colores']['figura'])


class Film:
    def __init__(self):
        self.tb, self.ta, self.items, self.lines = layout_text()
        self.tmask = np.maximum(self.tb, self.ta)
        box = np.zeros((H, W), f32)
        for (x0, y0, x1, y1), _ in self.items: box[max(int(y0) - 10, 0):int(y1) + 10, max(int(x0) - 10, 0):int(x1) + 10] = 1
        self.tzone = np.clip(gaussian_filter(dil(box, 26), 18) * 1.3, 0, 1)
        yy, xx = np.mgrid[0:H, 0:W].astype(f32); self.yy, self.xx = yy, xx
        self.vig = (1 - ((xx / W - .5) ** 2 * .5 + (yy / H - .45) ** 2 * .7) * .6).astype(f32)
        self.stars, self.mw = make_stars()
        hh = int(HOR)
        fade = sst(0, 140, HOR - np.arange(hh))[:, None].astype(f32)
        keep = (1 - .93 * self.tzone[:hh])
        self.stars = [g * fade * self._pad(keep) for g in self.stars]
        self.mw = self.mw * (fade * self._pad(keep))[..., None]
        self.seaA, self.seaB = make_sea()
        self.cream, self.gold, self.gold_n = hx(CFG['colores']['texto']), hx(CFG['colores']['acento']), hx(CFG['colores']['acento_noche'])
        # dirección hacia el sol (borde de luz) en la franja de las siluetas
        self.r0, self.r1 = 900, H
        dx, dy = SUN_X - xx[self.r0:], HOR - 10 - yy[self.r0:]; dl = np.hypot(dx, dy) + 1e-6
        self.sdx, self.sdy, self.sdl = dx / dl, dy / dl, dl

    @staticmethod
    def _pad(a):
        return np.pad(a, ((0, 0), (PAD, PAD)), mode='edge')

    def crop(self, a, off):
        """Ventana con desplazamiento subpíxel (paralaje) sobre una textura con margen PAD."""
        o = PAD - off; i = int(math.floor(o)); f = o - i
        return a[:, i:i + W] * (1 - f) + a[:, i + 1:i + 1 + W] * f

    # ── siluetas: colina + pasto + perro (capa media), islas (lejos), pasto cercano (primer plano) ──
    def silhouettes(self, t):
        oh, of, ofg = drift(t, PAR['hill']), drift(t, PAR['far']), drift(t, PAR['fg'])
        M = Image.new('L', (W * SUP, H * SUP), 0); d = ImageDraw.Draw(M)
        P = lambda pts, ox=0, oy=0: [((x + ox) * SUP, (y + oy) * SUP) for x, y in pts]
        d.polygon(P(HILL + [(1220, 1960), (-140, 1960)], oh), fill=255)
        for i, x in enumerate(TUFT_X):                                     # pasto de la cresta, mecido por el viento
            y = hill_y(x) + 4; h = TUFT_H[i]
            sw = TUFT_L[i] + .22 * math.sin(TAU * 2 * t / DUR + x * .013) + .07 * math.sin(TAU * 5 * t / DUR + x * .05)
            tip = (x + oh + h * sw, y - h * (1 - .1 * abs(sw)))
            d.polygon(P([(x + oh - 1.7, y), tip, (x + oh + 1.7, y)]), fill=255)
        for shp in dog_shapes(t, oh): d.polygon(P(shp), fill=255)
        I = Image.new('L', (W * SUP, H * SUP), 0); di = ImageDraw.Draw(I)
        di.polygon(P(ISL_L, of), fill=255); di.polygon(P(ISL_R, of), fill=255)
        IR = Image.new('L', (W * SUP, H * SUP), 0); dr = ImageDraw.Draw(IR)
        for isl in (ISL_L, ISL_R): dr.polygon(P([(x, 2 * HOR - y) for x, y in isl], of), fill=255)
        G = Image.new('L', (W * SUP, H * SUP), 0); dg = ImageDraw.Draw(G)
        for i in range(FG_N):                                              # pasto cercano, desenfocado
            x0 = FG_X[i] + ofg; h = FG_H[i]; w = FG_W[i]
            sw = FG_L[i] + .16 * math.sin(TAU * 2 * t / DUR + FG_PH[i]) + .05 * math.sin(TAU * 6 * t / DUR + 2 * FG_PH[i])
            pts_l, pts_r = [], []
            for k in range(7):
                l = k / 6; bend = sw * h * l * l
                cx, cy = x0 + bend, 1935 - h * l * (1 - .08 * abs(sw) * l); ww = w * (1 - l) * .5 + .6
                pts_l.append((cx - ww, cy)); pts_r.append((cx + ww, cy))
            dg.polygon([(x * SUP, y * SUP) for x, y in pts_l + pts_r[::-1]], fill=255)
        f = lambda im: np.asarray(im.resize((W, H), Image.BOX), f32) / 255
        return f(M), f(I), f(IR), f(G)

    def frame(self, phi):
        t = phi * DUR; ph = sky_phase(t); so = stars_on(t)
        img = np.zeros((H, W, 3), f32); hh = int(HOR)
        rows = sky_rows(ph)
        img[:hh] = rows[:, None, :]
        osk = drift(t, PAR['sky']); sun_x = SUN_X + osk
        # resplandor del sol, banda del horizonte
        cap = sun_cap(t); sy = HOR + SUN_R - cap
        r = np.hypot(self.xx[:hh] - sun_x, (self.yy[:hh] - sy) * 1.25)
        gl = (1 - ph) * (.55 + .45 * ss(-24, 26, cap))
        img[:hh] += (np.array([1., .52, .18], f32) * (np.exp(-r / 300) * .42 * gl)[..., None]
                     + np.array([1., .74, .40], f32) * (np.exp(-r / 95) * .45 * gl)[..., None])
        band = np.exp(-(HOR - self.yy[:hh, :1]) / 55)
        img[:hh] += band[..., None] * (np.array([1., .62, .30], f32) * .32 * (1 - ph) + np.array([.62, .22, .46], f32) * .16 * ph)
        # vía láctea y estrellas (parpadean en tres grupos, con frecuencias enteras en el ciclo)
        if so > 0:
            mw = self.crop(self.mw.transpose(2, 0, 1).reshape(3 * hh, -1), osk).reshape(3, hh, W).transpose(1, 2, 0)
            img[:hh] += mw * ss(.6, 1, ph)
            st = np.zeros((hh, W), f32)
            for k, g in enumerate(self.stars):
                tw = .72 + .28 * math.sin(TAU * (3 + 2 * k) * t / DUR + 1.7 * k)
                st += self.crop(g, osk) * tw
            img[:hh] += (st * so)[..., None] * np.array([1., .93, .86], f32)
        # disco solar, recortado por el horizonte
        if cap > -SUN_R * .2:
            rr = np.hypot(self.xx[:hh] - sun_x, self.yy[:hh] - sy)
            disc = sst(SUN_R, SUN_R - 1.5, rr)
            img[:hh] += (np.array([1.25, 1.06, .80], f32) - img[:hh]) * disc[..., None]
        # estrella fugaz (fuera de la caja del texto)
        if STAR_T0 <= t <= STAR_T1 + .05:
            L = Image.new('L', (W * SUP, H * SUP), 0); dl_ = ImageDraw.Draw(L)
            u = (t - STAR_T0) / (STAR_T1 - STAR_T0); hp_ = star_pos(t)
            e = ss(0, .12, u) * (1 - ss(.82, 1.05, u))
            for k in range(14):
                a_ = star_pos(t - .022 * k); b_ = star_pos(t - .022 * (k + 1))
                v = int(255 * e * (1 - k / 14) ** 1.6)
                if v > 0: dl_.line([(a_[0] * SUP, a_[1] * SUP), (b_[0] * SUP, b_[1] * SUP)], fill=v, width=int((3.2 - k * .16) * SUP))
            ls = np.asarray(L.resize((W, H), Image.BOX), f32) / 255
            ls = ls + gaussian_filter(ls, 4) * 1.4
            img += ls[..., None] * np.array([1., .92, .78], f32)
        # mar: refleja el cielo, rizos que viajan, destellos bajo el sol
        sea = self.sea(t, ph, rows, sun_x, cap)
        img[hh:] = sea
        F, I, IR, G = self.silhouettes(t)
        # islas lejanas: casi negras, con la bruma del horizonte
        haze = rows[-6] * .14
        img = img * (1 - I[..., None]) + (FIG * .7 + haze) * I[..., None]
        img = img * (1 - (IR * .8)[..., None]) + (FIG + haze * .5) * (IR * .8)[..., None]
        # olas suaves que lamen la orilla de la colina (las oye efectos.py)
        img += self.foam(t, ph)
        # polvo en la luz del atardecer
        if ph < .98:
            img += self.dust(t, ph)
        # colina, pasto y perro: negro, con borde de luz del lado del cielo claro
        r0 = self.r0; a = F[r0:]
        e = 2.2
        a2 = map_coordinates(a, [self.yy[r0:] + self.sdy * e, self.xx[r0:] + self.sdx * e], order=1, mode='nearest')
        rim_sun = np.clip(a - a2, 0, 1) * np.exp(-self.sdl / 900)
        up = np.roll(a, 2, axis=0); up[:2] = 0
        rim_sky = np.clip(a - up, 0, 1)
        warm = (1 - ph) * (.55 + .45 * ss(-24, 26, cap))
        rimc = (np.array([1., .62, .32], f32) * (rim_sun * 1.35 * warm + rim_sky * .25 * (1 - ph))[..., None]
                + np.array([.62, .42, .85], f32) * (rim_sky * .30 * ph)[..., None])
        halo = gaussian_filter(a, 7) * (1 - a)
        hc = np.array([1., .5, .25], f32) * (halo * .18 * warm * np.exp(-self.sdl / 700))[..., None]
        sub = img[r0:]
        img[r0:] = sub * (1 - a[..., None]) + FIG * a[..., None] + rimc + hc
        # luciérnagas
        img += self.flies(t, ph)
        # primer plano: pasto cercano, desenfocado
        fg = gaussian_filter(G, 2.6)
        img = img * (1 - fg[..., None]) + FIG * .85 * fg[..., None]
        img *= self.vig[..., None]
        knee = .84; img = np.where(img > knee, knee + .16 * (1 - np.exp(-(img - knee) / .16)), img)
        n = int(round(phi * (N - 1))) % (N - 1)
        img += np.random.default_rng(n).normal(0, .008, (H, W, 1)).astype(f32)
        # texto: crema del sol teñida por la luz del cielo; «estrellas» se enciende de noche
        tint = rows[int(HOR) - 120]; tint = tint / max(float(tint.max()), 1e-3)
        tc = np.clip(self.cream * .85 + tint * .15, 0, 1)
        kn = keyword_night(t)
        gc = np.clip((self.gold * (1 - kn) + self.gold_n * kn) * .9 + tint * .1, 0, 1)
        img = img * (1 - self.tb[..., None]) + tc * self.tb[..., None]
        img = img * (1 - self.ta[..., None]) + gc * self.ta[..., None]
        return np.clip(img, 0, 1).astype(f32)

    def sea(self, t, ph, rows, sun_x, cap):
        hh = int(HOR); h = H - hh
        d = np.arange(h, dtype=f32)[:, None]
        vref = np.clip(d * .55 + 2, 0, hh - 1)
        base = rows[(hh - 1 - vref).astype(int)[:, 0]]                    # el cielo reflejado (más claro cerca del horizonte)
        osea = drift(t, PAR['sea'])
        sh = int(round(SEA_W * t / DUR)) % SEA_W                          # los rizos viajan un ciclo entero
        cols = (np.arange(W) - int(round(osea)) + sh) % SEA_W
        A = self.seaA[:, cols]; B = self.seaB[:, (np.arange(W) - int(round(osea)) - 2 * sh) % SEA_W]
        persp = np.exp(-d / 220)
        mod = 1 + (A * .22 + B * .12) * (.35 + .65 * (1 - persp))
        col = base[:, None, :] * np.array([.80, .66, .74], f32) * mod[..., None]
        col *= (1 - .55 * sst(0, 560, d))[..., None]
        # columna de destellos bajo el sol y bajo la vía láctea
        gx = (np.arange(W)[None] - sun_x) / (34 + d * .55)
        sp = sst(.9, 1.9, A * .7 + B * .6)
        glit = np.exp(-gx ** 2) * sp * np.exp(-d / 380) * (1 - ph) * (.5 + .5 * ss(-24, 26, cap))
        col += glit[..., None] * np.array([1., .74, .40], f32) * 1.3
        col += (sst(1.6, 2.4, B * 1.1 + A * .4) * np.exp(-d / 300) * ph * .16)[..., None] * np.array([.85, .70, 1.], f32)
        return col

    def foam(self, t, ph):
        out = np.zeros((H, W, 3), f32); oh = drift(t, PAR['hill'])
        x = np.arange(W); xs = x - oh; yb = hill_y(xs)
        amp = sum(math.exp(-((t - w0) % DUR) / 1.4) * (1 - math.exp(-((t - w0) % DUR) / .25)) for w0 in WAVES_T)
        amp = .35 + .65 * min(amp, 1.2)
        k = (xs > 520) * sst(520, 700, xs)
        mod = .55 + .45 * np.sin(xs * .045 + TAU * 3 * t / DUR) * np.sin(xs * .013 - TAU * t / DUR)
        for j in range(16):
            y = (yb - 3 - j).astype(int); ok = (y > HOR) & (y < H)
            v = k * mod * amp * math.exp(-j / 4.5) * .45
            c = np.array([1., .70, .45], f32) * (1 - ph) + np.array([.70, .52, .90], f32) * ph * .6
            out[y[ok], x[ok]] += v[ok, None] * c
        return out

    def dust(self, t, ph):
        L = np.zeros((H, W), f32); D = DUST
        x = D['x'] + D['ax'] * np.sin(TAU * D['kx'] * t / DUR + D['p1']) + drift(t, .3)
        y = D['y'] + D['ay'] * np.sin(TAU * D['ky'] * t / DUR + D['p2'])
        tw = .5 + .5 * np.sin(TAU * D['kt'] * t / DUR + D['p1'] * 2)
        near = np.exp(-np.hypot(x - SUN_X, y - HOR) / 450)
        splat(L, x % W, y, (D['b'] * tw * (.25 + near)).astype(f32))
        L = gaussian_filter(L, 1.3) * 7 + gaussian_filter(L, 5) * 14
        return L[..., None] * np.array([1., .70, .38], f32) * (1 - ph) * .5

    def flies(self, t, ph):
        ff = fireflies(t)
        if not ff: return 0.
        L = np.zeros((H, W), f32); oh = drift(t, PAR['hill'])
        xs = np.array([f[0] + oh for f in ff]); ys = np.array([f[1] for f in ff]); vs = np.array([f[2] for f in ff], f32)
        splat(L, xs, ys, vs)
        core = gaussian_filter(L, 1.6) * 16; glow = gaussian_filter(L, 10) * 300
        return core[..., None] * np.array([1., .93, .62], f32) + glow[..., None] * np.array([1., .74, .30], f32) * .5

    def contrast_check(self, img):
        L = lum(img); worst = (99., '')
        for bb, name in self.items:
            x0, y0, x1, y1 = (int(round(v)) for v in bb)
            x0, y0 = max(x0 - 6, 0), max(y0 - 6, 0); x1, y1 = min(x1 + 6, W), min(y1 + 6, H)
            tm = self.tmask[y0:y1, x0:x1]; core = ero(tm, 1) > .95
            if not core.any(): core = tm > .9
            bgm = (dil(tm, 3) < .02) & (dil(tm, 6) > .02)
            lt, lb = L[y0:y1, x0:x1][core], L[y0:y1, x0:x1][bgm]
            if len(lt) and len(lb): worst = min(worst, (cratio(np.percentile(lt, 2), np.percentile(lb, 98)), name))
        return worst


def to8(img): return (np.clip(img, 0, 1) * 255 + .5).astype(np.uint8)


_FILM = None


def _work(n):
    phi = (n % (N - 1)) / (N - 1)
    img = _FILM.frame(phi); b = to8(img)
    return n, b.tobytes(), _FILM.contrast_check(img), hashlib.md5(b.tobytes()).hexdigest() if n in (0, N - 1) else None


def main():
    global _FILM
    ap = argparse.ArgumentParser(); ap.add_argument('--stills', nargs='*', type=float); ap.add_argument('--jobs', type=int, default=4)
    a = ap.parse_args()
    film = Film(); _FILM = film
    errs, nw = validate_static(film.items, film.lines)
    if errs: sys.exit('✗ reglas de ALQUIMIA.md:\n  ' + '\n  '.join(errs))
    print(f'✓ texto: {nw} palabras, {len(film.lines)} líneas, {CFG["tipografia"]["frase_px"]} px, dentro de la zona segura', flush=True)
    if a.stills is not None:
        os.makedirs(os.path.join(BUILD, 'stills'), exist_ok=True)
        for ts in a.stills:
            img = film.frame(ts / DUR); p = os.path.join(BUILD, 'stills', f't_{ts:05.2f}.png'); Image.fromarray(to8(img)).save(p)
            print(p, 'contraste mín. %.2f (%s)' % film.contrast_check(img), flush=True)
        return
    out = os.path.join(BUILD, 'video.mp4')
    ff = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS),
                           '-i', '-', '-c:v', 'libx264', '-preset', 'slow', '-qp', '14', '-pix_fmt', 'yuv420p',
                           '-force_key_frames', f'expr:eq(n,0)+eq(n,{N - 1})', '-x264-params', 'keyint=400:min-keyint=1:scenecut=0',
                           '-r', str(FPS), '-movflags', '+faststart', out], stdin=subprocess.PIPE)
    import multiprocessing as mp
    md5 = {}; cmin = (99., '')
    with mp.get_context('fork').Pool(a.jobs) as pool:
        for n, b, cc, h in pool.imap(_work, range(N), chunksize=1):
            if n == 0: Image.frombytes('RGB', (W, H), b).save(os.path.join(HERE, f'{CFG["SALIDA"]}_miniatura.png'))
            if h: md5[n] = h
            cmin = min(cmin, (float(cc[0]), cc[1]))
            ff.stdin.write(b)
            if n % 30 == 0: print(f'  cuadro {n}/{N}', flush=True)
    ff.stdin.close(); ff.wait()
    if ff.returncode: sys.exit('✗ ffmpeg falló')
    rep = {'cuadros': N, 'md5_primero': md5[0], 'md5_ultimo': md5[N - 1], 'identicos': md5[0] == md5[N - 1],
           'contraste_min': round(cmin[0], 2), 'contraste_min_en': cmin[1]}
    json.dump(rep, open(os.path.join(BUILD, 'render.json'), 'w'), indent=2, ensure_ascii=False)
    print(json.dumps(rep, ensure_ascii=False))
    if not rep['identicos']: sys.exit('✗ el primer y el último cuadro renderizados no son idénticos')
    if cmin[0] < 7: sys.exit(f'✗ contraste {cmin[0]:.2f}:1 < 7:1 en {cmin[1]}')


if __name__ == '__main__':
    main()
