#!/usr/bin/env python3
"""Las placas del Short 28, pintadas a espátula: una calle nevada de Londres antiguo en Nochebuena, de noche.

Capas (de atrás hacia delante), cada una = referencia de valores + mapa de grupos de forma + campo de dirección,
pintada al doble de resolución con luz rasante y guardada premultiplicada (RGB·a, a) a 1× con margen lateral PX:
  cielo   noche de nieve, nubes bajas en planos grandes y calmos (ahí va el texto)
  lejos   tejados del fondo con chimeneas y el campanario (dos huecos con luz: ahí se mecen las campanas)
  medio   la calle en perspectiva: casas de la izquierda con ventanas y escaparates encendidos, faroles de gas,
          la acera y la calzada nevadas, y casas del fondo a la derecha
  casa    la casa de la derecha, de frente: la ventana grande (el interior cálido ya pintado detrás), el alféizar,
          la puerta con su corona, la ventana de arriba
  primer  un farol de gas cercano, un montón de nieve y la verja de hierro con nieve
«medio» y «casa» se pintan dos veces con los mismos trazos: de noche (ventana entreabierta) y con la luz de la
ventana abierta derramada sobre la nieve; cada píxel guarda la clave (distancia a la ventana) del trazo de encima.
Coordenadas de diseño en píxeles de salida (1×); x va de −PX a W+PX.
"""
import json, math, os, sys, time
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter, zoom
import impasto as I
from impasto import hx, f32, c01, ss, mix, down2

W, H, PX = 1080, 1920, 48
CW = W + 2 * PX; W2, H2 = 2 * CW, 2 * H
HERE = os.path.dirname(os.path.abspath(__file__)); BUILD = os.path.join(HERE, 'build')

VP = (440., 1052.)                                   # punto de fuga de la calle
WIN = (650, 1140, 890, 1415)                          # hueco de la ventana grande (x0, y0, x1, y1)
WIN_C = ((WIN[0] + WIN[2]) / 2, (WIN[1] + WIN[3]) / 2)
SILL_Y = 1418                                         # el alféizar (donde se posa el petirrojo)
BELFRY = [(431, 972), (469, 972)]                     # los dos huecos del campanario (centro): el pivote de cada campana
LIT = []                                              # ventanas encendidas que titilan: (x, y, r, capa)
LAMPS = []                                            # faroles de gas: (x, y, r, capa)


def grid():
    Y, X = np.mgrid[0:H2, 0:W2].astype(f32)
    return (Y + .5) / 2, (X + .5) / 2 - PX


def smooth_noise(shape, cell, seed):
    r = np.random.default_rng(seed); h, w = shape
    sm = r.standard_normal((int(h / cell) + 3, int(w / cell) + 3)).astype(f32)
    sm = gaussian_filter(sm, 1.0)
    z = zoom(sm, (h / (sm.shape[0] - 2), w / (sm.shape[1] - 2)), order=1)[:h, :w]
    return z / (np.abs(z).max() + 1e-6)


class Ref:
    """Referencia de valores pintada con polígonos: color, grupo de forma y dirección del trazo por grupo."""

    def __init__(s):
        s.im = Image.new('RGB', (W2, H2), (0, 0, 0)); s.dr = ImageDraw.Draw(s.im)
        s.g = Image.new('I', (W2, H2), 0); s.dg = ImageDraw.Draw(s.g)
        s.flows = {0: 0.0}; s.n = 1

    @staticmethod
    def P(pts): return [(2 * (x + PX), 2 * y) for x, y in pts]

    def gid(s, flow):
        g = s.n; s.n += 1; s.flows[g] = flow; return g

    def poly(s, pts, col, flow=0.0, g=None):
        g = s.gid(flow) if g is None else g
        c = tuple(int(v * 255) for v in hx(col)) if isinstance(col, str) else tuple(int(v * 255) for v in col)
        s.dr.polygon(s.P(pts), fill=c); s.dg.polygon(s.P(pts), fill=g); return g

    def rect(s, x0, y0, x1, y1, col, flow=0.0, g=None): return s.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], col, flow, g)

    def ell(s, cx, cy, rx, ry, col, flow=0.0, g=None, n=40):
        return s.poly([(cx + rx * math.cos(a), cy + ry * math.sin(a)) for a in np.linspace(0, 2 * math.pi, n, endpoint=False)], col, flow, g)

    def arrays(s):
        ref = np.asarray(s.im, f32) / 255; gid = np.asarray(s.g, np.int32)
        lut = np.zeros(s.n + 1, f32)
        for k, v in s.flows.items(): lut[k] = v
        return ref, gid, lut[gid], gid > 0


