#!/usr/bin/env python3
"""Alquimia 38 · «Los que amamos…» — Watercolor Brush, poema visual de 28 s (840 cuadros).

Escenas (cuadros):  1 corredor 0–179 · 2 patio 180–329 · 3 primer plano 330–419 (lavado a sepia desde 375)
                    4 recuerdo 420–629 · 5a corredor vacío 630–719 · 5b los nietos 720–839
Texto: parte 1 desde 0 (hasta el corte de 11 s), parte 2 desde 14 s, parte 3 desde 21 s, firma desde 24,5 s; fundido 0,4 s.
Uso:  python render.py [--stills 0 200 …] [--jobs 4]
"""
import argparse, hashlib, json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, minimum_filter, maximum_filter, zoom as ndzoom

from acuarela import Sheet, down, make_paper, hx, ss, noise, f32
import escena as E
import personajes as C

HERE = os.path.dirname(os.path.abspath(__file__)); BUILD = os.path.join(HERE, 'build')
CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
W, H, FPS = CFG['ANCHO'], CFG['ALTO'], CFG['FPS']; N = int(round(CFG['DURACION_S'] * FPS)); T = N / FPS
PAD = E.PAD; TAU = 2 * math.pi
SEG = CFG['SEGMENTOS']; SEG_F = [int(round(s['desde_s'] * FPS)) for s in SEG]; SEG_END = [int(round(s['hasta_s'] * FPS)) for s in SEG]
FIRMA_F = int(round(CFG['FIRMA_DESDE_S'] * FPS))
FADE = int(round(CFG['FUNDIDO_S'] * FPS))                        # 12 cuadros
SC = [int(round(s * FPS)) for s in CFG['ESCENAS_S']]             # 0 180 330 420 630 840
CUT_5B = 720                                                     # 24 s: de la mecedora vacía a los nietos
WASH0 = 375                                                      # 12,5 s: empieza el lavado a sepia
SAFE_TOP, SAFE_BOTTOM, SAFE_RIGHT = 230, 1536, 918


def sssf(a, b, x): return float(ss(a, b, x))
def lum(rgb):
    c = np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)
    return .2126 * c[..., 0] + .7152 * c[..., 1] + .0722 * c[..., 2]
def cratio(a, b): return (max(a, b) + .05) / (min(a, b) + .05)


# ───────────────────────────── animación ─────────────────────────────

ROCK_P = 2.4                                                     # periodo de la mecedora (s): un crujido en cada extremo
def rock(t, amp=.065): return amp * math.sin(TAU * t / ROCK_P)


def eyes_at(t):
    return sssf(11.9, 12.7, t)


KID_SC, KID_Y = 430, 1600
BOY_X, GIRL_X = 235, 880


def bez(p0, p1, p2, u):
    return (1 - u) ** 2 * np.array(p0) + 2 * (1 - u) * u * np.array(p1) + u * u * np.array(p2)


# lanzamientos en la escena 2 (tiempo local τ = t − 6): (soltar, atrapar, quien lanza)
THROWS = [(.70, 1.55, 'nino'), (3.25, 4.10, 'nina')]
CATCH_T = [1.55, 4.10]


def kid_pose(who, tau):
    """Pose de cada nieto (brazo cercano/lejano, inclinación, salto, risa) en la escena 2."""
    an, af = (1.05, 1.0), (1.0, 1.05); lean = 0.0; jump = 0.0; laugh = .3; head = 0.0
    me_throw = [th for th in THROWS if th[2] == who]
    me_catch = [th for th in THROWS if th[2] != who]
    for rel, cat, _ in me_throw:                                 # lanzar por abajo: atrás → adelante-arriba
        if rel - .75 <= tau <= rel + .35:
            u = (tau - (rel - .75)) / .75
            if u <= 1:
                k = sssf(0, .55, u); k2 = sssf(.55, 1, u)
                sa = 1.05 - 1.25 * k + 2.2 * k2; el = 1.0 - .8 * k - .1 * k2
                an = af = (sa, el); lean = -.10 * k + .16 * k2
            else:
                v = (tau - rel) / .35; an = af = (2.15 - .9 * v, .1 + .7 * v); lean = .16 - .16 * v
    for rel, cat, _ in me_catch:                                 # recibir: brazos al frente → abrazar
        if cat - .65 <= tau <= cat + .8:
            u = sssf(cat - .65, cat - .15, tau); v = sssf(cat, cat + .35, tau)
            an = (1.05 + .45 * u - .4 * v, 1.0 - .8 * u + .9 * v); af = (an[0] - .05, an[1] + .05)
            lean = .06 * u - .1 * v
            jump = .05 * math.sin(math.pi * np.clip((tau - cat - .2) / .45, 0, 1)) if tau > cat + .2 else 0.0
            laugh = .3 + .7 * sssf(cat, cat + .15, tau) * (1 - sssf(cat + .9, cat + 1.4, tau))
            head = .15 * laugh
    # quien acaba de lanzar se ríe al ver la atrapada
    for rel, cat, _ in me_throw:
        if cat <= tau <= cat + 1.2:
            laugh = max(laugh, .9 * (1 - sssf(cat + .7, cat + 1.2, tau))); head = .12 * laugh
    br = .01 * math.sin(TAU * tau / 1.9 + (0 if who == 'nino' else 1.3))
    return dict(an=an, af=af, lean=lean + br, jump=jump, laugh=laugh, head=head, ln=(.03, .05), lf=(-.06, .02))


