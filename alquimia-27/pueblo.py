#!/usr/bin/env python3
"""Las capas pintadas del Short 27: un pueblo de montaña en Nochebuena, en acuarela (motor acuarela.py).

Cada capa se pinta una sola vez, con semilla fija, en ABSORBANCIA (A) más una cobertura (cov), y se guarda en
build/capas.npz. render.py las compone en cada cuadro con parallax, luces, humo, niebla, la aguada que borra y el
repintado. Las luces (estrellas, focos, velas, faroles) no se pintan aquí: son listas de posiciones que render.py
enciende cuadro a cuadro.

Capas, de atrás hacia delante:  cielo · montañas · pueblo (casas, iglesia, plaza con pesebre) · interior (mesa y
sillas, en versión fría y versión cálida) · casa (la fachada con la ventana grande) · primer plano (farol, flor de
Nochebuena).
"""
import math, os, sys
import numpy as np
from scipy.ndimage import gaussian_filter
import acuarela as Q

W, H, PAD = 1080, 1920, 70
CW = W + 2 * PAD
f32 = np.float32


def sheet(seed): return Q.Sheet(CW, H, 1.0, -PAD, 0, seed)


def rect(x0, y0, x1, y1): return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def vgrad(sh, y0, y1, a0, a1):
    y = (np.arange(sh.h) / sh.k + sh.oy)[:, None]
    return np.broadcast_to(np.interp(y, [y0, y1], [a0, a1]).astype(f32), (sh.h, sh.w)).copy()


# ═══════════════════ cielo ═══════════════════
def cielo():
    sh = sheet(1)
    # aguada de noche en bandas: añil arriba, violeta abajo, un resplandor cálido del pueblo en el horizonte
    Q.glaze(sh, vgrad(sh, 0, 1000, 1.0, .55), '#232b5c', 1.55, gran=.18)
    Q.glaze(sh, vgrad(sh, 300, 1100, .2, 1.0), '#5e4378', .75, gran=.2)
    Q.glaze(sh, vgrad(sh, 800, 1080, 0., 1.0) * vgrad(sh, 1000, 1150, 1., 0.), '#c98a6a', .25, gran=.15)
    rng = np.random.default_rng(4)
    for i in range(9):                                                     # nubes largas, pinceladas horizontales
        y = rng.uniform(380, 900); x = rng.uniform(-60, 900); L = rng.uniform(260, 520)
        path = [(x, y), (x + L * .5, y + rng.uniform(-14, 14)), (x + L, y + rng.uniform(-10, 10))]
        Q.stroke(sh, path, rng.uniform(26, 48), '#3b3366', .55, profile='leaf', bristles=7, dry=.55, seed=40 + i, cover=False)
    sh.cov[:] = 1
    return sh


def estrellas():
    rng = np.random.default_rng(12); st = []
    while len(st) < 170:
        x, y = rng.uniform(-PAD, W + PAD), rng.uniform(10, 1000) ** 1.0
        if y > 960 * (.9 + .1 * rng.uniform()): continue
        st.append((x, y, rng.uniform(.8, 2.6) * (1.6 if rng.uniform() < .08 else 1), int(rng.integers(0, 3)), rng.uniform(0, 6.283)))
    return np.array(st, f32)


# ═══════════════════ montañas ═══════════════════
def montanas():
    sh = sheet(2); rng = np.random.default_rng(5)
    def ridge(y0, amp, seed, n=14):
        xs = np.linspace(-PAD - 20, W + PAD + 20, n); r = np.random.default_rng(seed)
        ys = y0 + amp * (np.sin(xs / 210 + seed) * .6 + r.uniform(-1, 1, n) * .5)
        return list(zip(xs, ys)) + [(W + PAD + 20, 1400), (-PAD - 20, 1400)]
    Q.wash(sh, ridge(930, 60, 1), '#8580b0', .9, rough=6, seed=1, passes=3, edge=.6, soft=1.5, flow=.35)
    Q.wash(sh, ridge(1010, 45, 3, 18), '#4a4d7a', 1.25, rough=5, seed=3, passes=3, edge=.7, soft=1.0, flow=.35)
    for i in range(14):                                                    # quebradas: trazos secos oblicuos
        x = rng.uniform(-40, 1100); y = rng.uniform(980, 1060)
        Q.stroke(sh, [(x, y), (x + rng.uniform(-40, 40), y + 60)], 14, '#33365e', .45, profile='tip', bristles=4, dry=.6, seed=80 + i, cover=False)
    return sh


