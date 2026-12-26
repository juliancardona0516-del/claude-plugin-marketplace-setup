#!/usr/bin/env python3
"""Fondos en acuarela, pintados una sola vez → build/enero.npz y build/diciembre.npz (absorbancia + cobertura por capa).

Enero es un solo paisaje largo por capas: los tres planos (lista, carrera, arbolito) son la misma ladera vista desde tres
sitios. Diciembre es un comedor de noche: ventana, pared y mesa.
"""
import math, os
import numpy as np
from acuarela import *

HERE = os.path.dirname(os.path.abspath(__file__)); BUILD = os.path.join(HERE, 'build')
W, H = 1080, 1920; M = 80
GW = 3900; FGW = 2600                                           # ancho del suelo; el primer plano se repite cada FGW


def col(sh, x0, x1, y0, y1, color, d0, d1, seed=0, cover=False):
    yy = (np.arange(sh.h) / sh.k + sh.oy); v = np.interp(yy, [y0, y1], [d0, d1]) * ((yy >= y0) & (yy < y1))
    glaze(sh, np.repeat(v[:, None], sh.w, 1).astype(f32) * (1 + .22 * sh.flow), color, 1.0)
    if cover: sh.cov[(yy >= y0) & (yy <= y1)] = 1


def ridge(sh, x0, x1, base, amp, cell, seed, color, d, bottom, **kw):
    n = int((x1 - x0) / 14); x = np.linspace(x0, x1, n); y = base - amp * (noise1(n, cell, seed) * .7 + noise1(n, cell / 3.2, seed + 1) * .3)
    wash(sh, [(x0, bottom)] + list(zip(x, y)) + [(x1, bottom)], color, d, rough=2, seed=seed, **kw); return x, y


def arbol(sh, x, y, h, seed, c='#5f9440'):
    rng = np.random.default_rng(seed)
    stroke(sh, [(x, y), (x + rng.uniform(-3, 3), y - h * .5)], h * .09, '#7a5236', .9, profile='trunk', seed=seed)
    for i in range(7):
        a = rng.uniform(0, TAU); r = h * .20 * rng.uniform(.2, 1)
        wash(sh, ellipse_pts(x + r * math.cos(a), y - h * .68 + r * math.sin(a), h * rng.uniform(.16, .25), h * rng.uniform(.14, .22)), c, .38,
             rough=h * .035, seed=seed + i, passes=2, edge=.5)
    for i in range(4):
        wash(sh, ellipse_pts(x + h * .10 + rng.uniform(-.1, .1) * h, y - h * .60 + rng.uniform(-.08, .1) * h, h * .11, h * .08), '#3a6a3c', .32, rough=h * .03, seed=seed + 20 + i, cover=False)


TAU = 2 * math.pi