def plush_state(tau):
    """('mano', quien) o ('vuelo', posición en pantalla, giro)."""
    holder = 'nino'
    for rel, cat, who in THROWS:
        if tau < rel: return ('mano', holder)
        if tau < cat: return ('vuelo', who, (tau - rel) / (cat - rel))
        holder = 'nina' if who == 'nino' else 'nino'
    return ('mano', holder)


# columpio del recuerdo (escena 4): la madre empuja en cada vuelta hacia ella
SW_P, SW_A = 2.8, .30
def swing_ang(t):
    tau = t - 14.0; a = SW_A * (1 - .08 * sssf(0, 7, tau))
    return a * math.cos(TAU * tau / SW_P)


def swing_old_ang(t):
    """Columpio viejo: se mece solo un instante en 21,3 s y se detiene (≈ 2,5 s)."""
    tau = t - 21.3
    if tau <= 0: return 0.0
    return .20 * math.sin(TAU * tau / 1.9) * math.exp(-tau * 1.15) * sssf(0, .25, tau)


GLOW_T = 25.6
def tail_glow(t): return math.exp(-((t - GLOW_T) / .42) ** 2)


# ───────────────────────────── cámara por escena ─────────────────────────────

def scene_of(n):
    if n < SC[1]: return 1
    if n < SC[2]: return 2
    if n < SC[3]: return 3
    if n < SC[4]: return 4
    if n < CUT_5B: return 5
    return 6                                                     # 5b


HEAD_XY = None


CORR_Z, CORR_C = 1.22, (640.0, 1000.0)


def camera(n):
    """(placa, zoom, cx, cy, {capa: parallax}, centro base) — cámaras casi fijas con una deriva lenta.
    Cada capa ve la cámara en base + (cámara − base)·parallax."""
    t = n / FPS; sc = scene_of(n)
    if sc in (1, 5):
        u = (t - (0 if sc == 1 else 21)) / (6 if sc == 1 else 3)
        dx = -8 + 16 * u if sc == 1 else -4 + 8 * u
        bx, by = CORR_C
        return ('corredor_oro' if sc == 1 else 'corredor_ocaso', CORR_Z, bx + dx, by + dx * .3,
                {'patio': .35, 'corr': 1.0, 'fg': 1.8}, (bx, by))
    if sc == 3:
        u = (t - 11) / 3
        hx_, hy_ = HEAD_XY
        z = 5.3 + .35 * u; bx, by = hx_ + 13, hy_ + 58
        return ('corredor_oro', z, bx - 10 * u, by - 4 * u, {'patio': .5, 'corr': 1.0, 'fg': 1.4}, (bx, by))
    if sc in (2, 4, 6):
        t0 = {2: 6, 4: 14, 6: 24}[sc]; d = {2: 5, 4: 7, 6: 4}[sc]; u = (t - t0) / d
        dx = -7 + 14 * u
        pl = {2: 'patio_oro', 4: 'patio_ayer', 6: 'patio_ocaso'}[sc]
        return (pl, 1.0, W / 2 + dx, H / 2, {'sky': .2, 'far': .4, 'ground': .8, 'tree': .7, 'fg': 1.6}, (W / 2, H / 2))


def eff(cam, f):
    bx, by = cam[5]; return bx + (cam[2] - bx) * f, by + (cam[3] - by) * f


def scr(cam, f, x, y):
    ex, ey = eff(cam, f); z = cam[1]
    return (x - ex) * z + W / 2, (y - ey) * z + H / 2


# ───────────────────────────── texto ─────────────────────────────

FONT = os.path.join(HERE, 'fonts', 'Caveat.ttf')
TXT = hx(CFG['colores']['texto'])
TEXT_CX, TEXT_TOP = 470, 270


def font(px, wght=640):
    F = ImageFont.truetype(FONT, px)
    try: F.set_variation_by_axes([wght])
    except Exception: pass
    return F


