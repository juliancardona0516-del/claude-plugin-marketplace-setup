#!/usr/bin/env python3
"""Alquimia 28 — «Honraré la Navidad en mi corazón…» en Impasto Oil Painting. 1080×1920, 30 fps, 12 s, loop perfecto.

  * cinco placas pintadas a espátula una sola vez (calle.py): cielo, lejos, medio, casa, primer plano, con parallax
    por capas (un vaivén de cámara de un ciclo exacto);
  * la luz de la ventana se re-pinta trazo a trazo («el color re-puesto por la espátula»): cada píxel de «medio» y
    «casa» pasa de la versión de noche a la versión con luz cuando la ola alcanza la clave de su trazo;
  * las hojas de la ventana, la persona a contraluz, el petirrojo y las campanas son trazos de espátula con semilla
    fija, re-pintados cada cuadro en coordenadas del objeto (sin hervor), al doble de resolución;
  * nieve en tres profundidades, faroles de gas que titilan, una luz que va de azul frío a oro y vuelve;
  * texto legible desde el cuadro 0 (gancho, frase, firma) con halo oscuro y el tinte de la luz del ambiente;
  * φ = (n mod (N−1))/(N−1): el último cuadro se pinta en t = 0 y es idéntico al primero.
Uso: python render.py [--jobs 4] [--stills 0 60 90 …]
"""
import argparse, hashlib, json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, maximum_filter, minimum_filter
import impasto as I
from impasto import hx, f32, c01, ss, mix
import linea as LN
from linea import TAU, ssf

HERE = os.path.dirname(os.path.abspath(__file__)); BUILD = os.path.join(HERE, 'build')
CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
W, H, FPS, DUR = CFG['ANCHO'], CFG['ALTO'], CFG['FPS'], CFG['DURACION_S']
N = int(round(FPS * DUR)); T = float(DUR)
PX = 48
SAFE_TOP, SAFE_BOTTOM, SAFE_RIGHT = 230, 1536, 918
WIN = (650, 1140, 890, 1415)
LAYERS = ['cielo', 'lejos', 'medio', 'casa', 'primer']


def lum(rgb):
    c = np.asarray(rgb, np.float64); c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    return c[..., 0] * .2126 + c[..., 1] * .7152 + c[..., 2] * .0722


def cratio(a, b): return (max(a, b) + .05) / (min(a, b) + .05)


def rot(v, a):
    c, s = math.cos(a), math.sin(a); return np.array([v[0] * c - v[1] * s, v[0] * s + v[1] * c])


def shift(L, d):
    """Ventana de W columnas de una capa con margen PX, desplazada d px (subpíxel, lineal)."""
    o = PX - d; i = int(math.floor(o)); f = o - i
    a = L[:, i:i + W + 1]
    return a[:, :W] * (1 - f) + a[:, 1:W + 1] * f


def over(img, L):
    return img * (1 - L[..., 3:]) + L[..., :3]


def paste(img, P, x0, y0):
    h, w = P.shape[:2]
    X0, Y0 = max(x0, 0), max(y0, 0); X1, Y1 = min(x0 + w, W), min(y0 + h, H)
    if X1 <= X0 or Y1 <= Y0: return
    p = P[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0]
    img[Y0:Y1, X0:X1] = img[Y0:Y1, X0:X1] * (1 - p[..., 3:]) + p[..., :3]


def splat(img, x, y, sig, amp, col, sx=1.0, add=False):
    if amp <= .002: return
    r = int(3 * sig * max(sx, 1)) + 1; X0, X1 = int(x) - r, int(x) + r + 1; Y0, Y1 = int(y) - r, int(y) + r + 1
    cx0, cy0 = max(X0, 0), max(Y0, 0); cx1, cy1 = min(X1, W), min(Y1, H)
    if cx1 <= cx0 or cy1 <= cy0: return
    yy, xx = np.mgrid[cy0:cy1, cx0:cx1].astype(f32)
    g = np.exp(-(((xx - x) / sx) ** 2 + (yy - y) ** 2) / (2 * sig * sig)) * amp
    if add:
        img[cy0:cy1, cx0:cx1] += g[..., None] * col
    else:
        g = np.clip(g, 0, 1)[..., None]
        img[cy0:cy1, cx0:cx1] = img[cy0:cy1, cx0:cx1] * (1 - g) + col * g


# ───────────────────────────── pintor de objetos (al doble) ─────────────────────────────