def lerp(a, b, u): return a + (b - a) * u


# ═══════════════════ cielo ═══════════════════
def cielo():
    Y, X = grid()
    st = [(0, '#0b0f26'), (400, '#141b3c'), (760, '#1d2650'), (930, '#2e355e'), (1060, '#4a4566'), (1200, '#5a4a62')]
    ys = np.array([a for a, _ in st], f32); cs = np.array([hx(c) for _, c in st], f32)
    ref = np.stack([np.interp(Y, ys, cs[:, c]) for c in range(3)], -1).astype(f32)
    # resplandor cálido de la ciudad en el horizonte, detrás del campanario
    g = np.exp(-(((X - 450) / 520) ** 2 + ((Y - 1060) / 170) ** 2))[..., None]
    ref = ref * (1 - .45 * g) + hx('#8a6460') * (.45 * g)
    # nubes bajas de nieve: planos algo más claros, con el vientre tibio por la ciudad
    n = smooth_noise((H2, W2), 120, 3) * .6 + smooth_noise((H2, W2), 40, 4) * .25
    cl = c01((n - .05) * 3) * ss(560, 820, Y) * (1 - ss(1000, 1080, Y))
    ref = mix(ref, ref * 1.35 + hx('#262a48') * .15, cl[..., None] * .8)
    ref = np.clip(ref * (1 + .03 * smooth_noise((H2, W2), 60, 5)[..., None]), 0, 1)
    band = np.floor((Y + 26 * np.sin(X / 210) + 12 * np.sin(X / 83 + 1)) / 90).astype(np.int32)
    gid = 1 + np.clip(band, 0, 40) + 50 * (cl > .35)
    flow = (-.05 + .06 * np.sin(X / 300) + .03 * np.sin(Y / 170)).astype(f32)
    return ref.astype(f32), gid.astype(np.int32), flow, np.ones((H2, W2), bool)


# ═══════════════════ lejos: tejados del fondo y el campanario ═══════════════════
def lejos(R):
    rng = np.random.default_rng(21)
    # tejados lejanos: una franja dentada entre las dos filas de casas
    x = 250; pts = [(250, 1090)]
    while x < 720:
        w = rng.uniform(26, 60); h = rng.uniform(1000, 1040)
        pts += [(x, h), (x + w, h)]
        if rng.uniform() < .6:
            cx = x + w * rng.uniform(.3, .7); R.rect(cx - 5, h - rng.uniform(14, 26), cx + 5, h + 2, '#1c1c30', 1.57)
        x += w
    pts += [(720, 1090)]
    R.poly(pts, '#232640', 0.)
    for k in range(9):                                                      # ventanitas encendidas a lo lejos
        wx, wy = rng.uniform(270, 700), rng.uniform(1040, 1075)
        if abs(wx - 450) < 60: continue
        R.rect(wx - 3, wy - 4, wx + 3, wy + 4, '#e8b060', 1.57); LIT.append((wx, wy, 6, 'lejos'))
    # el campanario
    R.rect(405, 1000, 495, 1092, '#3a3a52', 1.57)                          # cuerpo
    R.rect(400, 940, 500, 1004, '#44445e', 1.57)                           # cuerpo del campanario
    for (cx, cy) in BELFRY:                                                  # huecos con luz cálida (las campanas van encima)
        R.poly([(cx - 14, 1000), (cx - 14, 958), (cx, 946), (cx + 14, 958), (cx + 14, 1000)], '#e8a050', 1.57)
    R.rect(396, 1000, 504, 1010, '#5a5a76', 0.)                             # cornisa con nieve
    R.rect(396, 934, 504, 942, '#cfd2e6', 0.)
    R.poly([(398, 936), (502, 936), (450, 870)], '#2c2c48', 1.2)            # chapitel
    R.poly([(398, 936), (450, 870), (450, 936)], '#3d3e5c', 1.9)
    R.rect(448, 846, 452, 872, '#2a2a40', 1.57); R.rect(442, 853, 458, 857, '#2a2a40', 0.)   # cruz
    R.ell(450, 1030, 22, 22, '#f0c878', 0.)                                  # reloj iluminado
    R.rect(449, 1014, 451, 1031, '#4a3a2a', 1.57); R.rect(449, 1029, 462, 1031, '#4a3a2a', 0.)
    LIT.append((450, 1030, 26, 'lejos'))


