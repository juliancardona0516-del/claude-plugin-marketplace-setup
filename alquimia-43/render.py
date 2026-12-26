#!/usr/bin/env python3
"""Alquimia 43 · «Expectativa vs. realidad» — Watercolor Brush, 10 s (300 cuadros), loop.

Planos: A lista 0–2,1 · B carrera 2,1–3,5 · C arbolito 3,5–5 · D diciembre 5–9,95 (la aguada que vuelve a A empieza en 9,15).
Durante la aguada se pinta el plano A con τ = t − 10, así que llega al cuadro 0 sin salto. El cuadro N−1 usa φ = 0.
Uso:  python placas.py && python render.py [--stills 0 60 …] [--jobs 4]
"""
import argparse, hashlib, json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, minimum_filter, maximum_filter, uniform_filter1d
from acuarela import *
import kitsu as K, linea as LN, placas as PL

HERE = os.path.dirname(os.path.abspath(__file__)); BUILD = os.path.join(HERE, 'build')
CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8')); COL = CFG['colores']; TIP = CFG['tipografia']
W, H, FPS, T = CFG['ANCHO'], CFG['ALTO'], CFG['FPS'], float(CFG['DURACION_S']); N = int(round(T * FPS)); TAU = 2 * math.pi
SAFE = (0, 230, 918, 1536); INK, CREAM = hx(COL['tinta']), hx(COL['claro'])
S = lambda a, b, x: float(ss(a, b, x))
def lum(c): c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4); return .2126 * c[..., 0] + .7152 * c[..., 1] + .0722 * c[..., 2]


# ───────────── texto ─────────────
class Texto:
    def __init__(s):
        cg = lambda px: s.var('CormorantGaramond-VF.ttf', px, 700); cv = lambda px, w: s.var('Caveat.ttf', px, w)
        im = Image.new('L', (W, H), 0); d = ImageDraw.Draw(im); s.items = []; cx = 480
        G = CFG['GANCHO']; F = cg(TIP['gancho_px']); sp = 5; w = sum(d.textlength(c, font=F) + sp for c in G) - sp; x = cx - w / 2; x0 = x; y = 244
        for c in G: d.text((x, y), c, font=F, fill=255); x += d.textlength(c, font=F) + sp
        bb = d.textbbox((x0, y), G, font=F); s.items.append(((x0, bb[1], x - sp, bb[3]), 'gancho')); yl = (bb[1] + bb[3]) / 2
        for a, b in ((x0 - 74, x0 - 22), (x - sp + 22, x - sp + 74)): d.line([(a, yl), (b, yl)], fill=255, width=3)
        F = cv(TIP['frase_px'], 700); y = 292
        for ln in [l.strip() for l in CFG['FRASE'].split('|')]:
            bb = d.textbbox((0, 0), ln, font=F); x = cx - (bb[2] + bb[0]) / 2; d.text((x, y), ln, font=F, fill=255)
            s.items.append((d.textbbox((x, y), ln, font=F), f'«{ln}»')); y += int(TIP['frase_px'] * .98)
        F = cv(TIP['firma_px'], 600); y += 12; w = d.textlength(CFG['AUTOR'], font=F); d.text((cx + 330 - w, y), CFG['AUTOR'], font=F, fill=255)
        s.items.append((d.textbbox((cx + 330 - w, y), CFG['AUTOR'], font=F), 'firma'))
        s.m = np.asarray(im, f32) / 255; s.halo = np.clip(gaussian_filter(s.m, 16) * 1.5 + gaussian_filter(s.m, 4) * .8, 0, 1)

    @staticmethod
    def var(fn, px, w): F = ImageFont.truetype(os.path.join(HERE, 'fonts', fn), px); F.set_variation_by_axes([w]); return F

    def validate(s):
        e = []; ls = CFG['FRASE'].split('|')
        if len(CFG['FRASE'].replace('|', ' ').split()) > 20: e.append('más de 20 palabras')
        if not 3 <= len(ls) <= 4: e.append('la frase debe ir en 3–4 líneas')
        if TIP['frase_px'] < 64: e.append('frase < 64 px')
        for (a, b, c, d), nm in s.items:
            if a < SAFE[0] or b < SAFE[1] or c > SAFE[2] or d > SAFE[3]: e.append(f'{nm} fuera de la zona segura: {[round(v) for v in (a, b, c, d)]}')
        return e

    def put(s, img, dark, tint=None):
        """dark: texto de tinta sobre fondo claro (enero); si no, crema sobre fondo oscuro (diciembre)."""
        a = (s.halo * (.50 if dark else .55))[..., None]; img = img * (1 - a) + (hx('#fff8ea') if dark else hx('#171a38')) * a
        c = INK if dark else (CREAM if tint is None else CREAM * tint); m = s.m[..., None]; return img * (1 - m) + c * m

    def contrast(s, img, dark, region=None):
        L = lum(img); worst = (99., '')
        for bb, nm in s.items:
            x0, y0, x1, y1 = (int(round(v)) for v in bb); x0, y0, x1, y1 = max(x0 - 8, 0), y0 - 8, min(x1 + 8, W), y1 + 8
            t = s.m[y0:y1, x0:x1]; core = minimum_filter(t, 3) > .95
            if core.sum() < 200: core = t > .9
            bg = (maximum_filter(t, 7) < .02) & (maximum_filter(t, 13) > .02)
            if region is not None: r = region[y0:y1, x0:x1]; core = core & r; bg = bg & r
            if core.sum() < 60 or bg.sum() < 60: continue
            l = L[y0:y1, x0:x1]; a, b = (np.percentile(l[bg], 2), np.percentile(l[core], 98)) if dark else (np.percentile(l[core], 2), np.percentile(l[bg], 98))
            worst = min(worst, (float((a + .05) / (b + .05)), nm))
        return worst


