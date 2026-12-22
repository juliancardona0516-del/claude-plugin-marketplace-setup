#!/usr/bin/env python3
"""Alquimia 31 — «poema visual» en Impasto Oil Painting. 1080×1920, 30 fps, 20 s (600 cuadros).

  * fondos: tres placas pintadas a espátula una sola vez (placas.py), casi fijas: parallax leve por capas,
    nubes a la deriva y un pulso lento de la luz del atardecer;
  * personajes (águila, aguilucho, Kitsu): trazos de espátula con semilla fija, repintados cada cuadro
    siguiendo el cuerpo (sin hervor), al doble de resolución;
  * texto: la frase entra por partes, una por escena, con un fundido de 0,3 s (9 cuadros) que empieza
    exactamente en los cuadros 0, 120, 240, 360 y 480; corte directo entre escenas;
  * codifica en H.264 (-qp 14) y guarda la miniatura PNG del cuadro 0.
Uso: python render.py [--jobs 4] [--stills 0 60 130 ...]
"""
import argparse, hashlib, json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, maximum_filter, minimum_filter
import impasto as I
from impasto import hx, f32, c01, ss, mix
import placas

HERE = os.path.dirname(os.path.abspath(__file__)); BUILD = os.path.join(HERE, 'build')
CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
W, H, FPS = CFG['ANCHO'], CFG['ALTO'], CFG['FPS']; T = float(CFG['DURACION_S']); N = int(round(T * FPS))
SEG = CFG['SEGMENTOS']; SEG_F = [int(round(s['desde_s'] * FPS)) for s in SEG]
FADE = int(round(CFG['FUNDIDO_S'] * FPS))                     # 9 cuadros
SAFE_TOP, SAFE_BOTTOM, SAFE_RIGHT = int(.12 * H), int(.80 * H), 918
END_SHOT = 564                                                # 18,8 s: plano del nido vacío
TAU = 2 * math.pi


def sssf(a, b, x): return float(ss(a, b, x))


def lum(rgb):
    c = np.asarray(rgb, np.float64); c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    return c[..., 0] * .2126 + c[..., 1] * .7152 + c[..., 2] * .0722


def cratio(a, b): return (max(a, b) + .05) / (min(a, b) + .05)


def rot(v, a):
    c, s = math.cos(a), math.sin(a); return np.array([v[0] * c - v[1] * s, v[0] * s + v[1] * c])


def unit(a): return np.array([math.cos(a), math.sin(a)])


def keys(t, ks):
    """Interpolación suave entre fotogramas clave [(t, valor), …] (valor escalar o vector)."""
    if t <= ks[0][0]: return np.asarray(ks[0][1], np.float64)
    for (t0, v0), (t1, v1) in zip(ks, ks[1:]):
        if t <= t1:
            u = (t - t0) / (t1 - t0); u = u * u * (3 - 2 * u)
            return np.asarray(v0, np.float64) * (1 - u) + np.asarray(v1, np.float64) * u
    return np.asarray(ks[-1][1], np.float64)


def path(t, ks):
    """Trayectoria Catmull-Rom por puntos clave [(t, (x, y)), …] (sin paradas en los nudos intermedios)."""
    ts = [k[0] for k in ks]; P = [np.asarray(k[1], np.float64) for k in ks]
    if t <= ts[0]: return P[0]
    if t >= ts[-1]: return P[-1]
    i = max(j for j in range(len(ts) - 1) if ts[j] <= t)
    u = (t - ts[i]) / (ts[i + 1] - ts[i])
    p0 = P[max(i - 1, 0)]; p1 = P[i]; p2 = P[i + 1]; p3 = P[min(i + 2, len(P) - 1)]
    return .5 * ((2 * p1) + (-p0 + p2) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u + (-p0 + 3 * p1 - 3 * p2 + p3) * u ** 3)


def vel(t, ks, d=1 / 60):
    return (path(t + d, ks) - path(t - d, ks)) / (2 * d)


# ───────────────────────────── pintor de personajes ─────────────────────────────

LD = np.array([.82, -.57]); LD /= np.linalg.norm(LD)          # hacia la luz (pantalla): atardecer a la derecha
RIM = hx('#ff9a52'); COOL = hx('#5a4a7a')


def litc(base, nd, edge=0.0, rim=.4, amb=.62):
    """Color de un trazo según la orientación de su parte respecto a la luz (nd ∈ [−1, 1]) y su cercanía al borde."""
    lam = amb + .42 * nd
    c = np.asarray(base, f32) * lam
    c = mix(c, np.asarray(base, f32) * .55 + COOL * .25, c01(-nd) * .22)
    c = mix(c, RIM, c01((nd - .45) / .55) * c01((edge - .6) / .4) * rim)
    return np.clip(c, 0, 1)


class Painter:
    """Lienzo de personajes al doble de resolución; recibe coordenadas de la placa y aplica la cámara."""

    def __init__(s, cam, box, emit=False):
        s.sc, s.cx, s.cy, s.ox, s.oy = cam
        X0, Y0, X1, Y1 = box
        a = s.to(np.array([X0, Y0])); b = s.to(np.array([X1, Y1]))
        x0 = int(max(math.floor(min(a[0], b[0])) - 4, 0)); y0 = int(max(math.floor(min(a[1], b[1])) - 4, 0))
        x1 = int(min(math.ceil(max(a[0], b[0])) + 4, W)); y1 = int(min(math.ceil(max(a[1], b[1])) + 4, H))
        s.x0, s.y0 = x0, y0
        s.cv = I.Canvas(2 * max(x1 - x0, 2), 2 * max(y1 - y0, 2), 2 * x0, 2 * y0)
        if emit: s.cv.emit = np.zeros((s.cv.H, s.cv.W), f32)
        s.empty = x1 <= x0 or y1 <= y0

    def to(s, p): return np.array([(p[0] - s.cx) * s.sc + W / 2 + s.ox, (p[1] - s.cy) * s.sc + H / 2 + s.oy])

    def k(s, p, ang, L, Wd, c, c2=None, seed=0, **kw):
        q = s.to(p) * 2
        I.knife(s.cv, q[0], q[1], ang, L * s.sc * 2, Wd * s.sc * 2, c, c2, seed=seed, **kw)

    def seg(s, p0, p1, Wd, c, c2=None, seed=0, ext=0.0, **kw):
        p0 = np.asarray(p0, np.float64); p1 = np.asarray(p1, np.float64); d = p1 - p0
        L = float(np.hypot(*d)) + ext; a = math.atan2(d[1], d[0])
        s.k((p0 + p1) / 2, a, L, Wd, c, c2, seed=seed, **kw)

    def layer(s, k=.62, strength=.34):
        lit = I.shade(s.cv, k=k, strength=strength, spec=.08)
        return I.premul_down(s.cv, lit), s.x0, s.y0


# ── ala: plumas de vuelo (secundarias y primarias con "dedos"), coberteras y borde de ataque ──

