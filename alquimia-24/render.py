#!/usr/bin/env python3
"""Alquimia Visual — renderizador en estilo Chalkboard (una pizarra de verdad, recién borrada, en la que la tiza
escribe sola, trazo a trazo, en el orden de la mano).

Lee config.json y:
  * valida las reglas de ALQUIMIA.md (palabras, líneas, tamaño, zona segura, contraste ≥ 7:1 en cada cuadro);
  * la frase está escrita en la pizarra con tiza blanca, letra de una sola línea (EMS Delight, OFL) dibujada trazo a
    trazo por el motor de tiza; «entendimiento», las dos veces, en la tiza de acento (amarilla): es lo que la escena
    sigue (las letras que se vuelven estrellas);
  * METAFORA "letras-que-suben-a-constelacion-y-monedas-de-polvo" (protagonista: un lugar y sus objetos; ALQUIMIA.md
    §9): la celda de Sor Juana dibujada en tiza: libros, una vela, una ventana con luna y nubes que pasan, un papel con
    tintero y pluma. La pluma escribe sola; cada palabra, ya escrita, sube del papel y se vuelve una estrella; las
    estrellas se unen en una constelación. Las monedas de la mesa se deshacen en polvo de tiza, que el aire saca por
    la ventana. Un borrador de fieltro pasa una sola vez y borra las estrellas; la tiza vuelve a dibujar las monedas
    y el ciclo empieza otra vez;
  * capas con profundidad: las nubes, lentas, detrás de la ventana; las palabras que suben y el polvo que se va,
    a media velocidad; la pluma y el borrador, delante; la luz de la sala pasa de la luna (fría) a la vela (cálida)
    y vuelve;
  * todo es cíclico: φ = (n mod (N-1)) / (N-1); el último cuadro es, bit a bit, el primero;
  * codifica en H.264 (-qp 14) y guarda la miniatura PNG del cuadro 0.
El relato corre en τ = (t + TAU0) mod T; EVENTOS da los tiempos en segundos del vídeo: efectos.py los lee de aquí.
"""
import argparse, hashlib, html, json, math, os, re, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter, maximum_filter, minimum_filter

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
W, H, FPS, DUR = CFG['ANCHO'], CFG['ALTO'], CFG['FPS'], CFG['DURACION_S']
N = int(round(FPS * DUR))
SS = 2
BUILD = os.path.join(HERE, 'build'); os.makedirs(BUILD, exist_ok=True)
SAFE_TOP, SAFE_BOTTOM, SAFE_RIGHT = round(.12 * H), round(.80 * H), round(.85 * W)
TAU = 2 * math.pi
FONTS = os.path.join(HERE, 'fonts')
f32 = np.float32


def hx(h): h = h.lstrip('#'); return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], f32) / 255


def lum(rgb):
    c = np.asarray(rgb, np.float64); c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    return c[..., 0] * .2126 + c[..., 1] * .7152 + c[..., 2] * .0722


def cratio(a, b): return (max(a, b) + .05) / (min(a, b) + .05)
def c01(x): return np.clip(x, 0., 1.)
def ss(a, b, x): u = c01((np.asarray(x, np.float64) - a) / (b - a)); return u * u * (3 - 2 * u)
def sss(a, b, x): return float(ss(a, b, x))
def down(a):
    h, w = a.shape[0] // SS, a.shape[1] // SS
    return a.reshape(h, SS, w, SS).mean((1, 3)).astype(f32)


C = {k: hx(v) for k, v in CFG['colores'].items()}
CHALK = [C['tiza'], C['acento'], C['palida']]          # 0 blanca · 1 acento · 2 pálida
WHITE, ACC, PALE = 0, 1, 2

# ═══════════════════ geometría ═══════════════════
BOARD = (44, 88, 1036, 1738)                 # pizarra (interior del marco)
DESK_Y = 828                                 # canto delantero de la mesa
WIN_C, WIN_R, WIN_X, WIN_B = (812, 302), 146, (666, 958), 600     # ventana: arco de medio punto
MOON = (878, 236, 40)
PAPER = [(492, 812), (752, 812), (786, 688), (524, 688)]
INK = (822, 786)
COINS = [(900, 812, 0), (900, 798, 1), (900, 784, 2), (966, 806, 3)]          # (cx, cy de la cara, id): pila de tres y una de canto
STARS = [(118, 330), (226, 228), (344, 304), (452, 196), (566, 268), (500, 398)]
WORDS = ['alma', 'verso', 'luz', 'saber', 'razón', 'cielo']

# ═══════════════════ calendario (τ) ═══════════════════
TAU0 = 6.7                     # el cuadro 0: cinco estrellas unidas, la sexta palabra en el papel, monedas hechas polvo
WS0, WSTEP, WDUR = .45, 1.12, .72          # la pluma escribe la palabra k en [WS0 + k·WSTEP, … + WDUR]
LIFT, FLY = .22, 1.25                       # la palabra sube LIFT s después y viaja FLY s hasta su estrella
STAR_D, LINE_D = .24, .34
CRUMBLE = [3.0 + 1.15 * k for k in range(4)]       # cada moneda se deshace (.6 s), y su polvo se va por la ventana
REWRITE = [10.35 + .36 * k for k in range(4)]      # la tiza vuelve a dibujar las monedas
ERASE = (9.55, 10.6)                               # una sola pasada del borrador
DRY = (10.6, 11.7)                                 # la huella húmeda se seca
SWEEP = (.30, 1.40)                                # (t del vídeo) — aquí la tiza da un toque: el punto final de la frase


def vt(tau): return round((tau - TAU0) % DUR, 3)


def word_t(k): s = WS0 + k * WSTEP; return s, s + WDUR, s + WDUR + LIFT, s + WDUR + LIFT + FLY     # empieza, acaba, sube, llega