# ═══════════════════ medio: la calle en perspectiva ═══════════════════
def medio(R):
    rng = np.random.default_rng(31)
    # calzada nevada
    R.poly([(-PX, 1722), (415, 1082), (470, 1080), (CW, 1500), (CW, H), (-PX, H)], '#6a7090', -0.55)
    # huellas de las ruedas: dos pares de surcos que convergen
    for x0 in (120, 260, 560, 700):
        R.poly([(x0 - 10, H), (x0 + 10, H), (VP[0] + (x0 - VP[0]) * .04 + 1, 1084), (VP[0] + (x0 - VP[0]) * .04 - 1, 1084)], '#575d7c',
               math.atan2(1084 - H, VP[0] - x0))
    # acera izquierda y bordillo
    R.poly([(-PX, 1560), (405, 1076), (415, 1082), (-PX, 1722)], '#7c82a0', -0.9)
    R.poly([(-PX, 1716), (415, 1080), (415, 1086), (-PX, 1734)], '#565a74', -0.9)
    # casas de la izquierda: tejado y base son rectas que van al punto de fuga
    def line(x, y_near):                      # y en x de una recta que pasa por (−PX, y_near) y por VP
        return VP[1] + (y_near - VP[1]) * (VP[0] - x) / (VP[0] + PX)
    blds = [(-PX, 150, 836, '#5a3a34'), (150, 290, 905, '#3e3a46'), (290, 410, 800, '#6a5640')]
    for i, (xa, xb, top0, col) in enumerate(blds):
        tA, tB = line(xa, top0), line(xb, top0); ba, bb = line(xa, 1560), line(xb, 1560)
        fl = math.atan2(tB - tA, xb - xa)
        def P(u, v, xa=xa, xb=xb, top0=top0):
            x = lerp(xa, xb, u); return (x, lerp(line(x, top0), line(x, 1560), v))
        R.poly([(xa, tA), (xb, tB), (xb, bb), (xa, ba)], col, fl)
        s_ = (VP[0] - xa) / (VP[0] + PX)
        R.poly([(xa, tA - 16 * s_), (xb, tB - 16 * s_ * .5), (xb, tB + 1), (xa, tA + 2)], '#d4d7ea', fl)     # nieve en la cornisa
        R.poly([(xa, tA + 2), (xb, tB + 1), (xb, tB + 10 * s_), (xa, tA + 14 * s_)], '#2a2430', fl)
        for u in (.3, .75):                                                   # chimeneas
            cx, cy = P(u, 0); sc = (VP[0] - cx) / (VP[0] + PX)
            R.rect(cx - 16 * sc, cy - 70 * sc, cx + 16 * sc, cy + 2, '#4a3434', 1.57)
            R.rect(cx - 20 * sc, cy - 78 * sc, cx + 20 * sc, cy - 66 * sc, '#d4d7ea', 0.)
        n_ = 3 if xb - xa > 130 else 2
        for f in range(3):                                                    # pisos y ventanas
            for j in range(n_):
                u0 = (j + .22) / n_; u1 = (j + .72) / n_
                v0 = .10 + f * .2; v1 = v0 + .12
                lit = rng.uniform() < .55
                R.poly([P(u0, v0), P(u1, v0), P(u1, v1), P(u0, v1)], '#f0b85a' if lit else '#1e2236', 1.57)
                R.poly([P(u0 - .03, v1), P(u1 + .03, v1), P(u1 + .03, v1 + .02), P(u0 - .03, v1 + .02)], '#d8dbee', 0.)
                if lit:
                    cx_, cy_ = P((u0 + u1) / 2, (v0 + v1) / 2); LIT.append((cx_, cy_, (P(u1, v0)[0] - P(u0, v0)[0]) * .8, 'medio'))
        # planta baja: escaparate encendido, su toldo y la puerta con corona
        R.poly([P(.08, .74), P(.6, .74), P(.6, .95), P(.08, .95)], '#f4c070', 1.57)
        for q in (.25, .43):
            R.poly([P(q - .008, .74), P(q + .008, .74), P(q + .008, .95), P(q - .008, .95)], '#3a2a24', 1.57)
        R.poly([P(.04, .69), P(.64, .69), P(.64, .74), P(.04, .74)], ('#2c4a34', '#5a2a2a', '#2a3a4a')[i], 0.)
        cx_, cy_ = P(.34, .85); LIT.append((cx_, cy_, (P(.6, .8)[0] - P(.08, .8)[0]) * .5, 'medio'))
        R.poly([P(.72, .72), P(.9, .72), P(.9, 1.0), P(.72, 1.0)], '#2a1e22', 1.57)
        cx_, cy_ = P(.81, .80); sc = (VP[0] - cx_) / (VP[0] + PX)
        R.ell(cx_, cy_, 22 * sc, 22 * sc, '#2f5a34')
    # faroles de gas al borde de la acera izquierda (postes y faroles; el brillo lo pone render.py)
    for lx in (215., 338., 392.):
        s_ = (VP[0] - lx) / (VP[0] + PX); base = line(lx, 1700); ly = base - 330 * s_
        R.rect(lx - 5 * s_, ly + 40 * s_, lx + 5 * s_, base, '#1a1a24', 1.57)
        R.poly([(lx - 22 * s_, ly - 30 * s_), (lx + 22 * s_, ly - 30 * s_), (lx + 16 * s_, ly + 40 * s_), (lx - 16 * s_, ly + 40 * s_)], '#f6d48a', 1.57)
        R.poly([(lx - 28 * s_, ly - 30 * s_), (lx + 28 * s_, ly - 30 * s_), (lx, ly - 56 * s_)], '#1a1a24', 0.)
        LAMPS.append((lx, ly + 5 * s_, 46 * s_, 'medio'))
    # casas del fondo a la derecha (detrás de la casa grande)
    R.poly([(470, 1000), (640, 930), (640, 1200), (470, 1080)], '#3a3446', 0.35)
    R.poly([(470, 993), (640, 921), (640, 932), (470, 1002)], '#ccd0e4', 0.35)
    for k in range(3):
        u = .2 + .27 * k; x = lerp(470, 640, u); t = lerp(1000, 930, u); b = lerp(1080, 1200, u)
        R.poly([(x - 10, lerp(t, b, .2)), (x + 10, lerp(t, b, .2) - 5), (x + 10, lerp(t, b, .45) - 5), (x - 10, lerp(t, b, .45))],
               '#eab45c' if k != 1 else '#262a40', 1.57)
        if k != 1: LIT.append((x, lerp(t, b, .33), 12, 'medio'))


