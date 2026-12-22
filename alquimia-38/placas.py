#!/usr/bin/env python3
"""Placas pintadas en acuarela (fijas; se guardan en build/*.npz).

  corredor_oro / corredor_ocaso : el corredor de la casa con la luz del atardecer (escena 1 y 3) y más baja (escena 5)
  patio_oro / patio_ocaso       : el patio con el mango a contraluz (escena 2 y plano final de la 5)
  patio_ayer                    : el mismo patio en el recuerdo, con el mango joven (escena 4; se vira a sepia al componer)

Cada placa tiene capas con absorbancia (A, 3 canales) y cobertura (cov) en unidades de diseño ×K, con un margen PAD
para el parallax. Uso: python placas.py corredor_oro   (o sin argumentos: todas)
"""
import math, os, sys, time
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

from acuarela import (Sheet, wash, wash_mask, stroke, raster, roughen, ellipse_pts, glaze, pig, hx, noise, ss, down,
                      make_paper, f32)
import escena as E
from escena import W, H, PAD, P, Pa

HERE = os.path.dirname(os.path.abspath(__file__)); BUILD = os.path.join(HERE, 'build')
K = 2.0


def new_sheet(seed):
    return Sheet(W + 2 * PAD, H + 2 * PAD, K, -PAD, -PAD, seed=seed)


def field_poly(sh, polys, soft):
    """Campo [0,1] del tamaño del lienzo con los polígonos (diseño) rellenos y suavizados."""
    im = np.zeros((sh.h, sh.w), f32)
    for pts in polys:
        m, x0, y0 = raster(sh, pts, pad=2)
        if m is None: continue
        h, w = m.shape; X0, Y0 = max(x0, 0), max(y0, 0); X1, Y1 = min(x0 + w, sh.w), min(y0 + h, sh.h)
        if X1 > X0 and Y1 > Y0: im[Y0:Y1, X0:X1] = np.maximum(im[Y0:Y1, X0:X1], m[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0])
    return gaussian_filter(im, soft * sh.k) if soft else im


def quad3(pts3):
    return [P(*p) for p in pts3]


# ───────────────────────────── helecho (sprite reutilizable) ─────────────────────────────

def fern(sh, x, y, size, seed, ang0=-90, spread=150, n=11, color='#4d6b34', dark='#2c4426', d=1.0, droop=.55):
    """Helecho: frondas arqueadas desde (x, y) con foliolos a ambos lados."""
    rng = np.random.default_rng(seed)
    for i in range(n):
        a = math.radians(ang0 + spread * (i / (n - 1) - .5) + rng.normal(0, 6))
        L = size * rng.uniform(.7, 1.05)
        side = 1 if math.cos(a) >= 0 else -1
        pts = []
        for t in np.linspace(0, 1, 9):
            bend = droop * t * t * L * .55
            pts.append((x + math.cos(a) * L * t, y + math.sin(a) * L * t + bend))
        pts = np.array(pts)
        c = color if rng.random() > .3 else dark
        stroke(sh, pts, max(2.0, size * .018), dark, .9 * d, profile='tip', bristles=0, seed=seed * 50 + i, edge=.2)
        for j in range(3, 26):
            t = j / 26; idx = t * (len(pts) - 1); i0 = int(idx); fr = idx - i0
            p = pts[i0] * (1 - fr) + pts[min(i0 + 1, len(pts) - 1)] * fr
            q = pts[min(i0 + 1, len(pts) - 1)] - pts[i0]; q = q / (np.hypot(*q) + 1e-9)
            nrm = np.array([q[1], -q[0]])
            ll = size * .16 * math.sin(math.pi * (.15 + .85 * t)) * (1 - .4 * t)
            for sgn in (-1, 1):
                tip = p + nrm * sgn * ll + q * ll * .45
                stroke(sh, [p, (p + tip) / 2 + q * ll * .08, tip], max(2.2, ll * .42), c, .75 * d, profile='leaf',
                       bristles=0, seed=seed * 977 + i * 61 + j * 2 + (sgn > 0), edge=.45, gran=.25)


def pot(sh, cx, base, w, h, seed, color='#b0603c', d=1.0):
    pts = [(cx - w * .5, base - h), (cx + w * .5, base - h), (cx + w * .38, base), (cx - w * .38, base)]
    wash(sh, pts, color, d, rough=1.5, seed=seed, edge=.6)
    wash(sh, [(cx - w * .55, base - h - h * .14), (cx + w * .55, base - h - h * .14), (cx + w * .52, base - h + h * .02),
              (cx - w * .52, base - h + h * .02)], color, d * 1.15, rough=1.2, seed=seed + 1, edge=.7)
    wash(sh, [(cx + w * .1, base - h), (cx + w * .5, base - h), (cx + w * .38, base), (cx + w * .05, base)], '#5a4a6a', .5 * d,
         rough=1, seed=seed + 2, edge=.3, soft=2, cover=False)


# ───────────────────────────── mango ─────────────────────────────

LEAF_C = ['#24391f', '#2f4a26', '#3f5a2c', '#4f6a30', '#62783a']


