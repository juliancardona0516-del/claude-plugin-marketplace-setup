#!/usr/bin/env python3
"""Alquimia Visual — renderizador en estilo 2.5D Pixel Art (diorama de píxeles con luz, niebla y tilt-shift).

Lee config.json y:
  * valida las reglas de ALQUIMIA.md (palabras, líneas, tamaño, zona segura, contraste ≥ 7:1 en cada cuadro);
  * dibuja por capas a resolución de píxel (270×480, escala 4): cielo, ladera lejana, niebla, cuadra de casas con
    la ventana de la familia, andén con faroles, primer plano; cada capa con su paralaje, su desenfoque de
    tilt-shift y luz real (faroles, la ventana y su sombra sobre el andén, el árbol que cambia de color);
  * METAFORA "barrio-navidad": una familia en silueta se separa, brinda, ríe y vuelve a abrazarse;
  * todo es cíclico: φ = (n mod (N-1)) / (N-1), el último cuadro es, bit a bit, el primero;
  * codifica en H.264 (-qp 14) y guarda la miniatura PNG del cuadro 0.
Los tiempos de los eventos (chispas, brindis, risas) están en EVENTOS: efectos.py los lee de aquí.
"""
import argparse, colorsys, hashlib, json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, maximum_filter, minimum_filter, zoom

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
W, H, FPS, DUR = CFG['ANCHO'], CFG['ALTO'], CFG['FPS'], CFG['DURACION_S']
N = int(round(FPS * DUR))
BUILD = os.path.join(HERE, 'build'); os.makedirs(BUILD, exist_ok=True)
SAFE_TOP, SAFE_BOTTOM, SAFE_RIGHT = round(.12 * H), round(.80 * H), round(.85 * W)

# ── calendario (segundos): lo usan la imagen y los efectos ──
EVENTOS = {
    'chispas': [2.1, 6.9, 10.2],          # el farol de la derecha parpadea y suelta chispas
    'separarse': [2.5, 3.5],              # del abrazo a la mesa
    'brindis': [3.9, 5.4],                # brazos arriba (choque de vasos al empezar)
    'risa': [5.4, 7.6],
    'acercarse': [7.6, 8.7],              # de la mesa al abrazo
}


def hx(h): h = h.lstrip('#'); return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255


def lum(rgb):
    c = np.asarray(rgb, np.float64); c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    return c[..., 0] * .2126 + c[..., 1] * .7152 + c[..., 2] * .0722