class Painter:
    def __init__(s, x0, y0, x1, y1):
        s.x0, s.y0 = int(math.floor(x0)), int(math.floor(y0))
        s.cv = I.Canvas(2 * (int(math.ceil(x1)) - s.x0), 2 * (int(math.ceil(y1)) - s.y0), 2 * s.x0, 2 * s.y0)

    def k(s, p, ang, L, Wd, c, c2=None, seed=0, **kw):
        I.knife(s.cv, 2 * p[0], 2 * p[1], ang, 2 * L, 2 * Wd, c, c2, seed=seed, **kw)

    def seg(s, p0, p1, Wd, c, c2=None, seed=0, ext=0.0, **kw):
        p0 = np.asarray(p0, np.float64); p1 = np.asarray(p1, np.float64); d = p1 - p0
        s.k((p0 + p1) / 2, math.atan2(d[1], d[0]), float(np.hypot(*d)) + ext, Wd, c, c2, seed=seed, **kw)

    def layer(s, k=.62, strength=.34):
        lit = I.shade(s.cv, k=k, strength=strength, spec=.08)
        return I.premul_down(s.cv, lit), s.x0, s.y0


# ── las hojas de la ventana: casement que abre hacia fuera; proyección con un punto de vista centrado
F_PROJ = 700.0; WCX, WCY = (WIN[0] + WIN[2]) / 2, (WIN[1] + WIN[3]) / 2
LEAF_W = (WIN[2] - WIN[0]) / 2
WOOD = hx('#3d3026'); WOOD_L = hx('#a2663c'); GLASS_N = hx('#8a7070'); GLASS_W = hx('#ffc274')


def leaf_pt(side, th, u, v, ox):
    """side −1: hoja izquierda (bisagra en x0), +1: derecha (bisagra en x1). u: 0 bisagra → 1 borde libre; v: 0 arriba → 1 abajo."""
    xh = WIN[0] if side < 0 else WIN[2]
    x = xh - side * LEAF_W * u * math.cos(th); z = LEAF_W * u * math.sin(th); y = WIN[1] + (WIN[3] - WIN[1]) * v
    s_ = F_PROJ / (F_PROJ - z)
    return np.array([WCX + (x - WCX) * s_ + ox, WCY + (y - WCY) * s_])


def draw_leaf(P, side, deg, ox, wv, seed):
    th = math.radians(deg); so = math.sin(max(th, 0))
    pt = lambda u, v: leaf_pt(side, th, u, v, ox)
    # vidrio: tres paños por columna, dos columnas; trazos verticales planos y translúcidos
    gl = mix(GLASS_N, GLASS_W, min(1.0, .25 + .9 * so)) * (1 + .1 * wv)
    ga = .20 + .40 * so
    k = 0
    for ci in range(2):
        for ri in range(3):
            for j in range(3):
                u = (ci + (j + .5) / 3) / 2; v0 = ri / 3 + .02; v1 = (ri + 1) / 3 - .02
                p0, p1 = pt(u, v0), pt(u, v1); wpx = abs(pt(u + .17, .5)[0] - pt(u, .5)[0]) + 2
                c = gl * (1 + .07 * ((j + ri) % 3 - 1))
                c2 = mix(c, GLASS_N * 1.3, .35 * (1 - so)) if j == 0 else None
                P.seg(p0, p1, max(wpx * 1.25, 3), c, c2, seed=seed + k, alpha=ga, flat=True); k += 1
    # marco y montantes
    wc = mix(WOOD, WOOD_L, .55 * so * (.4 + .6 * wv))
    bars = [((0, 0), (1, 0), 10), ((0, 1), (1, 1), 12), ((0, 0), (0, 1), 10), ((1, 0), (1, 1), 10),
            ((.5, 0), (.5, 1), 6), ((0, 1 / 3), (1, 1 / 3), 6), ((0, 2 / 3), (1, 2 / 3), 6)]
    for bi, ((u0, v0), (u1, v1), wd) in enumerate(bars):
        nseg = 3 if v0 != v1 else 2
        for sj in range(nseg):
            a = (u0 + (u1 - u0) * sj / nseg, v0 + (v1 - v0) * sj / nseg); b = (u0 + (u1 - u0) * (sj + 1) / nseg, v0 + (v1 - v0) * (sj + 1) / nseg)
            p0, p1 = pt(*a), pt(*b)
            sc = F_PROJ / (F_PROJ - LEAF_W * (a[0] + b[0]) / 2 * so)
            c = wc * (1 + .06 * ((bi + sj) % 3 - 1))
            P.seg(p0, p1, wd * sc, c, wc * .8, seed=seed + 100 + bi * 7 + sj, ext=3)
    # el tirador
    P.k(pt(.93, .5), math.pi / 2, 14, 5, hx('#c8a050') * (.6 + .5 * wv), seed=seed + 190)


# ── la persona: silueta a contraluz (gorro de dormir y bata)
SIL = hx('#1b1420'); SIL2 = hx('#33252f')