def copa(sh, blobs, seed, n_leaves=900, sun=(1, -0.3), dark=1.0, leaf=26, sunc='#f2b24c', sund=.35, holes=10, young=False):
    """Copa de mango: masa húmeda en dos valores (luz arriba, sombra abajo), racimos colgantes de hojas lanceoladas
    en cinco verdes y huecos de cielo irregulares. blobs: lista de (cx, cy, rx, ry) que forman la silueta."""
    rng = np.random.default_rng(seed)
    B = np.array(blobs, np.float64)
    for j, (cx, cy, rx, ry) in enumerate(B):
        wash(sh, ellipse_pts(cx, cy, rx, ry, rng.uniform(-.3, .3), 40), '#3c5a2c', .62 * dark, rough=min(rx, ry) * .14,
             seed=seed + j, edge=.4, soft=3, passes=2)
    for j, (cx, cy, rx, ry) in enumerate(B):
        wash(sh, ellipse_pts(cx + rx * .1, cy + ry * .35, rx * .8, ry * .55, 0, 30), '#1e2c24', .5 * dark, rough=10,
             seed=seed + 50 + j, edge=.25, soft=9, passes=1, cover=False)
    sx, sy = sun; sn = math.hypot(sx, sy); sx, sy = sx / sn, sy / sn
    order = []
    for i in range(n_leaves):
        j = rng.integers(0, len(B)); cx, cy, rx, ry = B[j]
        a = rng.uniform(0, 2 * np.pi); r = math.sqrt(rng.uniform(.05, 1.0)) * 1.04
        x = cx + math.cos(a) * rx * r; y = cy + math.sin(a) * ry * r
        up = -math.sin(a) * r                                   # arriba de la masa = más luz
        facing = (math.cos(a) * sx + math.sin(a) * sy) * r
        order.append((y, x, up, facing, i))
    order.sort()
    for (y, x, up, facing, i) in order:
        nl = rng.integers(3, 7); base_ang = rng.uniform(1.0, 2.2)           # racimo que cuelga
        lv = np.clip(1.6 + up * 1.6 + facing * .9 + rng.normal(0, .7), 0, 4.4)
        for q in range(nl):
            ang = base_ang + (q - nl / 2) * .32 + rng.normal(0, .12)
            L0 = leaf * rng.uniform(.75, 1.3)
            c = LEAF_C[int(np.clip(lv + rng.normal(0, .4), 0, 4))]
            p0 = (x, y); p1 = (x + math.cos(ang) * L0 * .5, y + math.sin(ang) * L0 * .5)
            p2 = (x + math.cos(ang) * L0 + rng.normal(0, 2), y + math.sin(ang) * L0 + L0 * .15)
            stroke(sh, [p0, p1, p2], L0 * (.28 if not young else .32), c, .8 * dark, profile='leaf', bristles=0,
                   seed=seed * 7 + i * 13 + q, edge=.6, gran=.2)
    for h in range(holes):                                       # huecos de cielo: grupos irregulares
        j = rng.integers(0, len(B)); cx, cy, rx, ry = B[j]
        a = rng.uniform(0, 2 * np.pi); r = rng.uniform(.35, .9)
        x0c = cx + math.cos(a) * rx * r; y0c = cy + math.sin(a) * ry * r
        for g in range(rng.integers(2, 5)):
            x = x0c + rng.normal(0, 14); y = y0c + rng.normal(0, 10)
            m, x0, y0 = raster(sh, roughen(ellipse_pts(x, y, rng.uniform(4, 11), rng.uniform(3, 8), rng.uniform(0, 3), 16), 2.5, seed + h * 9 + g))
            if m is None: continue
            m = gaussian_filter(m, .8 * sh.k)
            hh, ww = m.shape; X0, Y0 = max(x0, 0), max(y0, 0); X1, Y1 = min(x0 + ww, sh.w), min(y0 + hh, sh.h)
            if X1 <= X0 or Y1 <= Y0: continue
            mm = m[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0]
            sh.A[Y0:Y1, X0:X1] *= (1 - .85 * mm)[..., None]
            sh.cov[Y0:Y1, X0:X1] *= (1 - .92 * mm)
    return B


def ribbon(path, w0, w1):
    from acuarela import catmull
    P = catmull(path, 10); n = len(P); L, R = [], []
    for i in range(n):
        q = P[min(i + 1, n - 1)] - P[max(i - 1, 0)]; q = q / (np.hypot(*q) + 1e-9); nr = np.array([-q[1], q[0]])
        w = (w0 + (w1 - w0) * (i / (n - 1)) ** .8) / 2
        L.append(P[i] + nr * w); R.append(P[i] - nr * w)
    return np.vstack([L, R[::-1]])