def cratio(a, b): return (max(a, b) + .05) / (min(a, b) + .05)
def smooth(e0, e1, x): t = np.clip((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)
def ero(m, r): return minimum_filter(m, size=2 * r + 1)
def dil(m, r): return maximum_filter(m, size=2 * r + 1)
TAU = 2 * math.pi
INK = hx(CFG['colores']['tinta'])

# ═══════════════════ rejilla de píxeles ═══════════════════
P = 4                                   # 1 píxel del mundo = 4×4 píxeles de pantalla
MX, MY = 12, 8                          # margen para el paralaje (en píxeles del mundo)
SW, SH = W // P + 2 * MX, H // P + 2 * MY
YY, XX = np.mgrid[0:SH, 0:SW].astype(np.float32); XX -= MX; YY -= MY      # coordenadas de pantalla (píxeles del mundo)
_B4 = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], np.float32) / 16 + 1 / 32
BAY = np.tile(_B4, (SH // 4 + 1, SW // 4 + 1))[:SH, :SW]


def rng(seed): return np.random.default_rng(seed)


def layer():  # albedo, alfa, emisivo
    return np.zeros((SH, SW, 3), np.float32), np.zeros((SH, SW), np.float32), np.zeros((SH, SW, 3), np.float32)


def sl(x0, y0, x1, y1):
    return slice(max(int(y0) + MY, 0), max(min(int(y1) + MY, SH), 0)), slice(max(int(x0) + MX, 0), max(min(int(x1) + MX, SW), 0))


def rect(a, x0, y0, x1, y1, v):
    ys, xs = sl(x0, y0, x1, y1); a[ys, xs] = v


def dither(col, x0, y0, x1, y1, amt=.07, seed=0):
    """Color con variación de rampa por Bayer: textura de píxel, banda estrecha."""
    ys, xs = sl(x0, y0, x1, y1)
    n = rng(seed).random((ys.stop - ys.start, xs.stop - xs.start)).astype(np.float32)
    f = 1 + amt * ((n * .6 + BAY[ys, xs] * .4) > .62) - amt * ((n * .6 + BAY[ys, xs] * .4) < .28)
    return np.asarray(col, np.float32)[None, None] * f[..., None]


def upscale(a):
    return np.repeat(np.repeat(a, P, 0), P, 1)


# ═══════════════════ luz que cambia de color (el árbol) ═══════════════════
HUES = [hx('#FFC35A'), hx('#FF4A3A'), hx('#4DFF7E'), hx('#5A8CFF'), hx('#FFC35A')]


def hue(phi):
    k = phi * 4; i = int(k) % 4; f = float(smooth(0, 1, k - int(k)))
    return HUES[i] * (1 - f) + HUES[i + 1] * f


# ═══════════════════ CIELO (paralaje 0,05) ═══════════════════
def make_sky():
    y = (YY / 240.0).clip(0, 1.4)
    top, mid, hor = hx('#05071A'), hx('#0C1233'), hx('#2B2452')
    c = np.where(y[..., None] < .6, top + (mid - top) * (y[..., None] / .6), mid + (hor - mid) * ((y[..., None] - .6) / .8).clip(0, 1))
    c = c * (1 + .04 * (BAY[..., None] - .5))
    # luna menguante
    mx, my, mr = 228, 196, 8
    d = np.hypot(XX - mx, YY - my); d2 = np.hypot(XX - mx - 4, YY - my + 2)
    moon = (d <= mr) & (d2 > mr - .5)
    c = c + hx('#3A3E6A')[None, None] * np.exp(-(d / 34) ** 2)[..., None] * .5
    c[moon] = hx('#F1E6C8') * (.92 + .08 * BAY[moon][:, None])
    r = rng(7); stars = []
    for _ in range(140):
        sx, sy = r.uniform(-10, 280), r.uniform(-6, 225)
        stars.append((int(sx), int(sy), r.uniform(.25, 1), int(r.integers(1, 4)), r.uniform(0, 1)))
    return c.astype(np.float32), stars


# ═══════════════════ LADERA LEJANA (paralaje 0,2) ═══════════════════
def make_far():
    alb, a, emi = layer()
    ht = 232 + 12 * np.sin(XX / 31) + 7 * np.sin(XX / 13 + 1) - 20 * np.exp(-((XX - 195) / 42) ** 2) + 10 * np.exp(-((XX - 40) / 50) ** 2)
    hill = YY >= ht
    a[hill] = 1; alb[hill] = (hx('#121733') * (1 - .25 * ((YY - ht) / 80).clip(0, 1))[..., None])[hill]
    r = rng(11); dots = []
    walls = [hx('#1E2443'), hx('#262B4E'), hx('#2C2747'), hx('#1F2A47')]
    for y0 in range(212, 330, 4):
        x = -12 + int(r.integers(0, 4))
        while x < 282:
            w = int(r.integers(3, 7)); hh = int(r.integers(3, 5))
            if y0 >= ht[min(max(int(y0 + MY), 0), SH - 1), min(max(int(x + MX), 0), SW - 1)] + 1:
                rect(alb, x, y0, x + w, y0 + hh, walls[int(r.integers(0, 4))] * r.uniform(.8, 1.1))
                rect(alb, x, y0 - 1, x + w, y0, hx('#171A30'))                     # techito
                if r.random() < .2:
                    wx = x + int(r.integers(1, max(w - 1, 2)))
                    col = hx('#FFB54F') if r.random() < .75 else hx('#DCE6FF')
                    rect(emi, wx, y0 + 1, wx + 1, y0 + 2, col * r.uniform(.55, .95))
                if r.random() < .12:
                    dots.append((x + int(r.integers(0, w)), y0 - 1, int(r.integers(0, 5)), int(r.integers(1, 5)), r.uniform(0, 1)))
            x += w + int(r.integers(0, 3))
    # un alumbrado en forma de estrella sobre la loma
    cx, cy = 196, 222
    for k in range(10):
        ang = -math.pi / 2 + k * math.pi / 5; rr = 7 if k % 2 == 0 else 3
        for s in np.linspace(0, 1, 6):
            ang2 = -math.pi / 2 + (k + 1) * math.pi / 5; rr2 = 7 if (k + 1) % 2 == 0 else 3
            px = cx + (1 - s) * rr * math.cos(ang) + s * rr2 * math.cos(ang2)
            py = cy + (1 - s) * rr * math.sin(ang) + s * rr2 * math.sin(ang2)
            dots.append((int(round(px)), int(round(py)), 5, 2, k / 10))
    return alb, a, emi, dots


DOT_COLS = [hx('#FF4A4A'), hx('#4CFF7A'), hx('#5AA0FF'), hx('#FFD24A'), hx('#FF5AD0'), hx('#FFE08A')]

# ═══════════════════ CUADRA (paralaje 0,5): casas, ventana, andén, faroles ═══════════════════
GROUND = 418                          # base de las fachadas
WIN = (104, 330, 172, 372)            # ventana grande (x0, y0, x1, y1) en píxeles de pantalla
LAMPS = [(68, 352), (216, 352)]       # cabezas de los faroles (A, B)
HOUSES = [  # x0, x1, techo, alero, color
    (-12, 48, 300, 318, '#2F6F73'), (48, 92, 292, 308, '#A8743A'), (92, 190, 280, 300, '#B0525F'),
    (190, 238, 296, 312, '#3C5A9A'), (238, 282, 304, 320, '#4F7A45')]


def make_mid():
    alb, a, emi = layer()
    r = rng(21); strings = []
    for i, (x0, x1, top, eave, col) in enumerate(HOUSES):
        # techo de teja visto desde arriba
        ys, xs = sl(x0, top, x1, eave)
        yy = YY[ys, xs]; xx = XX[ys, xs]
        row = ((yy - top) % 3 == 0); joint = (((xx + 2 * (((yy - top) // 3) % 2)) % 5) == 0)
        base = hx('#8A3A26') * (.85 + .2 * ((yy - top) / max(eave - top, 1)))[..., None]
        base = base * np.where(row | joint, .72, 1)[..., None] * (1 + .06 * (BAY[ys, xs] > .7))[..., None]
        alb[ys, xs] = base; a[ys, xs] = 1
        rect(alb, x0, top, x1, top + 1, hx('#B5583A'))                             # cumbrera
        rect(alb, x0, eave, x1, eave + 2, hx('#3A1A14'))                           # alero y su sombra
        # fachada
        alb[sl(x0, eave + 2, x1, GROUND)] = dither(hx(col), x0, eave + 2, x1, GROUND, .06, 30 + i)
        a[sl(x0, eave - 0, x1, GROUND)] = 1
        rect(alb, x0, eave + 2, x1, eave + 4, hx(col) * .55)                       # sombra bajo el alero
        rect(alb, x1 - 1, eave, x1, GROUND, hx(col) * .6)                          # esquina
        rect(alb, x0, GROUND - 3, x1, GROUND, hx('#2A2230'))                       # zócalo
        if i != 2:   # ventanas y puertas de las demás casas
            ww = (x1 - x0)
            for k, wx in enumerate([x0 + ww * .18, x0 + ww * .58]):
                wx = int(wx); wy = eave + 14
                rect(alb, wx - 1, wy - 1, wx + 11, wy + 15, hx('#2A1C18'))
                lit = (i + k) % 3 != 1
                if lit:
                    rect(emi, wx, wy, wx + 10, wy + 14, hx('#FFB050') * (.55 + .25 * r.random()))
                    rect(emi, wx + 4, wy, wx + 5, wy + 14, 0); rect(emi, wx, wy + 6, wx + 10, wy + 7, 0)
                else:
                    rect(alb, wx, wy, wx + 10, wy + 14, hx('#1B2440'))
            dx = x0 + ww // 2 - 5
            rect(alb, dx, GROUND - 26, dx + 10, GROUND - 3, hx('#3A2418'))         # puerta
            rect(alb, dx + 8, GROUND - 15, dx + 9, GROUND - 14, hx('#C9A050'))
        if i == 3:   # balcón
            rect(alb, x0 + 4, eave + 32, x1 - 4, eave + 34, hx('#1E1A24'))
            for bx in range(x0 + 5, x1 - 4, 3): rect(alb, bx, eave + 34, bx + 1, eave + 42, hx('#1E1A24'))
            strings.append(('rail', x0 + 5, x1 - 5, eave + 32, 1))
        strings.append(('eave', x0 + 2, x1 - 2, eave + 3, 4 if i != 2 else 6))
    # casa de la familia: marco de la ventana, cortinas, maceteros, puerta con corona
    x0, y0, x1, y1 = WIN
    rect(alb, x0 - 3, y0 - 3, x1 + 3, y1 + 4, hx('#3B2316'))
    rect(alb, x0 - 5, y1 + 2, x1 + 5, y1 + 5, hx('#D8C3A0'))                       # alféizar
    for px in range(x0 - 3, x1 + 3, 7):                                            # macetas con flores de pascua
        rect(alb, px, y1 - 1, px + 4, y1 + 2, hx('#8C3A24')); rect(alb, px, y1 - 3, px + 4, y1 - 1, hx('#2E5A2A'))
        rect(alb, px + 1, y1 - 4, px + 3, y1 - 2, hx('#C8282A'))
    dx0 = 177
    rect(alb, dx0 - 1, GROUND - 32, dx0 + 11, GROUND - 3, hx('#2A1810')); rect(alb, dx0, GROUND - 31, dx0 + 10, GROUND - 3, hx('#5A3220'))
    d = np.hypot(XX - (dx0 + 5.5), YY - (GROUND - 22)); ring = (d >= 2.5) & (d <= 4.5)
    alb[ring] = hx('#2F6A35'); a[ring] = 1
    rect(alb, dx0 + 5, GROUND - 19, dx0 + 7, GROUND - 17, hx('#D0302A'))
    strings.append(('door', dx0 - 2, dx0 + 13, GROUND - 34, 2))
    # andén (adoquín), bordillo y calle
    ys, xs = sl(-12, GROUND, 282, 432)
    yy, xx = YY[ys, xs], XX[ys, xs]
    pav = ((yy - GROUND) % 5 == 0) | (((xx + 3 * (((yy - GROUND) // 5) % 2)) % 8) == 0)
    alb[ys, xs] = hx('#5C5A66')[None, None] * np.where(pav, .7, 1)[..., None] * (1 + .05 * (BAY[ys, xs] > .6))[..., None]
    a[ys, xs] = 1
    rect(alb, -12, 432, 282, 435, hx('#8A8790')); rect(alb, -12, 435, 282, 437, hx('#2A2832'))
    ys, xs = sl(-12, 437, 282, 500)
    alb[ys, xs] = dither(hx('#2A2B3A'), -12, 437, 282, 500, .08, 77); a[ys, xs] = 1
    for lx in range(-8, 282, 26): rect(alb, lx, 466, lx + 12, 467, hx('#9A9070'))  # línea de la calle
    # faroles: poste de hierro, brazo, linterna
    for (lx, ly) in LAMPS:
        rect(alb, lx - 1, ly + 6, lx + 1, 428, hx('#1C1A22')); a[sl(lx - 1, ly + 6, lx + 1, 428)] = 1
        rect(alb, lx - 3, 424, lx + 3, 428, hx('#1C1A22')); a[sl(lx - 3, 424, lx + 3, 428)] = 1
        rect(alb, lx - 3, ly - 2, lx + 4, ly, hx('#1C1A22')); rect(alb, lx - 2, ly + 5, lx + 3, ly + 7, hx('#1C1A22'))
        a[sl(lx - 3, ly - 3, lx + 4, ly + 7)] = 1; rect(alb, lx, ly - 4, lx + 1, ly - 2, hx('#1C1A22'))
        rect(alb, lx - 2, ly, lx + 3, ly + 5, hx('#FFD9A0'))
        strings.append(('post', lx, lx, ly + 10, 0))
    # mapas de luz estáticos (frío de luna + faroles), sombra de los postes al pie
    amb = np.array([.30, .34, .55], np.float32)
    maps = []
    for (lx, ly) in LAMPS:
        face = 1 / (1 + ((XX - lx) ** 2 + ((YY - ly) * 1.2) ** 2) / 26 ** 2)
        pool = np.exp(-((XX - lx) / 30) ** 2 - ((YY - 428) / 10) ** 2) * 1.5
        m = np.where(YY < GROUND, face * .85, np.maximum(pool, face * .4))
        maps.append(m.astype(np.float32))
    # derrame de la ventana sobre el andén (trapecio) y sobre la fachada alrededor
    spread = (YY - GROUND).clip(0, None)
    inside = (YY >= GROUND) & (XX >= x0 - spread * .5) & (XX <= x1 + spread * .5)
    spill_g = inside * np.exp(-spread / 13) * .8
    spill_f = (YY < GROUND) * np.exp(-((np.maximum(np.abs(XX - (x0 + x1) / 2) - (x1 - x0) / 2, 0)) / 9) ** 2
                                     - ((np.maximum(np.abs(YY - (y0 + y1) / 2) - (y1 - y0) / 2, 0)) / 9) ** 2) * .55
    strings_pts = make_strings(strings, r)
    return dict(alb=alb, a=a, emi=emi, amb=amb, lampmaps=maps, spill_g=spill_g.astype(np.float32),
                spill_f=spill_f.astype(np.float32), bulbs=strings_pts)


def make_strings(strings, r):
    """Guirnaldas: bombillos cada 3 píxeles; cada uno con color, patrón de titileo y fase."""
    pts = []
    for kind, x0, x1, y, sag in strings:
        if kind == 'post':
            continue
        n = max(int((x1 - x0) / 3), 2); pat = int(r.integers(0, 3))
        for j in range(n + 1):
            u = j / n; x = x0 + (x1 - x0) * u
            yy = y + sag * 4 * u * (1 - u) if kind != 'rail' else y
            pts.append((int(round(x)), int(round(yy)), j % 5, pat, j))
    return pts


def bulb_level(pat, j, t):
    """Titileo en ciclo: persecución a 4 Hz, alternancia a 2 Hz o parpadeo suave; periodos enteros en 12 s."""
    if pat == 0: return 1.0 if (j + int(t * 4)) % 4 != 0 else .25
    if pat == 1: return 1.0 if (j + int(t * 2)) % 2 == 0 else .35
    return .6 + .4 * math.sin(TAU * (t / DUR * 9 + j * .37))


# ═══════════════════ la familia (siluetas que actúan la frase) ═══════════════════
WW, WH = WIN[2] - WIN[0], WIN[3] - WIN[1]
FAM = [  # alto, hombros, radio de cabeza, moño (mamá y abuela)
    dict(h=34, sw=11, r=4, bun=0), dict(h=21, sw=8, r=3, bun=0), dict(h=31, sw=10, r=4, bun=1), dict(h=27, sw=9, r=4, bun=-1)]
X_HUG, X_APART = [27, 34, 41, 49], [21, 33, 47, 59]


def pose(t):
    """Devuelve, por figura: x, brazos (izq, der), inclinación, rebote. Las figuras cambian de dibujo a saltos (~4 fps)."""
    E = EVENTOS; s0, s1 = E['separarse']; b0, b1 = E['brindis']; l0, l1 = E['risa']; a0, a1 = E['acercarse']
    hug = [(('down', 0), ('hug', 10), 1), (('hugup', 4), ('hugup', 4), 0), (('hug', 8), ('hug', 6), -1), (('hug', 7), ('down', 0), -1)]
    bob = int(t * 2) % 2                                                          # respiración a 2 Hz
    if t < s0 or t >= a1:
        return [(X_HUG[i], hug[i][0], hug[i][1], hug[i][2], bob * (i % 2)) for i in range(4)]
    if t < s1 or t >= a0:
        u = (t - s0) / (s1 - s0) if t < s1 else 1 - (t - a0) / (a1 - a0)
        u = math.floor(u * 4 + 1e-6) / 4                                          # cuatro pasos, como un sprite
        return [(round(X_HUG[i] + (X_APART[i] - X_HUG[i]) * u), ('down', 0), ('down', 0), 0, 0) for i in range(4)]
    if t < b0:
        return [(X_APART[i], ('down', 0), ('down', 0), 0, 0) for i in range(4)]
    if t < b1:
        up = [('down', 0), ('up', 0), ('up', 0), ('up', 0)]
        return [(X_APART[i], ('down', 0) if i else ('up', 0), up[i], 0, 0) for i in range(4)]
    k = int(t * 8) % 2                                                            # risa: rebote a 4 Hz, cabeza atrás
    lean = [-1, 0, 1, 1]
    return [(X_APART[i], ('out', 0), ('out', 0), lean[i], -k) for i in range(4)]


def draw_family(t):
    m = np.zeros((WH, WW), bool)
    yy, xx = np.mgrid[0:WH, 0:WW]

    def disk(cx, cy, r): m[(xx - cx) ** 2 + (yy - cy) ** 2 <= r * r + .5] = True

    def line(xa, ya, xb, yb, w=1):
        for s in np.linspace(0, 1, 24):
            px, py = xa + (xb - xa) * s, ya + (yb - ya) * s
            m[int(round(py)):int(round(py)) + w + 0, int(round(px)):int(round(px)) + w + 0] = True

    for f, (x, al, ar, lean, bob) in zip(FAM, pose(t)):
        top = WH - f['h'] + bob
        hcx, hcy = x + lean, top + f['r']
        disk(hcx, hcy, f['r'])
        if f['bun']: disk(hcx + f['bun'] * (f['r'] - 1), hcy - f['r'] + 1, 2)      # moño
        sy = hcy + f['r'] + 2
        hw = f['sw'] // 2
        for y in range(sy - 2, WH):                                              # cuello, hombros redondeados, torso
            w = 1 if y < sy else (hw - 2 if y == sy else (hw - 1 if y == sy + 1 else hw - (1 if y > sy + 9 else 0)))
            m[y, max(x - w, 0):min(x + w + 1, WW)] = True
        for side, (kind, reach) in ((-1, al), (1, ar)):
            ox = x + side * hw
            if kind == 'down': line(ox, sy + 2, ox + side, sy + 11, 2)
            elif kind == 'up': line(ox, sy + 2, ox + side * 3, sy - 8, 2); m[max(sy - 11, 0):sy - 8, ox + side * 3 - 1:ox + side * 3 + 2] = True
            elif kind == 'out': line(ox, sy + 2, ox + side * 4, sy + 8, 2)
            elif kind == 'hug': line(ox, sy + 3, ox + side * reach, sy + 4, 2)
            elif kind == 'hugup': line(ox, sy + 1, ox + side * reach, sy - 1, 1)
    m[WH - 8:WH - 6, 15:60] = True                                                # la mesa (poca cosa encima)
    m[WH - 6:, 17:19] = True; m[WH - 6:, 56:58] = True
    return m


def window_interior(t, phi):
    """La sala, vista desde fuera: pared cálida, el árbol con su luz que cambia, la familia en silueta."""
    yy, xx = np.mgrid[0:WH, 0:WW].astype(np.float32)
    hu = hue(phi)
    wall = hx('#FFC98A') * (.62 + .38 * np.exp(-(((xx - 34) / 22) ** 2 + ((yy - 4) / 20) ** 2)))[..., None]
    wall = wall + hu[None, None] * .55 * np.exp(-((xx - 9) / 12) ** 2 - ((yy - 18) / 16) ** 2)[..., None]
    wall *= (1 + .05 * (_B4[(yy.astype(int)) % 4, (xx.astype(int)) % 4] - .5))[..., None]
    img = wall
    rect_ = lambda c, x0, y0, x1, y1: img.__setitem__((slice(y0, y1), slice(x0, x1)), c)
    rect_(hx('#7A4A30'), 50, 5, 60, 13); rect_(hx('#E9D9B0') * .9, 51, 6, 59, 12)  # un cuadro en la pared
    # árbol
    tree = (yy >= 6) & (yy <= WH - 2) & (np.abs(xx - 10) <= (yy - 5) * .27 + .5)
    img[tree] = hx('#173A22') * 1.2
    r = rng(5)
    for k in range(18):
        by = int(r.integers(9, WH - 3)); bx = int(round(10 + r.uniform(-1, 1) * ((by - 5) * .27)))
        lv = 1.0 if (k + int(t * 3)) % 3 else .3
        img[by, bx] = (DOT_COLS[k % 5] * .5 + hu * .5) * (1.3 * lv)
    img[5, 10] = hx('#FFE9A0') * 1.6; img[4, 10] = hx('#FFE9A0') * 1.2; img[5, 9] = img[5, 11] = hx('#FFE9A0') * 1.1
    # velas
    for cx in (30, 44):
        img[WH - 11:WH - 8, cx] = hx('#F2E6D0'); img[WH - 12, cx] = hx('#FFD070') * 1.8
    fam = draw_family(t)
    img[fam] = hx('#2A1416') * (1 + .15 * (hu[None] - .5))
    # parteluz y travesaño del marco (por delante)
    img[:, WW // 2] = hx('#3B2316') * .9; img[15, :] = hx('#3B2316') * .9
    # cortinas
    for cx0, cx1 in ((0, 3), (WW - 3, WW)):
        img[:, cx0:cx1] = hx('#9C3B44') * (.75 + .25 * ((xx[:, cx0:cx1] % 2) == 0))[..., None]
    return img.astype(np.float32), fam


def family_shadow(fam):
    """Sombra de la familia (y de la mesa) proyectada por la luz de la sala sobre el andén, estirada hacia la cámara."""
    x0, y0, x1, y1 = WIN
    spread = (YY - GROUND).clip(0, None)
    cx = (x0 + x1) / 2
    u = ((XX - cx) / (1 + spread * .5 / ((x1 - x0) / 2)) + (x1 - x0) / 2).round().astype(int)
    v = (WH - 1 - spread * 1.1).round().astype(int)
    ok = (YY >= GROUND) & (u >= 0) & (u < WW) & (v >= 0) & (v < WH)
    sh = np.zeros_like(XX); sh[ok] = fam[v[ok], u[ok]]
    return sh


# ═══════════════════ PRIMER PLANO (paralaje 1,0): guirnalda colgante y rama ═══════════════════
def make_front():
    alb, a, emi = layer()
    bulbs = []
    xs = np.linspace(-14, 150, 400)
    for x in xs:                                                                 # cable
        u = (x + 14) / 164; y = 436 + 40 * u + 14 * 4 * u * (1 - u)
        rect(alb, x, y, x + 1, y + 1, hx('#0E0C12')); a[sl(x, y, x + 1, y + 1)] = 1
    for j, x in enumerate(np.arange(-8, 150, 11)):
        u = (x + 14) / 164; y = 436 + 40 * u + 56 * u * (1 - u)
        bulbs.append((int(x), int(y) + 1, j))
    r = rng(31)
    for _ in range(70):                                                          # rama con hojas, oscura
        cx, cy = r.uniform(205, 290), r.uniform(440, 500)
        if cy < 440 + (290 - cx) * .45: continue
        d = (XX - cx) ** 2 / 9 + (YY - cy) ** 2 / 4 <= 1
        alb[d] = hx('#0F1A14') * r.uniform(.8, 1.4); a[d] = 1
    return alb, a, emi, bulbs


# ═══════════════════ texto ═══════════════════
F_TIT = os.path.join(HERE, 'fonts', 'Cinzel-VF.ttf')
F_ROM = os.path.join(HERE, 'fonts', 'CormorantGaramond-VF.ttf')
F_IT = os.path.join(HERE, 'fonts', 'CormorantGaramond-Italic-VF.ttf')
MARGIN_L = 88


def font(path, px, wght):
    f = ImageFont.truetype(path, px)
    try: f.set_variation_by_axes([wght])
    except Exception: pass
    return f


def layout_text():
    T = CFG['tipografia']; frase = CFG['FRASE']; kw = (CFG.get('PALABRA_CLAVE') or '').lower()
    f_ph = font(F_ROM, T['frase_px'], 600); f_hook = font(F_TIT, T['gancho_px'], 600); f_sig = font(F_IT, T['firma_px'], 500)
    maxw = SAFE_RIGHT - MARGIN_L - 6
    if '|' in frase: lines = [l.strip() for l in frase.split('|')]
    else:
        lines, cur = [], ''
        for w in frase.split():
            t = (cur + ' ' + w).strip()
            if f_ph.getlength(t) <= maxw: cur = t
            else: lines.append(cur); cur = w
        lines.append(cur)
    base = Image.new('L', (W, H), 0); acc = Image.new('L', (W, H), 0)
    db, da = ImageDraw.Draw(base), ImageDraw.Draw(acc); items = []
    y = SAFE_TOP + 100; x = MARGIN_L; tr = .22 * T['gancho_px']
    for ch in CFG['GANCHO'].upper():
        db.text((x, y), ch, font=f_hook, fill=255, anchor='ls'); x += f_hook.getlength(ch) + tr
    items.append(((MARGIN_L, y - int(T['gancho_px'] * .78), int(x - tr), y + 4), 'gancho'))
    db.line([(MARGIN_L, y + 22), (MARGIN_L + 120, y + 22)], fill=200, width=2)
    lh = int(T['frase_px'] * 1.13); y += 30 + lh
    for ln in lines:
        x = MARGIN_L
        for w in ln.split(' '):
            core = ''.join(c for c in w.lower() if c.isalpha())
            d = da if (kw and core == kw) else db
            d.text((x, y), w, font=f_ph, fill=255, anchor='ls')
            items.append((d.textbbox((x, y), w, font=f_ph, anchor='ls'), f'frase:{w}'))
            x += f_ph.getlength(w + ' ')
        if x - f_ph.getlength(' ') > SAFE_RIGHT: items.append(((MARGIN_L, y - 60, int(x), y), 'línea demasiado ancha'))
        y += lh
    y += int(T['firma_px'] * .05)
    db.text((MARGIN_L, y), CFG['AUTOR'], font=f_sig, fill=255, anchor='ls')
    items.append((db.textbbox((MARGIN_L, y), CFG['AUTOR'], font=f_sig, anchor='ls'), 'firma'))
    return (np.asarray(base, np.float32) / 255, np.asarray(acc, np.float32) / 255, items, lines, y + 20)


def validate_static(items, lines):
    errs = []
    words = [w for w in CFG['FRASE'].replace('|', ' ').split() if any(c.isalnum() for c in w)]
    if len(words) > 20: errs.append(f'la frase tiene {len(words)} palabras (máx. 20)')
    if not 3 <= len(lines) <= 4: errs.append(f'la frase ocupa {len(lines)} líneas (deben ser 3-4)')
    if CFG['tipografia']['frase_px'] < 64: errs.append('cuerpo de la frase < 64 px')
    for (x0, y0, x1, y1), name in items:
        if y0 < SAFE_TOP or y1 > SAFE_BOTTOM or x1 > SAFE_RIGHT or x0 < 0: errs.append(f'{name} fuera de la zona segura: {(x0, y0, x1, y1)}')
    return errs, len(words)


# ═══════════════════ la película ═══════════════════
PAR = dict(sky=.05, far=.2, fog=.3, mid=.5, front=1.0)
CAM = (30.0, 12.0)                     # deriva de cámara (px de pantalla) en x / y


def cam(phi): return CAM[0] * math.sin(TAU * phi), CAM[1] * math.sin(2 * TAU * phi)


def periodic_noise(h, w, sigma, seed):
    n = gaussian_filter(rng(seed).standard_normal((h, w)).astype(np.float32), sigma, mode='wrap'); n -= n.mean(); return n / (n.std() + 1e-9)


class Film:
    def __init__(self):
        self.sky, self.stars = make_sky()
        self.far = make_far()
        self.mid = make_mid()
        self.front = make_front()
        self.text, self.acc, self.items, self.lines, self.text_bottom = layout_text()
        self.tmask = np.maximum(self.text, self.acc)
        zone = np.zeros((H, W), np.float32)
        for (x0, y0, x1, y1), _ in self.items: zone[max(int(y0) - 26, 0):int(y1) + 26, max(int(x0) - 26, 0):int(x1) + 26] = 1
        self.zone = gaussian_filter(zone, 18)                                     # placa suave detrás del texto
        self.shadow = gaussian_filter(dil(self.tmask, 3), 7)
        CH, CW = SH * P, SW * P
        self.fogA = periodic_noise(260 // 4, CW // 4, (3, 10), 3); self.fogB = periodic_noise(260 // 4, CW // 4, (3, 10), 4)
        self.lfogA = periodic_noise(300 // 4, CW // 4, (2, 12), 5); self.lfogB = periodic_noise(300 // 4, CW // 4, (2, 12), 6)
        r = rng(41)
        self.dust = [(r.uniform(0, W), r.uniform(0, 1), r.uniform(2.5, 6), int(r.integers(1, 3)), int(r.integers(1, 4)), r.uniform(0, 1), r.uniform(.25, .8)) for _ in range(46)]
        r = rng(43)
        self.sparks = [[(r.uniform(-1, 1) * 70, r.uniform(-160, -40), r.uniform(.35, .7)) for _ in range(12)] for _ in EVENTOS['chispas']]
        self.vign = (1 - .55 * smooth(.45, 1.15, np.hypot((np.mgrid[0:H, 0:W][1] - W / 2) / (W * .62), (np.mgrid[0:H, 0:W][0] - H * .55) / (H * .62)))).astype(np.float32)

    # — niveles de luz —
    @staticmethod
    def flick_b(t):
        lv = 1 + .05 * math.sin(TAU * 7 * t / DUR) + .03 * math.sin(TAU * 17 * t / DUR + 1)
        for te in EVENTOS['chispas']:
            if te <= t < te + .55:
                lv *= .25 + .75 * (math.sin(TAU * 14 * (t - te)) > -.1)
        return lv

    @staticmethod
    def flick_a(t): return 1 + .05 * math.sin(TAU * 5 * t / DUR) + .03 * math.sin(TAU * 13 * t / DUR + 2)

    def crop(self, big, par, phi):
        cx, cy = cam(phi); x0 = MX * P + int(round(par * cx)); y0 = MY * P + int(round(par * cy))
        return big[y0:y0 + H, x0:x0 + W]

    def frame(self, phi):
        t = phi * DUR; hu = hue(phi)
        # — cielo + estrellas —
        sky = self.sky.copy()
        for (sx, sy, b, k, ph) in self.stars:
            lv = b * (.55 + .45 * math.sin(TAU * (k * phi + ph)))
            ys, xs = sl(sx, sy, sx + 1, sy + 1); sky[ys, xs] += hx('#C8D4FF') * lv * .7
        img = self.crop(upscale(sky), PAR['sky'], phi).copy()
        img *= (1 - .45 * self.zone)[..., None]                                   # placa suave detrás del texto
        # — ladera lejana (desenfocada: fuera de la banda del tilt-shift) —
        alb, a, emi, dots = self.far
        col = alb * (np.array([.75, .8, 1.0]) * 1.0) + emi
        e2 = np.zeros_like(emi)
        for (x, y, ci, k, ph) in dots:
            lv = .55 + .45 * math.sin(TAU * (k * phi + ph))
            ys, xs = sl(x, y, x + 1, y + 1); e2[ys, xs] = DOT_COLS[ci] * lv * 1.2
        col = col + e2
        big = upscale(np.concatenate([col, a[..., None]], 2))
        y0b, y1b = (200 + MY) * P, (340 + MY) * P
        big[y0b:y1b] = gaussian_filter(big[y0b:y1b], (4.5, 4.5, 0))
        cr = self.crop(big, PAR['far'], phi)
        img = img * (1 - cr[..., 3:]) + cr[..., :3]
        # — niebla alta (respira: mezcla cíclica de dos texturas, vaivén lateral) —
        img = self.fog(img, phi, self.fogA, self.fogB, 1090, 260, hx('#6A74A0') * .6, .85, PAR['fog'], hu, 0)
        # — cuadra —
        M = self.mid
        int_img, fam = window_interior(t, phi)
        shadow = family_shadow(fam)
        light = M['amb'][None, None] + (np.array([1.0, .72, .42]) * .95)[None, None] * (M['lampmaps'][0] * self.flick_a(t))[..., None] \
            + (np.array([1.0, .72, .42]) * .95)[None, None] * (M['lampmaps'][1] * self.flick_b(t))[..., None]
        spill_col = hx('#FFC98A') * .7 + hu * .45
        light = light + spill_col[None, None] * (M['spill_g'] * (1 - .8 * shadow) + M['spill_f'])[..., None]
        lq = np.floor(light * 10 + BAY[..., None]) / 10                            # luz en escalones, con trama Bayer
        col = M['alb'] * lq + M['emi']
        x0, y0, x1, y1 = WIN
        ys, xs = sl(x0, y0, x1, y1); col[ys, xs] = int_img;
        for (lx, ly) in LAMPS:                                                    # vidrio de las linternas (HDR, para el bloom)
            f = self.flick_a(t) if lx == LAMPS[0][0] else self.flick_b(t)
            ys, xs = sl(lx - 2, ly, lx + 3, ly + 5); col[ys, xs] = hx('#FFE2B0') * 1.9 * f
        for (bx, by, ci, pat, j) in M['bulbs']:
            ys, xs = sl(bx, by, bx + 1, by + 1); col[ys, xs] = DOT_COLS[ci] * 1.5 * bulb_level(pat, j, t)
        big = upscale(np.concatenate([col, M['a'][..., None]], 2))
        cr = self.crop(big, PAR['mid'], phi)
        # tilt-shift: banda nítida en la ventana; arriba (techos lejanos) y abajo (calle) se ablandan un poco
        rows = np.arange(H, dtype=np.float32)
        sharp_c = (MY + (y0 + y1) / 2) * P - MY * P
        blur = gaussian_filter(cr, (2.2, 2.2, 0))
        wgt = smooth(170, 420, np.abs(rows - sharp_c))[:, None, None]
        cr = cr * (1 - wgt) + blur * wgt
        img = img * (1 - cr[..., 3:]) + cr[..., :3]
        # — niebla baja sobre la calle, teñida por la ventana —
        img = self.fog(img, phi, self.lfogA, self.lfogB, 1610, 300, hx('#5C6690') * .55, .75, .6, hu, 1)
        # — chispas del farol B —
        cx_, cy_ = cam(phi)
        lbx = (LAMPS[1][0] + .5) * P + PAR['mid'] * cx_; lby = (LAMPS[1][1] + 5) * P + PAR['mid'] * cy_
        for te, sp in zip(EVENTOS['chispas'], self.sparks):
            dt = t - te - .05
            for (vx, vy, life) in sp:
                if 0 <= dt < life:
                    px, py = lbx + vx * dt, lby + vy * dt + 420 * dt * dt
                    k = 1 - dt / life; yi, xi = int(py) // 4 * 4, int(px) // 4 * 4
                    if 0 <= yi < H - 4 and 0 <= xi < W - 4:
                        img[yi:yi + 4, xi:xi + 4] += hx('#FFB040') * 2.2 * k
        # — primer plano (muy desenfocado) —
        alb, a, emi, bulbs = self.front
        col = alb * .6 + emi
        for (bx, by, j) in bulbs:
            lv = .65 + .35 * math.sin(TAU * (3 * phi + j * .29))
            ys, xs = sl(bx, by, bx + 3, by + 4); col[ys, xs] = DOT_COLS[j % 5] * 2.2 * lv; a[ys, xs] = 1
        big = upscale(np.concatenate([col, a[..., None]], 2))
        y0b = (420 + MY) * P
        big[y0b:] = gaussian_filter(big[y0b:], (9, 9, 0))
        cr = self.crop(big, PAR['front'], phi)
        img = img * (1 - cr[..., 3:].clip(0, 1)) + cr[..., :3]
        # — polvo dorado que sube (solo por debajo del texto) —
        for (x, y0f, rad, kup, kx, ph, b) in self.dust:
            py = 880 + ((y0f - kup * phi) % 1.0) * (H - 880)
            px = x + 22 * math.sin(TAU * (kx * phi + ph)) + PAR['front'] * cx_
            lv = b * (.5 + .5 * math.sin(TAU * (2 * phi + ph)))
            r_ = int(rad * 3); yi, xi = int(py), int(px)
            if r_ < yi < H - r_ and r_ < xi < W - r_:
                g = np.exp(-((np.arange(-r_, r_ + 1)[:, None] ** 2 + np.arange(-r_, r_ + 1)[None] ** 2) / (rad * rad)))
                img[yi - r_:yi + r_ + 1, xi - r_:xi + r_ + 1] += (hx('#FFD58A') * lv * .5)[None, None] * g[..., None]
        # — post: bloom, viñeta, tono, la tinta más oscura nunca es negro puro —
        small = img.reshape(H // 4, 4, W // 4, 4, 3).mean((1, 3))
        br = np.clip(small - .75, 0, None)
        bl = gaussian_filter(br, (2.5, 2.5, 0)) * .7 + gaussian_filter(br, (9, 9, 0)) * .6
        img = img + zoom(bl, (4, 4, 1), order=1)
        img = img * self.vign[..., None]
        img = np.clip(img, 0, None); img = img / (1 + .3 * img) * 1.3
        img = INK * .06 + img * .94
        # — texto: recibe la luz del ambiente (crema teñido por el árbol), con sombra suave para el contraste —
        img = img * (1 - .55 * self.shadow)[..., None]
        tc = hx(CFG['colores']['texto']) * .9 + hu * .1
        ac = hx(CFG['colores']['acento']) * .9 + hu * .1
        img = img * (1 - self.tmask[..., None]) + tc * self.text[..., None] + ac * self.acc[..., None]
        return np.clip(img, 0, 1).astype(np.float32)

    def fog(self, img, phi, A, B, ytop, hgt, colr, dens, par, hu, tint):
        wa, wb = math.cos(math.pi * phi) ** 2, math.sin(math.pi * phi) ** 2
        n = wa * A + wb * B
        n = zoom(n, (4, 4), order=1)
        cx, cy = cam(phi); off = int(round(par * cx + 50 * math.sin(TAU * phi)))
        n = np.roll(n, -off, axis=1)[:, MX * P:MX * P + W]
        yy = np.arange(n.shape[0])[:, None]
        band = np.sin(np.pi * yy / n.shape[0]) ** 1.5
        al = np.clip(dens * (.45 + .35 * n), 0, 1) * band
        y1 = min(ytop + n.shape[0], H); al = al[:y1 - ytop]
        c = colr[None, None] * np.ones((1, W, 1))
        if tint:
            xw = ((WIN[0] + WIN[2]) / 2) * P + PAR['mid'] * cx
            c = c + hu[None, None] * .35 * np.exp(-((np.arange(W) - xw) / 260) ** 2)[None, :, None]
        img[ytop:y1] = img[ytop:y1] * (1 - al[..., None] * .6) + c * al[..., None] * .6
        return img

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


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--stills', nargs='*', type=float); a = ap.parse_args()
    film = Film()
    errs, nw = validate_static(film.items, film.lines)
    if errs: sys.exit('✗ reglas de ALQUIMIA.md:\n  ' + '\n  '.join(errs))
    print(f'✓ texto: {nw} palabras, {len(film.lines)} líneas, {CFG["tipografia"]["frase_px"]} px, dentro de la zona segura')
    if a.stills is not None:
        os.makedirs(os.path.join(BUILD, 'stills'), exist_ok=True)
        for phi in a.stills:
            img = film.frame(phi); p = os.path.join(BUILD, 'stills', f'phi_{phi:.3f}.png'); Image.fromarray(to8(img)).save(p)
            print(p, 'contraste mín. %.2f (%s)' % film.contrast_check(img))
        return
    out = os.path.join(BUILD, 'video.mp4')
    ff = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS),
                           '-i', '-', '-c:v', 'libx264', '-preset', 'slow', '-qp', '14', '-pix_fmt', 'yuv420p',
                           '-force_key_frames', f'expr:eq(n,0)+eq(n,{N - 1})', '-x264-params', 'keyint=400:min-keyint=1:scenecut=0',
                           '-r', str(FPS), '-movflags', '+faststart', out], stdin=subprocess.PIPE)
    md5 = {}; cmin = (99., '')
    for n in range(N):
        phi = (n % (N - 1)) / (N - 1)
        img = film.frame(phi); b = to8(img)
        if n in (0, N - 1):
            md5[n] = hashlib.md5(b.tobytes()).hexdigest()
            if n == 0: Image.fromarray(b).save(os.path.join(HERE, f'{CFG["SALIDA"]}_miniatura.png'))
        cmin = min(cmin, film.contrast_check(img))
        ff.stdin.write(b.tobytes())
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
