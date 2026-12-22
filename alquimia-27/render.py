#!/usr/bin/env python3
"""Alquimia Visual — Short 27 en estilo Watercolor Brush: «Esta noche no importa lo que hay en la mesa, sino quién
se sienta a ella.»

Un pueblo de montaña en Nochebuena, pintado en acuarela (capas de pueblo.py, en absorbancia sobre papel):
  * capas con profundidad que se mueven a distinta velocidad con una deriva de cámara cíclica: cielo (0,05) →
    montañas (0,15) → pueblo con iglesia, plaza y pesebre (0,45) → interior de la casa (0,62) → fachada con la
    ventana grande (0,70) → primer plano (farol y flor de Nochebuena, 1,2, algo desenfocado);
  * la protagonista es la mesa servida tras la ventana: seis sillas vacías que, una a una, se llenan de luz cálida
    (una luz con forma de alguien sentado); el interior pasa de frío a cálido y la luz se derrama por la fachada;
  * luz que cambia de color en el ciclo: azul de noche → oro cálido mientras se llenan las sillas → azul otra vez;
  * vida: estrellas que titilan en tres grupos, luces de colores que corren por las guirnaldas, ventanas del pueblo,
    faroles que titilan, velas, la estrella del pesebre, humo de chimenea, bancos de niebla que derivan y polvo de
    luz alrededor del farol;
  * a los 8 s una aguada color papel sube desde abajo y borra el pueblo (borde húmedo ondulado, sin tocar el texto);
    luego la escena se vuelve a pintar pincelada a pincelada (bandas que se barren a uno y otro lado) y las luces
    se encienden de a una: al final todo está como en el cuadro 0;
  * la frase está escrita desde el cuadro 0, sobre el cielo oscuro, y recibe la luz del ambiente (se entibia con
    el oro); «quién» va en oro y se aviva cuando se llena la última silla;
  * todo es cíclico: φ = (n mod (N−1)) / (N−1); el último cuadro es, bit a bit, el primero;
  * valida ALQUIMIA.md (palabras, líneas, tamaño, zona segura, contraste ≥ 7:1 en cada cuadro), codifica en H.264
    (-qp 14) y guarda la miniatura PNG del cuadro 0.
Los tiempos de los eventos (sillas, borrado, pinceladas, luces) los usa también efectos.py.
"""
import argparse, hashlib, json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, maximum_filter, minimum_filter

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
W, H, FPS, DUR = CFG['ANCHO'], CFG['ALTO'], CFG['FPS'], CFG['DURACION_S']
N = int(round(FPS * DUR)); T = float(DUR)
BUILD = os.path.join(HERE, 'build'); os.makedirs(BUILD, exist_ok=True)
SAFE_TOP, SAFE_BOTTOM, SAFE_RIGHT = 230, 1536, 918
TAU = 2 * math.pi
PAD = 70
f32 = np.float32


def hx(h):
    h = h.lstrip('#'); return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], f32)


def lum(rgb):
    c = np.asarray(rgb, np.float64); c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    return c[..., 0] * .2126 + c[..., 1] * .7152 + c[..., 2] * .0722