def enero():
    L = {}
    sh = Sheet(W + 2 * M + 140, H, 1.0, -M, 0, 1)                                 # cielo
    col(sh, 0, 0, 0, 760, '#7fb8e6', .62, .30); col(sh, 0, 0, 760, 1300, '#7fb8e6', .30, .02); col(sh, 0, 0, 560, 1400, '#ffd98a', .0, .55)
    yy, xx = np.mgrid[0:sh.h, 0:sh.w].astype(f32); X = xx + sh.ox; Y = yy
    r = np.hypot(X - 175, Y - 965); sh.A *= (1 - .97 * np.exp(-(np.maximum(r - 78, 0) / 60) ** 1.1))[..., None]     # sol: papel sin pintar
    sh.A += (.34 * np.exp(-((r - 150) / 70) ** 2))[..., None] * pig('#ffd257')
    for i, (cx, cy, s) in enumerate(((820, 905, 1.0), (430, 140, .9), (1010, 160, 1.1), (560, 1010, .7))):                # nubes levantadas
        rng = np.random.default_rng(50 + i)
        for j in range(7):
            m, x0, y0 = raster(sh, roughen(ellipse_pts(cx + rng.uniform(-110, 110) * s, cy + rng.uniform(-12, 16) * s, rng.uniform(40, 80) * s, rng.uniform(16, 30) * s), 4, i * 9 + j), pad=20)
            m = gaussian_filter(m, 5); h, w = m.shape; a, b = max(x0, 0), max(y0, 0); c, d = min(x0 + w, sh.w), min(y0 + h, sh.h)
            if c > a and d > b: sh.A[b:d, a:c] *= (1 - .5 * m[b - y0:d - y0, a - x0:c - x0])[..., None]
    sh.cov[:] = 1; L['cielo'] = sh
    sh = Sheet(1080 + 2 * M + 420, H, 1.0, -M, 0, 2); R = sh.w - M                  # montes
    ridge(sh, -M, R, 1130, 95, 15, 11, '#8fa9d8', .62, 1500, edge=.6)
    ridge(sh, -M, R, 1205, 70, 11, 21, '#7f9ec0', .75, 1500, edge=.5)
    fade(sh, 1230, 1420); L['montes'] = sh
    sh = Sheet(1080 + 2 * M + 1100, H, 1.0, -M, 0, 3); R = sh.w - M                  # lomas con árboles
    x, y = ridge(sh, -M, R, 1290, 42, 20, 31, '#b9d47c', .85, 1700, edge=.5)
    rng = np.random.default_rng(5)
    for i in range(34):
        q = rng.uniform(-60, R); yb = np.interp(q, x, y); arbol(sh, q, yb + rng.uniform(4, 60), rng.uniform(55, 120), 300 + i * 30, ['#6fa04a', '#86ad4e', '#5d9150'][i % 3])
    for i, q in enumerate((300, 1250, 1900)):                                         # casitas
        yb = np.interp(q, x, y) + 34
        for P, c, d in (([(q, yb), (q + 74, yb), (q + 74, yb - 44), (q, yb - 44)], '#f4e4cf', .2), ([(q - 10, yb - 42), (q + 12, yb - 74), (q + 66, yb - 74), (q + 86, yb - 42)], '#c9543a', 1.0),
                        ([(q + 30, yb), (q + 46, yb), (q + 46, yb - 28), (q + 30, yb - 28)], '#4f7f8f', .9)):
            m, x0, y0 = raster(sh, P); hh, ww = m.shape; sh.A[y0:y0 + hh, x0:x0 + ww] *= (1 - .95 * m)[..., None]; wash(sh, P, c, d, rough=1, seed=60 + i)
    L['lomas'] = sh
    sh = Sheet(GW + 2 * M, H, 1.0, -M, 0, 4); R = sh.w - M                          # ladera y sendero
    n = 300; x = np.linspace(-M, R, n); y = 1405 - 26 * noise1(n, 30, 41)
    wash(sh, [(-M, H + 20)] + list(zip(x, y)) + [(R, H + 20)], '#a9cc62', .95, rough=2, seed=42, passes=2, edge=.4)
    col(sh, 0, 0, 1560, 1920, '#5f9a48', 0, .55)
    cy = 1610 + 16 * np.sin(x / 260); up = cy - 48 - 8 * noise1(n, 6, 43); lo = cy + 62 + 10 * noise1(n, 7, 44)
    path = list(zip(x, up)) + list(zip(x[::-1], lo[::-1])); m, x0, y0 = raster(sh, path); a, b = max(-x0, 0), 0
    m2 = m[:, a:a + sh.w]; sh.A[y0:y0 + m.shape[0], x0 + a:x0 + a + m2.shape[1]] *= (1 - .93 * gaussian_filter(m2, 3))[..., None]
    wash(sh, path, '#e3bd86', .75, rough=3, seed=45, edge=.6)
    for i in range(420):                                                            # piedritas y surcos
        q = rng.uniform(-60, R); yy_ = 1610 + 16 * math.sin(q / 260) + rng.uniform(-38, 52)
        stroke(sh, [(q, yy_), (q + rng.uniform(10, 46), yy_ + rng.uniform(-2, 2))], rng.uniform(2, 5), '#9a6c42', rng.uniform(.2, .5), profile='leaf', bristles=0, dry=0, seed=700 + i, smooth=False)
    for i in range(1500):                                                           # hierba
        q = rng.uniform(-60, R); yb = rng.uniform(1420, 1545) if i % 2 else rng.uniform(1690, 1900); h = 14 + (yb - 1400) * .06 + rng.uniform(0, 16)
        stroke(sh, [(q, yb), (q + rng.uniform(-6, 6), yb - h * .6), (q + rng.uniform(-14, 14), yb - h)], 3 + (yb - 1400) * .006, ['#5f9440', '#7fae45', '#437a3c'][i % 3], .6, profile='tip', bristles=0, dry=0, seed=2000 + i, smooth=False)
    for i in range(170):
        q = rng.uniform(-60, R); yb = rng.uniform(1430, 1540) if i % 2 else rng.uniform(1700, 1880); r = 3.5 + (yb - 1400) * .012
        for j in range(5): a = j * TAU / 5; wash(sh, ellipse_pts(q + r * math.cos(a), yb + r * math.sin(a), r * .7, r * .7, n=10), ['#f2f0ff', '#f6a6b8', '#ffd24a'][i % 3], .5, rough=.4, seed=i * 7 + j, passes=1, edge=.6)
        wash(sh, ellipse_pts(q, yb, r * .5, r * .5, n=8), '#f0a020', .9, rough=.2, seed=i, passes=1)
    L['suelo'] = sh
    sh = Sheet(FGW, 620, 1.0, 0, 1300, 5)                                             # primer plano, se repite
    for i in range(260):
        q = rng.uniform(70, FGW - 70); h = rng.uniform(90, 300) * (1 if i % 5 else 1.35); l = rng.uniform(-60, 60)
        stroke(sh, [(q, 1935), (q + l * .3, 1935 - h * .55), (q + l, 1935 - h)], rng.uniform(9, 20), ['#3f7a3a', '#5c9440', '#2f6540'][i % 3], .95, profile='tip', seed=5000 + i, bristles=2)
    for i in range(16):
        q = 90 + i * (FGW - 180) / 15 + rng.uniform(-30, 30); yb = rng.uniform(1660, 1760)
        stroke(sh, [(q + 8, 1930), (q, yb)], 7, '#3f7a3a', 1.0, profile='even', bristles=0, dry=0, seed=6000 + i)
        for j in range(7): a = j * TAU / 7; wash(sh, ellipse_pts(q + 22 * math.cos(a), yb + 20 * math.sin(a), 17, 11, a), ['#f08aa4', '#ffcf45', '#e9e4ff'][i % 3], .85, rough=1.5, seed=6100 + i * 9 + j)
        wash(sh, ellipse_pts(q, yb, 11, 10), '#c9702a', 1.0, rough=1, seed=6500 + i)
    L['frente'] = sh
    return L