def draw_figure(P, F, ox):
    S = F['S']; o = np.array([F['x'] + ox, F['y']]); br = F['breath']; turn = F['turn']
    L = lambda q: o + S * np.asarray(q, np.float64)
    sd = 7000
    # torso (la bata): columnas de trazos verticales que se ensanchan hacia abajo
    cl = dict(flat=True, run=.04, slant=.12)
    for i, x in enumerate((-.24, -.08, .08, .24)):
        for j, y in enumerate((.4, .95, 1.5, 1.95)):
            P.k(L((x * (1 + .06 * j), y + br)), math.pi / 2, S * .85, S * .34, SIL, seed=sd + i * 5 + j, **cl)
    for side in (-1, 1):                                                                      # hombros caídos y costados
        P.seg(L((0, .02 + br)), L((side * .42, .16 + br)), S * .28, SIL, seed=sd + 30 + side, ext=S * .1, **cl)
        P.seg(L((side * .38, .18 + br)), L((side * .4, 2.0 + br)), S * .24, SIL, seed=sd + 33 + side, **cl)
    # cuello y cabeza (gira hacia el petirrojo: el perfil asoma la nariz)
    nod = F['nod']
    hc = np.array([.04 * turn, -.34 + nod])
    P.seg(L((0, -.02)), L(hc + [0, .12]), S * .17, SIL, seed=sd + 40, **cl)
    for j in range(3):
        P.k(L(hc), math.pi / 2 + (j - 1) * .7 + .2 * turn, S * .46, S * .34, SIL, seed=sd + 41 + j, **cl)
    if abs(turn) > .25:
        d = np.sign(turn); P.k(L(hc + [d * .22, .03]), .2 * d, S * .14 * abs(turn), S * .08, SIL, seed=sd + 45, flat=True)
    # gorro: cono caído hacia atrás, con borla
    cap0 = hc + [0, -.16]; tipdir = np.array([.5 - .35 * turn, -.35]); bob = .04 * math.sin(F['breath'] * 40)
    p1 = cap0 + tipdir * .45; p2 = p1 + np.array([.22 - .2 * turn, .18 + bob])
    P.seg(L(hc + [-.19, -.1]), L(hc + [.19, -.1]), S * .18, SIL, seed=sd + 50, ext=2, **cl)
    P.seg(L(cap0 + [0, .04]), L(p1), S * .3, SIL, seed=sd + 51, **cl)
    P.seg(L(p1), L(p2), S * .15, SIL, seed=sd + 52, **cl)
    P.k(L(p2 + [.03, .03]), .7, S * .14, S * .13, hx('#4a3a44'), seed=sd + 53)
    # brazos
    aL0, aL1, aR0, aR1 = (math.radians(v) for v in F['arms'])
    for side, a0, a1 in ((-1, aL0, aL1), (1, aR0, aR1)):
        sh = np.array([side * .46, .1 + br]); el = sh + .6 * np.array([math.cos(a0), math.sin(a0)])
        wr = el + .52 * np.array([math.cos(a1), math.sin(a1)])
        P.seg(L(sh), L(el), S * .24, SIL2, seed=sd + 60 + side, ext=S * .1, **cl)
        P.seg(L(el), L(wr), S * .19, SIL2, seed=sd + 70 + side, ext=S * .08, **cl)
        P.k(L(wr + .06 * np.array([math.cos(a1), math.sin(a1)])), a1, S * .2, S * .16, SIL2, seed=sd + 80 + side, **cl)


def rim_light(Pm, amt, col):
    """Borde iluminado por el cuarto (contraluz): la orilla de la silueta se tiñe de la luz cálida."""
    a = Pm[..., 3]
    inner = minimum_filter(a, 5)
    rim = np.clip((a - inner) * 1.4, 0, 1) * a
    Pm[..., :3] += (rim * amt)[..., None] * col
    return Pm


# ── el petirrojo
R_BACK = hx('#6e5c40'); R_BACK2 = hx('#4e4030'); R_BREAST = hx('#e2582c'); R_BELLY = hx('#e6dccb'); R_DARK = hx('#1e1812')