# ═══════════════════ pueblo ═══════════════════
WALLS = ['#e0b070', '#d99484', '#8eaad2', '#9fbf8e', '#efe2c8', '#e6c27a', '#c98f6e']
LIT_WIN = []          # (x, y, w, h) ventanas encendidas del pueblo (las enciende render.py)
CHIMNEYS = []         # (x, y) bocas de chimenea (humo)


def reserve(sh, x0, y0, x1, y1, k=.9, blur=1.5):
    """Reserva: limpia el pigmento de debajo (el papel queda blanco) antes de pintar un objeto claro encima."""
    m = np.zeros((sh.h, sh.w), f32)
    m[max(int(y0), 0):int(y1), max(int(x0 + PAD), 0):int(x1 + PAD)] = 1
    sh.A *= (1 - gaussian_filter(m, blur) * k)[..., None]


def casa(sh, x0, base, w, h, wall, seed, roof='#9a4028', balcony=False, door=True, scale=1.0, lit=(1, 0, 1)):
    r = np.random.default_rng(seed)
    reserve(sh, x0, base - h, x0 + w, base)
    Q.wash(sh, rect(x0, base - h, x0 + w, base), wall, .95, rough=2.2, seed=seed, passes=2, edge=.5, flow=.3)
    Q.wash(sh, rect(x0, base - h, x0 + w * .18, base), '#6a6a9a', .35, rough=2, seed=seed + 1, passes=1, edge=.3, cover=False)
    # tejado de teja: un lavado y trazos de teja
    rh = 22 * scale
    Q.wash(sh, [(x0 - 8 * scale, base - h), (x0 + w + 8 * scale, base - h), (x0 + w + 2, base - h - rh), (x0 + 4, base - h - rh)],
           roof, 1.1, rough=2, seed=seed + 2, passes=2, edge=.7)
    for k in range(int(w / (9 * scale))):
        xx = x0 + 4 + k * 9 * scale
        Q.stroke(sh, [(xx, base - h - rh + 2), (xx + 1, base - h + 2)], 4 * scale, '#6e2a1a', .5, profile='even', bristles=0, seed=seed * 7 + k, cover=False)
    if r.uniform() < .6: CHIMNEYS.append((x0 + w * r.uniform(.6, .85), base - h - rh - 14 * scale))
    if CHIMNEYS and CHIMNEYS[-1][0] > x0:
        cx, cy = CHIMNEYS[-1]; Q.wash(sh, rect(cx - 5 * scale, cy, cx + 5 * scale, cy + 18 * scale), '#7a3a2a', 1.2, rough=1, seed=seed + 3, passes=1)
    # ventanas y puerta
    nwin = max(1, int(w / (46 * scale)))
    for k in range(nwin):
        wx = x0 + (k + .5) * w / nwin - 9 * scale; wy = base - h * .72; ww, wh = 18 * scale, 24 * scale
        if lit[k % len(lit)]: LIT_WIN.append((wx + ww / 2, wy + wh / 2, ww, wh))
        Q.wash(sh, rect(wx, wy, wx + ww, wy + wh), '#f2c46a' if lit[k % len(lit)] else '#2c2a48', .9 if lit[k % len(lit)] else 1.3,
               rough=1, seed=seed * 3 + k, passes=1, edge=.5)
        Q.stroke(sh, [(wx - 2, wy + wh + 3), (wx + ww + 2, wy + wh + 3)], 3 * scale, '#3a2418', .9, profile='even', bristles=0, seed=seed + 50 + k)
    if balcony:
        by = base - h * .52
        Q.wash(sh, rect(x0 + w * .12, by, x0 + w * .88, by + 8 * scale), '#4a2c1e', 1.2, rough=1.2, seed=seed + 9, passes=1)
        for k in range(int(w * .76 / (7 * scale))):
            xx = x0 + w * .12 + k * 7 * scale
            Q.stroke(sh, [(xx, by - 18 * scale), (xx, by)], 2.2 * scale, '#3a2418', 1.0, profile='even', bristles=0, seed=seed * 11 + k)
        Q.stroke(sh, [(x0 + w * .1, by - 19 * scale), (x0 + w * .9, by - 19 * scale)], 3 * scale, '#3a2418', 1.0, profile='even', bristles=0, seed=seed + 12)
    if door:
        dx = x0 + w * .5 - 11 * scale
        Q.wash(sh, rect(dx, base - 40 * scale, dx + 22 * scale, base), '#5a3424', 1.2, rough=1.2, seed=seed + 13, passes=1)