# ═══════════════════ la casa de la derecha (de frente) ═══════════════════
def casa(R):
    x0, y0, x1, y1 = WIN
    R.rect(600, 905, CW, 1772, '#5c3c34', 1.57)                              # fachada de ladrillo
    for k in range(18):                                                      # hiladas: bandas de valor (trazos horizontales)
        R.rect(600, 940 + k * 46, CW, 940 + k * 46 + 3, '#4a302c', 0.)
    R.rect(592, 880, CW, 910, '#3a3442', 0.)                                 # cornisa
    R.rect(588, 866, CW, 882, '#dfe2f2', 0.)                                 # nieve sobre la cornisa
    R.rect(600, 1475, CW, 1492, '#7a6a64', 0.)                               # imposta de piedra
    R.rect(600, 1468, CW, 1476, '#d6d9ec', 0.)
    # la ventana de arriba
    R.rect(706, 952, 834, 1078, '#2c2a3a', 1.57); R.rect(714, 960, 826, 1070, '#c88a48', 1.57)
    R.rect(768, 960, 772, 1070, '#3a2a24', 1.57); R.rect(714, 1013, 826, 1017, '#3a2a24', 0.)
    R.rect(700, 1078, 840, 1090, '#8a7a72', 0.); R.rect(698, 1072, 842, 1080, '#dfe2f2', 0.)
    LIT.append((770, 1015, 60, 'casa'))
    # la ventana grande: marco de piedra, el interior cálido, alféizar con nieve
    R.rect(x0 - 24, y0 - 34, x1 + 24, y1 + 4, '#8c7c74', 1.57)
    R.poly([(x0 - 30, y0 - 34), (x1 + 30, y0 - 34), (x1 + 20, y0 - 58), (x0 - 20, y0 - 58)], '#9a8a80', 0.)     # dintel
    R.rect(x0 - 30, y0 - 66, x1 + 30, y0 - 56, '#e2e5f4', 0.)
    R.rect(x0, y0, x1, y1, '#d9934a', 1.57)                                  # pared del cuarto
    R.rect(x0, y1 - 70, x1, y1, '#8a4a2a', 0.)                               # zócalo / suelo
    R.rect(x1 - 92, y1 - 120, x1, y1, '#4a2a20', 1.57)                       # chimenea del cuarto
    R.rect(x1 - 78, y1 - 90, x1 - 14, y1 - 30, '#ff9a3a', 1.57)              # el fuego
    R.rect(x1 - 100, y1 - 128, x1, y1 - 118, '#6a4030', 0.)                  # repisa
    R.rect(x0 + 40, y0 + 50, x0 + 110, y0 + 120, '#7a4a2a', 1.57)           # un cuadro
    R.rect(x0 + 48, y0 + 58, x0 + 102, y0 + 112, '#c8a060', 1.57)
    for k in range(6):                                                       # guirnalda de acebo
        u0, u1 = k / 6, (k + 1) / 6
        xa, xb = lerp(x0, x1, u0), lerp(x0, x1, u1)
        R.poly([(xa, y0 + 12), (xb, y0 + 12), (xb, y0 + 22), ((xa + xb) / 2, y0 + 34), (xa, y0 + 22)], '#3a5a2a', 0.)
        R.ell(xb, y0 + 16, 4, 4, '#c8302a')
    R.rect(x0 - 34, y1 + 2, x1 + 34, y1 + 26, '#9a8a80', 0.)                 # alféizar
    R.rect(x0 - 36, y1 - 6, x1 + 36, y1 + 4, '#eef0fa', 0.)                  # nieve sobre el alféizar
    # planta baja: ventana con cortina y la puerta con corona
    R.rect(632, 1530, 880, 1720, '#2c2430', 1.57); R.rect(640, 1538, 872, 1712, '#6a3a2a', 1.57)
    R.rect(754, 1538, 758, 1712, '#2c2430', 1.57); R.rect(640, 1622, 872, 1626, '#2c2430', 0.)
    R.rect(626, 1720, 886, 1734, '#d6d9ec', 0.)
    R.rect(925, 1505, 1060, 1772, '#22303a', 1.57); R.rect(915, 1495, 1070, 1508, '#8c7c74', 0.)
    R.rect(935, 1515, 1050, 1640, '#2a3a46', 1.57); R.rect(935, 1650, 1050, 1765, '#2a3a46', 1.57)
    R.ell(992, 1580, 34, 34, '#2c4a2a'); R.ell(992, 1580, 18, 18, '#22303a'); R.ell(992, 1550, 10, 7, '#c8302a')
    R.ell(1035, 1650, 4, 4, '#d8b060')
    R.rect(910, 1772, 1075, 1790, '#8a8090', 0.)                             # escalón