def draw_robin(P, R, ox, lift):
    p = np.asarray(R['p'], np.float64) + [ox, 0]; d = R['d']; S = 19.0; tl = R['tilt']
    L = lambda q: p + S * rot(np.array([q[0] * d, q[1]]), tl * d)
    A = lambda a: (a if d > 0 else math.pi - a) + tl * d
    lit = lambda c: np.clip(np.asarray(c) * (1 + .35 * lift) + hx('#ffb060') * .06 * lift, 0, 1)
    sd = 9000
    fold = R['fold']
    # cola
    ta = .45 + R['tail']
    P.seg(L((-.7, -.05)), L((-.7 - 1.0 * math.cos(ta), -.05 - .7 * math.sin(ta) + .2)), 5.5, lit(R_BACK2), seed=sd + 1, ext=2)
    # cuerpo: lomo, vientre, pecho
    P.k(L((-.05, -.25)), A(-.12), S * 1.9, S * 1.05, lit(R_BACK), lit(R_BACK2), seed=sd + 2)
    P.k(L((-.1, .32)), A(.1), S * 1.6, S * .8, lit(R_BELLY), seed=sd + 3)
    P.k(L((.42, .1)), A(.5), S * 1.05, S * 1.0, lit(R_BREAST), lit(R_BREAST * .85), seed=sd + 4)
    # cabeza
    P.k(L((.78, -.62)), A(-.3), S * .95, S * .85, lit(R_BACK), seed=sd + 5)
    P.k(L((.9, -.42)), A(.6), S * .7, S * .62, lit(R_BREAST), seed=sd + 6)
    P.k(L((1.0, -.72)), 0, 2.6, 2.4, R_DARK, seed=sd + 7, flat=True)
    P.seg(L((1.18, -.55)), L((1.52, -.5)), 2.2, R_DARK, seed=sd + 8)
    # ala: plegada o batiendo
    if R['flap'] is None or fold > .9:
        P.k(L((-.15, -.28)), A(-.15), S * 1.35, S * .55, lit(R_BACK2), lit(R_BACK), seed=sd + 9)
    else:
        ph = math.sin(TAU * R['flap'])
        for j, s_ in enumerate((-1, 1)):
            a = -math.pi / 2 - .3 + .95 * ph * s_ * .5 + (0 if j else .5)
            base = L((0, -.35)); tip = base + S * 1.6 * np.array([math.cos(a) * .6 * d, math.sin(a)])
            P.seg(base, tip, S * .62, lit(R_BACK2 if j else R_BACK), seed=sd + 10 + j, ext=2)
    # patas (solo posado)
    if R['flap'] is None:
        for j, x in enumerate((-.05, .25)):
            P.seg(L((x, .7)), L((x - .05, 1.15 - .25 * R['hop'])), 1.5, R_DARK, seed=sd + 20 + j)


# ── las campanas
BRONZE = hx('#5e3e1e'); BRONZE_L = hx('#c8904a')


def draw_bell(P, pivot, ang, seed, lift):
    pv = np.asarray(pivot, np.float64)
    L = lambda q: pv + rot(np.asarray(q, np.float64), ang)
    c = mix(BRONZE, BRONZE_L, .25 + .25 * lift)
    P.seg(pv + [-11, 0], pv + [11, 0], 3, hx('#2a1e14'), seed=seed)                         # yugo
    P.k(L((0, 6)), ang + math.pi / 2, 6, 9, c, seed=seed + 1)
    P.k(L((0, 14)), ang + math.pi / 2, 14, 13, c, BRONZE * .7, seed=seed + 2)
    P.k(L((0, 22)), ang, 22, 5, mix(c, BRONZE_L, .35), seed=seed + 3)
    cl = pv + rot(np.array([0, 25.]), ang * .55)                                            # el badajo, con retraso
    P.k(cl, math.pi / 2, 4, 4, hx('#2a1e14'), seed=seed + 4, flat=True)


# ───────────────────────────── texto ─────────────────────────────

F_COR = os.path.join(HERE, 'fonts', 'CormorantGaramond.ttf')
TEXT_CX = 490
GANCHO_Y, FRASE_Y, LINE_DY = 252, 322, 104


def font(px, wght):
    F = ImageFont.truetype(F_COR, px)
    try: F.set_variation_by_axes([wght])
    except Exception: pass
    return F