def wing(pt, Sh, ang, span, o, trail, S, seed, dark=1.0, kind='adult', fold_w=.25):
    e = unit(ang); tr = np.asarray(trail, np.float64); tr = tr / (np.linalg.norm(tr) + 1e-9)
    side = 1.0 if e[0] * tr[1] - e[1] * tr[0] >= 0 else -1.0
    perp = rot(e, side * math.pi / 2)
    chick = kind == 'chick'
    lsc = .62 if chick else 1.0
    nsec, npri = 8, 7
    ts = list(np.linspace(.05, .55, nsec)) + list(np.linspace(.6, 1.0, npri))
    plen = [.58, .64, .70, .74, .74, .68, .58]
    fe = []
    for i, t in enumerate(ts):
        pri = i >= nsec
        if pri:
            j = i - nsec; bo = math.radians(66 + (10 - 66) * j / (npri - 1)); L = plen[j]; wd = .085
        else:
            bo = math.radians(90 - 16 * i / (nsec - 1)); L = .46; wd = .13
        bf = math.radians(8 - 6 * t)
        b = bf + (bo - bf) * o
        base = Sh + e * span * S * t + perp * (t - .5) * fold_w * S * (1 - o)
        d = rot(e, side * b)
        fe.append((pri, i, base, d, L * lsc * S, wd * S * (1.15 if chick else 1)))
    cfl = hx('#2a1e17') if not chick else hx('#3a2a20')
    # primarias de fuera hacia dentro, luego secundarias
    order = [f for f in fe if f[0]][::-1] + [f for f in fe if not f[0]][::-1]
    for pri, i, base, d, L, wd in order:
        nd = float(np.dot(rot(d, -side * math.pi / 2), LD)) * .6
        c = litc(cfl * dark * (1 + .08 * ((i * 37) % 5 - 2) / 2), nd, .9 if pri else .5, rim=.3)
        c2 = mix(c, hx('#5a4634') * dark, .5)
        pt.k(base + d * L / 2, math.atan2(d[1], d[0]), L, wd, c, c2, seed=seed * 101 + i, run=.25, slant=.35, hmul=.9)
    # coberteras: dos hileras
    cov1 = hx('#6b4a2e') if not chick else hx('#e9e1d3'); cov2 = hx('#a8743c') if not chick else hx('#f4eee4')
    for row, (n, Lr, off, col) in enumerate([(11, .26, .05, cov1), (9, .16, .02, cov2)]):
        for j, t in enumerate(np.linspace(.03, .92 if row == 0 else .62, n)):
            bo = math.radians(88 - 50 * t) if not chick else math.radians(80 - 40 * t)
            bf = math.radians(6)
            b = (bf + (bo - bf) * o) * .9
            base = Sh + e * span * S * t * .97 + perp * (off * S + (t - .5) * fold_w * S * (1 - o) * .8)
            d = rot(e, side * b); L = Lr * S * (1.25 if chick else 1)
            nd = float(np.dot(rot(d, -side * math.pi / 2), LD)) * .5 + .2
            c = litc(col * dark * (1 + .1 * (((j + row * 5) * 53) % 7 - 3) / 3), nd, .7, rim=.25)
            pt.k(base + d * L / 2, math.atan2(d[1], d[0]), L, (.11 if row == 0 else .09) * S * (1.2 if chick else 1),
                 c, mix(c, cfl * dark, .35), seed=seed * 211 + 50 * row + j, run=.3, hmul=.85)
    # borde de ataque (brazo)
    wr = Sh + e * span * S * .58
    nd = float(np.dot(rot(e, -side * math.pi / 2), LD))
    lead = hx('#3e2a1c') if not chick else hx('#ded5c6')
    for j in range(3):
        a0 = Sh + (wr - Sh) * (j / 3); a1 = Sh + (wr - Sh) * ((j + 1.2) / 3)
        pt.seg(a0, a1, .1 * S, litc(lead * dark, nd, 1.0, rim=.5), seed=seed * 307 + j, hmul=1.0)


# ── águila real adulta ──

def eagle(pt, P, S, f, th, look=None, beak=0.0, wn='fold', wf=None, legs='stand', seed=1, crouch=0.0, breath=0.0):
    """P centro del cuerpo, S largo del cuerpo (px), f = ±1 mira a la derecha/izquierda, th ángulo cola→cabeza."""
    P = np.asarray(P, np.float64)
    a = unit(th); b = f * np.array([math.sin(th), -math.cos(th)])
    Bp = lambda u, v: P + S * (u * a + v * b)
    body = hx('#4a3020'); chest = hx('#5e3a20'); dark = hx('#2e1e16')
    if wf: wing(pt, wf['sh'] if 'sh' in wf else Bp(.28, .1), wf['ang'], wf['span'], wf['o'], wf['trail'], S, seed + 50, dark=.72,
                fold_w=wf.get('fw', .25))
    # cola: abanico
    tb = Bp(-.42, .02)
    for j in range(7):
        sp = (j - 3) * .07
        d = rot(-a, sp * f); L = .52 * S * (1 - .05 * abs(j - 3))
        c = litc(mix(hx('#3a2a20'), hx('#5a4636'), (j % 2) * .5), float(np.dot(rot(d, math.pi / 2), LD)) * .4, .5)
        pt.k(tb + d * L / 2, math.atan2(d[1], d[0]), L, .12 * S, c, hx('#2a1e17'), seed=seed * 11 + j, run=.2)
    # patas
    if legs in ('stand', 'grab'):
        hip = Bp(-.2, -.06)
        down = np.array([0., 1.]) if legs == 'stand' else rot(a, f * 1.1)
        Lleg = .4 * S * (1 - .3 * crouch)
        for j in range(4):
            q0 = hip + rot(down, (j - 1.5) * .12) * 0; q1 = hip + down * Lleg * (.55 + .12 * j)
            pt.seg(q0 + np.array([(j - 1.5) * .04 * S, 0]), q1, .15 * S, litc(mix(body, hx('#6a4a2a'), .3), .1 * (j - 1.5), .4),
                   seed=seed * 13 + j)
        foot = hip + down * Lleg
        pt.seg(foot - down * .1 * S, foot + down * .03 * S, .08 * S, hx('#e0aa2a'), seed=seed * 17)
        for j in range(3):
            tdir = rot(np.array([f, 0.]) if legs == 'stand' else down, (j - 1) * .5)
            pt.seg(foot, foot + tdir * .13 * S, .045 * S, hx('#e8b830'), seed=seed * 19 + j)
            pt.seg(foot + tdir * .12 * S, foot + tdir * .17 * S + down * .03 * S, .03 * S, hx('#151212'), seed=seed * 23 + j)
    # cuerpo: plumas planas de cola a cabeza
    r = np.random.default_rng(seed)
    pts = []
    for j in range(74):
        while True:
            u, v = r.uniform(-.5, .5), r.uniform(-.23, .23)
            if (u / .5) ** 2 + (v / .23) ** 2 < 1: break
        pts.append((u, v, j))
    pts.sort()
    sq = 1 + .04 * breath
    for u, v, j in pts:
        p = Bp(u, v * sq)
        nrm = (u / .5) * a + (v / .23) * b
        nd = float(np.dot(nrm, LD)); edge = math.hypot(u / .5, v / .23)
        base = mix(chest, body, c01(v / .23 * .5 + .5)) if v < 0 else body
        base = mix(base, hx('#6a4426'), c01(u - .1) * .6)
        c = litc(base * (1 + r.uniform(-.06, .06)), nd, edge)
        ang = th + r.uniform(-.23, .23)
        pt.k(p, ang, .14 * S * r.uniform(.85, 1.2), .09 * S * r.uniform(.85, 1.2), c, mix(c, dark, .35),
             seed=seed * 1009 + j, run=.3)
    # cuello y cabeza
    Hc = Bp(.66, .02)
    if look is None: look = 0.0 if f > 0 else math.pi
    d = unit(look); fh = 1.0 if d[0] >= 0 else -1.0
    up = rot(d, -fh * math.pi / 2)
    nape = hx('#c8923e'); face = hx('#3a2616')
    for j in range(10):                                         # cuello
        u = .38 + .26 * j / 9
        p = Bp(u, .12 * (1 - j / 9) - .06 + .1 * ((j * 7) % 3 - 1) / 2)
        golden = j > 3
        c = litc(mix(body, nape, .55 if golden else 0) * (1 + .05 * ((j * 13) % 5 - 2) / 2), float(np.dot(b, LD)) * .5, .5)
        pt.k(p, th + .2 * ((j * 3) % 3 - 1), .13 * S, .1 * S, c, mix(c, dark, .3), seed=seed * 1201 + j, run=.3)
    rh = np.random.default_rng(seed + 9)
    for j in range(26):
        ang = rh.uniform(0, TAU); rr = math.sqrt(rh.uniform(0, 1)) * .14 * S
        o = np.array([math.cos(ang), math.sin(ang)]) * rr
        p = Hc + o
        back = float(np.dot(o, d)) < -.02 * S
        c = mix(face, nape, .85 if back else (.25 if float(np.dot(o, up)) > .05 * S else 0))
        nd = float(np.dot(o / (.14 * S), LD))
        c = litc(c * (1 + rh.uniform(-.06, .06)), nd, rr / (.14 * S))
        pt.k(p, look + math.pi + rh.uniform(-.3, .3), .1 * S, .055 * S, c, mix(c, dark, .3), seed=seed * 1301 + j, run=.3)
    # pico: cera amarilla, mandíbula alta y gancho
    bk0 = Hc + d * .11 * S
    dn = rot(d, fh * math.pi / 2)
    if beak > 0:
        lo = rot(d, fh * (.15 + .6 * beak))
        pt.seg(bk0 + d * .02 * S + dn * .03 * S, bk0 + d * .02 * S + dn * .03 * S + lo * .09 * S, .04 * S, hx('#4a4448'), seed=seed * 1403)
    pt.seg(bk0 - d * .02 * S, bk0 + d * .05 * S, .09 * S, hx('#e8b830'), seed=seed * 1401)
    pt.seg(bk0 + d * .03 * S, bk0 + d * .12 * S + dn * .015 * S, .08 * S, hx('#34323a'), hx('#7a787e'), seed=seed * 1405, run=.1)
    pt.seg(bk0 + d * .1 * S - dn * .01 * S, bk0 + d * .125 * S + dn * .075 * S, .05 * S, hx('#1e1c20'), seed=seed * 1407, run=.1)
    # ojo y ceja
    E = Hc + d * .05 * S + up * .03 * S
    pt.k(E, look, .05 * S, .045 * S, hx('#3a2208'), seed=seed * 1501, flat=True)
    pt.k(E + d * .008 * S - up * .008 * S, 0, .016 * S, .016 * S, hx('#ffe2b0'), seed=seed * 1503, flat=True)
    pt.seg(E + up * .035 * S - d * .05 * S, E + up * .025 * S + d * .06 * S, .035 * S, hx('#1e140e'), seed=seed * 1505)
    # ala cercana
    if wn == 'fold':
        Sh = Bp(.3, .1)
        wing(pt, Sh, math.atan2(*(-a + .22 * b)[::-1]), .3, 0, b, S, seed + 70, fold_w=.32)
    elif wn:
        wing(pt, wn['sh'] if 'sh' in wn else Bp(.28, .1), wn['ang'], wn['span'], wn['o'], wn['trail'], S, seed + 70,
             fold_w=wn.get('fw', .25))
    return dict(back=Bp(.06, .3), a=a, b=b, head=Hc)