class Texto:
    def __init__(s):
        s.masks = []; s.items = []
        px = CFG['tipografia']['frase_px']; F = font(px)
        for k, sg in enumerate(SEG):
            im = Image.new('L', (W, H), 0); dr = ImageDraw.Draw(im); its = []
            y = TEXT_TOP
            for line in sg['texto'].split('|'):
                bb = dr.textbbox((0, 0), line, font=F); w = bb[2] - bb[0]
                x = TEXT_CX - w / 2 - bb[0]
                dr.text((x, y), line, font=F, fill=255)
                its.append((dr.textbbox((x, y), line, font=F), f'parte {k + 1}: «{line}»'))
                y += int(px * .98)
            s.masks.append(s._mk(im)); s.items.append(its); s.last_y = y
        Fs = font(CFG['tipografia']['firma_px'], 560)
        im = Image.new('L', (W, H), 0); dr = ImageDraw.Draw(im)
        bb = dr.textbbox((0, 0), CFG['AUTOR'], font=Fs)
        x = 860 - (bb[2] - bb[0]) - bb[0]; yy = s.items[-1][-1][0][3] + 34
        dr.text((x, yy), CFG['AUTOR'], font=Fs, fill=255)
        s.firma = s._mk(im); s.firma_items = [(dr.textbbox((x, yy), CFG['AUTOR'], font=Fs), 'firma')]

    @staticmethod
    def _mk(im):
        m = np.asarray(im, f32) / 255
        halo = np.clip(gaussian_filter(m, 10) * 1.7 + gaussian_filter(m, 3) * 1.0, 0, 1)
        return m, halo

    def state(s, n):
        """[(máscara, halo, alfa, items)] visibles en el cuadro n."""
        out = []
        for k, (f0, f1) in enumerate(zip(SEG_F, SEG_END)):
            if f0 <= n < f1:
                out.append((k, min(1.0, (n - f0 + 1) / FADE)))
        if n >= FIRMA_F: out.append(('firma', min(1.0, (n - FIRMA_F + 1) / FADE)))
        return out

    def get(s, k): return (s.firma, s.firma_items) if k == 'firma' else (s.masks[k], s.items[k])

    def apply(s, img, n):
        dk = hx('#20142a')
        for k, a in s.state(n):
            (m, halo), _ = s.get(k)
            img = img * (1 - a * halo * .62)[..., None] + dk * (a * halo * .62)[..., None]
            img = img * (1 - a * m)[..., None] + TXT * (a * m)[..., None]
        return img

    def contrast(s, img, n):
        Lm = lum(img); worst = (99., '')
        for k, a in s.state(n):
            if a < 1: continue
            (m, _), items = s.get(k)
            for bb, name in items:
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

def crop(L, cam, fac):
    """Ventana de la cámara (zoom 1) sobre una capa con margen PAD, a 1×, con parallax. Interpolación bilineal."""
    ex, ey = eff(cam, fac)
    ox = ex - W / 2 + PAD; oy = ey - H / 2 + PAD
    ix, iy = int(math.floor(ox)), int(math.floor(oy)); fx, fy = ox - ix, oy - iy
    a = L[iy:iy + H + 1, ix:ix + W + 1]
    top = a[:H, :W] * (1 - fx) + a[:H, 1:W + 1] * fx
    bot = a[1:H + 1, :W] * (1 - fx) + a[1:H + 1, 1:W + 1] * fx
    return top * (1 - fy) + bot * fy


def zoom_crop(L2, cam, fac, blur):
    """Cámara con zoom: recorta la capa pintada a 2× y la lleva a pantalla."""
    z = cam[1]; ex, ey = eff(cam, fac)
    w2, h2 = W / z, H / z
    X0, Y0 = (ex - w2 / 2 + PAD) * 2, (ey - h2 / 2 + PAD) * 2
    im = []
    for c in range(L2.shape[2]):
        a = Image.fromarray(np.ascontiguousarray(L2[..., c]))
        a = a.transform((W, H), Image.AFFINE, (w2 * 2 / W, 0, X0, 0, h2 * 2 / H, Y0), resample=Image.BILINEAR)
        im.append(np.asarray(a, f32))
    out = np.stack(im, 2)
    return gaussian_filter(out, (blur, blur, 0)) if blur else out


def sepia(img, k=1.0):
    l = lum(img) ** (1 / 2.2)
    stops = np.array([0, .45, 1.0]); cols = np.stack([hx('#3a2616'), hx('#9a6a3e'), hx('#f4e6cc')])
    sp = np.stack([np.interp(l, stops, cols[:, c]) for c in range(3)], -1)
    return img * (1 - k) + sp * k