class Texto:
    def __init__(s):
        tp = CFG['tipografia']; key = CFG['PALABRA_CLAVE']
        gan = Image.new('L', (W, H), 0); main = Image.new('L', (W, H), 0); keyim = Image.new('L', (W, H), 0)
        dg, dm, dk = ImageDraw.Draw(gan), ImageDraw.Draw(main), ImageDraw.Draw(keyim)
        s.items = []
        Fg = font(tp['gancho_px'], 620); txt = CFG['GANCHO']; sp = tp['gancho_px'] * .3
        ws = [dg.textlength(ch, font=Fg) for ch in txt]; tw = sum(ws) + sp * (len(txt) - 1)
        x = TEXT_CX - tw / 2; bb_all = None
        for ch, w_ in zip(txt, ws):
            dg.text((x, GANCHO_Y), ch, font=Fg, fill=255)
            bb = dg.textbbox((x, GANCHO_Y), ch, font=Fg)
            if ch.strip(): bb_all = bb if bb_all is None else (min(bb_all[0], bb[0]), min(bb_all[1], bb[1]), max(bb_all[2], bb[2]), max(bb_all[3], bb[3]))
            x += w_ + sp
        s.items.append((bb_all, 'gancho')); s.gbb = bb_all
        cy = (bb_all[1] + bb_all[3]) / 2                                                       # adornos: rama fina y estrella
        s.orn = []
        for sgn in (-1, 1):
            xa = (bb_all[0] - 22) if sgn < 0 else (bb_all[2] + 22); xb = xa + sgn * 64
            dg.line([(xa, cy), (xb, cy)], fill=255, width=3)
            r = 4; xs_ = xb + sgn * 9
            dg.polygon([(xs_, cy - r - 3), (xs_ + r, cy), (xs_, cy + r + 3), (xs_ - r, cy)], fill=255)
            s.orn.append((min(xa, xs_ - r), cy - 8, max(xa, xs_ + r), cy + 8))
        F = font(tp['frase_px'], 600); y = FRASE_Y
        s.lines = [l.strip() for l in CFG['FRASE'].split('|')]
        for line in s.lines:
            bb = dm.textbbox((0, 0), line, font=F); w = bb[2] - bb[0]; x = TEXT_CX - w / 2 - bb[0]
            if key in line:
                pre, post = line.split(key, 1)
                dm.text((x, y), pre, font=F, fill=255)
                xk = x + dm.textlength(pre, font=F); dk.text((xk, y), key, font=F, fill=255)
                if post: dm.text((xk + dm.textlength(key, font=F), y), post, font=F, fill=255)
            else:
                dm.text((x, y), line, font=F, fill=255)
            s.items.append((dm.textbbox((x, y), line, font=F), f'«{line}»'))
            y += LINE_DY
        Fs = font(tp['firma_px'], 560)
        x1 = max(b[2] for b, n in s.items[1:]) - 4
        bb = dm.textbbox((0, 0), CFG['AUTOR'], font=Fs); x = x1 - (bb[2] - bb[0]) - bb[0]; yy = s.items[-1][0][3] + 30
        dm.text((x, yy), CFG['AUTOR'], font=Fs, fill=255)
        s.items.append((dm.textbbox((x, yy), CFG['AUTOR'], font=Fs), 'firma'))
        s.g = np.asarray(gan, f32) / 255; s.m = np.asarray(main, f32) / 255; s.k = np.asarray(keyim, f32) / 255
        s.all = np.maximum(np.maximum(s.g, s.m), s.k)
        s.halo = np.clip(gaussian_filter(s.all, 12) * 1.9 + gaussian_filter(s.all, 3.5) * 1.1, 0, 1)
        s.keep = np.clip(gaussian_filter((s.halo > .02).astype(f32), 8) * 1.6, 0, 1)      # zona sin copos delante
        C = CFG['colores']
        s.c_txt0, s.c_txt1 = hx(C['texto']), hx(C['texto_calido'])
        s.c_key0, s.c_key1 = hx('#efbd62'), hx(C['clave'])
        s.c_gan = hx(C['gancho']); s.c_halo = hx(C['halo'])
        s.xs = np.arange(W, dtype=f32)[None, :]

    def apply(s, img, t):
        wg = LN.warmth(t)
        a = (s.halo * .64)[..., None]
        img = img * (1 - a) + s.c_halo * a
        # gancho: el destello pasa de izquierda a derecha
        g0, g1 = LN.GLINT
        cg = np.broadcast_to(s.c_gan, (1, 1, 3))
        if g0 <= t <= g1:
            u = (t - g0) / (g1 - g0); xg = s.gbb[0] - 120 + (s.gbb[2] - s.gbb[0] + 240) * u
            band = np.exp(-((s.xs - xg) / 46) ** 2) * math.sin(math.pi * u) ** .5
            cg = s.c_gan + (hx('#fff9e8') - s.c_gan) * band[..., None]
        img = img * (1 - s.g[..., None]) + cg * s.g[..., None]
        ct = s.c_txt0 + (s.c_txt1 - s.c_txt0) * wg
        ck = s.c_key0 + (s.c_key1 - s.c_key0) * wg
        img = img * (1 - s.m[..., None]) + ct * s.m[..., None]
        img = img * (1 - s.k[..., None]) + ck * s.k[..., None]
        return img

    def contrast(s, img):
        Lm = lum(img); worst = (99., '')
        for bb, name in s.items:
            x0, y0, x1, y1 = (int(round(v)) for v in bb)
            x0, y0 = max(x0 - 8, 0), max(y0 - 8, 0); x1, y1 = min(x1 + 8, W), min(y1 + 8, H)
            tm = s.all[y0:y1, x0:x1]; core = minimum_filter(tm, 3) > .95
            if not core.any(): core = tm > .9
            bgm = (maximum_filter(tm, 7) < .02) & (maximum_filter(tm, 13) > .02)
            lt, lb = Lm[y0:y1, x0:x1][core], Lm[y0:y1, x0:x1][bgm]
            if not (len(lt) and len(lb)): continue
            worst = min(worst, (cratio(np.percentile(lt, 2), np.percentile(lb, 98)), name))
        return worst


# ───────────────────────────── la película ─────────────────────────────