# ── aguilucho: plumón claro, pico grande, alitas con cañones oscuros ──

def chick(pt, P, S, f, tilt=0.0, look=None, wings=None, legs='stand', beak=0.0, seed=5, crouch=0.0, part='all'):
    P = np.asarray(P, np.float64)
    up = rot(np.array([0., -1.]), tilt); fw = rot(np.array([f, 0.]), tilt)
    down = hx('#f1e7d8'); shadow = hx('#c2b2c0'); dark = hx('#3a2a20')
    sy = 1 - .16 * crouch
    Hc = P + up * .5 * S * sy + fw * .1 * S
    if part == 'head': return _chick_head(pt, Hc, S, look, f, beak, seed, down, shadow)
    if wings:
        for wgp in wings:
            if wgp.get('far'): wing(pt, wgp['sh'], wgp['ang'], wgp['span'], wgp['o'], wgp['trail'], S, seed + 40, dark=.75,
                                    kind='chick', fold_w=.2)
    if legs == 'stand':
        for j, dx in enumerate((-.08, .1)):
            hp = P + fw * dx * S + up * (-.3 * S * sy)
            ft = hp - up * .2 * S
            pt.seg(hp, ft, .1 * S, hx('#e0aa2a'), seed=seed * 7 + j)
            pt.seg(ft, ft + fw * .12 * S, .06 * S, hx('#e8b830'), seed=seed * 9 + j)
    elif legs == 'dangle':
        for j, dx in enumerate((-.1, .06)):
            hp = P + fw * dx * S - up * .28 * S
            ft = hp - up * .16 * S - fw * .06 * S
            pt.seg(hp, ft, .09 * S, hx('#e0aa2a'), seed=seed * 7 + j)
            pt.seg(ft, ft + fw * .09 * S - up * .04 * S, .05 * S, hx('#e8b830'), seed=seed * 9 + j)
    r = np.random.default_rng(seed)
    bp = []
    for j in range(58):                                          # cuerpo: plumón en capas, de abajo arriba
        while True:
            u, v = r.uniform(-1, 1), r.uniform(-1, 1)
            if u * u + v * v < 1: break
        bp.append((-v, u, j))
    bp.sort()
    for mv, u, j in bp:
        v = -mv
        o = fw * u * .36 * S + up * (-v) * .4 * S * sy
        nd = float(np.dot(fw * u + up * (-v), LD))
        c = litc(mix(down, shadow, c01(-nd) * .3) * (1 + r.uniform(-.04, .04)), nd, math.hypot(u, v), rim=.45, amb=.78)
        ang = math.atan2(*(up * -1 + fw * u * .6)[::-1]) + r.uniform(-.5, .5)
        pt.k(P + o, ang, .15 * S * r.uniform(.8, 1.15), .11 * S * r.uniform(.85, 1.1), c, mix(c, hx('#fff6ea'), .4),
             seed=seed * 1009 + j, run=.7, slant=.7, hmul=1.1)
    if wings is None or wings == 'fold':                         # alita plegada: plumón gris y tres cañones oscuros
        Sh = P + up * .12 * S - fw * .05 * S; dd = rot(-fw, -.9 * (1 if f > 0 else -1) * 0) * 1
        dd = (-fw * .75 + -up * .65); dd = dd / np.linalg.norm(dd)
        for j in range(5):
            q = Sh + dd * (.06 + .05 * j) * S + fw * (.03 * (j % 2)) * S
            pt.k(q, math.atan2(dd[1], dd[0]), .16 * S, .1 * S, litc(mix(down, shadow, .35), .1, .5, amb=.75), down,
                 seed=seed * 3001 + j, run=.6)
        for j in range(3):
            q = Sh + dd * (.3 + .02 * j) * S + up * (-.04 + .04 * j) * S
            pt.k(q, math.atan2(dd[1], dd[0]) + .1 * (j - 1), .14 * S, .045 * S, hx('#3a2a22'), hx('#6a5444'), seed=seed * 3011 + j)
    else:
        for wgp in wings:
            if not wgp.get('far'): wing(pt, wgp['sh'], wgp['ang'], wgp['span'], wgp['o'], wgp['trail'], S, seed + 60,
                                        kind='chick', fold_w=.2)
    if part == 'body': return dict(head=Hc)
    return _chick_head(pt, Hc, S, look, f, beak, seed, down, shadow)