def tronco(sh, base, limbs, w0, seed, color='#4a3326', d=1.25, lit_side=1, litc='#d08a44'):
    """Tronco cónico que se abre en ramas gruesas: lavado sólido + corteza a pincel seco + filo de luz.
    limbs: lista de (camino desde la horquilla, ancho al inicio, ancho al final)."""
    x, y = base
    fork = limbs[0][0][0]
    trunk = ribbon([(x, y + 6), ((x + fork[0]) / 2 + 4, (y + fork[1]) / 2), fork], w0, w0 * .62)
    wash(sh, trunk, color, d, rough=3, seed=seed, edge=.5)
    wash(sh, [(x - w0 * .5, y + 4), (x - w0 * 1.1, y + 22), (x + w0 * 1.1, y + 22), (x + w0 * .5, y + 4), (x, y - 20)], color, d,
         rough=4, seed=seed + 1, edge=.5)
    for i, (path, wa, wb) in enumerate(limbs):
        wash(sh, ribbon(path, wa, wb), color, d, rough=2, seed=seed + 10 + i, edge=.5)
    rng = np.random.default_rng(seed)
    for i in range(16):                                         # corteza
        u = rng.uniform(-.4, .4)
        p0 = (x + u * w0, y); p1 = (fork[0] + u * w0 * .6, fork[1] + 30)
        stroke(sh, [p0, ((p0[0] + p1[0]) / 2 + rng.normal(0, 3), (p0[1] + p1[1]) / 2), p1], w0 * .06, '#2a1a12', .6,
               profile='even', bristles=2, dry=.7, seed=seed + 30 + i, edge=.2, cover=False)
    for i, (path, wa, wb) in enumerate([((x, y), w0, w0 * .62)] + list(limbs[:2])):    # luz del sol en un costado
        pts = [(x, y), fork] if i == 0 else path
        off = lit_side * wa * .32
        stroke(sh, [(p[0] + off, p[1]) for p in pts], wa * .22, litc, .45, profile='trunk', bristles=4, dry=.6,
               seed=seed + 60 + i, edge=.2, cover=False)


# ───────────────────────────── el corredor ─────────────────────────────

def baldosas(sh, v):
    """Piso de baldosas hidráulicas en perspectiva: base crema, círculos rojos en los vértices, rombos verdes al centro."""
    s = .2125; xs = np.arange(E.XA, E.XW + 1e-6, s); zs = np.arange(.6, E.END_Z + 1e-6, s)
    rng = np.random.default_rng(5)
    floor = quad3([(E.XA, 0, .4), (E.XW, 0, .4), (E.XW, 0, E.END_Z), (E.XA, 0, E.END_Z)])
    wash(sh, floor, '#e6d6b6', .55, rough=0, seed=11, edge=.1, passes=1)
    for j, z in enumerate(zs[:-1]):
        sc = E.scale_at(0, z) * s
        if sc < 3: break
        for i, x in enumerate(xs[:-1]):
            border = i == 0 or i == len(xs) - 2
            if border:
                q = quad3([(x, 0, z), (x + s, 0, z), (x + s, 0, z + s), (x, 0, z + s)])
                wash(sh, q, '#9c3d2a', .6, rough=sc * .02, seed=1000 + i * 97 + j, edge=.4, passes=1)
                continue
            if sc > 7:
                # cuarto de círculo en cada esquina → círculos en los vértices de la retícula
                for (cxo, czo, a0) in ((0, 0, 0), (1, 0, 90), (1, 1, 180), (0, 1, 270)):
                    pts = [(x + cxo * s, 0, z + czo * s)]
                    for t in np.linspace(math.radians(a0), math.radians(a0 + 90), 7):
                        pts.append((x + cxo * s + math.cos(t) * s * .42, 0, z + czo * s + math.sin(t) * s * .42))
                    col = '#b24a2f' if (i + j) % 2 == 0 else '#c98a32'
                    wash(sh, quad3(pts), col, .42 * rng.uniform(.75, 1.1), rough=sc * .012, seed=3000 + i * 131 + j * 7 + a0, edge=.55, passes=1)
                c = (x + s / 2, z + s / 2); r = s * .22
                dia = [(c[0] - r, 0, c[1]), (c[0], 0, c[1] - r), (c[0] + r, 0, c[1]), (c[0], 0, c[1] + r)]
                wash(sh, quad3(dia), '#3f6b55', .5, rough=sc * .01, seed=5000 + i * 31 + j, edge=.6, passes=1)
                if sc > 16:
                    dot = [(c[0] + math.cos(t) * s * .06, 0, c[1] + math.sin(t) * s * .06) for t in np.linspace(0, 2 * np.pi, 10)]
                    wash(sh, quad3(dot), '#d9a640', .9, rough=0, seed=7000 + i + j * 13, edge=.4, passes=1)
            else:
                q = quad3([(x, 0, z), (x + s, 0, z), (x + s, 0, z + s), (x, 0, z + s)])
                wash(sh, q, '#b06a3a' if (i + j) % 2 else '#8e7a52', .32, rough=0, seed=9000 + i + j * 17, edge=.2, passes=1)
    # juntas
    for x in xs:
        a, b = P(x, 0, .6), P(x, 0, E.END_Z)
        stroke(sh, [a, b], 1.6, '#6b5a48', .35, profile='even', bristles=0, seed=int(x * 100) + 40, edge=0, smooth=False)
    for z in zs:
        if E.scale_at(0, z) * s < 5: break
        a, b = P(E.XA, 0, z), P(E.XW, 0, z)
        stroke(sh, [a, b], 1.4, '#6b5a48', .3, profile='even', bristles=0, seed=int(z * 100) + 41, edge=0, smooth=False)