def pueblo():
    sh = sheet(3); rng = np.random.default_rng(6)
    # ladera
    Q.wash(sh, [(-PAD - 10, 1080), (300, 1060), (700, 1110), (W + PAD, 1150), (W + PAD, 1700), (-PAD - 10, 1700)],
           '#3f4a50', 1.1, rough=5, seed=7, passes=3, edge=.5, flow=.4)
    # fila de atrás (más pequeña, más lejos)
    x = -70; k = 0
    while x < 640:
        w = rng.uniform(70, 110)
        if 140 < x + w / 2 < 330 and k >= 0:                                # iglesia: muros blancos y campanario
            reserve(sh, 150, 1000, 300, 1150); reserve(sh, 170, 905, 220, 1005)
            Q.wash(sh, rect(150, 1000, 300, 1150), '#f1e6d2', .8, rough=2, seed=21, passes=2, edge=.5)
            Q.wash(sh, [(140, 1000), (310, 1000), (225, 955)], '#9a4028', 1.1, rough=2, seed=22, passes=2, edge=.7)
            Q.wash(sh, rect(170, 905, 220, 1005), '#f3e8d6', .8, rough=1.5, seed=23, passes=2, edge=.6)
            Q.wash(sh, [(164, 905), (226, 905), (195, 872)], '#9a4028', 1.1, rough=1.5, seed=24, passes=2, edge=.7)
            Q.wash(sh, rect(184, 925, 206, 955), '#2c2a48', 1.2, rough=1, seed=25, passes=1)          # vano de la campana
            Q.stroke(sh, [(195, 872), (195, 850)], 3, '#3a2418', 1.0, profile='even', bristles=0, seed=26)
            Q.stroke(sh, [(187, 860), (203, 860)], 3, '#3a2418', 1.0, profile='even', bristles=0, seed=27)
            Q.wash(sh, [(206, 1150), (244, 1150), (244, 1095), (225, 1080), (206, 1095)], '#5a3424', 1.2, rough=1, seed=28, passes=1)
            LIT_WIN.append((225, 1120, 30, 50))
            x = 310; k += 1; continue
        casa(sh, x, 1160 + rng.uniform(-8, 8), w, rng.uniform(70, 95), WALLS[k % len(WALLS)], 100 + k, scale=.75,
             lit=(int(rng.uniform() < .6), int(rng.uniform() < .5)), door=False)
        x += w + rng.uniform(2, 10); k += 1
    # fila de delante, con balcones
    x = -60; k = 0
    while x < 600:
        w = rng.uniform(130, 175)
        casa(sh, x, 1335, w, rng.uniform(150, 190), WALLS[(k + 3) % len(WALLS)], 200 + k, balcony=k % 2 == 0, scale=1.0,
             lit=(1, int(rng.uniform() < .5), 1))
        x += w + rng.uniform(0, 6); k += 1
    # plaza: suelo claro y el pesebre
    reserve(sh, -PAD, 1335, 620, H, k=.8)
    Q.wash(sh, [(-PAD - 10, 1335), (620, 1335), (640, 1530), (-PAD - 10, 1530)], '#b9a184', .8, rough=3, seed=30, passes=2, edge=.4, flow=.4)
    for i in range(30):
        y = 1350 + i * 6 + rng.uniform(-2, 2)
        Q.stroke(sh, [(-60, y), (620, y + rng.uniform(-3, 3))], 2, '#7d6a58', .18, profile='even', bristles=3, dry=.7, seed=300 + i, cover=False)
    px, py = 340, 1470                                                    # pesebre
    Q.wash(sh, [(px - 95, py - 80), (px + 95, py - 80), (px, py - 132)], '#7a4a2e', 1.25, rough=2, seed=31, passes=2, edge=.7)
    for xx in (px - 80, px + 80):
        Q.stroke(sh, [(xx, py - 82), (xx, py + 5)], 8, '#4a2c1e', 1.2, profile='even', bristles=3, seed=int(xx))
    Q.wash(sh, rect(px - 80, py - 80, px + 80, py + 5), '#2e2a40', .7, rough=2, seed=32, passes=1, cover=False)
    Q.wash(sh, Q.ellipse_pts(px, py - 6, 26, 12), '#c8904a', 1.0, rough=1.5, seed=33, passes=1)                 # pesebre
    Q.wash(sh, Q.ellipse_pts(px - 42, py - 26, 16, 30), '#3c4a8a', 1.15, rough=1.5, seed=34, passes=2, edge=.6)  # María
    Q.wash(sh, Q.ellipse_pts(px - 42, py - 62, 9, 10), '#3a2c40', 1.2, rough=1, seed=35, passes=1)
    Q.wash(sh, Q.ellipse_pts(px + 44, py - 34, 15, 40), '#6a4a3a', 1.15, rough=1.5, seed=36, passes=2, edge=.6)  # José
    Q.wash(sh, Q.ellipse_pts(px + 44, py - 80, 9, 10), '#3a2c40', 1.2, rough=1, seed=37, passes=1)
    Q.stroke(sh, [(px + 62, py - 70), (px + 66, py + 4)], 3, '#3a2418', 1.0, profile='even', bristles=0, seed=38)
    # calle empedrada que baja hacia el espectador (de la plaza al borde del cuadro)
    Q.wash(sh, [(-PAD - 10, 1528), (600, 1528), (600, H + 10), (-PAD - 10, H + 10)], '#8c7c6c', .85, rough=3, seed=301, passes=2, edge=.4, flow=.4)
    for j in range(120):
        yy0 = rng.uniform(1540, 1900); xx0 = rng.uniform(-60, 590); s_ = .6 + (yy0 - 1530) / 380 * .9
        Q.wash(sh, Q.ellipse_pts(xx0, yy0, 13 * s_, 6 * s_, rot=rng.uniform(-.2, .2), n=20), '#5e5048', .55, rough=1.2, seed=1000 + j,
               passes=1, edge=.8, cover=False)
    Q.stroke(sh, [(-60, 1530), (600, 1530)], 7, '#4a3e38', .9, profile='even', bristles=3, dry=.3, seed=302)
    # postes de los faroles de la plaza
    for fx in (100, 560):
        Q.stroke(sh, [(fx, 1330), (fx, 1250)], 5, '#1e1a26', 1.3, profile='even', bristles=2, seed=fx)
    # noche: veladura fría sobre todo el pueblo (las ventanas encendidas se dejan casi limpias)
    yy = (np.arange(sh.h) / sh.k)[:, None] * np.ones((1, sh.w))
    Q.glaze(sh, np.clip((yy - 840) / 60, 0, 1) * .9, '#3a4278', .2, gran=.2)
    return sh