# ═══════════════════ primer plano ═══════════════════
def primer(R):
    # farol de gas cercano, a la izquierda
    R.rect(58, 1262, 80, H, '#14141c', 1.57)
    R.rect(48, 1840, 90, H, '#14141c', 1.57)
    R.poly([(28, 1150), (110, 1150), (98, 1250), (40, 1250)], '#ffe2a0', 1.57)
    R.rect(66, 1150, 72, 1250, '#2a2420', 1.57)
    R.poly([(20, 1152), (118, 1152), (69, 1112)], '#14141c', 0.)
    R.rect(64, 1098, 74, 1114, '#14141c', 1.57)
    R.poly([(22, 1112), (116, 1112), (69, 1100)], '#e6e8f6', 0.)             # nieve sobre el sombrerete
    R.rect(36, 1250, 102, 1266, '#14141c', 0.)
    LAMPS.append((69, 1200, 60, 'primer'))
    # montón de nieve abajo a la izquierda
    pts = [(-PX, 1800)] + [(x, 1830 - 70 * math.exp(-((x - 150) / 190) ** 2) + 12 * math.sin(x / 40)) for x in range(-40, 480, 20)] + [(480, H), (-PX, H)]
    R.poly(pts, '#8a90b0', -.2)
    # verja de hierro delante de la casa, con nieve
    for x in range(612, CW, 30):
        R.rect(x - 3, 1798, x + 3, H, '#16161e', 1.57)
        R.poly([(x - 6, 1800), (x + 6, 1800), (x, 1784)], '#16161e', 1.57)
    R.rect(600, 1812, CW, 1822, '#16161e', 0.); R.rect(600, 1880, CW, 1888, '#16161e', 0.)
    R.rect(600, 1804, CW, 1812, '#e8ebf8', 0.)