# ───────────── utilidades de composición ─────────────
def crop(P, off, ox, wrap=False, blur=0):
    """Ventana de W px de una capa cuyo borde izquierdo está en ox, vista con la cámara en off (px, con subpíxel)."""
    x = off - ox; i = int(math.floor(x)); f = x - i; w = P.shape[1]
    idx = np.arange(i, i + W + 1); idx = idx % w if wrap else np.clip(idx, 0, w - 1)
    a = P[:, idx] if (wrap and (idx[0] > idx[-1])) or idx[-1] - idx[0] != W else P[:, idx[0]:idx[-1] + 1]
    a = a.astype(f32); a = a[:, :W] * (1 - f) + a[:, 1:W + 1] * f
    return uniform_filter1d(a, blur, axis=1) if blur > 1 else a


def over(A, c, y0=0):
    h = c.shape[0]; A[y0:y0 + h] = A[y0:y0 + h] * (1 - c[..., 3:]) + c[..., :3]; return A


def put(A, sh):
    k = int(sh.k); a = down(sh.A, k); c = down(sh.cov, k); x0, y0 = int(round(sh.ox)), int(round(sh.oy)); h, w = c.shape
    X0, Y0, X1, Y1 = max(x0, 0), max(y0, 0), min(x0 + w, W), min(y0 + h, H)
    if X1 > X0 and Y1 > Y0:
        q = np.s_[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0]; A[Y0:Y1, X0:X1] = A[Y0:Y1, X0:X1] * (1 - c[q][..., None]) + a[q] * 1.0
    return A


def warp(A, spr, quad, dark=0.0):
    """Pega un sprite (h×w×4: absorbancia y cobertura) en el cuadrilátero quad (sup-izq, sup-der, inf-der, inf-izq)."""
    q = np.asarray(quad, np.float64); x0, y0 = np.floor(q.min(0)).astype(int) - 1; x1, y1 = np.ceil(q.max(0)).astype(int) + 2
    X0, Y0, X1, Y1 = max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)
    if X1 - X0 < 2 or Y1 - Y0 < 2: return A
    h, w = spr.shape[:2]; src = [(0, 0), (w, 0), (w, h), (0, h)]; M = []; b = []
    for (X, Y), (u, v) in zip(q - [X0, Y0], src): M += [[X, Y, 1, 0, 0, 0, -u * X, -u * Y], [0, 0, 0, X, Y, 1, -v * X, -v * Y]]; b += [u, v]
    try: c = np.linalg.solve(np.array(M), np.array(b))
    except np.linalg.LinAlgError: return A
    out = np.stack([np.asarray(Image.fromarray(spr[..., i]).transform((X1 - X0, Y1 - Y0), Image.PERSPECTIVE, tuple(c), Image.BILINEAR), f32) for i in range(4)], 2)
    A[Y0:Y1, X0:X1] = A[Y0:Y1, X0:X1] * (1 - out[..., 3:]) + out[..., :3] + dark * out[..., 3:] * pig('#6a5a94'); return A


def dots(img, pts, color, r, amt):
    """Puntos de luz suaves (x, y, brillo, radio)."""
    for x, y, a, q in pts:
        R = int(q * r * 3) + 2; X, Y = int(x), int(y); x0, y0, x1, y1 = max(X - R, 0), max(Y - R, 0), min(X + R + 1, W), min(Y + R + 1, H)
        if x1 <= x0 or y1 <= y0 or a <= .01: continue
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(f32); g = np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * (q * r) ** 2)) * a * amt
        img[y0:y1, x0:x1] += (color - img[y0:y1, x0:x1]) * np.clip(g, 0, 1)[..., None]
    return img


LIST = (552, 902, 792, 1562); SY = 1392; ROW = 86                 # papel (x0, y0, x1, y1), altura a la que tacha, renglón
KA = (352, 1596, 118); KC = (350, 1604, 118); KD = (392, 1612, 128); SAP = (668, 1610)


def strike_state(t):
    """(renglones ya subidos, avance del tachón actual, x de la punta del lápiz)."""
    x0, x1 = LIST[0] + 26, LIST[0] + 178; done = 0; up = 0.; cur = 0.
    for i, (a, d) in enumerate(LN.STRIKES):
        if t >= a + d:
            nxt = LN.STRIKES[i + 1][0] if i + 1 < len(LN.STRIKES) else a + d + .1; done = i + 1; up = i + S(a + d + .01, max(nxt - .015, a + d + .05), t); cur = 0.
            px = x1 + (x0 - x1) * S(a + d, nxt, t); continue
        if t >= a: cur = (t - a) / d; return i, float(i), cur, x0 + (x1 - x0) * cur
    if not done: return 0, 0., 0., x0
    return done, up, 0., px