def fade(sh, y0, y1):
    k = (1 - ss(y0, y1, np.arange(sh.h) / sh.k + sh.oy)).astype(f32)[:, None]; sh.A *= .35 + .65 * k[..., None]


# comedor de diciembre: medidas que también usa render.py
WIN = (70, 930, 372, 1330); CAL = (640, 960, 900, 1330); TABLE_Y = 1500
WIRES = [[(-60, 872), (150, 912), (380, 872)], [(380, 872), (600, 925), (820, 872)], [(820, 872), (980, 908), (1160, 868)]]


def rect(x0, y0, x1, y1): return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def clear(sh, P, k=.97, blur=.8):
    m, x0, y0 = raster(sh, P); m = gaussian_filter(m, blur * sh.k); h, w = m.shape; a, b, c, d = max(x0, 0), max(y0, 0), min(x0 + w, sh.w), min(y0 + h, sh.h)
    sh.A[b:d, a:c] *= (1 - k * m[b - y0:d - y0, a - x0:c - x0])[..., None]


def diciembre():
    L = {}; rng = np.random.default_rng(12)
    x0, y0, x1, y1 = WIN
    sh = Sheet(W + 2 * M, H, 1.0, -M, 0, 21)                                          # afuera: noche y pueblo
    col(sh, 0, 0, 800, 1250, '#2a3f86', 1.7, 1.0); sh.cov[:] = 1
    for i in range(60): wash(sh, ellipse_pts(rng.uniform(20, 430), rng.uniform(900, 1130), 1.6, 1.6, n=8), '#000000', 0, seed=i)
    ridge(sh, -M, 600, 1195, 40, 9, 71, '#1c2a5a', 1.5, 1500)
    for i in range(9):
        q = 30 + i * 46; h = rng.uniform(40, 70); yb = 1290 + rng.uniform(-14, 14)
        wash(sh, rect(q, yb - h, q + 44, yb + 80), ['#4a5078', '#5a4a70', '#3f5a78'][i % 3], 1.0, rough=1, seed=80 + i)
        wash(sh, [(q - 5, yb - h), (q + 22, yb - h - 24), (q + 49, yb - h)], '#5a2a30', 1.3, rough=1, seed=90 + i)
        P = rect(q + 13, yb - h + 16, q + 27, yb - h + 34); clear(sh, P, .98, .5); wash(sh, P, '#ffc860', .55, rough=.5, seed=99 + i)
    for i in range(34): clear(sh, ellipse_pts(rng.uniform(40, 420), rng.uniform(905, 1120), 2.2, 2.2, n=8), .9, .6)
    L['afuera'] = sh
    sh = Sheet(W + 2 * M, H, 1.0, -M, 0, 22)                                          # pared
    X0, X1 = -M, W + M; wall = [(X0, -20), (X1, -20), (X1, H), (X0, H)]
    wash(sh, wall, '#5b6fa0', 1.0, rough=0, seed=1, passes=1, edge=0, flow=.22); col(sh, 0, 0, 0, 900, '#33406f', 1.25, .85); col(sh, 0, 0, 900, 1920, '#5a3f6a', .25, .7)
    for i in range(26):                                                              # papel de colgadura
        q = X0 + 24 + i * 48
        stroke(sh, [(q, 0), (q, H)], 15, '#2c3a6c', .40, profile='even', bristles=2, dry=.2, seed=100 + i, smooth=False)
    clear(sh, rect(x0, y0, x1, y1), 1.0, .5)
    m, a, b = raster(sh, rect(x0, y0, x1, y1)); sh.cov[b:b + m.shape[0], a:a + m.shape[1]] *= 1 - m                 # hueco de la ventana
    wood = '#8a5a3a'
    for i, P in enumerate((rect(x0 - 24, y0 - 24, x1 + 24, y0 + 2), rect(x0 - 24, y0, x0 + 2, y1), rect(x1 - 2, y0, x1 + 24, y1), rect((x0 + x1) / 2 - 7, y0, (x0 + x1) / 2 + 7, y1),
                           rect(x0, (y0 + y1) / 2 - 7, x1, (y0 + y1) / 2 + 7), rect(x0 - 42, y1 - 2, x1 + 42, y1 + 28))):
        clear(sh, P); wash(sh, P, wood, 1.25, rough=1.2, seed=140 + i, edge=.8)
    for i, w in enumerate(WIRES): stroke(sh, w, 4.5, '#20202c', 1.4, profile='even', bristles=0, dry=0, seed=160 + i)
    for i in range(24):                                                               # guirnalda de hojas sobre la ventana
        q = x0 - 20 + i * (x1 - x0 + 40) / 23; yb = y0 - 14 + 10 * math.sin(i * .8)
        for j in range(3): stroke(sh, [(q, yb), (q + rng.uniform(-20, 20), yb + rng.uniform(8, 26))], 10, ['#2f6a44', '#3f8050', '#25563c'][j], 1.1, profile='leaf', bristles=0, dry=0, seed=170 + i * 3 + j, smooth=False)
    for i in range(9): wash(sh, ellipse_pts(x0 + i * (x1 - x0) / 8, y0 + 2 + rng.uniform(-4, 6), 7, 7, n=12), '#c4302c', 1.2, rough=.5, seed=250 + i)
    L['pared'] = sh
    sh = Sheet(W + 2 * M + 80, H, 1.0, -M - 40, 0, 23); X0, X1 = -M - 40, W + M + 40      # mesa
    top = [(X0, TABLE_Y), (X1, TABLE_Y + 4), (X1, H + 20), (X0, H + 20)]
    wash(sh, top, '#efe0cf', .55, rough=2, seed=300, edge=.5, op=1.0)
    for i in range(-14, 30):                                                          # mantel de cuadros en perspectiva
        q = i * 92; wash(sh, [(540 + (q - 556) * .72, TABLE_Y + 2), (540 + (q - 524) * .72, TABLE_Y + 2), (540 + (q - 520) * 1.34, H + 10), (540 + (q - 560) * 1.34, H + 10)], '#c4302c', .5, rough=1.2, seed=310 + i, edge=.3, cover=False)
    for i, yb in enumerate((1522, 1566, 1628, 1712, 1826)): stroke(sh, [(X0, yb), (X1, yb + 3)], 16 + i * 9, '#c4302c', .5, profile='even', bristles=3, dry=.1, seed=350 + i, smooth=False, cover=False)
    col(sh, 0, 0, TABLE_Y, H, '#5a3f6a', .0, .55); yy = np.arange(sh.h)[:, None]
    sh.A *= sh.cov[..., None] > .02
    natilla(sh, 270, 1640); bunuelos(sh, 800, 1625)
    L['mesa'] = sh
    return L