class Film:
    def __init__(s):
        global HEAD_XY
        s.L = {}; s.L2 = {}
        for nm in ('corredor_oro', 'corredor_ocaso', 'patio_oro', 'patio_ocaso', 'patio_ayer'):
            Z = np.load(os.path.join(BUILD, nm + '.npz'))
            keys = sorted({k.rsplit('_', 1)[0] for k in Z.files if k.endswith('_A')})
            s.L[nm] = {}
            for k in keys:
                A = Z[k + '_A'].astype(f32); c = Z[k + '_c'].astype(f32)
                s.L[nm][k] = np.concatenate([down(A, 2), down(c, 2)[..., None]], 2)
                if nm.startswith('corredor'): s.L2.setdefault(nm, {})[k] = np.concatenate([A, c[..., None]], 2)
                if k + '_lit' in Z.files: s.L2[nm]['lit'] = Z[k + '_lit'].astype(f32)[..., None]
                if k + '_lit' in Z.files: s.L[nm]['lit'] = down(Z[k + '_lit'].astype(f32), 2)
        s.paper, s.tooth = make_paper(W, H)
        x, z = E.CHAIR; s.chair_xy = E.P(x, 0, z); s.chair_sc = E.scale_at(x, z)
        HEAD_XY = (s.chair_xy[0] - .035 * s.chair_sc, s.chair_xy[1] - 1.165 * s.chair_sc)
        s.txt = Texto()
        s.shafts = {v: s._shafts(v) for v in ('oro', 'ocaso')}
        rng = np.random.default_rng(38)
        s.dust = rng.uniform(0, 1, (220, 5))                       # x, y, fase, tamaño, brillo
        s.dapple = noise(H // 4 + 40, W // 4 + 40, 18, 7, 2)

    def _shafts(s, v):
        """Máscara en pantalla del volumen de luz entre la arcada y las manchas de sol (para el polvo)."""
        im = Image.new('L', (W, H), 0); dr = ImageDraw.Draw(im)
        for p in E.light_patches(v):
            z0, z1 = p['z']
            pts = [E.P(E.XA, E.HR, z0), E.P(E.XA, E.HR, z1), E.P(E.XA, E.HB, z1), E.P(E.XA, E.HB, z0)]
            pts += [E.P(*q) for q in p['wall']] + ([E.P(*q) for q in p['floor']] if p['floor'] else [])
            P = np.array(pts)
            if (P[:, 0].max() < -200) or (P[:, 0].min() > W + 200): continue
            from scipy.spatial import ConvexHull
            try:
                hpts = P[ConvexHull(P).vertices]
            except Exception:
                continue
            dr.polygon([tuple(q) for q in hpts], fill=255)
        m = gaussian_filter(np.asarray(im, f32) / 255, 18)
        z = CORR_Z; bx, by = CORR_C
        m = Image.fromarray(m).transform((W, H), Image.AFFINE, (1 / z, 0, bx - W / (2 * z), 0, 1 / z, by - H / (2 * z)),
                                         resample=Image.BILINEAR)
        return np.asarray(m, f32)

    # ── personajes de cada escena: devuelven (sheet, capa tras la que van)
    def chars(s, n, cam):
        t = n / FPS; sc = scene_of(n); out = []
        pl, z, cx, cy, fac, base = cam
        def to_screen_fig(sh, ax, ay, scale, f=1.0, **kw):
            X, Y = scr(cam, f, ax, ay)
            return C.Fig(sh, X, Y, scale * z, **kw)
        if sc in (1, 3, 5):
            # columpio viejo en el patio, entre los pilares (lejos)
            if sc != 3:
                px_, py_ = scr(cam, .35, 230, 700)
                sh = Sheet(int(260 * z), int(420 * z), 2.0, px_ - 130 * z, py_ - 20 * z, seed=31)
                f = C.Fig(sh, px_, py_, 140 * z, light=(-1, .2), seed=31)
                C.columpio(f, (0, 0), 1.45, swing_old_ang(t), worn=True, seed=1300)
                out.append((sh, 'patio'))
            # la abuela (o la mecedora vacía)
            ax, ay = s.chair_xy
            if sc == 3:
                hx_, hy_ = HEAD_XY
                bw, bh = W, H
                sh = Sheet(W, H, 1.0, 0, 0, seed=41)
            else:
                X, Y = scr(cam, 1.0, ax, ay); q = s.chair_sc * z
                sh = Sheet(int(q * 1.75), int(q * 1.7), 2.0, X - q * .8, Y - q * 1.45, seed=41)
            ang = rock(t) if sc != 5 else 0.0
            f = to_screen_fig(sh, ax, ay, s.chair_sc, rot=ang, light=(-1, .25) if sc != 5 else (-1, .1), seed=4)
            C.mecedora(f, front=False)
            if sc != 5: C.abuela(f, t, eyes=eyes_at(t) if sc == 3 else 0.0, smile=1.0)
            C.mecedora(f, front=True)
            out.append((sh, 'corr'))
        elif sc == 2:
            tau = t - 6.0
            sh = Sheet(W, 1200, 2.0, 0, 560, seed=51)
            pv = ((640 - (cx - W / 2) * .7) / KID_SC, -(640) / KID_SC)
            f = C.Fig(sh, 0, 0, KID_SC, light=(1, -.3), seed=51)
            C.columpio(f, pv, 1.45, .012 * math.sin(TAU * t / 3.1), worn=True, seed=1300)
            st = plush_state(tau); hands = {}
            figs = {}
            for who, x0, fl in (('nino', BOY_X, -1), ('nina', GIRL_X, 1)):
                ff = C.Fig(sh, x0 - (cx - W / 2) * .8, KID_Y, KID_SC, flip=fl, light=(1, -.3), seed=60 + fl)
                pose = kid_pose(who, tau)
                hold = None
                if st[0] == 'mano' and st[1] == who:
                    def hold(wn, wf, shp, hip, ff=ff):
                        m = (wn + wf) / 2
                        C.peluche(ff, m[0] - .03, m[1] + .1, .30, worn=True, seed=900)
                r = C.persona(ff, who, pose, seed=100 if who == 'nino' else 200, hold=hold)
                hands[who] = ff.T([(r['hand_n'] + r['hand_f']) / 2])[0]
                figs[who] = ff
            if st[0] == 'vuelo':
                thrower, u = st[1], st[2]
                catcher = 'nina' if thrower == 'nino' else 'nino'
                a = hands[thrower] + [0, -40]; b = hands[catcher] + [0, -40]
                apex = ((a[0] + b[0]) / 2, min(a[1], b[1]) - 330)
                p = bez(a, apex, b, u)
                fp = C.Fig(sh, p[0], p[1], KID_SC, light=(1, -.3), seed=70)
                C.peluche(fp, 0, 0, .30, worn=True, seed=900, ang=(u * 2.2 * math.pi) * (1 if thrower == 'nino' else -1))
            out.append((sh, 'tree'))
        elif sc == 4:
            sh = Sheet(W, 1300, 2.0, 0, 560, seed=61)
            a = swing_ang(t)
            f = C.Fig(sh, 0, 0, KID_SC, light=(1, -.3), seed=61)
            pv = ((560 - (cx - W / 2) * .7) / KID_SC, -600 / KID_SC)
            Ls = 1.54
            # la madre: empuja cuando el columpio llega a ella (ángulo máximo)
            push = max(0.0, math.cos(TAU * (t - 14.0) / SW_P)) ** 6
            fm = C.Fig(sh, 975 - (cx - W / 2) * .8, KID_Y + 20, KID_SC, flip=1, light=(1, -.3), seed=62)
            C.persona(fm, 'madre', dict(an=(1.25 + .35 * push, .35 - .25 * push), af=(1.2 + .35 * push, .4 - .25 * push),
                                       lean=.08 + .1 * push, laugh=.5 + .5 * push, head=-.05 + .12 * push,
                                       ln=(.15 * push, .1), lf=(-.2, .05)), seed=300)
            tire = C.columpio(f, pv, Ls, a, worn=False, seed=1400)
            # la niña sentada en la llanta, abrazando el peluche nuevo
            tx, ty = tire
            fg = C.Fig(sh, *f.T([(tx + .02, ty + .19)])[0], KID_SC, rot=-a * .6, flip=1, light=(1, -.3), seed=63)
            lg = .6 + .4 * abs(math.sin(TAU * (t - 14) / SW_P))
            s.plush_mark = []
            def hold(wn, wf, shp, hip, ff=fg):
                s.plush_mark.append(ff.sh.cov.copy())
                C.peluche(ff, (wn[0] + wf[0]) / 2 - .03, (wn[1] + wf[1]) / 2 + .06, .28, worn=False, seed=950)
                s.plush_mark.append(ff.sh.cov.copy())
            C.persona(fg, 'hija', dict(sit=True, jump=0.0, an=(.45, 2.0), af=(.4, 2.05), lean=-.08 + .15 * a, laugh=lg,
                                       head=.14 * lg, ln=(1.45, 1.35 + .3 * a), lf=(1.4, 1.3 + .3 * a)), seed=400, hold=hold)
            s.plush_mark.append(sh.cov.copy())
            out.append((sh, 'tree'))
        elif sc == 6:
            tau = t - 24.0
            sh = Sheet(W, 1200, 2.0, 0, 560, seed=71)
            f = C.Fig(sh, 0, 0, KID_SC, light=(1, -.3), seed=71)
            pv = ((640 - (cx - W / 2) * .7) / KID_SC, -640 / KID_SC)
            C.columpio(f, pv, 1.45, 0.0, worn=True, seed=1300)
            br = .012 * math.sin(TAU * tau / 2.6)
            fb = C.Fig(sh, 500 - (cx - W / 2) * .8, KID_Y - 12, KID_SC, flip=1, light=(1, -.3), seed=72)
            C.persona(fb, 'nino', dict(an=(1.5, .35), af=(1.1, .9), lean=.12 + br, head=.1, laugh=.1), seed=100)
            fgirl = C.Fig(sh, 395 - (cx - W / 2) * .8, KID_Y, KID_SC, flip=1, light=(1, -.3), seed=73)
            tip = {}
            def hold(wn, wf, shp, hip, ff=fgirl):
                m = (wn + wf) / 2
                q = C.peluche(ff, m[0] - .03, m[1] + .07, .30, worn=True, seed=900)
                tip['p'] = ff.T([q])[0]
            C.persona(fgirl, 'nina', dict(an=(.45, 2.0), af=(.4, 2.05), lean=.04 - br, head=.08, laugh=.15), seed=200, hold=hold)
            s.tail_tip = tip.get('p')
            out.append((sh, 'tree'))
        return out

    def frame(s, n, text=True):
        t = n / FPS; sc = scene_of(n); s._n = n
        cam = s.cam = camera(n); pl, z, cx, cy, fac, base = cam
        Ls = s.L[pl]
        order = ['patio', 'corr', 'fg'] if pl.startswith('corredor') else ['sky', 'far', 'ground', 'tree', 'fg']
        chars = s.chars(n, cam)
        A = np.zeros((H, W, 3), f32)
        s.plush_vis = None
        for name in order:
            if z == 1.0:
                c = crop(Ls[name], cam, fac[name])
                if name == 'tree' and sc in (2, 4, 6):
                    c = sway(c, t, 2.2)
                if name == 'fg' and pl.startswith('corredor'):
                    c = sway(c, t + 1.3, 3.0, y0=1500, y1=1960, xmax=420)
            else:
                c = zoom_crop(s.L2[pl][name], cam, fac[name], blur=(5.0 if name != 'fg' else 9.0) if sc == 3 else 0)
                if name == 'fg' and sc != 3: c = sway(c, t + 1.3, 3.0, y0=1500, y1=1960, xmax=520)
            A = A * (1 - c[..., 3:]) + c[..., :3]
            if name == 'corr' and sc in (1, 5):
                lit = zoom_crop(s.L2[pl]['lit'], cam, 1.0, 0)[..., 0]
                A = s._dapple(A, lit, t)
            for sh, after in chars:
                if after != name: continue
                A = s._put(A, sh, cam)
        img = s.paper * np.exp(-A)
        if sc in (1, 5): img = s._dust(img, t, 'oro' if sc == 1 else 'ocaso', cam)
        if sc == 6: img = s._glow(img, t)
        # el recuerdo: lavado a sepia, luz lavada, grano de papel
        if sc == 3 and n >= WASH0:
            k = sssf(WASH0, SC[3] + 2, n)
            img = s._memory(img, k)
        if sc == 4:
            col = img.copy()
            img = s._memory(img, 1.0 - .15 * sssf(14.0, 14.6, t) * 0)
            if s.plush_vis is not None:
                v = np.clip(s.plush_vis * .85, 0, 1)[..., None]
                img = img * (1 - v) + (col * .8 + img * .2) * v
        if not text: return np.clip(img, 0, 1).astype(f32)
        return np.clip(s.txt.apply(np.clip(img, 0, 1), n), 0, 1).astype(f32)

    def _put(s, A, sh, cam):
        a = down(sh.A, int(sh.k)) if sh.k > 1 else sh.A; c = down(sh.cov, int(sh.k)) if sh.k > 1 else sh.cov
        x0, y0 = int(round(sh.ox)), int(round(sh.oy)); h, w = c.shape
        X0, Y0 = max(x0, 0), max(y0, 0); X1, Y1 = min(x0 + w, W), min(y0 + h, H)
        if X1 <= X0 or Y1 <= Y0: return A
        aa = a[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0]; cc = c[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0, None]
        A[Y0:Y1, X0:X1] = A[Y0:Y1, X0:X1] * (1 - cc) + aa
        if getattr(s, 'plush_mark', None) and len(s.plush_mark) == 3 and scene_of(int(round(s._n))) == 4:
            b0, b1, fin = s.plush_mark
            pa = np.clip((b1 - b0) / (1 - b0 + 1e-4), 0, 1); arm = np.clip((fin - b1) / (1 - b1 + 1e-4), 0, 1)
            vis = pa * (1 - arm)
            vis = down(vis, int(sh.k)) if sh.k > 1 else vis
            pv = np.zeros((H, W), f32); pv[Y0:Y1, X0:X1] = vis[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0]
            s.plush_vis = pv; s.plush_mark = None
        return A

    def _dapple(s, A, lit, t):
        """Sombras de hojas que se mueven sobre las manchas de sol."""
        ox = 20 + 6 * math.sin(TAU * t / 7.0); oy = 20 + 4 * math.sin(TAU * t / 5.3 + 1)
        d = s.dapple
        ix, iy = int(ox), int(oy)
        sm = np.asarray(Image.fromarray(d[iy:iy + H // 4, ix:ix + W // 4]).resize((W, H), Image.BILINEAR), f32)
        leaf = np.clip((sm - .15) * 2.2, 0, 1) * lit
        return A + (leaf * .35)[..., None] * C.pig('#4a4470')

    def _dust(s, img, t, v, cam):
        m = s.shafts[v]
        z = cam[1]
        out = img
        warm = hx('#fff0cc')
        yy, xx = np.mgrid[0:13, 0:13].astype(f32) - 6
        for i, (x, y, ph, sz, br) in enumerate(s.dust):
            px = (x * 1100 + 40 * math.sin(TAU * (t / 9 + ph)) + t * 6) % 1100 - 10
            py = (y * 1300 + 300 + 30 * math.sin(TAU * (t / 7 + ph * 1.7)) - t * 3) % 1300 + 300
            X, Y = int(px), int(py)
            if X < 6 or Y < 6 or X >= W - 7 or Y >= H - 7: continue
            a = m[Y, X] * (.35 + .65 * br) * (.6 + .4 * math.sin(TAU * (t * .5 + ph)))
            if a < .03: continue
            r = .9 + 1.8 * sz
            g = np.exp(-(xx ** 2 + yy ** 2) / (2 * r * r)) * a * (.8 if v == 'oro' else .45)
            reg = out[Y - 6:Y + 7, X - 6:X + 7]
            out[Y - 6:Y + 7, X - 6:X + 7] = reg + (warm - reg) * g[..., None]
        # el aire iluminado
        return out + (hx('#ffe2a8') - out) * (m * (.10 if v == 'oro' else .06))[..., None]

    def _glow(s, img, t):
        g = tail_glow(t)
        if g < .002 or s.tail_tip is None: return img
        x, y = s.tail_tip
        yy, xx = np.mgrid[0:H, 0:W].astype(f32)
        d2 = (xx - x) ** 2 + (yy - y) ** 2
        G = (np.exp(-d2 / (2 * 38 ** 2)) * .55 + np.exp(-d2 / (2 * 9 ** 2)) * .6) * g
        return img + (hx('#ffd36a') - img) * np.clip(G, 0, 1)[..., None]

    def _memory(s, img, k):
        """Recuerdo: la acuarela se aclara, se lava hacia sepia y aparece el grano del papel."""
        sp = sepia(img, .92 * k)
        l = lum(sp)[..., None] ** .5
        wash = 1 - (1 - sp) * (1 - .34 * k * np.clip((l - .25) / .5, 0, 1))
        grain = 1 + (.10 * k) * s.tooth[..., None]
        return np.clip(wash * grain, 0, 1)


def sway(c, t, amp, y0=0, y1=900, xmax=None):
    """Vaivén de hojas: cada fila de la capa se corre un poco según su altura (más arriba = más)."""
    rows = np.arange(H, dtype=f32)
    w = np.clip((y1 - rows) / (y1 - y0), 0, 1) if y1 > y0 else np.ones(H, f32)
    dx = amp * w * (np.sin(TAU * t / 4.3 + rows * .004) + .4 * np.sin(TAU * t / 2.1 + rows * .011))
    if not np.any(np.abs(dx) > .01): return c
    out = c.copy()
    xs = np.arange(W if xmax is None else xmax, dtype=f32)
    sel = np.nonzero(w > 0)[0]
    for r in sel:
        src = xs - dx[r]
        i0 = np.clip(np.floor(src).astype(int), 0, W - 1); fr = (src - np.floor(src))[:, None]
        i1 = np.clip(i0 + 1, 0, W - 1)
        out[r, :len(xs)] = c[r, i0] * (1 - fr) + c[r, i1] * fr
    return out


# ───────────────────────────── validación y salida ─────────────────────────────

def validate_static(txt):
    errs = []
    if CFG['tipografia']['frase_px'] < 64 or CFG['tipografia']['firma_px'] < 64: errs.append('cuerpo de letra < 64 px')
    for its in txt.items + [txt.firma_items]:
        for (x0, y0, x1, y1), name in its:
            if y0 < SAFE_TOP or y1 > SAFE_BOTTOM or x1 > SAFE_RIGHT or x0 < 0: errs.append(f'{name} fuera de la zona segura: {(x0, y0, x1, y1)}')
    return errs


def to8(img): return (np.clip(img, 0, 1) * 255 + .5).astype(np.uint8)


_FILM = None


def _work(n):
    _FILM._n = n
    img = _FILM.frame(n); b = to8(img)
    st = _FILM.txt.state(n)
    cc = _FILM.txt.contrast(img, n) if any(a >= 1 for _, a in st) else None
    return n, b.tobytes(), [(str(k), round(a, 4)) for k, a in st], cc, hashlib.md5(b.tobytes()).hexdigest() if n in (0, N - 1) else None


def main():
    global _FILM
    ap = argparse.ArgumentParser(); ap.add_argument('--stills', nargs='*', type=int); ap.add_argument('--jobs', type=int, default=4)
    ap.add_argument('--half', action='store_true'); a = ap.parse_args()
    film = Film(); _FILM = film
    errs = validate_static(film.txt)
    if errs: sys.exit('✗ reglas de ALQUIMIA.md:\n  ' + '\n  '.join(errs))
    print(f'✓ texto: {len(SEG)} partes + firma, {CFG["tipografia"]["frase_px"]} px / {CFG["tipografia"]["firma_px"]} px, dentro de la zona segura', flush=True)
    if a.stills is not None:
        os.makedirs(os.path.join(BUILD, 'stills'), exist_ok=True)
        for n in a.stills:
            film._n = n
            img = film.frame(n); p = os.path.join(BUILD, 'stills', f'f{n:03d}.png')
            im = Image.fromarray(to8(img)); (im.resize((540, 960), Image.LANCZOS) if a.half else im).save(p)
            st = film.txt.state(n); cc = film.txt.contrast(img, n) if any(x >= 1 for _, x in st) else None
            print(p, st, ('contraste mín. %.2f (%s)' % cc) if cc else '', flush=True)
        return
    out = os.path.join(BUILD, 'video.mp4')
    keys = sorted(set([0] + SEG_F + SC[1:-1] + [CUT_5B, FIRMA_F, N - 1]))
    ff = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS),
                           '-i', '-', '-c:v', 'libx264', '-preset', 'slow', '-qp', '14', '-pix_fmt', 'yuv420p',
                           '-force_key_frames', 'expr:' + '+'.join(f'eq(n,{f})' for f in keys),
                           '-x264-params', 'keyint=400:min-keyint=1:scenecut=0',
                           '-r', str(FPS), '-movflags', '+faststart', out], stdin=subprocess.PIPE)
    import multiprocessing as mp
    md5 = {}; cmin = (99., ''); alog = {}
    with mp.get_context('fork').Pool(a.jobs) as pool:
        for n, b, st, cc, h in pool.imap(_work, range(N), chunksize=1):
            if n == 0: Image.frombytes('RGB', (W, H), b).save(os.path.join(HERE, f'{CFG["SALIDA"]}_miniatura.png'))
            if h: md5[n] = h
            if cc: cmin = min(cmin, cc)
            alog[n] = st; ff.stdin.write(b)
            if n % 60 == 0: print(f'  cuadro {n}/{N}', flush=True)
    ff.stdin.close(); ff.wait()
    if ff.returncode: sys.exit('✗ ffmpeg falló')
    rep = {'cuadros': N, 'contraste_min': round(float(cmin[0]), 2), 'contraste_min_en': cmin[1],
           'md5_primero': md5[0], 'md5_ultimo': md5[N - 1],
           'texto_por_cuadro': {str(n): alog[n] for n in sorted(set(sum([[f - 1, f, f + FADE - 1, f + FADE] for f in SEG_F + [FIRMA_F]], [])
                                                                       + [x - 1 for x in SEG_END] + SEG_END)) if 0 <= n < N}}
    json.dump(rep, open(os.path.join(BUILD, 'render.json'), 'w'), indent=1, ensure_ascii=False)
    print(json.dumps({k: v for k, v in rep.items() if k != 'texto_por_cuadro'}, ensure_ascii=False))
    if cmin[0] < 7: sys.exit(f'✗ contraste {cmin[0]:.2f}:1 < 7:1 en {cmin[1]}')


if __name__ == '__main__':
    main()