def pilar(sh, z, seed, d=1.0):
    x0, x1 = E.XA - .11, E.XA + .11; z0, z1 = z - .11, z + .11
    # cara frontal (mira a la cámara) y cara interior (hacia el corredor)
    front = quad3([(x0, .32, z0), (x1, .32, z0), (x1, E.HB - .12, z0), (x0, E.HB - .12, z0)])
    inner = quad3([(x1, .32, z0), (x1, .32, z1), (x1, E.HB - .12, z1), (x1, E.HB - .12, z0)])
    wash(sh, front, '#5a3522', 1.25 * d, rough=1, seed=seed, edge=.5)
    wash(sh, inner, '#3c2418', 1.35 * d, rough=1, seed=seed + 1, edge=.5)
    # vetas
    a, b = P(x0 + .05, .4, z0), P(x0 + .05, E.HB - .2, z0); w = max(1.5, E.scale_at(E.XA, z) * .03)
    stroke(sh, [a, b], w, '#2a180f', .6, profile='even', bristles=3, dry=.5, seed=seed + 2, smooth=False)
    # base de piedra
    bx0, bx1, bz0, bz1 = E.XA - .16, E.XA + .16, z - .16, z + .16
    wash(sh, quad3([(bx0, 0, bz0), (bx1, 0, bz0), (bx1, .34, bz0), (bx0, .34, bz0)]), '#a89c8a', .8, rough=1, seed=seed + 3)
    wash(sh, quad3([(bx1, 0, bz0), (bx1, 0, bz1), (bx1, .34, bz1), (bx1, .34, bz0)]), '#7d7468', .9, rough=1, seed=seed + 4)
    # zapata bajo la viga
    wash(sh, quad3([(x0 - .02, E.HB - .14, z - .38), (x1, E.HB - .14, z - .38), (x1, E.HB, z + .38), (x0 - .02, E.HB, z + .38)]),
         '#4a2c1c', 1.3, rough=.8, seed=seed + 5)