# ═══════════════════ la luz de la ventana abierta ═══════════════════
def light_field(Y, X, layer):
    """Cuánta luz de la ventana abierta recibe cada punto (0…1)."""
    x0, y0, x1, y1 = WIN
    if layer == 'casa':
        d = np.sqrt(((X - WIN_C[0]) / 1.2) ** 2 + ((Y - (y1 + 10)) / 1.0) ** 2)
        f = np.exp(-np.maximum(d - 120, 0) / 140) * (Y > y0 - 80)
        f *= ~((X > x0) & (X < x1) & (Y > y0) & (Y < y1))                     # el interior no cambia
        return np.clip(f, 0, 1).astype(f32)
    # en la calle: un trapecio de luz que cae desde la ventana hacia abajo a la izquierda
    u = c01((Y - 1500) / 420)                                               # 0 al pie de la casa, 1 abajo del cuadro
    xl = lerp(560, 120, u); xr = lerp(900, 980, u)
    inside = c01((X - xl) / 70) * c01((xr - X) / 70) * c01((Y - 1440) / 120)
    return (inside * (.65 + .35 * u)).astype(f32)


def warm(ref, L, k=1.0):
    """La misma pintura bajo la luz cálida de la ventana: más clara y más dorada donde llega la luz."""
    Lw = (L * k)[..., None]
    lit = ref * (1 + 1.1 * Lw) * np.array([1.18, .98, .70], f32) + hx('#ffb860') * (.30 * Lw)
    return np.clip(mix(ref, lit, c01(Lw * 1.4)), 0, 1).astype(f32)