class Film:
    def __init__(s):
        s.J = dict(np.load(os.path.join(BUILD, 'enero.npz'))); s.D = dict(np.load(os.path.join(BUILD, 'diciembre.npz')))
        s.paper, s.tooth = make_paper(W, H); s.txt = Texto(); rng = np.random.default_rng(43); s.motes = rng.uniform(0, 1, (110, 5))
        s.wn = noise(H, W, 150, 9, 3) * 60 + noise(H, W, 26, 10, 2) * 16; s.pages = [s.page(m, i) for i, m in enumerate(LN.MESES)]
        s.bulbs = []
        for w in PL.WIRES:
            P = resample(catmull(w, 12), 58)
            for x, y in P[:-1]: s.bulbs.append((x, y + 13))
        s.bcol = [hx(c) for c in ('#ff4b3e', '#ffcf3a', '#3fd07a', '#4aa8ff', '#ff7ad0')]
        yy, xx = np.mgrid[0:H // 4, 0:W // 4].astype(f32); s.qy, s.qx = yy * 4 + 2, xx * 4 + 2

    def page(s, name, i):
        w, h = PL.CAL[2] - PL.CAL[0] - 20, PL.CAL[3] - PL.CAL[1] - 34; sh = Sheet(w, h, 2.0, 0, 0, 77)
        P = PL.rect(2, 2, w - 2, h - 2); wash(sh, P, '#efe6d6', .22, rough=.6, seed=i, edge=1.0, op=1.0); wash(sh, P, '#efe6d6', .02, rough=.4, seed=i + 40, op=1.0)
        hd = PL.rect(4, 4, w - 4, 112); wash(sh, hd, '#c4302c', 1.0, rough=1, seed=i + 20, edge=.6)
        im = Image.new('L', (sh.w, sh.h), 0); d = ImageDraw.Draw(im); F = Texto.var('Caveat.ttf', 216, 700); bb = d.textbbox((0, 0), name, font=F)
        d.text((sh.w / 2 - (bb[0] + bb[2]) / 2, 116 - (bb[1] + bb[3]) / 2), name, font=F, fill=255); m = np.asarray(im, f32) / 255; sh.A *= (1 - .96 * m)[..., None]
        for r in range(5):
            for c in range(7):
                q = r * 7 + c
                if q < i % 5 or q > 30 + i % 5: continue
                x, y = 18 + c * (w - 36) / 7, 128 + r * (h - 142) / 5; R = PL.rect(x + 3, y + 3, x + (w - 36) / 7 - 3, y + (h - 142) / 5 - 4)
                wash(sh, R, '#c4302c' if c == 6 else '#6a78a8', .42, rough=.6, seed=i * 40 + q, passes=1, edge=.8)
        return np.concatenate([sh.A, sh.cov[..., None]], 2).astype(f32)

    # ── enero ──
    def paisaje(s, cam, v=0.):
        A = np.zeros((H, W, 3), f32); b = lambda f: int(abs(v) * f / FPS * .45)
        for nm, f in (('cielo', .02), ('montes', .10), ('lomas', .36), ('suelo', 1.0)): over(A, crop(s.J[nm], cam * f, s.J[nm + '_o'][0], blur=b(f)))
        return A

    def frente(s, A, cam, v=0., t=0.):
        c = crop(s.J['frente'], cam * 1.7 + 6 * math.sin(TAU * 3 * t / T), 0, wrap=True, blur=max(int(abs(v) * 1.7 / FPS * .5), 5)); return over(A, c, 1300)

    def lista(s, A, t):
        x0, y0, x1, y1 = LIST; sh = Sheet(500, 860, 2.0, 520, 860, 5); cx = (x0 + x1) / 2
        stroke(sh, [(cx, y0 - 20), (cx, 1586)], 26, '#8a5a36', 1.1, profile='even', seed=1, smooth=False)
        P = [(x0, y0), (x1, y0), (x1 + 2, y1 - 24), (x1 + 34, y1 + 34), (x1 + 118, y1 + 62), (x1 + 70, y1 + 98), (x0 + 92, y1 + 74), (x0 + 6, y1 + 22), (x0 - 2, y1 - 24)]
        PL.clear(sh, P, 1.0, .6); wash(sh, P, '#f4ead6', .22, rough=1, seed=2, edge=1.1, op=1.0)
        wash(sh, [(x0 + 4, y1 - 16), (x1, y1 - 20), (x1 + 34, y1 + 34), (x0 + 60, y1 + 50)], '#7a6a9a', .22, rough=1, seed=3, soft=9, cover=False)
        done, up, cur, _ = strike_state(t); i0 = int(up) - 7
        for r in range(i0, i0 + 14):
            y = SY + (r - up) * ROW
            if not y0 + 34 < y < y1 - 6: continue
            rg = np.random.default_rng(900 + r % 9 + 9 * (r < 0) * abs(r)); w = rg.uniform(120, 172); xs = np.linspace(x0 + 58, x0 + 58 + w, 26); k = rg.uniform(.9, 1.4)
            stroke(sh, np.stack([xs, y + 7 * np.sin(np.arange(26) * k + r) * rg.uniform(.5, 1, 26)], 1), 5, '#3a3550', 1.0, profile='even', bristles=0, dry=0, seed=r + 60)
            for q in (0, 1): stroke(sh, [(x0 + 20, y - 13 + q * 24), (x0 + 42, y - 14 + q * 24)], 3.4, '#3a3550', .9, profile='even', bristles=0, dry=0, seed=q, smooth=False); stroke(sh, [(x0 + 20 + q * 23, y - 14), (x0 + 21 + q * 22, y + 12)], 3.4, '#3a3550', .9, profile='even', bristles=0, dry=0, seed=q + 5, smooth=False)
            u = 1. if r < done else (cur if r == done else 0.)
            if u > .02:
                xs = np.linspace(x0 + 14, x0 + 14 + 212 * u, max(int(18 * u), 3)); stroke(sh, np.stack([xs, y + 9 * np.sin(np.arange(len(xs)) * 2.2 + r)], 1), 10, '#d23a2c', 1.1, profile='even', bristles=2, dry=.15, seed=r + 90)
        rl = [(x0 - 26, y0 - 22), (x1 + 26, y0 - 22), (x1 + 26, y0 + 14), (x0 - 26, y0 + 14)]; PL.clear(sh, rl, 1); wash(sh, rl, '#a06a40', 1.0, rough=1.2, seed=7, edge=.8)
        for q in (x0 - 28, x1 + 28): wash(sh, ellipse_pts(q, y0 - 4, 15, 24), '#7a4a2c', 1.2, rough=1, seed=int(q))
        rx, ry = x1 + 122, y1 + 60; PL.clear(sh, ellipse_pts(rx, ry, 36, 42, .3), 1); wash(sh, ellipse_pts(rx, ry, 36, 42, .3), '#f0e2c8', .3, rough=1, seed=8, edge=1.3, op=1.0)
        a = np.linspace(0, 2.4 * TAU, 60) - up * 1.6; rr = np.linspace(4, 30, 60); stroke(sh, np.stack([rx + rr * np.cos(a), ry + rr * 1.12 * np.sin(a)], 1), 3, '#6a5a7a', .8, profile='even', bristles=0, dry=0, seed=9)
        return put(A, sh)

    def sombra(s, A, x, y, w):
        sh = Sheet(int(w * 2.6), 120, 1.0, x - w * 1.3, y - 60); wash(sh, ellipse_pts(x + w * .15, y, w, 22), '#4a5a8a', .5, rough=2, seed=3, soft=7, cover=False); return put(A, sh)

    def plano_a(s, t):
        cam = 14 * t; A = s.paisaje(cam); A = s.sombra(A, 360, 1622, 170); A = s.sombra(A, 720, 1622, 120)
        A = s.lista(A, t); ax, ay, R = KA; _, up, cur, px = strike_state(t); act = S(-.05, .1, t); lean = -.10 - .05 * (px - LIST[0]) / 180
        zig = 9 * math.sin(cur * 26) if cur else 0.; tipx = np.array([px, SY + zig])
        sh = Sheet(760, 800, 2.0, 40, 900, 11); f = K.Fig(sh, ax, ay, R, light=(-1, .7), seed=11)
        lc = lambda p: (lambda q: (q[0] * math.cos(-lean) - q[1] * math.sin(-lean), q[0] * math.sin(-lean) + q[1] * math.cos(-lean)))(((p[0] - ax) / R, (ay - p[1]) / R))
        tl = np.array(lc(tipx)); hand = tl + np.array([-1.02, -.34])
        def lapiz(c):
            v = tl - c; v = v / np.hypot(*v); e = c - v * .55; n = np.array([v[1], -v[0]]) * .07; k = tl - v * .26
            f.part([e + n, k + n, k - n, e - n], '#f2b02e', 1.0, 700, smooth=False); f.part([k + n, tl, k - n], '#e8c9a0', .7, 701, smooth=False); f.part([tl - v * .1 + n * .4, tl, tl - v * .1 - n * .4], '#d23a2c', 1.2, 702, smooth=False); f.part([e + n, e - n, e - n - v * .12, e + n - v * .12], '#e07a8a', .9, 703, smooth=False)
        f_bob = .02 * math.sin(TAU * 6 * t / T)
        K.sentado(f, t, hand, (.95, .95), lean=lean, head=-.05 + .05 * math.sin(TAU * 8 * t / T), bob=f_bob + (.05 * abs(math.sin(t * 16)) if t > .1 else 0), wag=math.sin(TAU * (12 * t / T)) * .8, face=dict(eyes='normal', ear=.35, gaze=(1, -.6)), hold=lapiz, L=.86)
        A = put(A, sh); A = s.frente(A, cam, 0, t); return s.luz_enero(A, t, cam)

    def plano_b(s, t):
        u = t - LN.CUT_B; v = 1250.; cam = 620 + v * u; A = s.paisaje(cam, v); ph = TAU * LN.GALLOP_HZ * u; x = 440 + 130 * u; y = 1500 - 34 * max(math.sin(ph + .9), 0)
        A = s.sombra(A, x - 10, 1640, 230); sh = Sheet(1080, 760, 2.0, 0, 1000, 11)
        for i in range(int(u * LN.GALLOP_HZ * 2) + 3):                          # polvo de las patas
            a = u - (i - 2) / (LN.GALLOP_HZ * 2)
            if not 0 < a < .55: continue
            q = np.random.default_rng(i); X = x - 90 - v * a * .62 + q.uniform(-20, 20); Y = 1632 - 60 * a
            for j in range(3): wash(sh, ellipse_pts(X + q.uniform(-34, 34), Y + q.uniform(-16, 12), 20 + 95 * a, 14 + 62 * a), '#b98652', 1.0 * (1 - a / .55), rough=3, seed=i * 5 + j, soft=9, edge=.35, cs=.9, op=.6)
        f = K.Fig(sh, x, y, 106, light=(-1, .7), seed=11); K.galope(f, ph, t); A = put(A, sh); A = s.frente(A, cam, v, t); return s.luz_enero(A, t, cam)

    def plano_c(s, t):
        u = t - LN.CUT_C; sl, td = LN.SLAM - LN.CUT_C, LN.TADA - LN.CUT_C; sk = 7 * math.exp(-max(u - sl, 0) * 16) * math.sin((u - sl) * 90) if u > sl else 0
        cam = 2560 + 14 * u + sk; A = s.paisaje(cam); A = s.sombra(A, 360, 1628, 170); ax, ay, R = KC; gx, gy = SAP
        pat = max([math.exp(-((t - p) / .045) ** 2) for p in LN.PATS] + [0]); up = S(td - .06, td + .16, u); rise = 1 - S(0, sl, u) ** 2 if u < sl else 0.
        sh = Sheet(860, 900, 2.0, 40, 860, 11)
        wob = math.exp(-max(u - td, 0) * 5) * math.sin((u - td) * 26) if u > td else 0.; sq = 1 - .22 * math.exp(-max(u - sl, 0) * 14) * (u >= sl) - .10 * pat + .10 * wob
        def arbolito():
            gx = SAP[0] - 118 * rise; y0 = gy - 235 * rise; h = 235 * sq * (1 + .22 * up); lx = 14 * wob + 5 * math.sin(TAU * 4 * t / T) + 20 * rise
            if rise > 0: PL.clear(sh, ellipse_pts(gx, y0 + 2, 34, 26), 1); wash(sh, ellipse_pts(gx, y0 + 2, 34, 26), '#7a4a2c', 1.1, rough=3, seed=30)
            stroke(sh, [(gx, y0), (gx + lx * .3, y0 - h * .5), (gx + lx, y0 - h)], 15, '#8a5a34', 1.1, profile='trunk', seed=31, bristles=2)
            for i in range(11):
                k = .34 + .066 * i; sg = -1 if i % 2 else 1; bx, by = gx + lx * k * k, y0 - h * k; ln = (74 - 3.2 * i) * (1 + .2 * up); an = .5 + .05 * i + .12 * wob * sg
                stroke(sh, [(bx, by), (bx + sg * ln * .5, by - ln * .5 * math.sin(an) - 6), (bx + sg * ln * math.cos(an), by - ln * math.sin(an))], 30, ['#6fae3e', '#4f9440', '#8cc24a'][i % 3], 1.05, profile='leaf', seed=40 + i, bristles=2, dry=.1)
        f = K.Fig(sh, ax, ay, R, light=(-1, .7), seed=11); hx_, hy_ = (gx - ax) / R, (ay - gy) / R
        if u < sl: lean = .06 - .36 * S(0, sl, u); c_, s_ = math.cos(-lean), math.sin(-lean); g_ = lambda dx, dy: ((lambda a, b: (a * c_ - b * s_, a * s_ + b * c_))((gx - 118 * rise - ax) / R + dx, (ay - gy + 235 * rise) / R + dy)); hn = g_(-.10, .42); hf = g_(.02, .72)
        else: hn = np.array([1.45, .62 - .30 * pat + .25]) * (1 - up) + np.array([-1.50, 2.35 + .1 * wob]) * up; hf = np.array([1.75, .70 - .30 * pat + .25]) * (1 - up) + np.array([1.62, 2.55 + .1 * wob]) * up; lean = -.30 * (1 - up) + .05 * up
        if u < sl: arbolito()
        else:
            wash(sh, [(gx - 100, gy + 14), (gx - 60, gy - 18 - 8 * up), (gx, gy - 30), (gx + 62, gy - 17), (gx + 104, gy + 14), (gx, gy + 26)], '#8a5a36', 1.0, rough=4, seed=33, edge=.7); arbolito()
        hop = .32 * math.sin(math.pi * min(max((u - td) / .30, 0), 1)); f.ay -= hop * R
        K.sentado(f, t, hn, hf, lean=lean, head=.06 * up, bob=-.05 * pat, wag=math.sin(TAU * 1.8 * u) * .9 + .3 * up, face=dict(eyes='happy' if up > .5 else 'normal', ear=.2 + .7 * up, gaze=(1, -1)), L=.86)
        rng = np.random.default_rng(77)                                                # tierra que salta
        for t0, m, v in [(LN.SLAM, 26, 1.)] + [(p, 9, .55) for p in LN.PATS]:
            for i in range(m):
                a = t - t0; an = rng.uniform(.25, math.pi - .25); sp = rng.uniform(260, 620) * v; r = rng.uniform(3, 9)
                if not 0 < a < .7: continue
                X, Y = gx + sp * math.cos(an) * a, gy - 10 - sp * math.sin(an) * a + 1150 * a * a
                if Y < gy + 40: wash(sh, ellipse_pts(X, Y, r, r * .8, n=9), '#6e4226', 1.2, rough=.8, seed=i, passes=1, op=1.0)
        A = put(A, sh); A = s.frente(A, cam, 0, t); return s.luz_enero(A, t, cam)

    def luz_enero(s, A, t, cam):
        img = s.paper * np.exp(-A); sx, sy = 175 - cam * .02, 965; dx, dy = s.qx - sx, s.qy - sy; r = np.hypot(dx, dy); an = np.arctan2(dy, dx)
        ray = (.5 + .5 * np.sin(an * 11 + TAU * t / T)) * (.6 + .4 * np.sin(an * 7 - TAU * 2 * t / T + 1)); g = np.exp(-r / 420) * (.16 + .16 * ray) + .55 * np.exp(-(r / 95) ** 2)
        g = np.asarray(Image.fromarray(g.astype(f32)).resize((W, H), Image.BILINEAR), f32); img = img + (hx('#fffdf0') - img) * np.clip(g, 0, 1)[..., None]
        P = [((a * 1180 + 60 * math.sin(TAU * (t / T * (1 + int(c * 3)) + c)) - cam * (.5 + d)) % 1180 - 50, 850 + (b * 820 - 82 * t * (1 if d > .5 else 2) / 1.0 / 1.0) % 820, .25 + .6 * abs(math.sin(TAU * (t / T * 4 + c))), .6 + 1.3 * d) for a, b, c, d, e in s.motes]
        return dots(img, P, hx('#fff6cf'), 2.6, .9)

    # ── diciembre ──
    def vuelo(s, i, t):
        """Cuadrilátero de la hoja i arrancada hace a segundos; None si sigue en la pared o ya salió."""
        a = t - LN.RIPS[i]
        if a < 0: return None
        x0, y0, x1, y1 = PL.CAL; x0 += 10; x1 -= 10; y0 += 26; y1 -= 8; w, h = x1 - x0, y1 - y0; rng = np.random.default_rng(500 + i); peel = min(a / .10, 1)
        c0 = np.array([(x0 + x1) / 2, (y0 + y1) / 2]); last = i == len(LN.RIPS) - 1
        if last:                                                                       # la de diciembre planea hasta su cabeza
            u = min(a / (LN.LAND - LN.RIPS[i]), 1); e = np.array([KD[0] + 22, KD[1] - 3.34 * KD[2]]); k = S(0, 1, u)
            c = c0 * (1 - k) + e * k + [90 * math.sin(math.pi * u), -90 * math.sin(math.pi * u)]; sc = 1 - .22 * k; rot = -.9 * math.sin(math.pi * u) + .10 * k + .04 * math.exp(-max(t - LN.LAND, 0) * 6) * math.sin(a * 30); fy = 1 - .62 * k + .25 * math.sin(u * 9) * (1 - u); fx = 1.
        else:
            if a > 1.25: return None
            dirx = [-1, .5, 1.05, -.9, .8, -1.1][i % 6] * rng.uniform(.85, 1.1); z = 1 + a * [.0, 1.9, .7, -.1, 1.6, .05][i % 6]
            c = c0 + [dirx * 1000 * a ** 1.15, -210 * a + (560 + 140 * (i % 3)) * a * a + 26 * math.sin(a * 11 + i)]; sc = z; rot = dirx * -2.0 * a + .3 * math.sin(a * 8 + i); fx = math.cos(a * (5 + i % 3)) * .75 + (.25 if i % 2 else .4); fy = 1 - .35 * abs(math.sin(a * 7 + i))
        Q = np.array([(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)]) * sc * [fx, fy]; Q[2:, 0] += 30 * peel * math.sin(a * 10 + i); R = np.array([[math.cos(rot), -math.sin(rot)], [math.sin(rot), math.cos(rot)]]); Q = Q @ R.T + c
        if not last and Q[:, 1].min() < 850: Q[:, 1] += 850 - Q[:, 1].min()              # ninguna hoja cruza la frase
        return Q, (i % 6 in (1, 4) and a > .16)

    def plano_d(s, t):
        u = t - LN.CUT_D; cam = -16 + 32 * S(0, 5, u); A = np.zeros((H, W, 3), f32); o = -PL.M
        over(A, crop(s.D['afuera'], cam * .3 , o)); over(A, crop(s.D['pared'], cam * .8, o)); wx = -cam * .8
        x0, y0, x1, y1 = PL.CAL; sh = Sheet(340, 460, 2.0, x0 - 40, y0 - 50, 6); k = sum(t >= r for r in LN.RIPS); rec = max([t - r for r in LN.RIPS if t >= r], default=9); rec = t - LN.RIPS[k - 1] if k else 9
        sw = .012 * math.exp(-rec * 6) * math.sin(rec * 40)
        wash(sh, PL.rect(x0 + 8, y0 + 12, x1 + 14, y1 + 16), '#20203c', .8, rough=2, seed=5, soft=7, cover=False)
        PL.clear(sh, PL.rect(x0, y0, x1, y1), 1); wash(sh, PL.rect(x0, y0, x1, y1), '#8a5a3a', 1.2, rough=1.2, seed=6, edge=.8); stroke(sh, [(x0 + 60, y0 + 4), ((x0 + x1) / 2, y0 - 34), (x1 - 60, y0 + 4)], 4, '#d8c090', .8, profile='even', bristles=0, dry=0, seed=7, smooth=False)
        sh.ox += wx; put(A, sh)
        def base(d=0.): return np.array([(x0 + 10, y0 + 26), (x1 - 10, y0 + 26), (x1 - 10 + 160 * sw, y1 - 8), (x0 + 10 + 160 * sw, y1 - 8)]) + [wx + d, d]
        if k < 12: warp(A, s.pages[min(k + 1, 12)], base(4)); 
        warp(A, s.pages[k], base())
        fly = [(i, s.vuelo(i, t)) for i in range(12)]; fly = [(i, *q) for i, q in fly if q is not None]
        for i, Q, near in fly:
            if not near and i != 11: warp(A, s.pages[i], Q + [wx, 0], .12)
        # Kitsu, quieto: solo mueve las pupilas y parpadea
        ax, ay, R = KD; ax -= cam * 1.1; sh = Sheet(820, 860, 2.0, 0, 900, 11); f = K.Fig(sh, ax, ay, R, light=(.4, 1), seed=11); sup = S(LN.RIPS[0], LN.RIPS[0] + .14, t); bl = any(b <= t < b + .12 for b in LN.BLINKS)
        gz = (1., .55)
        for i, a in enumerate(LN.RIPS): 
            if 0 <= t - a < .16: gz = (1., .55 - .9 * math.sin((t - a) / .16 * math.pi) * (1 if i % 2 else -.3))
        if t > LN.LAND - .3: gz = (.35 * (1 - S(LN.LAND - .3, LN.LAND, t)) + .15, 1.)
        thud = -.07 * math.exp(-max(t - LN.LAND, 0) * 9) * (t >= LN.LAND) - .05 * math.exp(-((t - LN.RIPS[0] - .05) / .05) ** 2)
        def bun(c): 
            q = f.T([(c[0] + .16, c[1] + .30)])[0]; PL.bunuelo(sh, q[0], q[1], 50, 990)
        s.tip = K.sentado(f, t, (1.22, 1.22), (1.55, .98), lean=0., head=.03 * sup, bob=.05 * sup + thud, wag=.25 * math.sin(TAU * u / 2.5), feet=False, hold=bun,
                          face=dict(eyes='wide' if sup > .4 else 'normal', ear=.25 + .75 * sup - (.9 if t >= LN.LAND else 0), gaze=gz, mouth='o' if sup > .4 else 'smile', blink=1. if bl else 0.))
        put(A, sh)
        for i, Q, near in fly:
            if i == 11: warp(A, s.pages[i], Q - [cam * 1.1, 0] * np.array(S(8.3, 9, t)), .06)
        over(A, crop(s.D['mesa'], cam * 1.5, o - 40))
        for i, Q, near in fly:
            if near and i != 11: warp(A, s.pages[i], Q + [wx * 1.5, 0], .25)
        return s.luz_diciembre(A, t, cam)

    def bulb(s, i, t): return (.35 + .65 * ss(-.2, .5, math.sin(TAU * (t * .9 - i * .21)))) * S(LN.CUT_D - .02, LN.CUT_D + .10, t - (i % 4) * .03)

    def luz_diciembre(s, A, t, cam):
        L = np.ones((H // 4, W // 4, 3), f32) * np.array([.60, .60, .80], f32); wx = -cam * .8; halo = np.zeros_like(L)
        for i, (x, y) in enumerate(s.bulbs):
            b = float(s.bulb(i, t)); d2 = (s.qx - x - wx) ** 2 + ((s.qy - y) * np.where(s.qy < y, 1.7, 1.)) ** 2; c = s.bcol[i % 5]
            L += (np.exp(-d2 / (2 * 190 ** 2)) * .16 * b)[..., None] * (.35 + .65 * c); halo += (np.exp(-d2 / (2 * 24 ** 2)) * .55 * b)[..., None] * c
        fx, fy = s.tip; fl = 1 + .08 * math.sin(TAU * 3.1 * t) + .05 * math.sin(TAU * 4.7 * t + 1); d2 = (s.qx - fx) ** 2 + (s.qy - fy) ** 2; warm = hx('#ffc070')
        L += (np.exp(-d2 / (2 * 230 ** 2)) * .75 * fl)[..., None] * warm; halo += (np.exp(-d2 / (2 * 60 ** 2)) * .38 * fl)[..., None] * warm
        L += (np.exp(-((s.qx - 620) ** 2 / (2 * 520 ** 2) + (s.qy - 1500) ** 2 / (2 * 330 ** 2))) * .42)[..., None] * hx('#ffd9a0')          # lámpara del comedor
        up = lambda a: np.stack([np.asarray(Image.fromarray(a[..., c]).resize((W, H), Image.BILINEAR), f32) for c in range(3)], 2)
        img = s.paper * np.exp(-A) * up(L); img = 1 - (1 - np.clip(img, 0, 1)) * (1 - np.clip(up(halo), 0, .9))
        for i, (x, y) in enumerate(s.bulbs):                                             # bombillos
            b = float(s.bulb(i, t)); dots(img, [(x + wx, y, 1., 1.)], s.bcol[i % 5] * (.45 + .55 * b), 7.5, 1.); dots(img, [(x + wx, y - 1, b, 1.)], hx('#fff8e0'), 3.4, .95)
            q = math.sin(TAU * (t * 1.7 + i * .37)); 
            if q > .93: dots(img, [(x + wx + 14 * math.cos(i), y + 26 + 10 * math.sin(i * 3), (q - .93) * 12, .8)], hx('#fff0c0'), 3, 1.)
        return img

    # ── cuadro ──
    def frame(s, n):
        n = n % (N - 1); t = n * T / (N - 1)
        if t < LN.CUT_D:
            img = s.plano_a(t) if t < LN.CUT_B else s.plano_b(t) if t < LN.CUT_C else s.plano_c(t)
            img = np.clip(s.txt.put(np.clip(img, 0, 1), True), 0, 1); return img, s.txt.contrast(img, True)
        tint = None if t > 5.2 else np.array([1, .97, .9], f32); d = np.clip(s.txt.put(np.clip(s.plano_d(t), 0, 1), False, tint), 0, 1).astype(f32)
        if t < LN.WIPE[0]: return d, s.txt.contrast(d, False)
        p = (t - LN.WIPE[0]) / (LN.WIPE[1] - LN.WIPE[0]); yy, xx = np.mgrid[0:H, 0:W].astype(f32); p = p * (1.25 - .25 * p)
        u = -220 + 2050 * p - (xx + .22 * (yy - 960) + s.wn + 34 * np.sin(yy / 47.))                 # distancia por detrás del frente de agua
        wet = ss(0, 10, u).astype(f32)[..., None]; r = ss(30, 430, u).astype(f32)[..., None]; j = s.plano_a(t - T)
        rim = (np.exp(-((u - 12) / 9) ** 2) * .40 + np.exp(-np.maximum(u - 12, 0) / 90) * .12) * (u > -8); pool = s.paper * np.exp(-(rim * np.clip(1 + .4 * s.tooth, .4, 2))[..., None] * pig('#6fa4d8'))
        a = np.clip(pool * (1 - r) + np.clip(j, 0, 1) * r, 0, 1); a = s.txt.put(a, True); img = np.clip(d * (1 - wet) + a * wet, 0, 1)
        return img, min(s.txt.contrast(img, False, u < -4), s.txt.contrast(img, True, u > 14))


to8 = lambda i: (np.clip(i, 0, 1) * 255 + .5).astype(np.uint8)
FILM = None
def _work(n): img, c = FILM.frame(n); b = to8(img).tobytes(); return n, b, c, hashlib.md5(b).hexdigest() if n in (0, N - 1) else None


def main():
    global FILM
    ap = argparse.ArgumentParser(); ap.add_argument('--stills', nargs='*', type=int); ap.add_argument('--jobs', type=int, default=4); a = ap.parse_args()
    FILM = Film(); e = FILM.txt.validate()
    if e: sys.exit('✗ reglas de ALQUIMIA.md:\n  ' + '\n  '.join(e))
    print('✓ texto dentro de la zona segura:', ', '.join(f'{nm} x {b[0]:.0f}–{b[2]:.0f} y {b[1]:.0f}–{b[3]:.0f}' for b, nm in FILM.txt.items), flush=True)
    if a.stills is not None:
        os.makedirs(os.path.join(BUILD, 'stills'), exist_ok=True); import multiprocessing as mp
        with mp.get_context('fork').Pool(a.jobs) as p:
            for n, b, c, _ in p.imap(_work, a.stills): Image.frombytes('RGB', (W, H), b).save(os.path.join(BUILD, 'stills', f'f{n:03d}.png')); print(n, 'contraste mín. %.2f (%s)' % c, flush=True)
        return
    ff = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-', '-c:v', 'libx264', '-preset', 'slow', '-qp', '14',
                           '-pix_fmt', 'yuv420p', '-force_key_frames', f'expr:eq(n,0)+eq(n,{N - 1})', '-x264-params', 'keyint=400:min-keyint=1:scenecut=0', '-r', str(FPS), '-movflags', '+faststart', os.path.join(BUILD, 'video.mp4')], stdin=subprocess.PIPE)
    import multiprocessing as mp
    md = {}; cm = (99., '')
    with mp.get_context('fork').Pool(a.jobs) as p:
        for n, b, c, h in p.imap(_work, range(N), chunksize=1):
            if n == 0: Image.frombytes('RGB', (W, H), b).save(os.path.join(HERE, CFG['SALIDA'] + '_miniatura.png'))
            if h: md[n] = h
            cm = min(cm, (c[0], f'{c[1]} (cuadro {n})')); ff.stdin.write(b)
            if n % 30 == 0: print(f'  cuadro {n}/{N}', flush=True)
    ff.stdin.close(); ff.wait()
    if ff.returncode: sys.exit('✗ ffmpeg falló')
    rep = dict(cuadros=N, md5_primero=md[0], md5_ultimo=md[N - 1], identicos=md[0] == md[N - 1], contraste_min=round(cm[0], 2), contraste_min_en=cm[1])
    json.dump(rep, open(os.path.join(BUILD, 'render.json'), 'w'), ensure_ascii=False); print(json.dumps(rep, ensure_ascii=False))
    if cm[0] < 7 or md[0] != md[N - 1]: sys.exit('✗ contraste < 7:1 o el último cuadro no es igual al primero')


if __name__ == '__main__': main()