def corredor(v):
    t0 = time.time()
    dusk = v == 'ocaso'
    L = {}
    # ── fondo: el patio que se ve entre los pilares
    bg = new_sheet(1)
    Y, X = np.mgrid[0:bg.h, 0:bg.w].astype(f32) / bg.k
    sky_y = (Y - PAD) / H
    sky = np.clip(1 - sky_y * 1.6, 0, 1)
    glaze(bg, (.25 + .55 * sky) * (1.0 if not dusk else 1.25), '#e9a25c' if not dusk else '#d9774f', .55, gran=.1)
    glaze(bg, np.clip((X - PAD) / 700, 0, 1) * .5, '#9a86b0', .4, gran=.1)
    # muro del fondo del patio, encalado, con techo de teja
    wash(bg, [(-60, 860), (780, 900), (780, 1250), (-60, 1240)], '#e3c9a2', .55, rough=3, seed=21)
    wash(bg, [(-60, 838), (780, 878), (780, 912), (-60, 874)], '#9a4a2e', 1.0, rough=2, seed=22)
    rng = np.random.default_rng(4)
    for i in range(160):                                              # buganvilia sobre el muro
        x = rng.uniform(300, 760); y = rng.uniform(880, 1080) + (x - 300) * .08
        wash(bg, ellipse_pts(x, y, rng.uniform(6, 13), rng.uniform(5, 9), rng.uniform(0, 3)), '#b23a6a', .75, rough=1.5,
             seed=40 + i, edge=.6, passes=1)
    wash(bg, [(-60, 1100), (780, 1110), (780, 1500), (-60, 1500)], '#9c8050', .8, rough=3, seed=23)
    wash(bg, [(-60, 1130), (520, 1140), (780, 1170), (780, 1500), (-60, 1500)], '#6f8a3e', .65, rough=4, seed=24, soft=2)
    # el mango: tronco a la izquierda, copa que llena la parte alta de las aberturas
    tronco(bg, (150, 1150), [([(150, 820), (120, 720), (100, 600)], 34, 18), ([(150, 820), (220, 740), (290, 680)], 26, 12)], 56, 25, lit_side=-1)
    copa(bg, [(120, 560, 260, 190), (380, 600, 220, 150), (-60, 700, 180, 160), (300, 760, 160, 90), (560, 690, 160, 120)],
         500, n_leaves=420, sun=(-1, .2), leaf=24, holes=14)
    # el sol, a la izquierda, dora las hojas de ese lado
    glaze(bg, np.clip(1 - np.hypot(X - PAD + 80, (Y - PAD - 760) * .8) / 520, 0, 1) ** 1.5,
          '#f4c25a' if not dusk else '#e8823c', .3)
    L['patio'] = bg

    # ── el corredor
    sh = new_sheet(2)
    # techo: teja por debajo, muy en sombra
    ceil = quad3([(E.XA, E.HC, .25), (E.XW, E.HC, .25), (E.XW, E.HC, E.END_Z), (E.XA, E.HC, E.END_Z)])
    wash(sh, ceil, '#8e5236', .85, rough=0, seed=50, edge=.2, passes=1)
    wash(sh, ceil, '#3a2c48', .35, rough=0, seed=51, edge=.1, passes=1, soft=6)
    for i, z in enumerate(np.arange(.3, E.END_Z, .2)):
        a, b = P(E.XA, E.HC, z), P(E.XW, E.HC, z)
        if E.scale_at(0, z) * .2 < 3: break
        stroke(sh, [a, b], max(1.5, E.scale_at(0, z) * .05), '#5e3020', .5, profile='even', bristles=4, dry=.5,
               seed=60 + i, smooth=False)
    # vigas
    for i, z in enumerate(E.BEAMS_Z):
        if z > E.END_Z: break
        bot = quad3([(E.XA, E.HB, z - .07), (E.XW, E.HB, z - .07), (E.XW, E.HB, z + .07), (E.XA, E.HB, z + .07)])
        fr = quad3([(E.XA, E.HB, z - .07), (E.XW, E.HB, z - .07), (E.XW, E.HC, z - .07), (E.XA, E.HC, z - .07)])
        wash(sh, fr, '#5a321c', .9, rough=1, seed=200 + i, edge=.6)
        wash(sh, bot, '#3a2214', 1.0, rough=1, seed=300 + i, edge=.5)
        a, b = P(E.XA, E.HB + .06, z - .07), P(E.XW, E.HB + .06, z - .07)
        stroke(sh, [a, b], max(1.4, E.scale_at(0, z) * .025), '#1e120c', .6, profile='even', bristles=3, dry=.6,
               seed=400 + i, smooth=False)
    # viga de la arcada (frente vertical en x = XA) y solera de la pared
    wash(sh, quad3([(E.XA, E.HB - .14, .25), (E.XA, E.HB - .14, E.END_Z), (E.XA, E.HC, E.END_Z), (E.XA, E.HC, .25)]),
         '#3e2418', 1.55, rough=1, seed=70, edge=.5)
    wash(sh, quad3([(E.XW, E.HB - .05, .25), (E.XW, E.HB - .05, E.END_Z), (E.XW, E.HC, E.END_Z), (E.XW, E.HC, .25)]),
         '#3e2418', 1.4, rough=1, seed=71, edge=.5)
    # pared de la casa: cal, zócalo verde, ventana con reja y puerta
    wall = quad3([(E.XW, 0, .25), (E.XW, 0, E.END_Z), (E.XW, E.HB - .05, E.END_Z), (E.XW, E.HB - .05, .25)])
    wash(sh, wall, '#ecd8b4', .55, rough=1, seed=80, edge=.3)
    rng = np.random.default_rng(81)
    for i in range(10):                                           # manchas de humedad y cal vieja
        z = rng.uniform(1, 12); y = rng.uniform(.4, 2.4); r = rng.uniform(.15, .45)
        pts = quad3([(E.XW, y + r * math.sin(t) * .7, z + r * math.cos(t)) for t in np.linspace(0, 2 * np.pi, 16)])
        wash(sh, pts, '#c9a77a', .25, rough=2, seed=82 + i, edge=.8, soft=1.5)
    zoc = quad3([(E.XW, 0, .25), (E.XW, 0, E.END_Z), (E.XW, .85, E.END_Z), (E.XW, .85, .25)])
    wash(sh, zoc, '#3f6d63', 1.0, rough=1, seed=90, edge=.5)
    wash(sh, quad3([(E.XW, .85, .25), (E.XW, .85, E.END_Z), (E.XW, .9, E.END_Z), (E.XW, .9, .25)]), '#8c3a28', 1.1, rough=.5, seed=91)
    z0, z1, y0, y1 = E.WIN
    wash(sh, quad3([(E.XW, y0 - .1, z0 - .12), (E.XW, y0 - .1, z1 + .12), (E.XW, y1 + .1, z1 + .12), (E.XW, y1 + .1, z0 - .12)]),
         '#4c3424', 1.3, rough=1, seed=92, edge=.6)
    wash(sh, quad3([(E.XW, y0, z0), (E.XW, y0, z1), (E.XW, y1, z1), (E.XW, y1, z0)]), '#d8c7a6', .7, rough=1, seed=93, edge=.4)
    for i, zz in enumerate(np.linspace(z0 + .1, z1 - .1, 7)):        # visillo con pliegues detrás de la reja
        wash(sh, quad3([(E.XW, y0 + .02, zz - .05), (E.XW, y0 + .02, zz + .05), (E.XW, y1 - .02, zz + .04), (E.XW, y1 - .02, zz - .04)]),
             '#8a7a6a', .45, rough=.5, seed=94 + i, edge=.3, soft=2)
    wash(sh, quad3([(E.XW, y0 - .14, z0 - .2), (E.XW, y0 - .14, z1 + .2), (E.XW, y0 - .06, z1 + .2), (E.XW, y0 - .06, z0 - .2)]),
         '#e2cfae', .5, rough=.5, seed=95)
    for i, z in enumerate(np.linspace(z0 + .08, z1 - .08, 10)):    # barrotes de la reja
        a, b = P(E.XW - .06, y0 - .04, z), P(E.XW - .06, y1 + .04, z)
        stroke(sh, [a, b], max(2.2, E.scale_at(E.XW, z) * .022), '#141012', 1.4, profile='even', bristles=2, dry=.25,
               seed=500 + i, smooth=False, edge=.3)
    for y in (y0 + .35, y1 - .35):
        a, b = P(E.XW - .06, y, z0 + .05), P(E.XW - .06, y, z1 - .05)
        stroke(sh, [a, b], 3.0, '#141012', 1.3, profile='even', bristles=2, dry=.2, seed=520 + int(y * 10), smooth=False)
    for i, z in enumerate(np.linspace(z0 + .2, z1 - .2, 4)):      # volutas de la reja arriba
        pts = [P(E.XW - .06, y1 - .35 + .16 * math.sin(t) + .16, z + .14 * math.cos(t) - .14) for t in np.linspace(-1.2, 4.4, 14)]
        stroke(sh, pts, 2.6, '#141012', 1.2, profile='even', bristles=0, seed=540 + i)
    d0, d1, dy0, dy1 = E.DOOR
    wash(sh, quad3([(E.XW, dy0, d0 - .1), (E.XW, dy0, d1 + .1), (E.XW, dy1 + .1, d1 + .1), (E.XW, dy1 + .1, d0 - .1)]),
         '#4c3424', 1.3, rough=1, seed=96)
    wash(sh, quad3([(E.XW, dy0, d0), (E.XW, dy0, d1), (E.XW, dy1, d1), (E.XW, dy1, d0)]), '#7a3b26', 1.2, rough=1, seed=97, edge=.6)
    for zz in (d0 + .1, (d0 + d1) / 2 + .05):
        for (ya, yb) in ((.2, 1.05), (1.25, 2.15)):
            wash(sh, quad3([(E.XW, ya, zz), (E.XW, ya, zz + .4), (E.XW, yb, zz + .4), (E.XW, yb, zz)]), '#5a2a1a', .7, rough=.5,
                 seed=98 + int(zz * 10 + ya * 10), edge=.7)
    # pared del fondo del corredor
    endw = quad3([(E.XA, 0, E.END_Z), (E.XW, 0, E.END_Z), (E.XW, E.HC, E.END_Z), (E.XA, E.HC, E.END_Z)])
    wash(sh, endw, '#e0c8a2', .6, rough=1, seed=99)
    wash(sh, quad3([(.2, 0, E.END_Z), (.9, 0, E.END_Z), (.9, 2.1, E.END_Z), (.2, 2.1, E.END_Z)]), '#3a2a2a', 1.2, rough=.5, seed=100)
    # piso
    baldosas(sh, v)
    # antepecho: muro bajo encalado con remate de ladrillo entre los pilares
    xi = E.XA + .1
    wash(sh, quad3([(xi, 0, .25), (xi, 0, E.END_Z), (xi, E.HR, E.END_Z), (xi, E.HR, .25)]), '#e6d0ac', .55, rough=1, seed=101, edge=.4)
    wash(sh, quad3([(xi, 0, .25), (xi, 0, E.END_Z), (xi, .3, E.END_Z), (xi, .3, .25)]), '#3f6d63', .9, rough=1, seed=102, edge=.5)
    wash(sh, quad3([(xi, E.HR - .06, .25), (xi, E.HR - .06, E.END_Z), (xi - .2, E.HR + .02, E.END_Z), (xi - .2, E.HR + .02, .25)]),
         '#9a4a30', 1.1, rough=1, seed=103, edge=.5)
    for i, z in enumerate(E.PILLARS_Z):
        if z < E.END_Z and z > 1.5: pilar(sh, z, 600 + i * 10)
    # macetas con helecho al pie de los pilares y una colgada (lejos del texto)
    for i, z in enumerate([3.5 + 1.2, 6.1 + 1.3, 8.7 + 1.2]):
        cx, base = P(E.XA, E.HR + .02, z); sc = E.scale_at(E.XA, z)
        pot(sh, cx, base, .3 * sc, .28 * sc, 700 + i * 5)
        fern(sh, cx, base - .26 * sc, .5 * sc, 720 + i, n=9, spread=170, d=1.0)
    cx, base = P(E.XW - .25, 0, 9.4); sc = E.scale_at(E.XW - .25, 9.4)
    pot(sh, cx, base, .3 * sc, .3 * sc, 740); fern(sh, cx, base - .28 * sc, .5 * sc, 741, n=8)

    # ── luz: sombra violeta en todo lo que no da el sol, veladura dorada donde da
    polys = []
    for p in E.light_patches(v):
        if p['floor']: polys.append(quad3(p['floor']))
        polys.append(quad3(p['wall']))
    lit = field_poly(sh, polys, 3.0)
    # la arcada y la mecedora proyectan sombra sobre el suelo: ya están en los huecos; el techo y las vigas no reciben sol
    ceilmask = field_poly(sh, [quad3([(E.XA, E.HB - .14, .25), (E.XW, E.HB - .14, .25), (E.XW, E.HC + .2, E.END_Z),
                                      (E.XA, E.HC + .2, E.END_Z)])], 2.0)
    lit *= (1 - ceilmask)
    fade = np.clip(1 - (np.mgrid[0:sh.h, 0:sh.w][1] / sh.k - PAD - 400) / 1400, .35, 1).astype(f32)
    cv = np.clip(sh.cov * 1.15, 0, 1)
    lit *= cv; ceilmask *= cv
    shade = (1 - lit) * (1 - .6 * ceilmask) * cv * (1.0 if not dusk else 1.35)
    glaze(sh, shade, '#5b5486', .55 if not dusk else .7, gran=.3)
    glaze(sh, ceilmask, '#2a2238', .12 if not dusk else .3, gran=.2)
    glaze(sh, lit * fade, '#f2b450' if not dusk else '#e0703c', .42 if not dusk else .5, gran=.2)
    if dusk:
        glaze(sh, cv, '#6a5080', .18, gran=.1)
    # aberturas sin cubrir: dejan ver el patio
    sh.lit = lit * fade
    L['corr'] = sh

    # ── primer plano: helecho grande en maceta, abajo a la izquierda
    fg = new_sheet(3)
    pot(fg, 70, 1905, 250, 210, 800, color='#a8553a')
    fern(fg, 70, 1700, 360, 801, ang0=-80, spread=200, n=13, d=1.05)
    glaze(fg, np.clip(fg.cov * 1.2, 0, 1), '#4a4470', .35 if not dusk else .55, gran=.1)
    L['fg'] = fg
    print(f'corredor_{v}: {time.time() - t0:.1f} s', flush=True)
    return L