# ═══════════════════ fuente de una sola línea ═══════════════════
def load_svg_font(path):
    s = open(path, encoding='utf-8').read(); G = {}
    for g in re.findall(r'<glyph [^>]*>', s):
        u = re.search(r'unicode="([^"]*)"', g)
        if not u: continue
        u = html.unescape(u.group(1)); a = re.search(r'horiz-adv-x="([\d.]+)"', g); d = re.search(r' d="([^"]*)"', g)
        G[u] = (float(a.group(1)) if a else 378., parse_path(d.group(1)) if d else [])
    return G


def parse_path(d):
    tok = re.findall(r'[A-Za-z]|-?\d*\.?\d+(?:e-?\d+)?', d); i = 0; out = []; cur = None; cmd = 'M'; x = y = 0.
    while i < len(tok):
        if re.match('[A-Za-z]', tok[i]): cmd = tok[i]; i += 1; continue
        if cmd in 'Mm':
            x, y = float(tok[i]), float(tok[i + 1]); i += 2; cur = [(x, y)]; out.append(cur); cmd = 'L'
        elif cmd in 'Ll':
            x, y = float(tok[i]), float(tok[i + 1]); i += 2; cur.append((x, y))
        elif cmd in 'Cc':
            p = [float(v) for v in tok[i:i + 6]]; i += 6; x0, y0 = x, y
            for u in np.linspace(0, 1, 9)[1:]:
                a = (1 - u) ** 3; b = 3 * (1 - u) ** 2 * u; c = 3 * (1 - u) * u * u; e = u ** 3
                cur.append((a * x0 + b * p[0] + c * p[2] + e * p[4], a * y0 + b * p[1] + c * p[3] + e * p[5]))
            x, y = p[4], p[5]
        else: i += 1
    return [np.array(p, np.float64) for p in out if len(p) > 1]


ACCENT = {'á': 'a', 'é': 'e', 'í': 'i', 'ó': 'o', 'ú': 'u', 'Á': 'A', 'É': 'E', 'Í': 'I', 'Ó': 'O', 'Ú': 'U'}


def glyph(G, ch):
    """Polilíneas del carácter (unidades de la fuente, y hacia arriba) y su avance. Tildes y raya: trazos propios."""
    if ch == '—': return [np.array([[40., 300.], [820., 300.]])], 900.
    base = ACCENT.get(ch, ch); adv, polys = G.get(base, (378., []))
    polys = [p.copy() for p in polys]
    if ch in ACCENT:
        up = ch.isupper(); cx = np.mean([p[:, 0].mean() for p in polys]) if polys else adv / 2
        if base == 'i': polys = [p for p in polys if p[:, 1].min() < 500]                     # sin el punto de la i
        y0 = 700 if up else 520
        polys.append(np.array([[cx - 20, y0], [cx + 70, y0 + 120]]))
    return polys, adv


def text_strokes(G, text, x, base, em, sx=1., slant=.06):
    """Trazos (en píxeles) del texto, en orden de escritura, y el ancho total."""
    k = em / 1000.; X = x; out = []
    for ch in text:
        polys, adv = glyph(G, ch)
        for p in polys:
            P = np.stack([X + (p[:, 0] + p[:, 1] * slant) * k * sx, base - p[:, 1] * k], 1); out.append(P)
        X += adv * k * sx
    return out, X - x


# ═══════════════════ trazos de tiza ═══════════════════
class Stroke:
    __slots__ = ('P', 'w', 'col', 't0', 't1', 'cum', 'len', 'tag')

    def __init__(self, P, w, col, t0=None, t1=None, tag=''):
        self.P = np.asarray(P, np.float64); self.w, self.col, self.t0, self.t1, self.tag = w, col, t0, t1, tag
        seg = np.hypot(*np.diff(self.P, axis=0).T); self.cum = np.r_[0, np.cumsum(seg)]; self.len = self.cum[-1]

    def upto(self, u):
        """Polilínea hasta la fracción u de su longitud (la tiza avanza por el centro del trazo)."""
        if u >= 1: return self.P
        L = u * self.len; j = int(np.searchsorted(self.cum, L, 'right'))
        if j <= 0: return self.P[:1]
        a = (L - self.cum[j - 1]) / max(self.cum[j] - self.cum[j - 1], 1e-9)
        return np.vstack([self.P[:j], self.P[j - 1] + a * (self.P[j] - self.P[j - 1])])

    def point(self, u):
        return self.upto(max(min(u, 1), 1e-6))[-1]


def draw_poly(d, P, w, fill=255):
    """Línea de tiza con extremos y uniones redondeados, a 2×."""
    if len(P) == 0: return
    Q = [(float(x) * SS, float(y) * SS) for x, y in P]; r = w * SS / 2
    if len(Q) > 1: d.line(Q, fill=fill, width=max(1, int(round(w * SS))), joint='curve')
    for qx, qy in (Q[0], Q[-1]): d.ellipse([qx - r, qy - r, qx + r, qy + r], fill=fill)


def wrap_strokes(strokes, ts, tag):
    """Reparte los trazos de una palabra en [ts[0], ts[1]] en proporción a su longitud, con aire entre trazos."""
    L = np.array([s.len for s in strokes]) + 6.; acc = np.r_[0, np.cumsum(L)] / L.sum(); a, b = ts
    for s, u0, u1 in zip(strokes, acc[:-1], acc[1:]): s.t0, s.t1, s.tag = a + (b - a) * u0, a + (b - a) * (u1 - .02), tag
    return strokes


def ellipse_pts(cx, cy, rx, ry, a0=0., a1=TAU, n=48):
    th = np.linspace(a0, a1, n); return np.stack([cx + rx * np.cos(th), cy + ry * np.sin(th)], 1)