def key_of(X, Y):
    """Clave de cada trazo para el re-pintado: la distancia a la ventana (en px de salida), con algo de azar."""
    xd, yd = X / 2 - PX, Y / 2
    return np.sqrt((xd - WIN_C[0]) ** 2 + (yd - (WIN[3] + 20)) ** 2) + 30 * np.sin(xd * .07) * np.sin(yd * .05)


def build():
    os.makedirs(BUILD, exist_ok=True); out = {}; t0 = time.time(); nk = 0
    ref, gid, flow, mask = cielo()
    cv, k = I.paint_layer(ref, gid, mask, flow, [(56, 1.2, 'all'), (34, 1.7, 'all'), (22, 1.6, 'edge')], 101, under_blur=4)
    out['cielo'] = I.premul_down(cv, I.shade(cv, k=.45)); nk += k
    print(f'  cielo: {k} trazos', flush=True)
    R = Ref(); lejos(R); ref, gid, flow, mask = R.arrays()
    cv, k = I.paint_layer(ref, gid, mask, flow, [(12, 1.2, 'all'), (6, 1.2, 'edge')], 201, under_blur=2)
    out['lejos'] = I.premul_down(cv, I.shade(cv, k=.6)); nk += k
    print(f'  lejos: {k} trazos', flush=True)
    Y, X = grid()
    for name, fn, passes, sd in (('medio', medio, [(22, 1.2, 'all'), (12, 1.25, 'all'), (6, 1.2, 'edge')], 301),
                                 ('casa', casa, [(20, 1.2, 'all'), (10, 1.2, 'all'), (5, 1.2, 'edge')], 401)):
        R = Ref(); fn(R); ref, gid, flow, mask = R.arrays()
        ref = np.clip(ref * (1 + .05 * smooth_noise((H2, W2), 50, sd)[..., None]), 0, 1).astype(f32)
        L0 = light_field(Y, X, name)
        refs = [warm(ref, L0, .22), warm(ref, L0, 1.0)]                     # entreabierta · abierta de par en par
        cvs, key, k = I.paint_dual(refs, gid, mask, flow, passes, sd, key_of, under_blur=2.5)
        for tag, cv in zip(('n', 'd'), cvs): out[f'{name}_{tag}'] = I.premul_down(cv, I.shade(cv, k=.75))
        out[f'{name}_key'] = I.down2(key[..., None])
        nk += k; print(f'  {name}: {k} trazos (dos versiones)', flush=True)
    R = Ref(); primer(R); ref, gid, flow, mask = R.arrays()
    cv, k = I.paint_layer(ref, gid, mask, flow, [(10, 1.2, 'all'), (5, 1.1, 'edge')], 501, under_blur=1.5)
    out['primer'] = I.premul_down(cv, I.shade(cv, k=.9)); nk += k
    print(f'  primer plano: {k} trazos', flush=True)
    np.savez(os.path.join(BUILD, 'placas.npz'), **{k: v.astype(np.float16) for k, v in out.items()},
             lit=np.array([(x, y, r, ['lejos', 'medio', 'casa', 'primer'].index(l)) for x, y, r, l in LIT], f32),
             lamps=np.array([(x, y, r, ['lejos', 'medio', 'casa', 'primer'].index(l)) for x, y, r, l in LAMPS], f32))
    print(f'✓ build/placas.npz: {nk} trazos de espátula en {time.time() - t0:.0f} s')




def ref_preview(path):
    """Vista rápida de las referencias de valores (sin espátula) para revisar la composición."""
    Y, X = grid()
    img = cielo()[0]
    for fn in (lejos, medio, casa, primer):
        R = Ref(); fn(R); ref, gid, flow, mask = R.arrays()
        if fn in (medio, casa): ref = warm(ref, light_field(Y, X, fn.__name__), .22)
        img = np.where(mask[..., None], ref, img)
    Image.fromarray((down2(img)[:, PX:PX + W] * 255).astype(np.uint8)).save(path)
    print('✓', path)


if __name__ == '__main__':
    ref_preview(sys.argv[2]) if sys.argv[1:2] == ['--ref'] else build()