# ═══════════════════ la casa de la ventana grande ═══════════════════
WIN = (615, 1235, 1015, 1625)                     # hueco de la ventana


def casa_grande():
    sh = sheet(4); x0, y0, x1, y1 = WIN
    Q.wash(sh, [(560, 1100), (W + PAD, 1100), (W + PAD, H + 10), (560, H + 10)], '#d8b27a', .95, rough=3, seed=41, passes=3, edge=.5, flow=.35)
    Q.wash(sh, [(560, 1100), (600, 1100), (600, H + 10), (560, H + 10)], '#5a5a8a', .55, rough=2, seed=42, passes=2, cover=False)
    Q.wash(sh, [(545, 1100), (W + PAD, 1100), (W + PAD, 1050), (575, 1040)], '#9a4028', 1.2, rough=2.5, seed=43, passes=2, edge=.7)
    for k in range(int((W + PAD - 560) / 11)):
        xx = 562 + k * 11
        Q.stroke(sh, [(xx, 1043 + (xx - 560) * .004), (xx + 1, 1102)], 5, '#6e2a1a', .55, profile='even', bristles=0, seed=500 + k, cover=False)
    Q.wash(sh, rect(560, 1100, W + PAD, 1118), '#3a2a3a', .9, rough=1.5, seed=44, passes=1, cover=False)     # sombra del alero
    CHIMNEYS.append((960, 1012)); Q.wash(sh, rect(948, 1010, 972, 1050), '#7a3a2a', 1.2, rough=1, seed=45, passes=1)
    # marco de madera de la ventana y el alféizar
    for (a, b) in (((x0 - 14, y0 - 14), (x1 + 14, y0 - 14)), ((x0 - 14, y1 + 10), (x1 + 14, y1 + 10)),
                   ((x0 - 10, y0 - 14), (x0 - 10, y1 + 10)), ((x1 + 10, y0 - 14), (x1 + 10, y1 + 10)), (((x0 + x1) / 2, y0), ((x0 + x1) / 2, y1))):
        Q.stroke(sh, [a, b], 16 if a[0] != b[0] or a[1] == b[1] else 14, '#5b3522', 1.25, profile='even', bristles=5, dry=.35, seed=int(a[0] + a[1]))
    Q.wash(sh, rect(x0 - 30, y1 + 14, x1 + 30, y1 + 34), '#4a2c1e', 1.2, rough=1.5, seed=46, passes=2, edge=.6)
    # macetas con flores en el alféizar
    rng = np.random.default_rng(47)
    for i, px in enumerate((x0 + 30, x0 + 140, x1 - 120, x1 - 20)):
        Q.wash(sh, [(px - 22, y1 + 14), (px + 22, y1 + 14), (px + 16, y1 - 22), (px - 16, y1 - 22)], '#b0603c', 1.1, rough=1, seed=48 + i, passes=1)
        for j in range(7):
            a = rng.uniform(-2.6, -.5); r = rng.uniform(14, 26)
            Q.stroke(sh, [(px, y1 - 22), (px + math.cos(a) * r, y1 - 22 + math.sin(a) * r)], 12, '#3f6a34', .9, profile='leaf', bristles=2, seed=600 + i * 10 + j)
    # bajo la ventana: una banca y la pared que sigue
    Q.wash(sh, rect(640, 1790, 990, 1812), '#4a2c1e', 1.2, rough=1.5, seed=49, passes=2)
    for xx in (660, 970): Q.stroke(sh, [(xx, 1812), (xx, 1880)], 8, '#3a2418', 1.2, profile='even', bristles=2, seed=xx)
    # noche: veladura fría
    Q.glaze(sh, np.ones((sh.h, sh.w), f32), '#3a4278', .55, gran=.25)
    # hueco de la ventana: sin pigmento ni cobertura (deja ver el interior)
    X0, Y0 = int(x0 + PAD), int(y0); X1, Y1 = int(x1 + PAD), int(y1)
    hole = np.zeros((sh.h, sh.w), f32); hole[Y0:Y1, X0:X1] = 1
    hole[Y0:Y1, int((x0 + x1) / 2 - 7 + PAD):int((x0 + x1) / 2 + 7 + PAD)] = 0
    sh.A *= (1 - hole)[..., None]; sh.cov *= (1 - hole)
    return sh