def cratio(a, b): return (max(a, b) + .05) / (min(a, b) + .05)
def sst(e0, e1, x): t = np.clip((np.asarray(x, np.float64) - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)
def ss(e0, e1, x): return float(sst(e0, e1, x))
def ease(u): u = min(max(u, 0.), 1.); return u * u * (3 - 2 * u)


# ═══════════════════ el reloj del ciclo (lo usa también efectos.py) ═══════════════════
CHAIR_ORDER = [2, 4, 1, 5, 0, 3]                                   # qué silla se enciende en cada turno
CHAIR_T = [1.00, 1.75, 2.50, 3.25, 4.00, 4.75]                     # cuándo (cada una tarda 0,6 s en llenarse)
CHAIR_RAMP = .6
KEY_T = 5.15                                                       # «quién» se aviva: la mesa está completa
ERASE = (8.00, 9.35)                                               # la aguada color papel sube y borra
RESET_T = 9.42                                                     # las sillas vuelven a estar vacías (ya borradas)
ERASE_TOP = 895                                                    # hasta dónde sube la aguada (el texto queda arriba)
REPAINT_END = 11.70                                                # todo vuelve a estar pintado
# pinceladas del repintado: (capa, inicio, duración, y0, y1, x0, x1, sentido)
STROKES = [
    ('cielo', 9.45, .42, 850, 1010, 0, W, +1),
    ('montanas', 9.62, .40, 850, 1040, 0, W, -1),
    ('montanas', 9.80, .40, 1040, 1210, 0, W, +1),
    ('pueblo', 9.96, .34, 830, 1010, 0, 620, +1),
    ('pueblo', 10.09, .34, 1010, 1175, 0, 620, -1),
    ('pueblo', 10.22, .34, 1175, 1345, 0, 620, +1),
    ('pueblo', 10.35, .34, 1345, 1535, 0, 620, -1),
    ('pueblo', 10.48, .34, 1535, 1730, 0, 620, +1),
    ('pueblo', 10.61, .34, 1730, 1925, 0, 620, -1),
    ('casa', 10.52, .32, 990, 1180, 540, W, -1),
    ('casa', 10.66, .32, 1180, 1420, 540, W, +1),
    ('casa', 10.80, .32, 1420, 1660, 540, W, -1),
    ('casa', 10.94, .32, 1660, 1925, 540, W, +1),
    ('primer', 11.10, .30, 1140, 1560, 0, 220, +1),
    ('primer', 11.24, .32, 1560, 1925, 0, 440, -1),
]
INT_PAINT = (10.60, 11.02)                                         # el interior: una aguada que florece desde el centro
LIGHT_POP = (11.30, 11.66)                                         # las luces se vuelven a encender, de a una
PAR = {'cielo': .05, 'montanas': .15, 'pueblo': .45, 'int': .62, 'casa': .70, 'primer': 1.2}


def xcam(t): return 14 * math.sin(TAU * t / T) + 5 * math.sin(2 * TAU * t / T + .7)


def chair_g(t):
    """Cuánto está «ocupada» cada silla (0…1), por índice de silla."""
    g = np.zeros(6, f32)
    if t >= RESET_T: return g
    for k, ci in enumerate(CHAIR_ORDER): g[ci] = ss(CHAIR_T[k], CHAIR_T[k] + CHAIR_RAMP, t)
    return g


def warmth(t):
    """La luz del ambiente: 0 = noche azul, 1 = oro cálido. Suave y cíclica (0 al principio y al final)."""
    return ss(CHAIR_T[0], CHAIR_T[-1] + .7, t) * (1 - ss(ERASE[0], ERASE[1] + .1, t))


# ═══════════════════ texto ═══════════════════
F_CAV = os.path.join(HERE, 'fonts', 'Caveat.ttf'); F_COR = os.path.join(HERE, 'fonts', 'CormorantGaramond.ttf')
TEXT_CX = 482
GANCHO_Y, FRASE_Y, LINE_DY = 250, 318, 101


def font(path, px, wght):
    F = ImageFont.truetype(path, px)
    try: F.set_variation_by_axes([wght])
    except Exception: pass
    return F


class Texto:
    def __init__(s):
        tp = CFG['tipografia']; key = CFG['PALABRA_CLAVE']
        main = Image.new('L', (W, H), 0); keyim = Image.new('L', (W, H), 0)
        dm, dk = ImageDraw.Draw(main), ImageDraw.Draw(keyim)
        s.items = []
        # gancho: versalitas espaciadas, centradas sobre la frase
        Fg = font(F_COR, tp['gancho_px'], 600); txt = CFG['GANCHO']; sp = tp['gancho_px'] * .26
        ws = [dm.textlength(ch, font=Fg) for ch in txt]; tw = sum(ws) + sp * (len(txt) - 1)
        x = TEXT_CX - tw / 2; bb_all = None
        for ch, w_ in zip(txt, ws):
            dm.text((x, GANCHO_Y), ch, font=Fg, fill=255)
            bb = dm.textbbox((x, GANCHO_Y), ch, font=Fg)
            bb_all = bb if bb_all is None else (min(bb_all[0], bb[0]), min(bb_all[1], bb[1]), max(bb_all[2], bb[2]), max(bb_all[3], bb[3]))
            x += w_ + sp
        s.items.append((bb_all, 'gancho'))
        # adornos finos a los lados del gancho
        cy = (bb_all[1] + bb_all[3]) / 2
        for sgn in (-1, 1):
            xa = (bb_all[0] - 22) if sgn < 0 else (bb_all[2] + 22); xb = xa + sgn * 70
            dm.line([(xa, cy), (xb, cy)], fill=255, width=3)
            r = 4; dm.ellipse([xb + sgn * 8 - r, cy - r, xb + sgn * 8 + r, cy + r], fill=255)
        s.orn = [(min(bb_all[0] - 22, bb_all[0] - 22 - 82), cy - 6, bb_all[0] - 16, cy + 6), (bb_all[2] + 16, cy - 6, bb_all[2] + 22 + 82, cy + 6)]
        # frase
        F = font(F_CAV, tp['frase_px'], 640); y = FRASE_Y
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
        # firma, alineada a la derecha de la frase
        Fs = font(F_CAV, tp['firma_px'], 560)
        x1 = max(b[2] for b, n in s.items[1:]) - 6
        bb = dm.textbbox((0, 0), CFG['AUTOR'], font=Fs); x = x1 - (bb[2] - bb[0]) - bb[0]; yy = s.items[-1][0][3] + 26
        dm.text((x, yy), CFG['AUTOR'], font=Fs, fill=255)
        s.items.append((dm.textbbox((x, yy), CFG['AUTOR'], font=Fs), 'firma'))
        s.m = np.asarray(main, f32) / 255; s.k = np.asarray(keyim, f32) / 255
        allm = np.maximum(s.m, s.k)
        s.all = allm
        s.halo = np.clip(gaussian_filter(allm, 11) * 1.8 + gaussian_filter(allm, 3.5) * 1.1, 0, 1)
        s.keep = np.clip(gaussian_filter((s.halo > .02).astype(f32), 6) * 1.5, 0, 1)    # zona sin humo ni estrellas
        s.c_txt0, s.c_txt1 = hx(CFG['colores']['texto']), hx('#ffe8c2')
        s.c_key0, s.c_key1 = hx('#e9b75a'), hx(CFG['colores']['clave'])
        s.c_halo = hx(CFG['colores']['halo'])

    def apply(s, img, t):
        wg = warmth(t); kk = ss(KEY_T - .2, KEY_T + .5, t) * (1 - ss(ERASE[0], ERASE[1], t))
        a = (s.halo * .66)[..., None]
        img = img * (1 - a) + s.c_halo * a
        ct = s.c_txt0 + (s.c_txt1 - s.c_txt0) * (.75 * wg)
        ck = s.c_key0 + (s.c_key1 - s.c_key0) * kk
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


# ═══════════════════ la película ═══════════════════
def shift(L, off, x0=0, w=W):
    """Ventana horizontal de una capa (columnas = x de lienzo + PAD) desde off, con interpolación lineal."""
    i = int(math.floor(off)); f = off - i
    a = L[:, i + x0:i + x0 + w + 1]
    return a[:, :w] * (1 - f) + a[:, 1:w + 1] * f


def catenary(p0, p1, sag, n):
    xs = np.linspace(p0[0], p1[0], n); u = np.linspace(0, 1, n)
    ys = p0[1] + (p1[1] - p0[1]) * u + sag * 4 * u * (1 - u)
    return list(zip(xs, ys))


BULB_COLS = ['#ff6a52', '#ffd36a', '#8ee89a', '#86c4ff']
PLAZA_STRINGS = [((-80, 1212), (100, 1250), 22), ((100, 1250), (560, 1250), 58),
                 ((-80, 1168), (300, 1190), 26), ((300, 1190), (560, 1176), 24)]


class Film:
    def __init__(s):
        Z = np.load(os.path.join(BUILD, 'capas.npz'))
        s.L = {}
        for nm in ('cielo', 'montanas', 'pueblo', 'casa', 'primer'):
            A = Z[nm + '_A'].astype(f32); c = Z[nm + '_c'].astype(f32)
            if nm == 'primer':                                        # el primer plano, algo desenfocado
                A = gaussian_filter(A, (1.3, 1.3, 0)); c = gaussian_filter(c, 1.3)
            s.L[nm] = np.concatenate([A, c[..., None]], 2)
        s.ifr, s.ica = Z['int_frio_A'].astype(f32), Z['int_calido_A'].astype(f32)
        s.icov = np.maximum(Z['int_frio_c'], Z['int_calido_c']).astype(f32)
        s.IY0, s.IY1 = 1180, 1680                                     # caja del interior (filas) y columnas de lienzo
        s.IX0, s.IX1 = 560 + PAD, 1080 + PAD
        pres = Z['presencias'][:, s.IY0:s.IY1].astype(f32)            # (6, h, CW)
        s.pres = pres
        s.stars = Z['estrellas']; s.wins = Z['ventanas']; s.chims = [tuple(c) for c in Z['chimeneas'] if c[0] < 540 or c[0] > 900]
        s.paper = s._paper()
        s.pm = s.paper.reshape(-1, 3).mean(0)
        s.txt = Texto()
        s._wires()
        rng = np.random.default_rng(27)
        s.nz = s._noise(H, W + 2, 90, 3); s.nz2 = s._noise(H, W + 2, 40, 5)
        s.star_grp = s.stars[:, 3].astype(int)
        s.motes = rng.uniform(0, 1, (38, 6))
        s.spill = s._spill()
        s.bulbs = s._bulbs()
        pops = [('pueblo', i) for i in range(len(s.wins))] + [('pueblo', 'farol1'), ('pueblo', 'farol2'), ('pueblo', 'estrella'), ('pueblo', 'pesebre'), ('primer', 'farol')]
        order = rng.permutation(len(pops) + len(s.bulbs))
        s.pop_t = {}
        allp = pops + [('b', i) for i in range(len(s.bulbs))]
        for r, j in enumerate(order):
            s.pop_t[allp[j]] = LIGHT_POP[0] + (LIGHT_POP[1] - LIGHT_POP[0] - .08) * r / max(len(allp) - 1, 1)

    # ── recursos fijos
    def _paper(self):
        sys.path.insert(0, HERE)
        import acuarela as Q
        p, _ = Q.make_paper(W, H)
        return p

    @staticmethod
    def _noise(h, w, cell, seed):
        import acuarela as Q
        return Q.noise(h, w, cell, seed, 2)

    def _wires(s):
        """Los cables de las guirnaldas, pintados en las capas del pueblo y de la casa (tinta oscura fina)."""
        import acuarela as Q
        for nm, strings in (('pueblo', PLAZA_STRINGS), ('casa', None)):
            im = Image.new('L', (W + 2 * PAD, H), 0); dr = ImageDraw.Draw(im)
            if nm == 'pueblo':
                for p0, p1, sag in strings:
                    dr.line([(x + PAD, y) for x, y in catenary(p0, p1, sag, 40)], fill=255, width=2)
            else:
                for x0 in range(570, 1150, 96):
                    dr.line([(x + PAD, y) for x, y in catenary((x0, 1118), (x0 + 96, 1118), 16, 16)], fill=255, width=2)
            m = gaussian_filter(np.asarray(im, f32) / 255, .6)
            s.L[nm][..., :3] += (m * 1.1)[..., None] * Q.pig('#1e1a26')
            s.L[nm][..., 3] = np.maximum(s.L[nm][..., 3], m * .9)

    def _bulbs(s):
        """(capa, x, y, color, fase, ciclos) de cada foco de las guirnaldas."""
        out = []
        for si, (p0, p1, sag) in enumerate(PLAZA_STRINGS):
            L = math.hypot(p1[0] - p0[0], p1[1] - p0[1]); n = int(L / 24)
            pts = catenary(p0, p1, sag, n + 1)
            for j, (x, y) in enumerate(pts[1:-1] if si else pts[1:-1]):
                out.append(('pueblo', x, y + 4, (j + si) % 4, j * .9 + si, 12 if si % 2 == 0 else 8))
        for k, x0 in enumerate(range(570, 1150, 96)):
            pts = catenary((x0, 1118), (x0 + 96, 1118), 16, 5)
            for j, (x, y) in enumerate(pts[1:]):
                out.append(('casa', x, y + 5, (j + k) % 4, (j + 4 * k) * .9, 10))
        return out

    def _spill(s):
        """Dónde cae la luz que sale de la ventana (en coordenadas de la capa de la casa)."""
        Y, X = np.mgrid[0:H, 0:W + 2 * PAD].astype(f32); X -= PAD
        cx, cy = 815, 1430
        r = np.sqrt(((X - cx) / 1.0) ** 2 + ((Y - cy) / 1.15) ** 2)
        m = np.exp(-np.maximum(r - 200, 0) / 120) * .8
        m *= np.clip((X - 548) / 12, 0, 1)                            # solo la fachada
        return m.astype(f32)

    # ── luces (en absorbancia: se acercan a la absorbancia de la luz)
    def AL(s, col):
        return (-np.log(np.clip(hx(col) / s.pm, 1e-3, 3))).astype(f32)

    def splat(s, A, x, y, sig, amp, AL, sx=1.0):
        if amp <= .002: return
        r = int(3 * sig * max(sx, 1)) + 1; X0, X1 = int(x) - r, int(x) + r + 1; Y0, Y1 = int(y) - r, int(y) + r + 1
        cx0, cy0 = max(X0, 0), max(Y0, 0); cx1, cy1 = min(X1, W), min(Y1, H)
        if cx1 <= cx0 or cy1 <= cy0: return
        yy, xx = np.mgrid[cy0:cy1, cx0:cx1].astype(f32)
        g = np.exp(-(((xx - x) / sx) ** 2 + (yy - y) ** 2) / (2 * sig * sig)) * amp
        g = np.clip(g, 0, 1)[..., None]
        A[cy0:cy1, cx0:cx1] = A[cy0:cy1, cx0:cx1] * (1 - g) + AL * g

    def glow(s, A, x, y, core, halo, amp, col, hamp=.45):
        al = s.AL(col)
        s.splat(A, x, y, halo, amp * hamp, al * .55 + .2)            # halo: aclara y entibia el aire
        s.splat(A, x, y, core, amp, al)

    # ── visibilidad: borrado y repintado
    def vis_maps(s, t):
        """{capa: máscara (H×W) o None = visible}, E (aguada que borra) y el borde húmedo."""
        if t < ERASE[0] or t >= REPAINT_END: return {}, None, None
        xs = np.arange(W, dtype=f32)
        u = ease((t - ERASE[0]) / (ERASE[1] - ERASE[0]))
        base = 1990 - (1990 - ERASE_TOP) * u
        wave = 16 * np.sin(xs / 85 + 2.3 * min(t, ERASE[1])) + 10 * np.sin(xs / 37 + 1.1) + 14 * s.nz[ERASE_TOP, :W] * 2
        ye = base + wave * (.4 + .6 * u)
        yy = np.arange(H, dtype=f32)[:, None]
        E = (np.clip((yy - ye[None, :]) / 14 + .5, 0, 1) * (1 - ss(REPAINT_END - .3, REPAINT_END, t))).astype(f32)
        edge = np.exp(-((yy - ye[None, :]) / 5.0) ** 2).astype(f32) * (1 - ss(ERASE[1] - .05, ERASE[1] + .3, t) * 0)
        vis = {}
        for nm in ('cielo', 'montanas', 'pueblo', 'int', 'casa', 'primer'):
            R = s.reveal(nm, t)
            vis[nm] = 1 - E * (1 - R) if R is not None else 1 - E
        return vis, E, edge

    def reveal(s, nm, t):
        if t < STROKES[0][1]: return None
        R = np.zeros((H, W), f32)
        if nm == 'int':
            if t < INT_PAINT[0]: return R
            u = ease((t - INT_PAINT[0]) / (INT_PAINT[1] - INT_PAINT[0]))
            yy, xx = np.mgrid[0:H, 0:W].astype(f32)
            r = np.sqrt((xx - 815) ** 2 + ((yy - 1430) * 1.1) ** 2) + 30 * s.nz2[:, :W]
            return np.clip((u * 380 - r) / 30, 0, 1).astype(f32)
        for (ln, t0, du, y0, y1, x0, x1, d) in STROKES:
            if ln != nm or t < t0: continue
            p = ease((t - t0) / du)
            ys = slice(max(int(y0) - 30, 0), min(int(y1) + 30, H))
            yy = np.arange(ys.start, ys.stop, dtype=f32)[:, None]
            yj = yy + 16 * s.nz2[ys, :W]
            band = np.clip((yj - y0) / 10 + .5, 0, 1) * np.clip((y1 - yj) / 10 + .5, 0, 1)
            if y0 <= 860: band = np.clip((y1 - yj) / 10 + .5, 0, 1) * np.clip((yj - y0 + 200) / 10, 0, 1)
            if y1 >= 1920: band = np.clip((yj - y0) / 10 + .5, 0, 1)
            xs = np.arange(W, dtype=f32)[None, :]
            xd = (xs - x0) if d > 0 else (x1 - xs)
            front = -60 + (x1 - x0 + 140) * p
            m = np.clip((front - xd + 26 * s.nz[ys, :W]) / 28, 0, 1)
            jx = 34 * s.nz2[ys, :W]
            m = m * np.clip((x1 + 50 - xs + jx) / 20, 0, 1) * np.clip((xs - x0 + 50 + jx) / 20, 0, 1)
            R[ys] = np.maximum(R[ys], band * m)
        return R

    @staticmethod
    def at(m, x, y):
        if m is None: return 1.
        xi, yi = int(min(max(x, 0), W - 1)), int(min(max(y, 0), H - 1)); return float(m[yi, xi])

    def lgate(s, vis, nm, key, x, y, t):
        """Factor de una luz: visible si su capa lo está; tras el borrado se vuelve a encender en su turno."""
        g = s.at(vis.get(nm), x, y)
        if ERASE[0] <= t < REPAINT_END and t >= STROKES[0][1]:
            g *= ss(s.pop_t.get(key, LIGHT_POP[0]), s.pop_t.get(key, LIGHT_POP[0]) + .1, t)
        return g

    # ── niebla y humo
    def fog(s, t, y0, y1, amp, seed):
        h, w = H // 8, W // 8 + 1
        ys = np.linspace(0, H, h, dtype=f32)[:, None]; xs = np.linspace(0, W, w, dtype=f32)[None, :]
        rng = np.random.default_rng(seed); f = np.zeros((h, w), f32)
        for k in range(5):
            kx = rng.uniform(1.2, 3.5) * (k + 1) * .6; m = int(rng.choice([1, -1, 2, -2])); ph = rng.uniform(0, TAU); q = rng.uniform(.004, .012)
            f += np.sin(TAU * (kx * xs / W) - TAU * m * t / T + ph + ys * q) / (k + 1)
        f = np.clip(.5 + .45 * f, 0, 1) ** 1.6
        prof = sst(y0 - 60, y0 + 40, ys) * (1 - sst(y1 - 60, y1 + 50, ys))
        f = (f * prof * amp).astype(f32)
        return np.asarray(Image.fromarray(f).resize((W + 8, H), Image.BILINEAR), f32)[:, :W]

    def smoke(s, A, t, cx, cy, vis_m, keep, seed, rise=70, life=3.0, P=.4, drift=22):
        al = s.AL('#a9a8c6')
        rng = np.random.default_rng(seed); ph = rng.uniform(0, TAU, 64)
        n = int(round(T / P))
        for j in range(n):
            age = (t - j * P - seed * .13) % T
            if age >= life: continue
            u = age / life
            x = cx + drift * age + 10 * math.sin(TAU * age / 1.6 + ph[j])
            y = cy - rise * age - 8 * u * u * 60
            sig = 7 + 26 * u
            amp = .40 * math.sin(math.pi * min(u * 1.6, 1.0)) ** 1.2 * (1 - u) ** .8
            amp *= s.at(vis_m, cx, cy + 6) * (1 - s.at(keep, x, y))
            s.splat(A, x, y, sig, amp, al, sx=1.25)

    # ── un cuadro
    def frame(s, phi):
        t = phi * T; xc = xcam(t)
        vis, E, edge = s.vis_maps(t)
        wg = warmth(t); g = chair_g(t); fill = float(g.mean())
        A = np.zeros((H, W, 3), f32)
        if E is not None:                                              # la aguada color papel: una mancha leve
            A += (E * (.05 + .03 * s.nz2[:, :W]))[..., None] * np.array([.10, .14, .22], f32)

        def comp(nm, Lx):
            nonlocal A
            v = vis.get(nm)
            c = Lx[..., 3:] if v is None else Lx[..., 3:] * v[..., None]
            a = Lx[..., :3] if v is None else Lx[..., :3] * v[..., None]
            A = A * (1 - c) + a

        # 1 · cielo y estrellas
        comp('cielo', shift(s.L['cielo'], PAD + xc * PAR['cielo']))
        hor = sst(760, 980, np.arange(H, dtype=f32))[:, None] * (1 - sst(990, 1120, np.arange(H, dtype=f32)))[:, None]
        hv = hor * (.10 + .22 * wg)
        if vis.get('cielo') is not None: hv = hv * vis['cielo']
        A -= hv[..., None] * np.array([.5, .3, -.05], f32) * .5                         # resplandor del pueblo
        sal = s.AL('#fff4dc')
        for i, (x, y, sz, grp, ph) in enumerate(s.stars):
            X = x - xc * PAR['cielo']
            if X < -4 or X > W + 4: continue
            per = (3, 4, 5)[int(grp)]
            tw = .55 + .45 * math.cos(TAU * per * t / T + ph)
            amp = (.55 + .45 * min(sz / 2.6, 1)) * tw * (1 - s.at(s.txt.keep, X, y)) * s.at(vis.get('cielo'), X, y)
            s.splat(A, X, y, .7 + .6 * sz, amp, sal)
            if sz > 1.9: s.splat(A, X, y, 3.0 * sz, amp * .22, sal * .5 + .15)
        # 2 · montañas y niebla lejana
        comp('montanas', shift(s.L['montanas'], PAD + xc * PAR['montanas']))
        afog = s.AL('#c9c6de')
        f1 = s.fog(t, 960, 1110, .55, 1)
        if vis.get('montanas') is not None: f1 = f1 * vis['montanas']
        A = A * (1 - f1[..., None]) + afog * f1[..., None]
        # 3 · pueblo, sus luces, la niebla de la plaza
        op = PAD + xc * PAR['pueblo']; dxp = -xc * PAR['pueblo']
        comp('pueblo', shift(s.L['pueblo'], op))
        vp = vis.get('pueblo')
        for i, (x, y, ww, hh) in enumerate(s.wins):
            k = s.lgate(vis, 'pueblo', ('pueblo', i), x + dxp, y, t)
            fl = .82 + .1 * math.sin(TAU * (7 + i % 5) * t / T + i) + .06 * math.sin(TAU * (19 + i % 7) * t / T + 2 * i)
            s.glow(A, x + dxp, y, ww * .32, ww * 1.6, .8 * k * fl, '#ffd27a', hamp=.35)
        for key, (x, y) in (('farol1', (100, 1240)), ('farol2', (560, 1240))):
            k = s.lgate(vis, 'pueblo', ('pueblo', key), x + dxp, y, t)
            fl = .86 + .07 * math.sin(TAU * 23 * t / T + x) + .05 * math.sin(TAU * 41 * t / T + 2 * x) + .03 * math.sin(TAU * 67 * t / T)
            s.glow(A, x + dxp, y, 6, 46, .95 * k * fl, '#ffe2a0', hamp=.5)
            s.splat(A, x + dxp, 1338, 22, .30 * k * fl, s.AL('#e8c890') * .6 + .25, sx=3.2)      # charco de luz en la plaza
        # la estrella del pesebre
        k = s.lgate(vis, 'pueblo', ('pueblo', 'estrella'), 340 + dxp, 1318, t)
        br = (.85 + .15 * math.sin(TAU * 2 * t / T)) * k
        s.glow(A, 340 + dxp, 1318, 4, 30, br, '#fff0b8', hamp=.6)
        s.splat(A, 340 + dxp, 1318, 1.8, br * .9, s.AL('#fff6d0'), sx=6)
        s._vbar(A, 340 + dxp, 1318, 12, br * .85)
        kp = s.lgate(vis, 'pueblo', ('pueblo', 'pesebre'), 340 + dxp, 1462, t)                   # la luz del pesebre
        s.glow(A, 340 + dxp, 1462, 9, 46, .75 * kp * (.9 + .1 * math.sin(TAU * 3 * t / T)), '#ffd88a', hamp=.6)
        for bi, (ln, x, y, ci, ph, cyc) in enumerate(s.bulbs):
            if ln != 'pueblo': continue
            k = s.lgate(vis, 'pueblo', ('b', bi), x + dxp, y, t)
            b = .35 + .65 * (.5 + .5 * math.cos(TAU * cyc * t / T - ph)) ** 2
            s.glow(A, x + dxp, y, 3.0, 13, .95 * b * k, BULB_COLS[ci], hamp=.6)
        for (cx, cy) in s.chims:
            if cx < 540: s.smoke(A, t, cx + dxp, cy, vp, s.txt.keep, int(cx) % 7 + 1, rise=55, life=2.6, drift=16)
        f2 = s.fog(t, 1300, 1440, .26, 2)
        if vp is not None: f2 = f2 * vp
        A = A * (1 - f2[..., None]) + afog * f2[..., None]
        # 4 · el interior: de frío a cálido, silla a silla
        oi = PAD + xc * PAR['int']
        y0, y1 = s.IY0, s.IY1
        ifr = shift(s.ifr[y0:y1], oi, 560, 520); ica = shift(s.ica[y0:y1], oi, 560, 520)
        icv = shift(s.icov[y0:y1][..., None], oi, 560, 520)
        pr = shift(np.moveaxis(s.pres, 0, -1), oi, 560, 520)            # (h, 520, 6)
        P = (pr * g[None, None, :]).sum(-1)
        mix = np.clip(.06 + .9 * fill + P * .8, 0, 1)[..., None]
        Ai = ifr + (ica - ifr) * mix
        hP = np.clip(P, 0, 1) * .8
        Ai = Ai * (1 - hP[..., None]) + s.AL('#fff7e4') * hP[..., None]   # quien se sienta es luz
        vi = vis.get('int')
        if vi is not None: icv = icv * vi[y0:y1, 560:, None]; Ai = Ai * vi[y0:y1, 560:, None]
        sub = A[y0:y1, 560:]
        A[y0:y1, 560:] = sub * (1 - icv) + Ai
        # velas
        for j, (cx, cy) in enumerate([(750, 1475), (805, 1475), (865, 1475)]):
            X = cx - xc * PAR['int']; kv = s.at(vi, X, cy)
            fl = .8 + .1 * math.sin(TAU * (29 + 7 * j) * t / T + j) + .08 * math.sin(TAU * (53 + 5 * j) * t / T + 3 * j)
            s.glow(A, X, cy, 2.4, 16, .95 * kv * fl * (.75 + .25 * fill), '#ffd98a', hamp=.55)
            s.splat(A, X, cy - 2, 1.4, .95 * kv, s.AL('#fff8e0'), sx=.7)
        # 5 · la casa: fachada, luz de la ventana, guirnalda del alero, humo
        oc = PAD + xc * PAR['casa']; dxc = -xc * PAR['casa']
        Lc = shift(s.L['casa'], oc)
        comp('casa', Lc)
        sp = shift(s.spill[..., None], oc)[..., 0] * (.18 + .7 * fill)
        if vis.get('casa') is not None: sp = sp * vis['casa']
        sp = sp * Lc[..., 3]
        warmA = s.AL('#ffcf86')
        A = A * (1 - sp[..., None] * .55) + (A * .35 + warmA) * (sp[..., None] * .55)
        for bi, (ln, x, y, ci, ph, cyc) in enumerate(s.bulbs):
            if ln != 'casa': continue
            k = s.lgate(vis, 'casa', ('b', bi), x + dxc, y, t)
            b = .35 + .65 * (.5 + .5 * math.cos(TAU * cyc * t / T - ph)) ** 2
            s.glow(A, x + dxc, y, 3.2, 14, .95 * b * k, BULB_COLS[ci], hamp=.6)
        s.smoke(A, t, 960 + dxc, 1004, vis.get('casa'), s.txt.keep, 3, rise=62, life=2.9, drift=20)
        # 6 · primer plano: farol y flor
        op1 = PAD + xc * PAR['primer']; dx1 = -xc * PAR['primer']
        Lp = shift(s.L['primer'], op1)
        Lp = s._sway(Lp, t)
        comp('primer', Lp)
        k = s.lgate(vis, 'primer', ('primer', 'farol'), 92 + dx1, 1226, t)
        fl = .86 + .07 * math.sin(TAU * 17 * t / T) + .05 * math.sin(TAU * 31 * t / T + 1) + .03 * math.sin(TAU * 59 * t / T + 2)
        s.glow(A, 92 + dx1, 1226, 13, 80, .9 * k * fl, '#ffe0a0', hamp=.5)
        f3 = s.fog(t, 1760, 1990, .22, 3)
        if vis.get('primer') is not None: f3 = f3 * vis['primer']
        A = A * (1 - f3[..., None]) + afog * f3[..., None]
        # el borde húmedo de la aguada que borra
        if edge is not None:
            ke = 1.0 if t < STROKES[0][1] else 1 - ss(STROKES[0][1], STROKES[0][1] + .3, t)
            A += (edge * .45 * ke)[..., None] * np.array([.18, .22, .30], f32)
        img = s.paper * np.exp(-A)
        # polvo de luz alrededor del farol y de la ventana
        img = s._motes(img, t, vis, xc)
        # la luz del ambiente: azul de noche ↔ oro cálido
        cool, warm = np.array([.97, .985, 1.04], f32), np.array([1.05, 1.0, .9], f32)
        img = img * (cool + (warm - cool) * wg)
        img = np.clip(img, 0, 1)
        return np.clip(s.txt.apply(img, t), 0, 1).astype(f32)

    def _vbar(s, A, x, y, L, amp):
        al = s.AL('#fff6d0')
        for d in (-1, 1):
            for k in range(1, L):
                s.splat(A, x, y + d * k, 1.1, amp * (1 - k / L) ** 1.5, al)

    def _sway(s, Lp, t):
        """Las brácteas de la flor se mecen apenas (las filas de arriba más que las de abajo)."""
        y0, y1 = 1560, 1800
        rows = np.arange(y0, y1, dtype=f32)
        w = np.clip((y1 - rows) / (y1 - y0), 0, 1)
        dx = 2.2 * w * np.sin(TAU * 3 * t / T + rows * .01) + .8 * w * np.sin(TAU * 5 * t / T + rows * .02)
        out = Lp.copy(); xs = np.arange(0, 440, dtype=f32)
        for r, d in zip(range(y0, y1), dx):
            src = xs - d; i0 = np.clip(np.floor(src).astype(int), 0, W - 2); fr = (src - np.floor(src))[:, None]
            out[r, :440] = Lp[r, i0] * (1 - fr) + Lp[r, i0 + 1] * fr
        return out

    def _motes(s, img, t, vis, xc):
        warm = hx('#ffe6b0')
        yy, xx = np.mgrid[0:11, 0:11].astype(f32) - 5
        for i, (a, b, c, d, e, f) in enumerate(s.motes):
            if i < 22: cx, cy, rx, ry, par, nm = 92 - xc * 1.2, 1240, 120, 150, 1.2, 'primer'
            else: cx, cy, rx, ry, par, nm = 815 - xc * .7, 1680, 220, 160, .7, 'casa'
            p, q = 1 + int(a * 2), 1 + int(b * 3)
            x = cx + rx * math.sin(TAU * p * t / T + c * TAU) * (.4 + .6 * d)
            y = cy + ry * math.sin(TAU * q * t / T + e * TAU) * (.4 + .6 * f) - 20
            X, Y = int(x), int(y)
            if X < 6 or Y < 6 or X >= W - 6 or Y >= H - 6: continue
            al = (.25 + .45 * (.5 + .5 * math.sin(TAU * (3 + i % 4) * t / T + i))) * s.at(vis.get(nm), X, Y) * (1 - s.at(s.txt.keep, X, Y))
            if al < .02: continue
            r = .8 + 1.2 * d
            gg = (np.exp(-(xx ** 2 + yy ** 2) / (2 * r * r)) * al)[..., None]
            reg = img[Y - 5:Y + 6, X - 5:X + 6]
            img[Y - 5:Y + 6, X - 5:X + 6] = reg + (warm - reg) * gg
        return img

    def contrast_check(s, img): return s.txt.contrast(img)


# ═══════════════════ validación y salida ═══════════════════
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
    return n, b.tobytes(), _FILM.contrast_check(img), hashlib.md5(b.tobytes()).hexdigest() if n in (0, N - 1) else None


def main():
    global _FILM
    ap = argparse.ArgumentParser(); ap.add_argument('--stills', nargs='*', type=float); ap.add_argument('--jobs', type=int, default=4)
    a = ap.parse_args()
    film = Film(); _FILM = film
    errs, nw, nl = validate(film.txt)
    if errs: sys.exit('✗ reglas de ALQUIMIA.md:\n  ' + '\n  '.join(errs))
    print(f'✓ texto: {nw} palabras en {nl} líneas, {CFG["tipografia"]["frase_px"]} px, dentro de la zona segura', flush=True)
    for bb, nm in film.txt.items: print(f'    {nm}: {tuple(int(v) for v in bb)}')
    if a.stills is not None:
        os.makedirs(os.path.join(BUILD, 'stills'), exist_ok=True)
        for t in a.stills:
            img = film.frame(t / T); p = os.path.join(BUILD, 'stills', f't{t:05.2f}.png')
            Image.fromarray(to8(img)).save(p)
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
            cmin = min(cmin, (cc[0], f'{cc[1]} (cuadro {n})'))
            ff.stdin.write(b)
            if n % 60 == 0: print(f'  cuadro {n}/{N}', flush=True)
    ff.stdin.close(); ff.wait()
    if ff.returncode: sys.exit('✗ ffmpeg falló')
    rep = {'cuadros': N, 'md5_primero': md5[0], 'md5_ultimo': md5[N - 1], 'identicos': md5[0] == md5[N - 1],
           'contraste_min': round(float(cmin[0]), 2), 'contraste_min_en': cmin[1]}
    json.dump(rep, open(os.path.join(BUILD, 'render.json'), 'w'), indent=2, ensure_ascii=False)
    print(json.dumps(rep, ensure_ascii=False))
    if cmin[0] < 7: sys.exit(f'✗ contraste {cmin[0]:.2f}:1 < 7:1 en {cmin[1]}')
    if md5[0] != md5[N - 1]: sys.exit('✗ el primer y el último cuadro no son idénticos')


if __name__ == '__main__':
    main()