def plato(sh, cx, cy, rx, ry, seed):
    clear(sh, ellipse_pts(cx, cy, rx, ry), .97, 1); wash(sh, ellipse_pts(cx + 6, cy + ry * .5, rx * 1.02, ry * .9), '#4a3560', .35, rough=1, seed=seed + 9, soft=8, cover=False)
    clear(sh, ellipse_pts(cx, cy, rx, ry), .97, 1)
    wash(sh, ellipse_pts(cx, cy, rx, ry), '#dfe6ee', .35, rough=1, seed=seed, edge=1.0); stroke(sh, ellipse_pts(cx, cy, rx * .92, ry * .9, n=60), 4, '#3f6aa8', .8, profile='even', bristles=0, dry=0, seed=seed + 1)
    wash(sh, ellipse_pts(cx, cy + 4, rx * .7, ry * .62), '#8a86b4', .22, rough=1, seed=seed + 2)


def natilla(sh, cx, cy):
    plato(sh, cx, cy, 190, 62, 400)
    top = ellipse_pts(cx, cy - 62, 118, 36); side = [(cx - 118, cy - 62)] + [(cx + 132 * math.cos(a), cy - 2 + 38 * math.sin(a)) for a in np.linspace(math.pi, 0, 24)] + [(cx + 118, cy - 62)]
    clear(sh, side); wash(sh, side, '#d99a4a', .95, rough=1.5, seed=410, edge=.7)
    clear(sh, top); wash(sh, top, '#f2c988', .7, rough=1.2, seed=411, edge=.7)
    rng = np.random.default_rng(3)
    for i in range(70):                                                               # canela
        a = rng.uniform(0, TAU); r = math.sqrt(rng.uniform(0, .75)); wash(sh, ellipse_pts(cx + 112 * r * math.cos(a), cy - 62 + 33 * r * math.sin(a), rng.uniform(1.5, 4), rng.uniform(1, 2.2), n=8), '#7a3a1c', .8, rough=.4, seed=420 + i, passes=1)
    for i, s in enumerate((-1, 1)): stroke(sh, [(cx - 34 * s, cy - 74), (cx + 30 * s, cy - 54)], 10, '#7a3a1c', 1.2, profile='even', bristles=2, seed=500 + i, smooth=False)