# ═══════════════════ el interior: mesa y sillas (fría y cálida) ═══════════════════
CHAIRS = [(655, 'L'), (712, 'B'), (782, 'B'), (848, 'B'), (918, 'B'), (975, 'R')]   # x del centro, tipo
TABLE_Y = 1515


def interior(warm):
    sh = sheet(5 + warm); x0, y0, x1, y1 = WIN
    wall = '#efb766' if warm else '#3d4676'
    Q.wash(sh, rect(x0 - 30, y0 - 30, x1 + 30, y1 + 30), wall, .75 if warm else 1.25, rough=3, seed=60, passes=3, edge=.4, flow=.4)
    Q.wash(sh, rect(x0 - 30, 1560, x1 + 30, y1 + 30), '#8a5a3a' if warm else '#2a2c48', .9, rough=2, seed=61, passes=2, edge=.4)
    # un cuadro en la pared y una guirnalda
    Q.wash(sh, rect(770, 1275, 860, 1340), '#a86a3a' if warm else '#33395e', 1.0, rough=1.5, seed=62, passes=2, edge=.6)
    Q.stroke(sh, [(x0 + 10, 1262), (700, 1290), (815, 1262), (930, 1290), (x1 - 10, 1262)], 12, '#3f6a34' if warm else '#26343a', 1.0,
             profile='even', bristles=5, dry=.4, seed=63)
    # sillas: respaldos detrás de la mesa y dos de perfil en las cabeceras
    wood = '#9a5a2e' if warm else '#3a2a30'
    for i, (cx, kind) in enumerate(CHAIRS):
        if kind == 'B':
            m = np.zeros((TABLE_Y - 1388 + 8, 60), f32)                 # respaldo calado: marco + travesaño + tablilla central
            m[4:, 5:55] = 1; m[:10, 9:51] = 1
            m[22:58, 13:47] = 0; m[70:, 13:47] = 0; m[22:58, 27:33] = 1; m[70:, 27:33] = 1
            m = gaussian_filter(m, .8)
            Q.wash_mask(sh, m, int(cx - 30 + PAD), 1388, wood, 1.15, edge=.7, gran=.35, flow=.2)
        else:
            s = -1 if kind == 'L' else 1
            Q.stroke(sh, [(cx + 26 * s, 1420), (cx + 22 * s, 1600)], 7, wood, 1.2, profile='even', bristles=3, seed=110 + i)
            Q.stroke(sh, [(cx + 24 * s, 1540), (cx - 20 * s, 1540)], 7, wood, 1.2, profile='even', bristles=3, seed=120 + i)
            Q.stroke(sh, [(cx - 18 * s, 1540), (cx - 18 * s, 1600)], 6, wood, 1.2, profile='even', bristles=3, seed=130 + i)
    # la mesa servida
    yy, xx = np.mgrid[0:sh.h, 0:sh.w].astype(f32); xx -= PAD                # reserva: el mantel deja el papel limpio
    t_ = np.clip((yy - TABLE_Y) / 73, 0, 1); inside = (yy >= TABLE_Y) & (yy <= 1588) & (xx >= 676 - 12 * t_) & (xx <= 954 + 12 * t_)
    sh.A *= (1 - gaussian_filter(inside.astype(f32), 1.5) * .92)[..., None]
    cloth = '#fbf3e4' if warm else '#8f98bf'
    Q.wash(sh, [(676, TABLE_Y), (954, TABLE_Y), (966, 1588), (664, 1588)], cloth, .45 if warm else .85, rough=2, seed=140, passes=2, edge=.6, op=1.0)
    Q.wash(sh, [(664, 1570), (966, 1570), (966, 1588), (664, 1588)], '#c08a5a' if warm else '#5a6290', .55, rough=1.2, seed=142, passes=1, edge=.6, cover=False)
    Q.stroke(sh, [(676, TABLE_Y + 1), (954, TABLE_Y + 1)], 4, '#b07a4a' if warm else '#4a5280', .6, profile='even', bristles=2, seed=143, cover=False)
    for xx in (690, 940): Q.stroke(sh, [(xx, 1585), (xx, 1625)], 7, wood, 1.2, profile='even', bristles=2, seed=xx)
    rng = np.random.default_rng(141)
    dishes = [(720, '#b0603c', 22), (775, '#c8904a', 26), (835, '#7a3a2a', 30), (895, '#6a8a44', 22), (930, '#b0603c', 16)]
    for j, (dx, c, r) in enumerate(dishes):
        Q.wash(sh, Q.ellipse_pts(dx, TABLE_Y + 12, r + 8, 7), '#f6eedf' if warm else '#b4bcd8', .5, rough=1, seed=150 + j, passes=1)
        Q.wash(sh, Q.ellipse_pts(dx, TABLE_Y + 6, r, r * .5), c, 1.0 if warm else 1.25, rough=1.5, seed=160 + j, passes=2, edge=.6)
    for j, cx in enumerate((750, 805, 865)):                                      # velas
        Q.stroke(sh, [(cx, TABLE_Y - 2), (cx, TABLE_Y - 34)], 7, '#f4ead8' if warm else '#aab2d0', .7, profile='even', bristles=0, seed=170 + j)
    return sh