class Film:
    def __init__(s):
        z = np.load(os.path.join(BUILD, 'placas.npz'))
        s.L = {k: z[k].astype(f32) for k in ('cielo', 'lejos', 'primer')}
        s.D = {}
        for nm in ('medio', 'casa'):
            n_, d_ = z[nm + '_n'].astype(f32), z[nm + '_d'].astype(f32)
            diff = np.abs(d_ - n_).max(2) > 1 / 1024
            ys, xs = np.where(diff)
            box = (ys.min(), ys.max() + 1, xs.min(), xs.max() + 1)
            s.D[nm] = (n_, d_, z[nm + '_key'][..., 0].astype(f32), box)
        s.lit = z['lit']; s.lamps = z['lamps']
        s.txt = Texto()
        rng = np.random.default_rng(2812)
        # nieve: (x0, y0, fase, ciclos, velocidad, deriva, vaivén, σ, brillo, sx)
        s.snow = []
        for cls, (n, sig, v, par, amp, cyc) in enumerate(((240, .9, 70, .15, .55, 1), (150, 1.5, 150, .45, .7, 1), (36, 3.6, 330, 1.15, .45, 2))):
            for i in range(n):
                s.snow.append(dict(x=rng.uniform(-80, W + 80), y=rng.uniform(-60, H), ph=rng.uniform(0, 1), cyc=cyc,
                                   v=v * rng.uniform(.75, 1.25), drift=rng.uniform(-25, 45) * (1 + cls), sway=rng.uniform(4, 14) * (1 + cls),
                                   sw_n=int(rng.integers(2, 6)), sw_ph=rng.uniform(0, TAU), sig=sig * rng.uniform(.75, 1.3),
                                   amp=amp * rng.uniform(.6, 1.0), par=par, cls=cls))
        # el haz de luz de la ventana (en coordenadas de la casa, con margen)
        Y, X = np.mgrid[0:H, 0:W + 2 * PX].astype(f32); X -= PX
        u = c01((Y - WIN[3]) / (H - WIN[3]))
        xl = WIN[0] - 10 - 520 * u; xr = WIN[2] + 40 + 60 * u
        beam = c01((X - xl) / 90) * c01((xr - X) / 60) * c01((Y - WIN[1] - 160) / 140) * (1 - .55 * u)
        beam *= ((X < 600) | (Y > 1770)).astype(f32) * .9 + .1                               # casi nada sobre la fachada
        s.beam = gaussian_filter(beam, 14).astype(f32)
        # mapa de luz (1/8) para teñir la nieve que cae
        s.lmap_cache = {}
        yy, xx = np.mgrid[0:H, 0:W].astype(f32)                                             # viñeta suave abajo y a los lados
        s.vig = (1 - .22 * ss(.55, 1.1, np.hypot((xx - W / 2) / (W * .75), (yy - H * .45) / (H * .62))))[..., None].astype(f32)

    def relaid(s, nm, t):
        n_, d_, key, (y0, y1, x0, x1) = s.D[nm]
        R = LN.relay_radius(t)
        if R <= -150: return n_
        out = n_.copy()
        wm = c01((R - key[y0:y1, x0:x1]) / 22.0)[..., None]
        out[y0:y1, x0:x1] = n_[y0:y1, x0:x1] * (1 - wm) + d_[y0:y1, x0:x1] * wm
        return out

    def frame(s, phi, text=True):
        t = phi * T; wg = LN.warmth(t)
        d = {k: LN.dx(k, t) for k in LAYERS}
        img = np.zeros((H, W, 3), f32)
        # 1 · cielo con el resplandor de la ciudad que se entibia
        img = over(img, shift(s.L['cielo'], d['cielo']))
        yy = np.arange(H, dtype=f32)[:, None]
        hor = (ss(760, 1000, yy) * (1 - ss(1010, 1140, yy))).astype(f32)
        img += (hor * (.035 + .05 * wg))[..., None] * np.array([.9, .55, .25], f32)
        # 2 · lejos y las campanas
        img = over(img, shift(s.L['lejos'], d['lejos']))
        P = Painter(395 + d['lejos'], 940, 510 + d['lejos'], 1010)
        for k, (bx, by) in enumerate(((431, 958), (469, 958))):
            draw_bell(P, (bx + d['lejos'], by), LN.bell_angle(t, k), 500 + 10 * k, wg)
        Pm, x0, y0 = P.layer(); paste(img, Pm, x0, y0)
        # 3 · medio (con la luz re-pintada)
        img = over(img, shift(s.relaid('medio', t), d['medio']))
        # 4 · la casa, el interior, la persona, las hojas, el petirrojo
        img = over(img, shift(s.relaid('casa', t), d['casa']))
        oc = d['casa']
        fl = .85 + .1 * math.sin(TAU * 29 * t / T) + .05 * math.sin(TAU * 53 * t / T + 1)
        splat(img, 844 + oc, 1356, 40, .10 * fl * (1 + wg), hx('#ff9a40'), sx=1.3, add=True)        # el fuego del cuarto
        F = LN.figure(t)
        if F is not None:
            P = Painter(WIN[0] + oc - 4, WIN[1] - 6, WIN[2] + oc + 4, WIN[3] + 14)
            draw_figure(P, F, oc)
            Pm, x0, y0 = P.layer(k=.12, strength=.15)
            Pm = rim_light(Pm, .55 + .25 * wg, hx('#ffb060'))
            Pm *= F['a']
            paste(img, Pm, x0, y0)
        thL, thR = LN.leaves(t)
        P = Painter(WIN[0] - 90 + oc, WIN[1] - 40, WIN[2] + 90 + oc, WIN[3] + 40)
        draw_leaf(P, -1, thL, oc, wg, 3000); draw_leaf(P, 1, thR, oc, wg, 3400)
        Pm, x0, y0 = P.layer(k=.6); paste(img, Pm, x0, y0)
        R = LN.robin(t)
        if R is not None:
            p = R['p']
            P = Painter(p[0] + oc - 52, p[1] - 52, p[0] + oc + 52, p[1] + 40)
            near = ssf(-200, 0, -abs(p[0] - 700)) if True else 0
            draw_robin(P, R, oc, wg * near)
            Pm, x0, y0 = P.layer(k=.5); paste(img, Pm, x0, y0)
        # 5 · primer plano
        img = over(img, shift(s.L['primer'], d['primer']))
        # 6 · la luz del ciclo: noche fría → oro cálido → noche (sobre la pintura; las luces se suman después)
        night = np.array([.66, .72, .92], f32); warm = np.array([.90, .84, .78], f32)
        img = img * (night + (warm - night) * (.6 * wg)) * s.vig
        # 6 · luces: ventanas que titilan, faroles de gas con su charco, el haz de la ventana
        lay = ['lejos', 'medio', 'casa', 'primer']
        for i, (x, y, r, li) in enumerate(s.lit):
            ox = d[lay[int(li)]]
            f_ = .8 + .12 * math.sin(TAU * (5 + i % 4) * t / T + i) + .08 * math.sin(TAU * (13 + i % 5) * t / T + 2 * i)
            splat(img, x + ox, y, max(r, 4) * 1.1, .05 * f_, hx('#ffb050'), add=True)
        for i, (x, y, r, li) in enumerate(s.lamps):
            ox = d[lay[int(li)]]
            f_ = .88 + .07 * math.sin(TAU * (23 + 4 * i) * t / T + x) + .05 * math.sin(TAU * (41 + 3 * i) * t / T + 2 * x)
            splat(img, x + ox, y, r * .45, .28 * f_, hx('#ffe2a0'), add=True)
            splat(img, x + ox, y, r * 1.6, .10 * f_, hx('#ffb460'), add=True)
            base = 1800 if li == 3 else y + 325 * r / 46
            splat(img, x + ox + (30 if li == 3 else 0), base, r * 1.5, .09 * f_, hx('#ffc070'), sx=2.4, add=True)
        if wg > 0:
            img += (shift(s.beam[..., None], oc)[..., 0] * .14 * wg)[..., None] * hx('#ffc070')
            splat(img, WCX + oc, WCY + 20, 170, .10 * wg, hx('#ffb860'), sx=1.1, add=True)
        # 7 · nieve (copos encendidos por los faroles y por el haz)
        keep = s.txt.keep
        for f_ in s.snow:
            u = (t * f_['cyc'] / T + f_['ph']) % 1.0
            life = T / f_['cyc']
            y = f_['y'] + f_['v'] * life * (u - .5)
            x = f_['x'] + f_['drift'] * (u - .5) * 2 + f_['sway'] * math.sin(TAU * f_['sw_n'] * t / T + f_['sw_ph']) + d['primer'] * f_['par'] / 1.15
            if not (-10 < x < W + 10 and -10 < y < H + 10): continue
            a = f_['amp'] * ssf(0, .07, u) * (1 - ssf(.93, 1, u))
            xi, yi = min(max(int(x), 0), W - 1), min(max(int(y), 0), H - 1)
            a *= 1 - keep[yi, xi]
            if a <= .01: continue
            bx = x - oc
            inb = s.beam[yi, min(max(int(bx + PX), 0), W + 2 * PX - 1)] * wg
            col = mix(hx('#c8d0ea'), hx('#ffe0b0'), min(1.0, inb * 1.6))
            splat(img, x, y, f_['sig'], a * (1 + .8 * inb), col, sx=1.0 + .15 * f_['cls'])
        img = np.clip(img, 0, 1)
        if not text: return img.astype(f32)
        return np.clip(s.txt.apply(img, t), 0, 1).astype(f32)