EVENTOS = {
    'brillo_letras': list(SWEEP),
    'palabra': [[vt(word_t(k)[0]), vt(word_t(k)[1])] for k in range(len(WORDS))],
    'sube': [vt(word_t(k)[2]) for k in range(len(WORDS))],
    'estrella': [vt(word_t(k)[3]) for k in range(len(WORDS))],
    'linea': [vt(word_t(k)[3] + STAR_D) for k in range(1, len(WORDS))],
    'moneda_polvo': [vt(c) for c in CRUMBLE],
    'moneda_tiza': [vt(c) for c in REWRITE],
    'borrador': [vt(ERASE[0]), vt(ERASE[1])],
    'TAU0': TAU0,
}


# ═══════════════════ la película ═══════════════════
class Film:
    def __init__(self):
        self.yy, self.xx = np.mgrid[0:H, 0:W].astype(f32)
        self.F = load_svg_font(os.path.join(FONTS, 'EMSDelight.svg'))
        self.Fq = load_svg_font(os.path.join(FONTS, 'EMSAllure.svg'))
        r = np.random.default_rng(5)
        g = gaussian_filter(r.standard_normal((H, W)), .7); g = (np.argsort(np.argsort(g.ravel())) / g.size).reshape(H, W)
        self.grain = g.astype(f32)                                                       # rango uniforme 0…1
        st = gaussian_filter(r.standard_normal((H, W)), (.8, 6)); self.streak = c01(st / np.abs(st).max() * 2.5 + .3).astype(f32)
        self._layout_text(); self._room(); self._static_drawing(); self._dynamic_parts()

    # ── tiza: cobertura → depósito en el grano ──
    def deposit(self, cov, heavy=1.0):
        d = c01((cov * heavy - .55 * (1 - self.grain)) / .34)
        return (d * (1 - .16 * self.streak * c01(1.6 - cov * heavy))).astype(f32)

    def raster(self, strokes, tau=None, extra=None):
        """Cobertura por color de los trazos (parciales según τ si tienen tiempo)."""
        ims = [Image.new('L', (W * SS, H * SS), 0) for _ in CHALK]; ds = [ImageDraw.Draw(i) for i in ims]; used = [False] * 3
        for s in strokes:
            if tau is None or s.t0 is None: P = s.P
            else:
                if tau < s.t0: continue
                P = s.upto((tau - s.t0) / max(s.t1 - s.t0, 1e-6))
            draw_poly(ds[s.col], P, s.w); used[s.col] = True
        if extra:
            for col, P, w in extra: draw_poly(ds[col], P, w); used[col] = True
        return [down(np.asarray(im, f32) / 255) if u else None for im, u in zip(ims, used)]

    # ── texto ──
    def _layout_text(self):
        T = CFG['tipografia']; kw = (CFG.get('PALABRA_CLAVE') or '').lower(); sx = T.get('ancho_x', 1.)
        lines = [l.strip() for l in CFG['FRASE'].split('|')]; self.lines = lines
        S, items = [], []
        em, eh, ef = T['frase_px'], T['gancho_px'], T['firma_px']
        wt, wh = 5.6, 5.0                                                             # tiza más gruesa en la letra
        XL = 54
        hook = CFG['GANCHO'].upper(); yb = 1040
        st, wd = text_strokes(self.F, hook, XL, yb, eh, 1.0, .0)
        S += [Stroke(p, wh, WHITE) for p in st]
        items.append(((XL - 3, yb - .662 * eh - 18, XL + wd + 3, yb + 3), 'gancho'))
        S.append(Stroke([(XL, yb + 16), (XL + wd * .55, yb + 13), (XL + wd, yb + 17)], 4.2, WHITE))       # subrayado
        y = yb + 92; lh = int(em * 1.24)
        self.key_boxes = []
        for ln in lines:
            x = XL
            for w in ln.split(' '):
                core = ''.join(c for c in w.lower() if c.isalpha())
                col = ACC if (kw and core == kw) else WHITE
                st, wd = text_strokes(self.F, w, x, y, em, sx)
                S += [Stroke(p, wt, col) for p in st]
                allp = np.vstack(st); items.append(((allp[:, 0].min() - 3, allp[:, 1].min() - 3, allp[:, 0].max() + 3, allp[:, 1].max() + 3), f'frase:{w}'))
                x += wd + self.F[' '][0] * em / 1000 * sx
            y += lh
        self.last_base = y - lh
        y = y - lh + 78
        st, wd = text_strokes(self.F, CFG['AUTOR'], 0, 0, ef, .92)
        xf = SAFE_RIGHT - 4 - wd
        st, wd = text_strokes(self.F, CFG['AUTOR'], xf, y, ef, .92)
        S += [Stroke(p, 4.6, WHITE) for p in st]
        allp = np.vstack(st); items.append(((allp[:, 0].min() - 3, allp[:, 1].min() - 3, allp[:, 0].max() + 3, allp[:, 1].max() + 3), 'firma'))
        self.text_strokes, self.items = S, items
        cov = self.raster(S)
        self.tmask = c01(sum(c for c in cov if c is not None))
        self.text_cov = cov

    # ── sala: pared, marco, bandeja ──
    def _room(self):
        yy, xx = self.yy, self.xx; r = np.random.default_rng(6)
        mot = gaussian_filter(r.standard_normal((H // 8, W // 8)), 6); mot = np.kron(mot / np.abs(mot).max(), np.ones((8, 8)))[:H, :W]
        slate = C['pizarra'][None, None, :] * (1 + .05 * mot + .025 * (self.grain - .5))[..., None]
        wall = C['pared'][None, None, :] * (1 + .03 * gaussian_filter(r.standard_normal((H, W)), 2))[..., None]
        wall = np.where((yy > 1842)[..., None], C['zocalo'], wall)
        wall = np.where(((yy > 1836) & (yy <= 1842))[..., None], C['zocalo'] * .7, wall)
        x0, y0, x1, y1 = BOARD; fw = 26
        inb = (xx >= x0) & (xx < x1) & (yy >= y0) & (yy < y1)
        frm = (xx >= x0 - fw) & (xx < x1 + fw) & (yy >= y0 - fw) & (yy < y1 + fw) & ~inb
        wood = C['madera'][None, None, :] * (1 + .10 * gaussian_filter(r.standard_normal((H, W)), (.6, 30)))[..., None]
        bev = c01(1 - np.minimum.reduce([np.abs(xx - (x0 - fw)), np.abs(xx - (x1 + fw)), np.abs(yy - (y0 - fw)), np.abs(yy - (y1 + fw))]) / 6.)
        wood = wood * (1 + .25 * bev[..., None])
        img = np.where(inb[..., None], slate, wall); img = np.where(frm[..., None], wood * .92, img)
        tray = (xx >= x0 - fw - 10) & (xx < x1 + fw + 10) & (yy >= y1 + fw) & (yy < y1 + fw + 30)
        img = np.where(tray[..., None], C['madera'] * 1.08, img)
        img[y1 + fw + 30:y1 + fw + 38] *= .55                                          # sombra de la bandeja
        for (a, b, col) in [(170, 300, C['tiza']), (330, 390, C['acento']), (960, 1000, C['palida'])]:           # tizas en la bandeja
            m = (xx >= a) & (xx < b) & (yy >= y1 + fw + 8) & (yy < y1 + fw + 22)
            img = np.where(m[..., None], col * (.9 + .1 * self.grain[..., None]), img)
        img[y0:y0 + 10, x0:x1] *= np.linspace(.6, 1, 10, dtype=f32)[:, None, None]       # sombra del marco en la pizarra
        self.bg = img.astype(f32); self.inb = inb.astype(f32)

    # ── la celda, dibujada en tiza (fija) ──
    def _static_drawing(self):
        S = []; r = np.random.default_rng(7)
        def L(*pts, w=4.2, col=WHITE): S.append(Stroke(pts, w, col))
        def wob(P, a=1.4): return np.asarray(P) + r.normal(0, a, (len(P), 2)) * np.r_[0, np.ones(len(P) - 2), 0][:, None]
        # mesa
        L((70, DESK_Y), (1010, DESK_Y)); L((118, DESK_Y - 54), (968, DESK_Y - 54)); L((70, DESK_Y), (118, DESK_Y - 54)); L((1010, DESK_Y), (968, DESK_Y - 54))
        L((70, DESK_Y + 22), (1010, DESK_Y + 22), w=3.4)
        for x in (96, 984): L((x, DESK_Y + 22), (x, 968)); L((x + 22, DESK_Y + 22), (x + 22, 964), w=3.0)
        for k in range(7): L((150 + 120 * k, DESK_Y - 26 + 3 * (k % 2)), (210 + 120 * k, DESK_Y - 22), w=2.0)                 # vetas
        # libros apilados y en pie
        for (x0, x1, y0, h) in [(130, 360, 774, 30), (148, 344, 744, 30), (138, 352, 714, 30)]:
            L((x0, y0), (x1, y0), (x1, y0 - h), (x0, y0 - h), (x0, y0)); L((x0 + 10, y0 - h / 2), (x1 - 40, y0 - h / 2), w=2.2)
            L((x1 - 26, y0), (x1 - 26, y0 - h), w=2.4)
        for k, (x, h) in enumerate([(380, 150), (414, 168), (452, 134)]):
            L((x, 774), (x + 30, 774), (x + 30, 774 - h), (x, 774 - h), (x, 774))
            L((x + 6, 774 - h * .25), (x + 24, 774 - h * .25), w=2.2); L((x + 6, 774 - h * .7), (x + 24, 774 - h * .7), w=2.2)
        # vela sobre los libros
        cx = 250; L(*ellipse_pts(cx, 684, 38, 9)); L((cx - 12, 680), (cx - 12, 600)); L((cx + 12, 680), (cx + 12, 600)); L(*ellipse_pts(cx, 600, 12, 4))
        L((cx, 598), (cx, 588), w=2.4)
        # papel, tintero
        L(*PAPER, PAPER[0])
        for k in range(4): L((PAPER[3][0] + 16 + 0 * k - 9 * (k + .8), 704 + 26 * k), (PAPER[2][0] - 14 - 9 * (k + .8), 704 + 26 * k), w=1.6)
        ix, iy = INK; L(*ellipse_pts(ix, iy - 34, 18, 5)); L((ix - 22, iy), (ix - 18, iy - 34)); L((ix + 22, iy), (ix + 18, iy - 34)); L(*ellipse_pts(ix, iy, 22, 6, 0, math.pi))
        # ventana: arco de medio punto, jambas, parteluz, alféizar
        cxw, cyw = WIN_C; R0 = WIN_R
        for R_, w in [(R0, 4.6), (R0 - 16, 3.4)]:
            arc = ellipse_pts(cxw, cyw, R_, R_, math.pi, TAU, 40)
            L(*np.vstack([[(cxw - R_, WIN_B)], arc, [(cxw + R_, WIN_B)]]), w=w)
        L((cxw, cyw - R0 + 16), (cxw, WIN_B), w=3.4); L((cxw - R0 + 16, 392), (cxw + R0 - 16, 392), w=3.4)
        L((WIN_X[0] - 24, WIN_B), (WIN_X[1] + 24, WIN_B)); L((WIN_X[0] - 30, WIN_B + 16), (WIN_X[1] + 30, WIN_B + 16)); L((WIN_X[0] - 30, WIN_B + 16), (WIN_X[0] - 24, WIN_B))
        L((WIN_X[1] + 30, WIN_B + 16), (WIN_X[1] + 24, WIN_B))
        # la luna (tiza pálida)
        mx, my, mr = MOON
        self.moon = [Stroke(wob(ellipse_pts(mx, my, mr, mr, 0, TAU, 40), .8), 4.0, PALE), Stroke(ellipse_pts(mx - 12, my - 8, 7, 6), 2.6, PALE),
                     Stroke(ellipse_pts(mx + 14, my + 12, 5, 4), 2.4, PALE)]
        self.static_strokes = S
        cov = self.raster(S + self.moon[:0]); self.static_cov = cov
        mcov = self.raster(self.moon); self.moon_cov = mcov[PALE]
        # máscara del interior de la ventana (para nubes y polvo que se va)
        im = Image.new('L', (W, H), 0); d = ImageDraw.Draw(im)
        Ri = R0 - 18; d.pieslice([cxw - Ri, cyw - Ri, cxw + Ri, cyw + Ri], 180, 360, fill=255); d.rectangle([cxw - Ri, cyw, cxw + Ri, WIN_B - 2], fill=255)
        self.win_mask = np.asarray(im, f32) / 255
        # depósito estático (la tiza ya está en la pizarra) — frase, gancho, firma, dibujo
        self.dep_static = []
        for c in range(3):
            parts = [x for x in (self.text_cov[c], self.static_cov[c]) if x is not None]
            cv = c01(sum(parts)) if parts else np.zeros((H, W), f32)
            heavy = 1.0 + .5 * (self.text_cov[c] is not None and True)
            self.dep_static.append(self.deposit(cv, 1.25 if c != PALE else 1.0))

    def _dynamic_parts(self):
        r = np.random.default_rng(11)
        # palabras de la pluma (tiza de acento), en las líneas del papel
        self.words = []
        pos = [(544, 706), (650, 706), (538, 732), (620, 732), (534, 758), (632, 758)]
        for k, w in enumerate(WORDS):
            st, wd = text_strokes(self.Fq, w, pos[k][0] + 8, pos[k][1] + 14, 40, .8, .0)
            strokes = [Stroke(p, 2.4, ACC) for p in st]
            a, b, lift, arr = word_t(k); wrap_strokes(strokes, (a, b), f'w{k}')
            P = np.vstack(st); self.words.append(dict(S=strokes, c=P.mean(0), arr=arr, lift=lift))
        # estrellas y líneas de la constelación
        self.stars = []
        for k, (sx_, sy_) in enumerate(STARS):
            arr = word_t(k)[3]; L1, L2 = 17, 9
            arms = [[(sx_, sy_ - L1), (sx_, sy_ + L1)], [(sx_ - L1, sy_), (sx_ + L1, sy_)], [(sx_ - L2, sy_ - L2), (sx_ + L2, sy_ + L2)], [(sx_ + L2, sy_ - L2), (sx_ - L2, sy_ + L2)]]
            st = [Stroke(p, 3.6, ACC) for p in arms]; wrap_strokes(st, (arr, arr + STAR_D), f's{k}')
            self.stars += st
            if k:
                (ax, ay), (bx, by) = STARS[k - 1], STARS[k]; dvec = np.array([bx - ax, by - ay]); u = dvec / np.hypot(*dvec)
                p0, p1 = np.array([ax, ay]) + u * 24, np.array([bx, by]) - u * 24
                mid = (p0 + p1) / 2 + np.array([-u[1], u[0]]) * 4
                ln = Stroke(np.vstack([p0, mid, p1]), 2.6, ACC); ln.t0, ln.t1 = arr + STAR_D, arr + STAR_D + LINE_D; self.stars.append(ln)
        # monedas: segmentos cortos que se sueltan (polvo) y que la tiza vuelve a escribir
        self.coin_segs = []; self.dust = []
        for (cx, cy, cid) in COINS:
            rx, ry, th = 30, 9, 7
            polys = [ellipse_pts(cx, cy, rx, ry, 0, TAU, 40), np.array([(cx - rx, cy), (cx - rx, cy + th)]), np.array([(cx + rx, cy), (cx + rx, cy + th)]),
                     ellipse_pts(cx, cy + th, rx, ry, 0, math.pi, 22), ellipse_pts(cx, cy, rx * .55, ry * .55, 0, TAU, 24)]
            if cid == 3:
                polys = [ellipse_pts(cx, cy - 26, 10, 28, 0, TAU, 40), ellipse_pts(cx + 6, cy - 26, 10, 28, -math.pi / 2, math.pi / 2, 22),
                         ellipse_pts(cx, cy - 26, 5, 15, 0, TAU, 24)]                    # una moneda de canto
            tot = sum(np.hypot(*np.diff(p, axis=0).T).sum() for p in polys); acc = 0
            cr0 = CRUMBLE[cid]; rw0 = REWRITE[cid]
            for p in polys:
                for a, b in zip(p[:-1], p[1:]):
                    sl = math.hypot(*(b - a)); u = acc / tot; acc += sl
                    tc = cr0 + .6 * (u * .5 + .5 * r.uniform())            # se suelta
                    self.coin_segs.append((a, b, 3.2 if p is not polys[-1] else 2.2, tc, rw0 + .32 * u))
                    for q in range(2):                                    # dos granos por segmento
                        g0 = a + (b - a) * r.uniform(); land = .25 + .25 * r.uniform()
                        tgt = np.array([r.uniform(WIN_X[0] + 30, WIN_X[1] - 30), r.uniform(200, WIN_B - 30)])
                        ctrl = np.array([g0[0] + r.uniform(-120, 60), r.uniform(560, 720)])
                        self.dust.append((g0, tc, land, ctrl, tgt, r.uniform(2.4, 3.6), r.uniform(0, TAU), int(r.integers(1, 3))))
        # nubes (tiza pálida): festones que pasan detrás de la ventana
        self.clouds = []
        for k, (y, s) in enumerate([(250, 1.0), (440, .8)]):
            pts = []; x = 0
            for j in range(4):
                rr = (22 + 10 * (j % 2)) * s; pts.append(ellipse_pts(x + rr, y, rr, rr * .8, math.pi, TAU, 14)); x += rr * 1.7
            top = np.vstack(pts); base = np.array([[top[-1, 0], y], [top[0, 0], y]])
            self.clouds.append((np.vstack([top, base, top[:1]]), x, k))
        # pluma: cañón y barbas (dibujo de tiza)
        sh = np.array([[0, 0], [26, -60], [58, -150]]); vane1 = np.array([[18, -40], [48, -80], [72, -130], [64, -170], [52, -150]])
        vane2 = np.array([[18, -40], [16, -90], [30, -140], [58, -150]])
        self.quill = [sh, vane1, vane2] + [np.array([[30 + 6 * j, -70 - 16 * j], [48 + 6 * j, -78 - 16 * j]]) for j in range(4)]

    # ── estado de cada cosa en τ ──
    def quill_tip(self, tau):
        rest = np.array([INK[0] + 4, INK[1] - 40])
        for k, w in enumerate(self.words):
            a, b = w['S'][0].t0, w['S'][-1].t1
            if a <= tau <= b:
                for s in w['S']:
                    if s.t0 <= tau <= s.t1: return s.point((tau - s.t0) / (s.t1 - s.t0)), True
                    if tau < s.t0: return s.P[0], True
                return w['S'][-1].P[-1], True
        # entre palabras: viaja del final de una al comienzo de la siguiente; antes y después, en el tintero
        ends = [(w['S'][-1].t1, w['S'][-1].P[-1]) for w in self.words]; starts = [(w['S'][0].t0, w['S'][0].P[0]) for w in self.words]
        seq = [(-1, rest)] + [x for k in range(len(self.words)) for x in (starts[k], ends[k])] + [(DUR + .3, rest)]
        first = starts[0][0]
        if tau < first - .35: return rest, False
        for (ta, pa), (tb, pb) in zip(seq[:-1], seq[1:]):
            if ta <= tau <= tb:
                if tb - ta > 1.0: tb2 = ta + .6 if pb is rest else tb; ta2 = ta if pb is rest else tb - .35
                else: ta2, tb2 = ta, tb
                u = sss(ta2, tb2, tau); p = pa + (pb - pa) * u; p = p - np.array([0, 24 * math.sin(math.pi * u)]); return p, False
        return rest, False

    def eraser_pose(self, tau):
        a, b = ERASE
        if not a <= tau <= b: return None
        u = sss(a, b, tau)
        P = [np.array(p, float) for p in [(-240, 420), (230, 540), (560, 380), (600, -260)]]
        def bz(u): return (1 - u) ** 3 * P[0] + 3 * (1 - u) ** 2 * u * P[1] + 3 * (1 - u) * u * u * P[2] + u ** 3 * P[3]
        p = bz(u); q = bz(min(u + .01, 1)) - bz(max(u - .01, 0)); ang = math.atan2(q[1], q[0]) * .35
        return p, ang

    def eraser_poly(self, p, ang, w=190, h=70):
        c, s = math.cos(ang), math.sin(ang)
        return [(p[0] + x * c - y * s, p[1] + x * s + y * c) for x, y in [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)]]

    def wiped(self, tau):
        """Lo que el borrador ya pasó (unión de huellas) — solo para las estrellas."""
        a, b = ERASE
        if tau < a: return None
        im = Image.new('L', (W // 2, H // 2), 0); d = ImageDraw.Draw(im)
        for tt_ in np.arange(a, min(tau, b) + 1e-9, 1 / 90):
            pose = self.eraser_pose(tt_)
            if pose: d.polygon([(x / 2, y / 2) for x, y in self.eraser_poly(*pose, w=200, h=84)], fill=255)
        m = np.asarray(im, f32) / 255
        return np.kron(gaussian_filter(m, 1.5), np.ones((2, 2), f32))[:H, :W]

    def haze_mask(self, Wp): return gaussian_filter(Wp[::4, ::4], 5).repeat(4, 0).repeat(4, 1)[:H, :W]

    def light(self, tau):
        """Luz de la sala: luna (fría) ↔ vela (cálida); multiplicativa, suave, sin formas sobre la letra."""
        warm = .5 - .5 * math.cos(TAU * (tau - 0.6) / DUR)                         # máxima hacia τ ≈ 6,6 (la pluma escribe)
        cover = self.moon_cover(tau)
        flick = .04 * math.sin(TAU * 7 * tau / DUR) + .025 * math.sin(TAU * 17 * tau / DUR + 1)
        cool = np.array([.86, .93, 1.06], f32) * (1 - .25 * cover); hot = np.array([1.08, .95, .78], f32) * (1 + flick)
        dc = np.hypot(self.xx - 250, self.yy - 590) / 700.; dm = np.hypot(self.xx - 812, self.yy - 360) / 760.
        fc = np.exp(-dc ** 2)[..., None]; fm = np.exp(-dm ** 2)[..., None]
        Lg = .80 + .16 * (warm * fc * hot + (1 - warm) * fm * cool) + .06 * ((1 - warm) * cool + warm * hot)
        return Lg.astype(f32), warm

    def cloud_x(self, k, tau):
        poly, wd, _ = self.clouds[k]; span = (WIN_X[1] - WIN_X[0]) + wd + 40
        return WIN_X[0] - wd - 20 + ((tau / DUR + .5 * k) % 1) * span

    def moon_cover(self, tau):
        poly, wd, _ = self.clouds[0]; x0 = self.cloud_x(0, tau)
        return float(c01(1 - abs((x0 + wd / 2) - MOON[0]) / (wd / 2 + MOON[2])))

    def frame(self, phi, n=0):
        t = phi * DUR; tau = (t + TAU0) % DUR
        dyn, extra = [], []
        # palabras: escribiéndose en el papel, o subiendo hacia su estrella
        flying = []
        for k, w in enumerate(self.words):
            a = w['S'][0].t0; arr = w['arr']; lift = w['lift']
            if tau < a or tau >= arr + .2: continue
            if tau < lift: dyn += w['S']; continue
            u = sss(lift, arr, tau); c0 = w['c']; tgt = np.array(STARS[k], float); ctrl = np.array([c0[0] - 140, (c0[1] + tgt[1]) / 2 - 60])
            pos = (1 - u) ** 2 * c0 + 2 * (1 - u) * u * ctrl + u * u * tgt
            sc = 1 - .55 * u if tau < arr else max(.45 * (1 - (tau - arr) / .2), .02)
            rot = .25 * math.sin(math.pi * u)
            cr, sr = math.cos(rot), math.sin(rot)
            for s in w['S']:
                Q = (s.P - c0) * sc; Q = np.stack([Q[:, 0] * cr - Q[:, 1] * sr, Q[:, 0] * sr + Q[:, 1] * cr], 1) + pos
                extra.append((ACC, Q, 2.4 * max(sc, .6)))
        # estrellas y líneas (las borra el borrador)
        star_strokes = [s for s in self.stars if s.t0 is not None and tau >= s.t0 and tau < ERASE[1] + .01]
        # monedas
        coin_ex = []
        for a, b, wd, tc, tr in self.coin_segs:
            if tau < tc: coin_ex.append((WHITE, np.vstack([a, b]), wd))
            elif tau >= tr:
                coin_ex.append((WHITE, np.vstack([a, a + (b - a) * c01((tau - tr) / .02)]), wd))
        # nubes (detrás de la ventana)
        cloud_ex = []; fill = Image.new('L', (W, H), 0); dfill = ImageDraw.Draw(fill)
        for k, (poly, wd, _) in enumerate(self.clouds):
            Q = poly + np.array([self.cloud_x(k, tau), 0]); cloud_ex.append((PALE, Q, 3.4)); dfill.polygon([tuple(q) for q in Q], fill=255)
        # pluma
        tip, writing = self.quill_tip(tau)
        ang = -.12 + (.05 * math.sin(TAU * 4 * tau) if writing else 0)
        ca, sa = math.cos(ang), math.sin(ang)
        qx = [(WHITE, np.stack([p[:, 0] * ca - p[:, 1] * sa, p[:, 0] * sa + p[:, 1] * ca], 1) + tip, 3.0 if j < 3 else 2.0) for j, p in enumerate(self.quill)]
        # llama de la vela
        fl = 1 + .12 * math.sin(TAU * 9 * tau / DUR) + .07 * math.sin(TAU * 23 * tau / DUR + .7)
        sway = 3 * math.sin(TAU * 5 * tau / DUR)
        flame = [(WHITE, np.array([(250 - 8, 584), (250 - 9 + sway * .3, 566), (250 + sway, 584 - 38 * fl), (250 + 9 + sway * .3, 566), (250 + 8, 584)]), 3.0)]
        # ── rasterizar ──
        cov_main = self.raster(dyn, tau, extra + coin_ex + qx + flame)
        cov_star = self.raster(star_strokes, tau)
        cov_cloud = self.raster([], None, cloud_ex)
        Wp = self.wiped(tau)
        dep = []
        cf = np.asarray(fill, f32) / 255
        for c in range(3):
            d = self.dep_static[c].copy()
            parts = []
            if cov_main[c] is not None: parts.append(self.deposit(cov_main[c], 1.2))
            if cov_star[c] is not None:
                ds_ = self.deposit(cov_star[c], 1.2)
                if Wp is not None: ds_ = ds_ * (1 - Wp)
                parts.append(ds_)
            if c == PALE:
                moon = self.deposit(self.moon_cov, 1.1) * (1 - gaussian_filter(cf, 1.5))
                parts.append(moon * self.win_mask)
                if cov_cloud[c] is not None: parts.append(self.deposit(cov_cloud[c], 1.1) * self.win_mask)
            for p in parts: d = 1 - (1 - d) * (1 - p)
            dep.append(d)
        # polvo de las monedas: cae a la mesa y el aire lo saca por la ventana
        dust = np.zeros((H, W), f32)
        pts = []
        for g0, tc, land, ctrl, tgt, life, ph, sz in self.dust:
            if tau < tc: continue
            dt = tau - tc
            if dt < land:
                p = g0 + np.array([6 * math.sin(ph) * dt, 0]) + np.array([0, (DESK_Y - 14 - g0[1]) * (dt / land) ** 2])
            else:
                u = (dt - land) / life
                if u >= 1: continue
                u = u ** 1.3; a0 = np.array([g0[0] + 6 * math.sin(ph) * land, DESK_Y - 14])
                p = (1 - u) ** 2 * a0 + 2 * (1 - u) * u * ctrl + u * u * tgt + np.array([14 * math.sin(ph + 9 * dt), 6 * math.cos(ph + 7 * dt)]) * u
                if self.win_mask[int(min(max(p[1], 0), H - 1)), int(min(max(p[0], 0), W - 1))] > .5: continue   # ya salió por la ventana
            pts.append((p, sz))
        for p, sz in pts:
            x, y = int(p[0]), int(p[1])
            if 0 <= x < W - 3 and 0 <= y < H - 3: dust[y:y + sz, x:x + sz] = np.maximum(dust[y:y + sz, x:x + sz], .85)
        dep[WHITE] = 1 - (1 - dep[WHITE]) * (1 - dust * self.inb)
        # huella húmeda del borrador: oscurece un poco y se seca
        haze = 0
        if Wp is not None and tau < DRY[1]:
            dry = 1 - sss(DRY[0], DRY[1], tau)
            haze = self.haze_mask(Wp) * dry
        # componer
        img = self.bg.copy()
        tot = np.zeros((H, W), f32); colsum = np.zeros((H, W, 3), f32)
        for c in range(3):
            d = dep[c] * self.inb; colsum += d[..., None] * CHALK[c]; tot += d
        over = np.maximum(tot, 1e-6); a = c01(tot)
        img = img * (1 - a[..., None]) + (colsum / over[..., None]) * a[..., None]
        if isinstance(haze, np.ndarray):
            img = img * (1 - .10 * haze[..., None]) + .035 * haze[..., None] * C['tiza']
        Lg, warm = self.light(tau)
        img = img * Lg
        # el borrador, objeto real (madera y fieltro), delante de todo
        pose = self.eraser_pose(tau)
        if pose:
            p, ang = pose; e = Image.new('L', (W * SS, H * SS), 0); de = ImageDraw.Draw(e)
            de.polygon([(x * SS, y * SS) for x, y in self.eraser_poly(p, ang)], fill=255); body = down(np.asarray(e, f32) / 255)
            f_ = Image.new('L', (W * SS, H * SS), 0); df = ImageDraw.Draw(f_)
            df.polygon([(x * SS, y * SS) for x, y in self.eraser_poly(p + np.array([-math.sin(ang), math.cos(ang)]) * 24, ang, 186, 22)], fill=255)
            felt = down(np.asarray(f_, f32) / 255) * body
            sh = gaussian_filter(np.roll(np.roll(body, 10, 0), 6, 1), 6) * (1 - body)
            img *= (1 - .45 * sh[..., None])
            woodc = C['madera'] * 1.25 * (1 + .08 * (self.grain[..., None] - .5))
            img = img * (1 - body[..., None]) + (woodc * (1 - felt[..., None]) + np.array([.30, .30, .32], f32) * felt[..., None]) * body[..., None]
        gr = np.random.default_rng(n % (N - 1)).normal(0, 1, (H // 2, W // 2)).astype(f32)
        img += np.repeat(np.repeat(gr, 2, 0), 2, 1)[..., None] * .006
        return np.clip(img, 0, 1).astype(f32)

    def contrast_check(self, img):
        Lm = lum(img); worst = (99., '')
        for bb, name in self.items:
            x0, y0, x1, y1 = (int(round(v)) for v in bb)
            x0, y0 = max(x0 - 8, 0), max(y0 - 8, 0); x1, y1 = min(x1 + 8, W), min(y1 + 8, H)
            tm = self.tmask[y0:y1, x0:x1]; core = minimum_filter(tm, 3) > .95
            if not core.any(): core = tm > .9
            bgm = (maximum_filter(tm, 7) < .02) & (maximum_filter(tm, 13) > .02)
            lt, lb = Lm[y0:y1, x0:x1][core], Lm[y0:y1, x0:x1][bgm]
            if not (len(lt) and len(lb)): continue
            c = cratio(np.percentile(lt, 2), np.percentile(lb, 98))
            worst = min(worst, (c, name))
        return worst


def validate_static(film):
    errs = []
    words = [w for w in CFG['FRASE'].replace('|', ' ').split() if any(c.isalnum() for c in w)]
    if len(words) > 20: errs.append(f'la frase tiene {len(words)} palabras (máx. 20)')
    if not 3 <= len(film.lines) <= 4: errs.append(f'la frase ocupa {len(film.lines)} líneas (deben ser 3-4)')
    if CFG['tipografia']['frase_px'] < 64: errs.append('cuerpo de la frase < 64 px')
    for (x0, y0, x1, y1), name in film.items:
        if y0 < SAFE_TOP or y1 > SAFE_BOTTOM or x1 > SAFE_RIGHT or x0 < 0: errs.append(f'{name} fuera de la zona segura: {(x0, y0, x1, y1)}')
    return errs, len(words)


def to8(img): return (np.clip(img, 0, 1) * 255 + .5).astype(np.uint8)


_FILM = None


def _work(n):
    phi = (n % (N - 1)) / (N - 1); img = _FILM.frame(phi, n % (N - 1)); b = to8(img)
    return n, b.tobytes(), _FILM.contrast_check(img), (hashlib.md5(b.tobytes()).hexdigest() if n in (0, N - 1) else None)


def main():
    global _FILM
    ap = argparse.ArgumentParser(); ap.add_argument('--stills', nargs='*', type=float); ap.add_argument('--jobs', type=int, default=4); a = ap.parse_args()
    film = Film(); _FILM = film
    errs, nw = validate_static(film)
    if errs: sys.exit('✗ reglas de ALQUIMIA.md:\n  ' + '\n  '.join(errs))
    print(f'✓ texto: {nw} palabras, {len(film.lines)} líneas, {CFG["tipografia"]["frase_px"]} px, dentro de la zona segura', flush=True)
    if a.stills is not None:
        os.makedirs(os.path.join(BUILD, 'stills'), exist_ok=True)
        for phi in a.stills:
            img = film.frame(phi, int(round(phi * (N - 1)))); p = os.path.join(BUILD, 'stills', f'phi_{phi:.3f}.png'); Image.fromarray(to8(img)).save(p)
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
            cmin = min(cmin, cc); ff.stdin.write(b)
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