def _chick_head(pt, Hc, S, look, f, beak, seed, down, shadow):
    if look is None: look = 0.0 if f > 0 else math.pi
    d = unit(look); fh = 1.0 if d[0] >= 0 else -1.0
    hu = rot(d, -fh * math.pi / 2)
    rh = np.random.default_rng(seed + 3)
    for j in range(34):                                          # cabeza
        ang = rh.uniform(0, TAU); rr = math.sqrt(rh.uniform(0, 1)) * .25 * S
        o = np.array([math.cos(ang), math.sin(ang)]) * rr
        nd = float(np.dot(o / (.25 * S), LD))
        c = litc(mix(down, shadow, c01(-nd) * .3) * (1 + rh.uniform(-.04, .04)), nd, rr / (.25 * S), rim=.45, amb=.8)
        pt.k(Hc + o, look + math.pi + rh.uniform(-.6, .6), .12 * S, .085 * S, c, mix(c, shadow, .3), seed=seed * 1301 + j, run=.6, slant=.8)
    # cara: zona gris del ojo, pico grande oscuro con cera amarilla
    E = Hc + d * .1 * S + hu * .05 * S
    pt.k(E - d * .02 * S, look, .13 * S, .08 * S, hx('#8a8090'), seed=seed * 1401, flat=True)
    pt.k(E, look, .07 * S, .065 * S, hx('#1a1210'), seed=seed * 1403, flat=True)
    pt.k(E + d * .012 * S + hu * .012 * S, 0, .022 * S, .022 * S, hx('#fff0d8'), seed=seed * 1405, flat=True)
    bk0 = Hc + d * .2 * S - hu * .03 * S
    dn = rot(d, fh * math.pi / 2)
    if beak > 0:
        lo = rot(d, fh * (.2 + .7 * beak))
        pt.seg(bk0 + dn * .04 * S, bk0 + dn * .04 * S + lo * .12 * S, .055 * S, hx('#e8c040'), seed=seed * 1409)
    pt.seg(bk0 - d * .03 * S, bk0 + d * .05 * S, .13 * S, hx('#e8c040'), seed=seed * 1407)
    pt.seg(bk0 + d * .03 * S, bk0 + d * .13 * S + dn * .02 * S, .11 * S, hx('#34303a'), hx('#8a8890'), seed=seed * 1411, run=.1)
    pt.seg(bk0 + d * .11 * S - dn * .01 * S, bk0 + d * .14 * S + dn * .09 * S, .065 * S, hx('#1e1c20'), seed=seed * 1413, run=.1)
    return dict(head=Hc)


# ── Kitsu: zorro de luz, máscara kitsune, cola con punta de llama ──

ORANGE = hx('#ee7a22'); ORANGE_L = hx('#f8a450'); BLACK = hx('#16110f'); MASK = hx('#f6f1e8'); RED = hx('#d41e26')


def kitsu(pt, F, K, t, tilt=0.0, wag=0.0, seed=900, breath=0.0):
    F = np.asarray(F, np.float64)
    Q = lambda x, y: F + K * np.array([x, y])
    # cola (curva de Bézier) — la punta es la llama
    R0 = np.array([-.26, -.22]); C1 = np.array([-.86, -.22]); T0 = np.array([-.64, -.96])
    C1 = R0 + rot(C1 - R0, -wag * .6); T0 = R0 + rot(T0 - R0, -wag)
    bez = lambda u: (1 - u) ** 2 * R0 + 2 * (1 - u) * u * C1 + u * u * T0
    for j, u in enumerate(np.linspace(0, .97, 15)):
        p = bez(u); tg = bez(min(u + .03, 1)) - bez(max(u - .03, 0)); ang = math.atan2(tg[1], tg[0])
        wd = (.12 + .2 * math.sin(math.pi * min(u * 1.1, 1)) ** .8) * K
        glow = c01((u - .6) / .4)
        c = mix(ORANGE, hx('#ffc060'), glow * .6)
        for s_ in (-1, 1):
            q = p + rot(unit(ang), math.pi / 2) * s_ * wd / K * .22
            nd = .4 * s_ * -1 + .3
            pt.k(Q(*q) - F + F, ang + s_ * .25, .2 * K, wd * .62, litc(c * (.85 if s_ > 0 else 1.0), nd, .6, rim=.2, amb=.78),
                 mix(c, ORANGE_L, .4), seed=seed + 20 * j + (s_ > 0), run=.6)
    tipP = Q(*bez(1.0))
    # anca y pata de atrás
    for j in range(16):
        a_ = j / 16 * TAU; rr = .6 + .35 * ((j * 7) % 3) / 2
        o = np.array([math.cos(a_) * .26, math.sin(a_) * .23]) * rr
        p = Q(-.1 + o[0], -.27 + o[1] + .01 * breath)
        nd = float(np.dot(o / .26, LD))
        pt.k(p, a_ + math.pi / 2, .16 * K, .11 * K, litc(ORANGE, nd, rr, rim=.4, amb=.8), ORANGE_L, seed=seed + 100 + j, run=.5)
    pt.seg(Q(-.3, -.03), Q(-.12, -.02), .07 * K, BLACK, seed=seed + 140)
    pt.seg(Q(.01, -.36), Q(.02, 0), .065 * K, BLACK * 1.4, seed=seed + 141)          # pata de atrás (lejana)
    # torso, pecho
    for j in range(14):
        u = j / 13
        p = Q(.0 + .1 * u, -.3 - .32 * u - .01 * breath)
        c = mix(ORANGE, ORANGE_L, .25 + .25 * (j % 2))
        pt.k(p + np.array([((j * 5) % 3 - 1) * .06 * K, 0]), -1.2 + .2 * ((j * 3) % 3 - 1), .2 * K, .17 * K,
             litc(c, .3 + .2 * ((j * 7) % 3 - 1), .5, rim=.3, amb=.82), ORANGE_L, seed=seed + 160 + j, run=.5)
    pt.seg(Q(.12, -.38), Q(.13, 0), .075 * K, BLACK, seed=seed + 180)                 # pata delantera
    pt.seg(Q(.12, -.01), Q(.18, -.005), .06 * K, BLACK, seed=seed + 181)
    # cabeza (gira alrededor del cuello)
    N_ = np.array([.12, -.72])
    hq = lambda x, y: Q(*(N_ + rot(np.array([x, y]) - N_, tilt)))
    for j in range(16):
        a_ = j / 16 * TAU; rr = .55 + .4 * ((j * 5) % 3) / 2
        o = np.array([math.cos(a_) * .17, math.sin(a_) * .15]) * rr
        pt.k(hq(.16 + o[0], -.88 + o[1]), a_ + math.pi / 2 + tilt, .12 * K, .09 * K,
             litc(ORANGE, float(np.dot(o / .17, LD)), rr, rim=.4, amb=.82), ORANGE_L, seed=seed + 200 + j, run=.5)
    for j, (b0, b1) in enumerate([((.07, -.98), (.02, -1.22)), ((.22, -.99), (.28, -1.21))]):   # orejas, punta negra
        b0 = np.array(b0); b1 = np.array(b1); mid_ = b0 + (b1 - b0) * .6
        pt.seg(hq(*b0), hq(*mid_), .1 * K, ORANGE * (.85 if j == 0 else 1), seed=seed + 240 + j)
        pt.seg(hq(*mid_), hq(*b1), .07 * K, BLACK, seed=seed + 242 + j)
    # máscara blanca con trazos rojos sobre los ojos y la frente
    for j, (x, y, a_, L) in enumerate([(.22, -.9, -.2, .14), (.3, -.86, .1, .16), (.38, -.82, .25, .1), (.24, -.8, .3, .12),
                                       (.2, -.96, -.5, .1), (.32, -.78, .3, .1)]):
        pt.k(hq(x, y), a_ + tilt, L * K, .085 * K, litc(MASK, .3, .4, rim=.1, amb=.9), hx('#e4ddd2'), seed=seed + 260 + j,
             run=.2, hmul=.7)
    pt.k(hq(.44, -.8), .2 + tilt, .045 * K, .04 * K, BLACK, seed=seed + 280, flat=True)            # nariz
    pt.k(hq(.27, -.895), -.15 + tilt, .07 * K, .022 * K, BLACK, seed=seed + 281, flat=True)        # ojo rasgado
    pt.k(hq(.255, -.94), -.45 + tilt, .12 * K, .026 * K, RED, seed=seed + 282, flat=True)          # trazo sobre el ojo
    pt.k(hq(.31, -.84), .55 + tilt, .07 * K, .022 * K, RED, seed=seed + 283, flat=True)            # mejilla
    pt.k(hq(.185, -1.0), -1.35 + tilt, .085 * K, .026 * K, RED, seed=seed + 284, flat=True)        # frente
    pt.k(hq(.215, -1.005), -1.6 + tilt, .06 * K, .02 * K, RED, seed=seed + 285, flat=True)
    # llama de la cola: brillo propio, parpadeo periódico (ciclos enteros en 20 s)
    fl = lambda m, ph: math.sin(TAU * m * t / T + ph)
    for j in range(8):
        a_ = -math.pi / 2 + (j - 3.5) * .17 + .12 * fl(37 + j, j) + wag * .35
        L = K * (.2 + .13 * (1 - abs(j - 3.5) / 3.5) + .05 * fl(53 + 2 * j, 2 * j) + .03 * fl(71 + j, 3 * j))
        col = [hx('#ff6a1a'), hx('#ff9a2a'), hx('#ffc94a'), hx('#fff0b0')][min(int(4 * (1 - abs(j - 3.5) / 4)), 3)]
        base = tipP + np.array([(j - 3.5) * .02 * K, .02 * K])
        pt.k(base + unit(a_) * L * .45, a_, L, .08 * K * (1 - abs(j - 3.5) / 6), col, hx('#fff6d0'), seed=seed + 300 + j,
             run=.8, emit=1.0, hmul=.5, drag=.6)
    pt.k(tipP + np.array([0, -.08 * K]), -math.pi / 2, .16 * K, .07 * K, hx('#fffbe8'), seed=seed + 320, emit=1.0, hmul=.3)
    return tipP