# ───────────────────────────── validación y salida ─────────────────────────────

def validate(txt):
    errs = []; tp = CFG['tipografia']
    words = [w for w in CFG['FRASE'].replace('|', ' ').split() if w.strip()]
    if len(words) > 20: errs.append(f'la frase tiene {len(words)} palabras (> 20)')
    nl = len(CFG['FRASE'].split('|'))
    if not 3 <= nl <= 4: errs.append(f'la frase ocupa {nl} líneas (3–4)')
    if tp['frase_px'] < 64: errs.append('cuerpo de la frase < 64 px')
    for (x0, y0, x1, y1), name in txt.items:
        if y0 < SAFE_TOP or y1 > SAFE_BOTTOM or x1 > SAFE_RIGHT or x0 < 0: errs.append(f'{name} fuera de la zona segura: {(x0, y0, x1, y1)}')
    for x0, y0, x1, y1 in txt.orn:
        if y0 < SAFE_TOP or x1 > SAFE_RIGHT or x0 < 0: errs.append(f'adorno del gancho fuera de la zona segura: {(x0, y0, x1, y1)}')
    return errs, len(words), nl


def to8(img): return (np.clip(img, 0, 1) * 255 + .5).astype(np.uint8)


_FILM = None


def _work(n):
    phi = (n % (N - 1)) / (N - 1)
    img = _FILM.frame(phi); b = to8(img)
    return n, b.tobytes(), _FILM.txt.contrast(img), hashlib.md5(b.tobytes()).hexdigest() if n in (0, N - 1) else None