CANDLES = [(750, TABLE_Y - 40), (805, TABLE_Y - 40), (865, TABLE_Y - 40)]


def presencias():
    """Una luz con forma de alguien sentado sobre cada silla (cabeza y hombros), suave: máscaras por silla."""
    out = []
    Y, X = np.mgrid[0:H, 0:CW].astype(f32); X -= PAD
    for cx, kind in CHAIRS:
        hx_ = cx if kind == 'B' else cx + (8 if kind == 'L' else -8)
        head = ((X - hx_) / 19) ** 2 + ((Y - 1432) / 22) ** 2
        neck = ((X - hx_) / 9) ** 2 + ((Y - 1458) / 10) ** 2
        body = ((X - hx_) / 40) ** 2 + ((Y - 1505) / 46) ** 2 + np.clip((1470 - Y) / 30, 0, None) ** 2 * 0
        sh_ = np.where(Y > 1466, ((X - hx_) / 42) ** 2 + ((Y - 1515) / 52) ** 2, 9)
        m = np.clip(1.25 - np.minimum(np.minimum(head, neck), np.minimum(body, sh_)), 0, 1) ** .6
        out.append(gaussian_filter(m, 3.5) * .95 + gaussian_filter(m, 16) * .35)
    return np.clip(np.stack(out), 0, 1).astype(np.float16)