# ───────────────────────────── escenas ─────────────────────────────

def pA(t): return math.sin(TAU * t / T)


KITSU_F = {'A': (170, 1503), 'B': (440, 1489), 'C': (520, 1437)}
KITSU_K = 125


def scene_of(n):
    if n >= END_SHOT: return 5
    return min(n // 120, 4)


def camera(n):
    """Placa, cámara (escala, centro) y desplazamientos de parallax por capa (px de pantalla)."""
    t = n / FPS; sc = scene_of(n)
    if sc in (0, 3, 5):
        p = pA(t); plate = 'A'; cam = (1.0, W / 2, H / 2)
        off = dict(sky=(0, 0), clouds=(26 * p, 0), far=(3 * p, 0), mid=(8 * p, 0), front=(8 * p, 0), fg=(15 * p, 0))
    elif sc == 2:
        p = pA(t); plate = 'A'; cam = (1.22, 480, 1150)
        off = dict(sky=(0, 0), clouds=(32 * p, 0), far=(4 * p, 0), mid=(10 * p, 0), front=(10 * p, 0), fg=(18 * p, 0))
    elif sc == 1:
        q = (t - 6) / 2; plate = 'B'; cam = (1.0, W / 2, H / 2)
        off = dict(sky=(0, 0), clouds=(10 * q, 0), far=(-3 * q, 1 * q), mid=(-7 * q, 2 * q), front=(-7 * q, 2 * q), fg=(-12 * q, 3 * q))
    else:
        q = (t - 18) / 2; plate = 'C'; cam = (1.0, W / 2, H / 2)
        off = dict(sky=(0, 0), clouds=(10 * q, 0), far=(-2 * q, 0), mid=(-6 * q, 0), front=(-6 * q, 0), fg=(-11 * q, 0))
    return plate, cam, off


def glow_level(n):
    """Pulso lento de la luz del atardecer (periódico en 20 s: el final enlaza con el cuadro 0)."""
    return .5 - .5 * math.cos(TAU * n / FPS / T)


# Escena 2 (placa B): trayectorias
CH2 = [(4.45, (400, 708)), (4.72, (468, 676)), (5.0, (528, 708)), (5.35, (574, 818)), (5.7, (610, 960)), (6.0, (640, 1078))]
AD2 = [(5.05, (268, 640)), (5.22, (350, 700)), (5.5, (470, 868)), (5.8, (580, 1050)), (6.02, (650, 1146)), (6.28, (706, 1150)),
       (6.8, (756, 1092)), (7.4, (806, 1016)), (8.02, (846, 956))]
# Escena 4 (placa A): el aguilucho salta solo
CH4 = [(14.3, (736, 1338)), (14.58, (806, 1262)), (14.95, (930, 1330)), (15.3, (1060, 1440)), (15.7, (1220, 1580))]
# Escena 5 (placa C): planeo
CH5 = [(16.0, (330, 900)), (16.8, (520, 842)), (17.8, (702, 782)), (18.8, (846, 730))]


def flap_ang(ph): return math.radians(-105 + 158 * (.5 - .5 * math.cos(ph)))


def actors(n, cam, off):
    """Dibuja águila y aguilucho del cuadro n. Devuelve [(capa premultiplicada, x0, y0)] y metadatos."""
    t = n / FPS; sc = scene_of(n)
    cam_mid = (cam[0], cam[1], cam[2], off['mid'][0], off['mid'][1])
    out = []
    if sc == 5: return out
    if sc == 0:                                                   # el águila cubre al aguilucho con el ala
        pt = Painter(cam_mid, (220, 960, 900, 1460))
        br = math.sin(TAU * 6 * t / T)
        aP = (622, 1258 + 2 * br); S = 250; th = math.radians(-106)
        lookA = math.pi - .35 - .3 * sssf(1.0, 1.8, t) + .3 * sssf(3.0, 3.8, t)
        cP = np.array([440, 1352 + 1.5 * math.sin(TAU * 9 * t / T)])
        a = unit(th); b = -1 * np.array([math.sin(th), -math.cos(th)])
        sh = np.array(aP) + S * (.3 * a + .08 * b)
        lift = .04 * math.sin(TAU * 3 * t / T)
        wn = dict(sh=sh, ang=math.radians(152) + lift, span=.85, o=.9, trail=(.2, 1), fw=.2)
        chick(pt, cP, 150, -1, seed=21, part='body')
        eagle(pt, aP, S, -1, th, look=lookA, wn=wn, legs='stand', seed=11, breath=br)
        chick(pt, cP + np.array([-8 * sssf(2.0, 2.8, t), 0]), 150, -1, look=math.pi + .2 - .25 * sssf(2.2, 2.9, t), seed=21, part='head')
        out.append(pt.layer())
    elif sc == 1:                                                 # cae y el águila lo atrapa en el aire
        pt = Painter(cam_mid, (60, 300, 1100, 1500))
        S = 200; Sc = 115
        # águila
        if t < 5.05:
            cr = sssf(4.75, 5.0, t)
            aP = np.array([268, 640 + 18 * cr]); th = math.radians(-70 + 25 * cr)
            lk = math.atan2(*(path(t, CH2) - np.array([300, 520]))[::-1]) if t > 4.45 else .1
            info = eagle(pt, aP, S, 1, th, look=lk, legs='stand', seed=12, crouch=cr)
        else:
            aP = path(t, AD2); v = vel(t, AD2); th = math.atan2(v[1], v[0])
            if t > 6.0: th = math.atan2(v[1], v[0]) * .6 - .25
            a = unit(th); b = np.array([math.sin(th), -math.cos(th)])
            if t < 5.8:
                o = .12; span = .3; ang = th + math.pi + .25
                wn = dict(ang=ang, span=span, o=o, trail=-b * .3 - a, fw=.3); wf = dict(wn, ang=ang - .08)
            else:
                ph = TAU * (t - 5.8) / .62 + math.pi * .35
                ea = flap_ang(ph) if t > 6.05 else math.radians(-100 + 60 * sssf(5.8, 6.05, t))
                o = sssf(5.75, 5.95, t) * .9 + .1; span = .3 + 1.2 * sssf(5.75, 5.95, t)
                wn = dict(ang=ea, span=span, o=o, trail=-a); wf = dict(wn, ang=ea - .18, span=span * .9)
            legs = 'grab' if 5.8 < t < 6.06 else 'tuck'
            info = eagle(pt, aP, S, 1, th, look=th * .5, legs=legs, wn=wn, wf=wf, seed=12)
        # aguilucho
        if t < 6.0:
            if t < 4.45:
                cr = sssf(4.05, 4.4, t)
                chick(pt, (400, 708 + 10 * cr), Sc, 1, look=.45 + .2 * cr, seed=22, crouch=cr)
            else:
                cp = path(t, CH2); tl = 1.6 * sssf(4.9, 5.95, t) * (1 + .15 * math.sin(TAU * 1.7 * t))
                ph = TAU * 7.5 * (t - 4.45) + .8 * math.sin(TAU * 2.3 * t)
                up = rot(np.array([0., -1.]), tl); fw = rot(np.array([1., 0.]), tl)
                wa = math.atan2(*(up * .2 - fw)[::-1]) + .9 * math.sin(ph)
                sh = cp + up * .15 * Sc - fw * .05 * Sc
                wings = [dict(sh=sh, ang=wa - .3, span=.55, o=.8, trail=-up, far=True),
                         dict(sh=sh + fw * .04 * Sc, ang=wa, span=.6, o=.8, trail=-up)]
                chick(pt, cp, Sc, 1, tilt=tl, look=tl + .4, wings=wings, legs='dangle', seed=22, beak=.6 * sssf(4.8, 5.0, t))
        else:
            cb = info['back'] + info['b'] * .12 * Sc
            th_b = math.atan2(info['a'][1], info['a'][0])
            chick(pt, cb, Sc, 1, tilt=th_b * .8, look=th_b * .6 + .1, legs='tuck', seed=22, crouch=.5)
        out.append(pt.layer())
    elif sc == 2:                                                 # en el borde, mira el vacío y duda
        pt = Painter(cam_mid, (380, 960, 900, 1460))
        br = math.sin(TAU * 6 * t / T)
        eagle(pt, (568, 1243 + 2 * br), 250, 1, math.radians(-72), look=.18, legs='stand', seed=11, breath=br)
        step = sssf(8.5, 8.9, t) - sssf(9.3, 9.8, t) + .6 * sssf(10.9, 11.3, t)
        hes = sssf(9.6, 10.0, t) - sssf(10.3, 10.8, t)
        lk = .65 - .25 * sssf(9.0, 9.4, t) + .25 * sssf(10.6, 11.0, t)
        cp = (738 + 14 * step, 1338 + 3 * math.sin(TAU * 1.3 * t))
        if hes > .01:
            up = np.array([0., -1.]); fw = np.array([1., 0.])
            sh = np.array(cp) + up * .15 * 140
            wings = [dict(sh=sh - fw * 10, ang=math.radians(-150 + 40 * (1 - hes)), span=.3 + .25 * hes, o=.25 + .5 * hes,
                          trail=(-.3, 1), far=True),
                     dict(sh=sh, ang=math.radians(-160 + 50 * (1 - hes)), span=.3 + .3 * hes, o=.25 + .5 * hes, trail=(-.3, 1))]
        else:
            wings = None
        chick(pt, cp, 140, 1, look=lk, wings=wings, seed=21)
        out.append(pt.layer())
    elif sc == 3:                                                 # el águila se aparta, abre las alas; el aguilucho salta solo
        pt = Painter(cam_mid, (-60, 760, 1140, 1640))
        S = 250
        x = 568 - 118 * sssf(12.05, 12.7, t); hop = -16 * math.sin(math.pi * c01((t - 12.05) / .65))
        op = sssf(12.8, 13.5, t) - .55 * sssf(15.5, 16.2, t)
        beat = math.sin(math.pi * c01((t - 13.7) / .8)) * .35
        th = math.radians(-72 - 18 * op)
        aP = (x, 1243 + hop)
        a = unit(th); b = np.array([math.sin(th), -math.cos(th)])
        if op > .01:
            shR = np.array(aP) + 250 * (.32 * a) + np.array([30, 0]) * op; shL = np.array(aP) + 250 * (.32 * a) - np.array([30, 0]) * op
            angR = math.radians(-25) + beat * op + (1 - op) * 1.9; angL = math.radians(-155) - beat * op - (1 - op) * 1.9
            sp = .3 + 1.2 * op
            wn = dict(sh=shR, ang=angR, span=sp, o=op, trail=(0, 1), fw=.32); wf = dict(sh=shL, ang=angL, span=sp * .95, o=op, trail=(0, 1), fw=.32)
            lk = .1 if t < 14.2 else math.atan2(*(path(t, CH4) - np.array(aP) + np.array([0, 160]))[::-1]) * .7
            eagle(pt, aP, S, 1, th, look=lk, wn=wn, wf=wf, legs='stand', seed=11)
        else:
            eagle(pt, aP, S, 1, th, look=.15, legs='stand', seed=11)
        Sc = 140
        if t < 14.3:
            imit = sssf(13.4, 13.9, t); cr = sssf(13.9, 14.25, t)
            cp = np.array([738 + 8, 1338 + 8 * cr])
            up = np.array([0., -1.]); fw = np.array([1., 0.]); sh = cp + up * .15 * Sc
            wings = None
            if imit > .01:
                wings = [dict(sh=sh - fw * 12, ang=math.radians(-150 + 30 * (1 - imit)), span=.3 + .45 * imit, o=.2 + .7 * imit,
                              trail=(0, 1), far=True),
                         dict(sh=sh + fw * 6, ang=math.radians(-35 - 30 * (1 - imit)), span=.3 + .45 * imit, o=.2 + .7 * imit, trail=(0, 1))]
            chick(pt, cp, Sc, 1, look=.4 - .3 * imit, wings=wings, seed=21, crouch=cr)
        else:
            cp = path(t, CH4); v = vel(t, CH4); tl = c01(math.atan2(v[1], v[0]) * .7, ) if False else math.atan2(v[1], v[0]) * .55
            up = rot(np.array([0., -1.]), tl); fw = rot(np.array([1., 0.]), tl)
            sh = cp + up * .15 * Sc
            fl = .25 * math.sin(TAU * 3 * (t - 14.3)) * (1 - sssf(14.6, 15.0, t))
            wings = [dict(sh=sh - fw * 10, ang=math.radians(-150) + tl - fl, span=.85, o=1.0, trail=-fw * .4 + up * -1, far=True),
                     dict(sh=sh + fw * 6, ang=math.radians(-30) + tl + fl, span=.9, o=1.0, trail=-fw * .4 + up * -1)]
            chick(pt, cp, Sc, 1, tilt=tl, look=tl + .3, wings=wings, legs='dangle', seed=21)
        out.append(pt.layer())
    elif sc == 4:                                                 # planea sobre el valle; el águila lo mira desde el risco
        cp = path(t, CH5)
        pt = Painter(cam_mid, (0, 560, 1080, 1420))
        lk = math.atan2(*(cp - np.array([230, 1060]))[::-1])
        eagle(pt, (206, 1180), 190, 1, math.radians(-72), look=lk, legs='stand', seed=13, breath=math.sin(TAU * 6 * t / T))
        Sc = 150 - 65 * sssf(16, 18.8, t)
        v = vel(t, CH5); hd = math.atan2(v[1], v[0])                  # vuela alejándose: de espaldas, alas abiertas
        bank = .12 * math.sin(TAU * (t - 16) / 2.6)
        flap = math.sin(math.pi * c01((t - 17.3) / .45)) * .5
        # de espaldas, alejándose: las dos alas extendidas a los lados, con un diedro leve
        wings = [dict(sh=cp + np.array([-.07, -.1]) * Sc, ang=math.pi + .2 + bank - flap, span=1.0, o=1.0, trail=(.15, 1), far=True),
                 dict(sh=cp + np.array([.07, -.1]) * Sc, ang=-.2 + bank + flap, span=1.0, o=1.0, trail=(-.15, 1))]
        chick(pt, cp, Sc, 1, tilt=bank * .6, look=-.5, wings=wings, legs='tuck', seed=23,
              beak=.7 * (sssf(16.5, 16.62, t) - sssf(17.1, 17.3, t)))
        out.append(pt.layer())
    return out


def kitsu_layer(n, plate, cam, off):
    t = n / FPS; sc = scene_of(n)
    F = np.array(KITSU_F[plate], np.float64)
    tilt = 0.0; wag = 0.0
    if sc == 1: tilt = .16 * sssf(4.6, 5.2, t) + .08 * sssf(5.4, 6.0, t) - .2 * sssf(6.3, 7.0, t)
    if sc == 2: tilt = -.32 * (sssf(9.9, 10.4, t) - sssf(11.3, 11.8, t))
    if sc == 4: wag = .38 * math.sin(TAU * (t - 17.0) / .7) * (sssf(16.9, 17.2, t) - sssf(18.2, 18.6, t))
    br = math.sin(TAU * 7 * t / T)
    camk = (cam[0], cam[1], cam[2], off['fg'][0], off['fg'][1])
    pt = Painter(camk, (F[0] - 120, F[1] - 150, F[0] + 70, F[1] + 12), emit=True)
    tip = kitsu(pt, F, KITSU_K, t, tilt=tilt, wag=wag, breath=br)
    return pt.layer(k=.5), pt.to(tip), wag


SPARK_T = [17.0 + .35 * k for k in range(4)] + [17.17 + .35 * k for k in range(4)]


def sparks(n, tip_fn):
    """Chispas que deja la cola al agitarse (escena 5): nacen en la llama, suben, derivan y se apagan en ~0,9 s."""
    t = n / FPS; out = []
    if scene_of(n) != 4: return out
    r = np.random.default_rng(31)
    for i, t0 in enumerate(SPARK_T):
        for j in range(5):
            vx, vy = r.uniform(-60, 40), r.uniform(-120, -50); life = r.uniform(.6, 1.0); ph = r.uniform(0, 6)
            age = t - t0 - j * .02
            if 0 <= age <= life:
                x0, y0 = tip_fn(t0)
                x = x0 + vx * age + 6 * math.sin(ph + age * 9); y = y0 + vy * age + 30 * age * age
                out.append((x, y, (1 - age / life) ** 1.5, r.uniform(1.6, 3.0)))
    return out


# ───────────────────────────── texto ─────────────────────────────

FONT = os.path.join(HERE, 'fonts', 'Caveat.ttf')
TXT = hx(CFG['colores']['texto'])
TEXT_POS = [(480, 290), (600, 270), (480, 300), (480, 300), (480, 290)]      # centro x y tope de cada parte


def font(px, wght=620):
    f = ImageFont.truetype(FONT, px)
    try: f.set_variation_by_axes([wght])
    except Exception: pass
    return f


class Texto:
    def __init__(s):
        s.masks = []; s.items = []
        px = CFG['tipografia']['frase_px']; F = font(px); Fs = font(CFG['tipografia']['firma_px'], 560)
        for k, sg in enumerate(SEG):
            im = Image.new('L', (W, H), 0); dr = ImageDraw.Draw(im); its = []
            cx, y = TEXT_POS[k]
            for line in sg['texto'].split('|'):
                bb = dr.textbbox((0, 0), line, font=F); w = bb[2] - bb[0]
                x = cx - w / 2 - bb[0]
                dr.text((x, y), line, font=F, fill=255)
                b2 = dr.textbbox((x, y), line, font=F); its.append((b2, f'parte {k + 1}: «{line}»'))
                y += int(px * 1.02)
            if k == len(SEG) - 1:
                bb = dr.textbbox((0, 0), CFG['AUTOR'], font=Fs); x = 860 - (bb[2] - bb[0]) - bb[0]
                yy = y + 18
                dr.text((x, yy), CFG['AUTOR'], font=Fs, fill=255)
                its.append((dr.textbbox((x, yy), CFG['AUTOR'], font=Fs), 'firma'))
            m = np.asarray(im, f32) / 255
            halo = np.clip(gaussian_filter(m, 9) * 1.6 + gaussian_filter(m, 2.5) * .9, 0, 1)
            s.masks.append((m, halo)); s.items.append(its)

    def alpha(s, n):
        k = 0
        for j, f0 in enumerate(SEG_F):
            if n >= f0: k = j
        return k, min(1.0, (n - SEG_F[k] + 1) / FADE)

    def apply(s, img, n):
        k, a = s.alpha(n); m, halo = s.masks[k]
        dk = hx('#1a1028')
        img = img * (1 - a * halo * .5)[..., None] + dk * (a * halo * .5)[..., None]
        return img * (1 - a * m)[..., None] + TXT * (a * m)[..., None], k, a

    def contrast(s, img, k):
        Lm = lum(img); worst = (99., '')
        m = s.masks[k][0]
        for bb, name in s.items[k]:
            x0, y0, x1, y1 = (int(round(v)) for v in bb)
            x0, y0 = max(x0 - 8, 0), max(y0 - 8, 0); x1, y1 = min(x1 + 8, W), min(y1 + 8, H)
            tm = m[y0:y1, x0:x1]; core = minimum_filter(tm, 3) > .95
            if not core.any(): core = tm > .9
            bgm = (maximum_filter(tm, 7) < .02) & (maximum_filter(tm, 13) > .02)
            lt, lb = Lm[y0:y1, x0:x1][core], Lm[y0:y1, x0:x1][bgm]
            if not (len(lt) and len(lb)): continue
            worst = min(worst, (cratio(np.percentile(lt, 2), np.percentile(lb, 98)), name))
        return worst


# ───────────────────────────── composición ─────────────────────────────

def shift(L, dx, dy, sc_key, cam):
    """Recorta la capa (premultiplicada, con margen) en la ventana de la cámara con desplazamiento subpíxel."""
    s, cx, cy = cam
    ox = cx * s - W / 2 - dx + PAD; oy = cy * s - H / 2 - dy + PAD
    ix, iy = int(math.floor(ox)), int(math.floor(oy)); fx, fy = ox - ix, oy - iy
    a = L[iy:iy + H + 1, ix:ix + W + 1]
    top = a[:H, :W] * (1 - fx) + a[:H, 1:W + 1] * fx
    if fy < 1e-4: return top
    bot = a[1:H + 1, :W] * (1 - fx) + a[1:H + 1, 1:W + 1] * fx
    return top * (1 - fy) + bot * fy


PAD = 48


class Film:
    def __init__(s):
        s.L = {}
        for nm in 'ABC':
            pl = placas.make_plate(nm)
            s.L[(nm, 1.0)] = {k: np.pad(v, ((PAD, PAD), (PAD, PAD), (0, 0)), mode='edge') for k, v in pl.items()}
            if nm == 'A':
                z = {}
                for k, v in pl.items():
                    ch = [np.asarray(Image.fromarray(v[..., c]).resize((round(W * 1.22), round(H * 1.22)), Image.LANCZOS))
                          for c in range(4)]
                    z[k] = np.pad(np.stack(ch, 2).astype(f32), ((PAD, PAD), (PAD, PAD), (0, 0)), mode='edge')
                s.L[(nm, 1.22)] = z
        s.glow = {}
        for nm in 'ABC':
            gx, gy, gr = placas.PLATES[nm]['sky'][1][:3]
            Y, X = np.mgrid[0:H, 0:W].astype(f32)
            s.glow[nm] = np.exp(-(((X - gx) / 1.3) ** 2 + (Y - gy) ** 2) / (2 * (gr * .7) ** 2)).astype(f32)
        s.txt = Texto()

    def frame(s, n, text=True):
        t = n / FPS
        plate, cam, off = camera(n)
        Ls = s.L[(plate, cam[0])]
        img = np.zeros((H, W, 3), f32)
        gl = glow_level(n)
        for name in ('sky', 'clouds', 'far', 'mid'):
            c = shift(Ls[name], *off[name], None, cam)
            if name == 'sky':
                g = s.glow[plate] if cam[0] == 1 else s.glow[plate]
                c = c.copy(); c[..., :3] *= (1 + .10 * gl * g)[..., None]
            img = img * (1 - c[..., 3:]) + c[..., :3]
        for P, x0, y0 in actors(n, cam, off):
            h, w = P.shape[:2]; h = min(h, H - y0); w = min(w, W - x0)
            reg = img[y0:y0 + h, x0:x0 + w]; Pp = P[:h, :w]
            img[y0:y0 + h, x0:x0 + w] = reg * (1 - Pp[..., 3:]) + Pp[..., :3]
        if 'front' in Ls:
            c = shift(Ls['front'], *off['front'], None, cam); img = img * (1 - c[..., 3:]) + c[..., :3]
        c = shift(Ls['fg'], *off['fg'], None, cam); img = img * (1 - c[..., 3:]) + c[..., :3]
        (P, x0, y0), tip, wag = kitsu_layer(n, plate, cam, off)
        h, w = P.shape[:2]; h = min(h, H - y0); w = min(w, W - x0)
        img[y0:y0 + h, x0:x0 + w] = img[y0:y0 + h, x0:x0 + w] * (1 - P[:h, :w, 3:]) + P[:h, :w, :3]
        # la llama ilumina lo que tiene cerca
        fl = 1 + .12 * math.sin(TAU * 41 * t / T) + .08 * math.sin(TAU * 67 * t / T + 1)
        Y0, X0 = max(int(tip[1]) - 260, 0), max(int(tip[0]) - 260, 0); Y1, X1 = min(int(tip[1]) + 260, H), min(int(tip[0]) + 260, W)
        yy, xx = np.mgrid[Y0:Y1, X0:X1].astype(f32)
        d2 = (xx - tip[0]) ** 2 + (yy - tip[1]) ** 2
        G = np.exp(-d2 / (2 * (70 * cam[0]) ** 2)) * fl; Gc = np.exp(-d2 / (2 * (14 * cam[0]) ** 2)) * fl
        reg = img[Y0:Y1, X0:X1]
        img[Y0:Y1, X0:X1] = reg * (1 + .55 * G[..., None] * np.array([1., .72, .38], f32)) + (.05 * G + .25 * Gc)[..., None] * hx('#ffc860')
        # chispas
        for x, y, a, rr in sparks(n, lambda tt: kitsu_tip_at(tt, plate, cam, off)):
            X0, Y0 = int(x) - 12, int(y) - 12
            if X0 < 0 or Y0 < 0 or X0 + 24 > W or Y0 + 24 > H: continue
            yy, xx = np.mgrid[Y0:Y0 + 24, X0:X0 + 24].astype(f32)
            d2 = (xx - x) ** 2 + (yy - y) ** 2
            g = (np.exp(-d2 / (2 * rr * rr)) + .25 * np.exp(-d2 / (2 * (3 * rr) ** 2))) * a
            img[Y0:Y0 + 24, X0:X0 + 24] += g[..., None] * hx('#ffd070')
        if not text: return np.clip(img, 0, 1).astype(f32), None, 0.0
        img, k, a = s.txt.apply(np.clip(img, 0, 1), n)
        return np.clip(img, 0, 1).astype(f32), k, a


def kitsu_tip_at(t, plate, cam, off):
    """Posición en pantalla de la llama en el instante t (para el nacimiento de las chispas)."""
    F = np.array(KITSU_F[plate], np.float64); K = KITSU_K
    wag = .38 * math.sin(TAU * (t - 17.0) / .7) * (sssf(16.9, 17.2, t) - sssf(18.2, 18.6, t))
    R0 = np.array([-.26, -.22]); T0 = R0 + rot(np.array([-.64, -.96]) - R0, -wag)
    p = F + K * T0 + np.array([0, -.12 * K])
    n = int(round(t * FPS)); _, _, off2 = camera(n)
    return ((p[0] - cam[1]) * cam[0] + W / 2 + off2['fg'][0], (p[1] - cam[2]) * cam[0] + H / 2 + off2['fg'][1])


# ───────────────────────────── validación y salida ─────────────────────────────

def validate_static(txt):
    errs = []; words = [w for w in CFG['FRASE'].replace('|', ' ').split() if any(c.isalnum() for c in w)]
    if CFG['tipografia']['frase_px'] < 64: errs.append('cuerpo de la frase < 64 px')
    for k, its in enumerate(txt.items):
        for (x0, y0, x1, y1), name in its:
            if y0 < SAFE_TOP or y1 > SAFE_BOTTOM or x1 > SAFE_RIGHT or x0 < 0: errs.append(f'{name} fuera de la zona segura: {(x0, y0, x1, y1)}')
    return errs, len(words)


def to8(img): return (np.clip(img, 0, 1) * 255 + .5).astype(np.uint8)


_FILM = None


def _work(n):
    img, k, a = _FILM.frame(n); b = to8(img)
    cc = _FILM.txt.contrast(img, k) if a >= 1 else None
    return n, b.tobytes(), k, a, cc, hashlib.md5(b.tobytes()).hexdigest() if n in (0, N - 1) else None


def main():
    global _FILM
    ap = argparse.ArgumentParser(); ap.add_argument('--stills', nargs='*', type=int); ap.add_argument('--jobs', type=int, default=4); a = ap.parse_args()
    film = Film(); _FILM = film
    errs, nw = validate_static(film.txt)
    if errs: sys.exit('✗ reglas de ALQUIMIA.md:\n  ' + '\n  '.join(errs))
    print(f'✓ texto: {len(SEG)} partes, {nw} palabras en total, {CFG["tipografia"]["frase_px"]} px, dentro de la zona segura', flush=True)
    if a.stills is not None:
        os.makedirs(os.path.join(BUILD, 'stills'), exist_ok=True)
        for n in a.stills:
            img, k, al = film.frame(n); p = os.path.join(BUILD, 'stills', f'f{n:03d}.png'); Image.fromarray(to8(img)).save(p)
            print(p, f'parte {k + 1} alfa {al:.3f}', ('contraste mín. %.2f (%s)' % film.txt.contrast(img, k)) if al >= 1 else '', flush=True)
        return
    out = os.path.join(BUILD, 'video.mp4')
    ff = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS),
                           '-i', '-', '-c:v', 'libx264', '-preset', 'slow', '-qp', '14', '-pix_fmt', 'yuv420p',
                           '-force_key_frames', 'expr:' + '+'.join(f'eq(n,{f})' for f in SEG_F + [END_SHOT, N - 1]),
                           '-x264-params', 'keyint=400:min-keyint=1:scenecut=0',
                           '-r', str(FPS), '-movflags', '+faststart', out], stdin=subprocess.PIPE)
    import multiprocessing as mp
    md5 = {}; cmin = (99., ''); alog = {}
    with mp.get_context('fork').Pool(a.jobs) as pool:
        for n, b, k, al, cc, h in pool.imap(_work, range(N), chunksize=1):
            if n == 0: Image.frombytes('RGB', (W, H), b).save(os.path.join(HERE, f'{CFG["SALIDA"]}_miniatura.png'))
            if h: md5[n] = h
            if cc: cmin = min(cmin, cc)
            alog[n] = (k, round(al, 4)); ff.stdin.write(b)
            if n % 30 == 0: print(f'  cuadro {n}/{N}', flush=True)
    ff.stdin.close(); ff.wait()
    if ff.returncode: sys.exit('✗ ffmpeg falló')
    trans = {}
    for k, f0 in enumerate(SEG_F):
        trans[f'parte_{k + 1}'] = {'cuadro_inicio': f0, 'segundo': f0 / FPS,
                                  'alfa': {str(n): alog[n][1] for n in range(max(f0 - 1, 0), min(f0 + FADE + 1, N))}}
    rep = {'cuadros': N, 'contraste_min': round(cmin[0], 2), 'contraste_min_en': cmin[1],
           'md5_primero': md5[0], 'md5_ultimo': md5[N - 1], 'transiciones_texto': trans}
    json.dump(rep, open(os.path.join(BUILD, 'render.json'), 'w'), indent=2, ensure_ascii=False)
    print(json.dumps({k: v for k, v in rep.items() if k != 'transiciones_texto'}, ensure_ascii=False))
    if cmin[0] < 7: sys.exit(f'✗ contraste {cmin[0]:.2f}:1 < 7:1 en {cmin[1]}')


if __name__ == '__main__':
    main()