def bunuelo(sh, cx, cy, r, seed):
    P = roughen(ellipse_pts(cx, cy, r, r * .93), r * .05, seed); clear(sh, P); wash(sh, P, '#e09a3a', 1.0, rough=1.2, seed=seed, edge=.9)
    wash(sh, ellipse_pts(cx + r * .22, cy + r * .28, r * .66, r * .55), '#a8541c', .55, rough=2, seed=seed + 1, soft=r * .12, cover=False)
    clear(sh, ellipse_pts(cx - r * .3, cy - r * .38, r * .26, r * .17), .45, r * .06)
    rng = np.random.default_rng(seed)
    for i in range(9): a = rng.uniform(0, TAU); q = rng.uniform(.2, .8) * r; wash(sh, ellipse_pts(cx + q * math.cos(a), cy + q * math.sin(a), r * .07, r * .05, n=9), '#8a4216', .5, rough=.4, seed=seed + 3 + i, passes=1, cover=False)


def bunuelos(sh, cx, cy):
    plato(sh, cx, cy, 180, 58, 600)
    for i, (dx, dy, r) in enumerate(((-88, -34, 50), (88, -34, 50), (0, -40, 53), (-46, -20, 52), (48, -18, 52), (-40, -104, 49), (46, -106, 48), (4, -92, 50), (6, -168, 47))): bunuelo(sh, cx + dx, cy + dy, r, 620 + i * 20)


def main():
    os.makedirs(BUILD, exist_ok=True)
    for nm, fn in (('enero', enero), ('diciembre', diciembre)):
        L = fn(); d = {}
        for k, sh in L.items(): d[k] = np.concatenate([sh.A, sh.cov[..., None]], 2).astype(np.float16); d[k + '_o'] = np.array([sh.ox, sh.oy])
        np.savez(os.path.join(BUILD, nm + '.npz'), **d); print('✓', nm, {k: v.shape for k, v in d.items() if v.ndim == 3}, flush=True)


if __name__ == '__main__': main()