# ═══════════════════ primer plano ═══════════════════
def primer_plano():
    sh = sheet(8); rng = np.random.default_rng(9)
    # farol de hierro a la izquierda
    Q.stroke(sh, [(30, H + 20), (32, 1190)], 16, '#1c1824', 1.4, profile='even', bristles=5, dry=.2, seed=81)
    Q.stroke(sh, [(32, 1196), (70, 1180), (92, 1188)], 8, '#1c1824', 1.4, profile='even', bristles=3, seed=82)
    Q.wash(sh, [(70, 1190), (114, 1190), (106, 1262), (78, 1262)], '#f6d48a', .45, rough=1, seed=83, passes=1, edge=.8)
    Q.wash(sh, [(64, 1180), (120, 1180), (92, 1160)], '#1c1824', 1.4, rough=1, seed=84, passes=1)
    Q.stroke(sh, [(70, 1264), (114, 1264)], 6, '#1c1824', 1.4, profile='even', bristles=0, seed=85)
    # flor de Nochebuena en una maceta de barro, abajo a la izquierda
    cx, cy = 230, 1700
    Q.wash(sh, [(cx - 120, 1790), (cx + 120, 1790), (cx + 95, 1960), (cx - 95, 1960)], '#a4502e', 1.15, rough=2.5, seed=86, passes=3, edge=.7)
    for j in range(16):
        a = rng.uniform(-math.pi, 0) * 1.05 + .05; r = rng.uniform(70, 150)
        Q.stroke(sh, [(cx, cy + 70), (cx + math.cos(a) * r * .5, cy + 70 + math.sin(a) * r * .5), (cx + math.cos(a) * r, cy + 60 + math.sin(a) * r)],
                 rng.uniform(26, 40), '#3a5a2c', 1.0, profile='leaf', bristles=4, dry=.3, seed=700 + j)
    for j in range(22):                                                    # brácteas rojas (el acento)
        a = rng.uniform(-math.pi, 0) * 1.1 + .1; r = rng.uniform(30, 120)
        ex, ey = cx + math.cos(a) * r, cy + 40 + math.sin(a) * r * .8
        Q.stroke(sh, [(cx + math.cos(a) * 12, cy + 40), ((cx + ex) / 2, (cy + 40 + ey) / 2 - 6), (ex, ey)],
                 rng.uniform(24, 34), '#c8302a', 1.05, profile='leaf', bristles=4, dry=.25, seed=800 + j)
    for j in range(6):
        Q.wash(sh, Q.ellipse_pts(cx + rng.uniform(-30, 30), cy - 10 + rng.uniform(-30, 20), 5, 5), '#e8c040', 1.0, rough=.5, seed=900 + j, passes=1)
    Q.glaze(sh, np.ones((sh.h, sh.w), f32), '#3a4278', .3, gran=.2)
    sh.A *= (sh.cov > .02)[..., None]
    return sh


def main():
    out = {}
    for name, fn in (('cielo', cielo), ('montanas', montanas), ('pueblo', pueblo), ('casa', casa_grande),
                     ('int_frio', lambda: interior(0)), ('int_calido', lambda: interior(1)), ('primer', primer_plano)):
        sh = fn(); out[name + '_A'] = sh.A.astype(np.float16); out[name + '_c'] = np.clip(sh.cov, 0, 1).astype(np.float16)
        print('  capa', name, flush=True)
    out['estrellas'] = estrellas(); out['presencias'] = presencias()
    out['ventanas'] = np.array(LIT_WIN, f32); out['chimeneas'] = np.array(CHIMNEYS, f32)
    os.makedirs('build', exist_ok=True); np.savez(os.path.join('build', 'capas.npz'), **out)
    print('✓ build/capas.npz')


if __name__ == '__main__':
    main()