def main():
    global _FILM
    ap = argparse.ArgumentParser(); ap.add_argument('--stills', nargs='*', type=int); ap.add_argument('--jobs', type=int, default=4)
    ap.add_argument('--notext', action='store_true'); a = ap.parse_args()
    film = Film(); _FILM = film
    errs, nw, nl = validate(film.txt)
    if errs: sys.exit('✗ reglas de ALQUIMIA.md:\n  ' + '\n  '.join(errs))
    print(f'✓ texto: {nw} palabras en {nl} líneas, {CFG["tipografia"]["frase_px"]} px, dentro de la zona segura '
          f'({", ".join(f"{nm} x {b[0]:.0f}–{b[2]:.0f} y {b[1]:.0f}–{b[3]:.0f}" for b, nm in film.txt.items)})', flush=True)
    if a.stills is not None:
        os.makedirs(os.path.join(BUILD, 'stills'), exist_ok=True)
        for n in a.stills:
            phi = (n % (N - 1)) / (N - 1)
            img = film.frame(phi, text=not a.notext); p = os.path.join(BUILD, 'stills', f'f{n:03d}.png'); Image.fromarray(to8(img)).save(p)
            print(p, '' if a.notext else 'contraste mín. %.2f (%s)' % film.txt.contrast(img), flush=True)
        return
    out = os.path.join(BUILD, 'video.mp4')
    ff = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS),
                           '-i', '-', '-c:v', 'libx264', '-preset', 'slow', '-qp', '14', '-pix_fmt', 'yuv420p',
                           '-force_key_frames', f'expr:eq(n,0)+eq(n,{N - 1})', '-x264-params', 'keyint=400:min-keyint=1:scenecut=0',
                           '-r', str(FPS), '-movflags', '+faststart', out], stdin=subprocess.PIPE)
    import multiprocessing as mp
    md5 = {}; cmin = (99., ''); cmin_n = 0
    with mp.get_context('fork').Pool(a.jobs) as pool:
        for n, b, cc, h in pool.imap(_work, range(N), chunksize=1):
            if n == 0: Image.frombytes('RGB', (W, H), b).save(os.path.join(HERE, f'{CFG["SALIDA"]}_miniatura.png'))
            if h: md5[n] = h
            if cc < cmin: cmin, cmin_n = cc, n
            ff.stdin.write(b)
            if n % 30 == 0: print(f'  cuadro {n}/{N}', flush=True)
    ff.stdin.close(); ff.wait()
    if ff.returncode: sys.exit('✗ ffmpeg falló')
    rep = {'cuadros': N, 'md5_primero': md5[0], 'md5_ultimo': md5[N - 1], 'identicos': md5[0] == md5[N - 1],
           'contraste_min': round(cmin[0], 2), 'contraste_min_en': f'{cmin[1]} (cuadro {cmin_n})'}
    json.dump(rep, open(os.path.join(BUILD, 'render.json'), 'w'), indent=2, ensure_ascii=False)
    print(json.dumps(rep, ensure_ascii=False))
    if md5[0] != md5[N - 1]: sys.exit('✗ el primer y el último cuadro no son idénticos')
    if cmin[0] < 7: sys.exit(f'✗ contraste {cmin[0]:.2f}:1 < 7:1 en {cmin[1]}')


if __name__ == '__main__':
    main()