# ───────────────────────────── el patio (contraplano) ─────────────────────────────

SWING_PIVOT = {'oro': (640, 640), 'ocaso': (640, 640), 'ayer': (560, 600)}
SUN_XY = (735, 960)


def patio(v):
    """El patio visto desde el corredor: el mango a contraluz, el muro encalado del fondo, tierra y pasto.
    v: 'oro' (escena 2), 'ocaso' (plano final de la 5), 'ayer' (escena 4: el árbol joven; se vira a sepia al componer)."""
    t0 = time.time(); young = v == 'ayer'; dusk = v == 'ocaso'
    L = {}
    sky = new_sheet(11)
    Y, X = np.mgrid[0:sky.h, 0:sky.w].astype(f32) / sky.k; Y -= PAD; X -= PAD
    r = np.hypot((X - SUN_XY[0]) * .9, (Y - SUN_XY[1]) * 1.1)
    glow = np.clip(1 - r / 900, 0, 1)
    glaze(sky, .55 * (1 - glow) + .12, '#e6955a' if not dusk else '#c8604a', .7, gran=.08)
    glaze(sky, np.clip((1 - Y / 1100), 0, 1) * (1 - glow) ** 2, '#8a78a8' if not dusk else '#5a4a80', .5, gran=.08)
    glaze(sky, glow ** 2, '#f6cf70' if not dusk else '#f0a050', .3, gran=.05)
    sky.A *= (1 - .75 * np.clip(1 - r / 260, 0, 1) ** 1.5)[..., None]          # el sol: papel casi limpio
    # lomas y copas lejanas tras el muro
    wash(sky, [(-60, 1010), (200, 960), (420, 985), (560, 950), (820, 990), (1140, 960), (1140, 1120), (-60, 1120)],
         '#7a6a8e' if not dusk else '#4a3a62', .6, rough=8, seed=12, soft=3, edge=.3)
    L['sky'] = sky

    far = new_sheet(13)
    wash(far, [(-60, 1012), (1140, 1000), (1140, 1225), (-60, 1235)], '#e3c9a2', .55, rough=2, seed=14, edge=.4)
    wash(far, [(-60, 990), (1140, 978), (1140, 1012), (-60, 1026)], '#9a4a2e', 1.05, rough=2, seed=15)
    for i in range(22):
        x = -50 + i * 56
        stroke(far, [(x, 998 - i * .5), (x + 48, 996 - i * .5)], 12, '#7d3a24', .9, profile='brush', bristles=3, seed=16 + i, dry=.3)
    rng = np.random.default_rng(17)
    for i in range(240 if not young else 120):                 # buganvilia
        x = rng.uniform(780, 1140) if i % 3 else rng.uniform(-60, 120); y = rng.uniform(1010, 1180)
        wash(far, ellipse_pts(x, y, rng.uniform(7, 15), rng.uniform(5, 10), rng.uniform(0, 3)), '#b23a6a', .8, rough=1.5,
             seed=40 + i, edge=.6, passes=1)
    for i in range(60):
        x = rng.uniform(760, 1140); y = rng.uniform(1020, 1200)
        stroke(far, [(x, y), (x + rng.uniform(-14, 14), y + 14)], 9, '#3f5a2c', .8, profile='leaf', bristles=0, seed=300 + i)
    glaze(far, np.clip(far.cov * 1.2, 0, 1), '#6a5a8a', .45 if not dusk else .65, gran=.1)   # el muro, a contraluz
    L['far'] = far

    gr = new_sheet(18)
    wash(gr, [(-60, 1215), (1140, 1205), (1140, 1990), (-60, 1990)], '#b08a58', .75, rough=3, seed=19, edge=.2)
    for i in range(14):                                        # manchas de pasto, irregulares
        cx, cy = rng.uniform(-60, 1140), rng.uniform(1260, 1900); rx = rng.uniform(70, 200); ry = rx * rng.uniform(.25, .45)
        wash(gr, ellipse_pts(cx, cy, rx, ry, rng.uniform(-.4, .4), 30), '#7a8a40', .45, rough=rx * .25, seed=60 + i, soft=4, edge=.35)
    for i in range(500):
        x, y = rng.uniform(-60, 1140), rng.uniform(1230, 1990); ln = 6 + (y - 1200) * .03
        stroke(gr, [(x, y), (x + rng.uniform(-4, 4), y - ln)], 2.4 + (y - 1200) * .003, '#4f6a30', .7, profile='tip', bristles=0,
               seed=400 + i, edge=.2)
    for i in range(90):                                        # hojas caídas
        x, y = rng.uniform(-60, 1140), rng.uniform(1240, 1990); a = rng.uniform(0, 3.14); ln = 10 + (y - 1200) * .02
        stroke(gr, [(x, y), (x + math.cos(a) * ln, y + math.sin(a) * ln * .4)], ln * .35,
               ['#8a6a30', '#a0803a', '#5a6a2a'][i % 3], .8, profile='leaf', bristles=0, seed=900 + i)
    # sombras largas del árbol hacia la cámara (contraluz)
    wash(gr, [(250, 1335), (350, 1335), (330, 1600), (220, 1990), (-20, 1990), (150, 1600)], SHADOW_C, .5, rough=12, seed=20, soft=10,
         edge=.1, cover=False)
    glaze(gr, np.clip((np.mgrid[0:gr.h, 0:gr.w][0] / gr.k - PAD - 1250) / 700, 0, 1) * np.clip(gr.cov * 1.2, 0, 1),
          '#5b5486', .45 if not dusk else .65, gran=.2)
    L['ground'] = gr

    tr = new_sheet(21)
    tx, ty = (300, 1335) if not young else (300, 1300)
    if young:
        tronco(tr, (tx, ty), [([(300, 860), (250, 700), (200, 560)], 26, 14), ([(300, 860), (420, 700), (600, 590)], 24, 10),
                              ([(330, 760), (450, 680), (560, 600), (680, 585)], 14, 8)], 44, 22)
        blobs = [(150, 420, 320, 260), (520, 360, 330, 240), (880, 420, 300, 230), (330, 650, 260, 150), (760, 690, 260, 140),
                 (40, 660, 200, 150), (560, 560, 260, 160), (1000, 700, 180, 130)]
        copa(tr, blobs, 700, n_leaves=800, sun=(1, .3), leaf=26, holes=5, young=True, dark=1.2)
    else:
        tronco(tr, (tx, ty), [([(305, 860), (220, 720), (150, 520)], 62, 30), ([(305, 860), (420, 720), (560, 560)], 56, 26),
                              ([(400, 730), (560, 650), (720, 632), (900, 600)], 26, 14)], 96, 22)
        blobs = [(120, 360, 380, 300), (520, 300, 380, 260), (920, 380, 330, 280), (300, 640, 300, 170), (760, 690, 300, 160),
                 (20, 700, 200, 170), (1000, 720, 200, 150), (600, 560, 260, 160)]
        copa(tr, blobs, 600, n_leaves=1100, sun=(1, .3), leaf=28, holes=30)
    # borde dorado de las hojas hacia el sol (contraluz)
    Yt, Xt = np.mgrid[0:tr.h, 0:tr.w].astype(f32) / tr.k; Yt -= PAD; Xt -= PAD
    rim = np.clip(1 - np.hypot(Xt - SUN_XY[0], (Yt - SUN_XY[1]) * .8) / 520, 0, 1) ** 1.4
    cov = tr.cov.copy()
    edge = np.clip(cov - gaussian_filter(cov, 4 * tr.k), 0, 1) * 3
    tr.A *= (1 - .5 * np.clip(edge * rim, 0, 1))[..., None]
    glaze(tr, np.clip(edge * rim, 0, 1), '#f2b24c' if not dusk else '#e07a3c', .45)
    glaze(tr, np.clip(cov * 1.2, 0, 1) * (1 - .6 * rim), '#3a3460', .35 if not dusk else .55, gran=.15)
    L['tree'] = tr

    fg = new_sheet(25)
    wash(fg, [(-60, 1735), (1140, 1712), (1140, 1990), (-60, 1990)], '#e6d0ac', .55, rough=1.5, seed=26, edge=.4)
    wash(fg, [(-60, 1712), (1140, 1690), (1140, 1730), (-60, 1752)], '#9a4a30', 1.1, rough=1.5, seed=27)
    pot(fg, 960, 1712, 150, 130, 28)
    fern(fg, 960, 1590, 220, 29, n=11, spread=190)
    glaze(fg, np.clip(fg.cov * 1.2, 0, 1), '#4a4470', .55 if not dusk else .8, gran=.1)
    L['fg'] = fg
    print(f'patio_{v}: {time.time() - t0:.1f} s', flush=True)
    return L


SHADOW_C = '#5b4a7a'


def save(name, L):
    out = {}
    for k, sh in L.items():
        out[k + '_A'] = sh.A.astype(np.float16); out[k + '_c'] = sh.cov.astype(np.float16)
        if hasattr(sh, 'lit'): out[k + '_lit'] = sh.lit.astype(np.float16)
    np.savez(os.path.join(BUILD, name + '.npz'), **out)


def preview(name, L, order):
    paper, _ = make_paper(W, H)
    A = np.zeros((H, W, 3), f32)
    for k in order:
        a = down(L[k].A, int(K))[PAD:PAD + H, PAD:PAD + W]; c = down(L[k].cov, int(K))[PAD:PAD + H, PAD:PAD + W]
        if k == order[0]: A = a; continue
        A = A * (1 - c[..., None]) + a
    img = paper * np.exp(-A)
    Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).save(os.path.join(BUILD, 'dev', name + '.png'))


if __name__ == '__main__':
    os.makedirs(os.path.join(BUILD, 'dev'), exist_ok=True)
    names = sys.argv[1:] or ['corredor_oro', 'corredor_ocaso', 'patio_oro', 'patio_ocaso', 'patio_ayer']
    for nm in names:
        if nm.startswith('corredor'):
            L = corredor(nm.split('_')[1]); save(nm, L); preview(nm, L, ['patio', 'corr', 'fg'])
        else:
            L = patio(nm.split('_')[1]); save(nm, L); preview(nm, L, ['sky', 'far', 'ground', 'tree', 'fg'])
