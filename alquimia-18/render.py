#!/usr/bin/env python3
"""Alquimia Visual — renderizador en estilo Shadow Puppetry (teatro de sombras de cuero teñido tras una tela de algodón).

Lee config.json y:
  * valida las reglas de ALQUIMIA.md (palabras, líneas, tamaño, zona segura, contraste ≥ 7:1 en cada cuadro);
  * modelo de luz por píxel: imagen = tonemap( luz de lámpara × transmisión del cuero × tela ):
    la transmisión empieza blanca y cada pieza la multiplica por su tinte (los calados brillan, los cruces oscurecen);
  * las piezas son títeres de cuero calado (textura de cuero, contorno tallado, remaches), movidos por varillas finas;
  * METAFORA "viajero-de-sombras": un viajero camina leyendo un libro abierto; detrás, el camino se arma con molinos,
    montañas y una ciudad que entran y salen (una banda que da una vuelta por ciclo); de las páginas salen pájaros de
    papel que vuelan sobre la tela; la llama titila; a los 12 s la casa de partida vuelve a estar detrás de él;
  * el texto es una placa de cuero oscuro colgada con letras caladas: brillan con la luz de la lámpara;
  * todo es cíclico: φ = (n mod (N-1)) / (N-1); el último cuadro es, bit a bit, el primero;
  * codifica en H.264 (-qp 14) y guarda la miniatura PNG del cuadro 0.
EVENTOS da los tiempos de cada gesto: efectos.py los lee de aquí.
"""
import argparse, hashlib, json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, minimum_filter, maximum_filter, zoom

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
W, H, FPS, DUR = CFG['ANCHO'], CFG['ALTO'], CFG['FPS'], CFG['DURACION_S']
N = int(round(FPS * DUR))
SS = 2; WS, HS = W * SS, H * SS
BUILD = os.path.join(HERE, 'build'); os.makedirs(BUILD, exist_ok=True)
SAFE_TOP, SAFE_BOTTOM, SAFE_RIGHT = round(.12 * H), round(.80 * H), round(.85 * W)
TAU = 2 * math.pi
FONTS = os.path.join(HERE, 'fonts')
F_ROM, F_IT, F_SC = (os.path.join(FONTS, f) for f in ('CormorantGaramond-VF.ttf', 'CormorantGaramond-Italic-VF.ttf', 'CormorantSC-SemiBold.ttf'))
MARGIN_L = 96


def hx(h): h = h.lstrip('#'); return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255


def lum(rgb):
    c = np.asarray(rgb, np.float64); c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    return c[..., 0] * .2126 + c[..., 1] * .7152 + c[..., 2] * .0722


def cratio(a, b): return (max(a, b) + .05) / (min(a, b) + .05)
def c01(x): return np.clip(x, 0., 1.)
def e_io(u): u = float(np.clip(u, 0, 1)); return u * u * u * (u * (u * 6 - 15) + 10)
def ero(m, r): return minimum_filter(m, size=2 * r + 1)
def dil(m, r): return maximum_filter(m, size=2 * r + 1)


# ═══════════════════ calendario (s) ═══════════════════
GROUND = 1560.0
V_MID = 120.0                     # px/s: la banda del camino da una vuelta de 1440 px por ciclo
BELT = V_MID * DUR
V_FAR, P_FAR = 60.0, 720.0        # cerros lejanos: mitad de velocidad
V_GR = 180.0                      # suelo del viajero (plano de la tela)
V_FG = 360.0                      # primer plano (fuera de la tela, grande y borroso): el doble
STEPS = 12                        # pasos por ciclo (zancada = 2 pasos); 120 px/s → 144 px por paso
BIRDS_T = [0.9, 3.9, 6.9, 9.9]    # nacen de las páginas
BIRD_LIFE = 5.6
EVENTOS = {
    'llama_aviva': [0.3, 1.4],     # la lámpara de arriba se aviva: las letras caladas brillan un poco más
    'pajaros': BIRDS_T,            # en cada uno pasa una página y sale un pájaro de papel
    'pasos': [round((k + .5) * DUR / STEPS, 3) for k in range(STEPS)],   # cada pie toca el suelo
    'casa_vuelve': 12.0,          # la casa de partida vuelve a estar detrás del viajero
}
# la banda del camino (plano medio): pieza, posición en la banda, escala; x(t) = belt_x(x0, t, V_MID, BELT, 220)
MIDS = [('casa', 360, 1.), ('molino', 640, .82), ('montanas', 930, .9), ('molino', 1180, .66), ('ciudad', 1400, .9)]
AMBER, ROSE, GOLD = np.array([1.0, .64, .30]), np.array([1.0, .54, .36]), np.array([1.0, .80, .50])


def lamp_col(t):
    p = (t % DUR) / DUR * 3; a, b = [(AMBER, ROSE), (ROSE, GOLD), (GOLD, AMBER)][int(p) % 3]
    return a + (b - a) * e_io(p - int(p))


def flicker(t, seed):
    ph = [1.3 * seed, 2.1 * seed + .4, .7 * seed + 2.2, 1.9 * seed + 1.1]
    return 1 + .045 * (math.sin(TAU * 83 * t / DUR + ph[0]) + math.sin(TAU * 89 * t / DUR + ph[1]) + .6 * math.sin(TAU * 97 * t / DUR + ph[2])) / 2.6 \
             + .02 * math.sin(TAU * 167 * t / DUR + ph[3])


def flare(t):
    a, b = EVENTOS['llama_aviva']
    if not a < t < b: return 0.
    u = (t - a) / (b - a); return math.sin(math.pi * u) ** 2 * (1.25 - .5 * u)


def belt_x(x0, t, v=V_MID, B=BELT, lead=200.): return ((x0 - v * t) % B) - lead


# ═══════════════════ piezas de cuero (sprites) ═══════════════════
INK = np.array([.11, .07, .05], np.float32)


def hide_tex(h, w, seed):
    r = np.random.default_rng(seed)
    low = gaussian_filter(r.standard_normal((h // 8 + 2, w // 8 + 2)), 2.2); low = zoom(low, (h / low.shape[0], w / low.shape[1]), order=1)[:h, :w]
    fib = gaussian_filter(r.standard_normal((h, w)), (.6, 4.0))
    spk = (r.uniform(0, 1, (h, w)) > .995) * r.uniform(.4, 1, (h, w))
    t = 1 - .10 * (low - low.min()) / (np.ptp(low) + 1e-6) - .05 * np.abs(fib) / (np.abs(fib).max() + 1e-6) - .25 * gaussian_filter(spk, .8)
    return np.clip(t, .6, 1).astype(np.float32)


class Piece:
    """Pieza de cuero: dibuja(dm, dh, dd, s) traza en coordenadas locales 1× (multiplicadas por SS):
    dm = cuero, dh = calados, dd = zonas de otro tinte (rgb, en una capa propia). pivote en px 1×."""
    def __init__(self, w, h, pivot, dye, draw, seed=0, outline=3):
        self.w, self.h = int(w * SS), int(h * SS); self.pivot = (pivot[0] * SS, pivot[1] * SS)
        m = Image.new('L', (self.w, self.h), 0); hl = Image.new('L', (self.w, self.h), 0)
        col = Image.new('RGB', (self.w, self.h), tuple(int(c * 255) for c in dye))
        draw(ImageDraw.Draw(m), ImageDraw.Draw(hl), ImageDraw.Draw(col), SS)
        a = (np.asarray(m) > 127) & ~(np.asarray(hl) > 127)
        rgb = np.asarray(col, np.float32) / 255 * hide_tex(self.h, self.w, seed)[..., None]
        line = a & ~ero(a, outline)
        rgb[line] = INK
        rgb[~a] = INK
        self.img = Image.fromarray(np.dstack([(rgb * 255 + .5).astype(np.uint8), (a * 255).astype(np.uint8)]), 'RGBA')


def place(T, P, x, y, ang=0., sx=1., sy=1., alpha=1.):
    """Multiplica la pieza en la transmisión T (2×) con su pivote en (x, y) px 1×, girada ang (rad) y escalada."""
    X, Y = x * SS, y * SS; c, s = math.cos(ang), math.sin(ang)
    corners = np.array([[0, 0], [P.w, 0], [0, P.h], [P.w, P.h]], float) - P.pivot
    pts = np.stack([corners[:, 0] * sx * c - corners[:, 1] * sy * s, corners[:, 0] * sx * s + corners[:, 1] * sy * c], 1) + [X, Y]
    x0, y0 = int(math.floor(pts[:, 0].min())) - 1, int(math.floor(pts[:, 1].min())) - 1
    x1, y1 = int(math.ceil(pts[:, 0].max())) + 2, int(math.ceil(pts[:, 1].max())) + 2
    cx0, cy0, cx1, cy1 = max(x0, 0), max(y0, 0), min(x1, WS), min(y1, HS)
    if cx1 <= cx0 or cy1 <= cy0 or abs(sx) < 1e-3 or abs(sy) < 1e-3: return
    a_, b_ = c / sx, s / sx; d_, e_ = -s / sy, c / sy
    cc = P.pivot[0] + a_ * (cx0 - X) + b_ * (cy0 - Y); ff = P.pivot[1] + d_ * (cx0 - X) + e_ * (cy0 - Y)
    out = P.img.transform((cx1 - cx0, cy1 - cy0), Image.AFFINE, (a_, b_, cc, d_, e_, ff), resample=Image.BILINEAR)
    o = np.asarray(out, np.float32) / 255
    al = o[..., 3:4] * alpha
    T[cy0:cy1, cx0:cx1] *= 1 - al * (1 - o[..., :3])


# ── patrones de calado ──
def coin_row(dh, dm, x0, y0, x1, y1, r, gap, S):
    n = max(1, int(math.hypot(x1 - x0, y1 - y0) / gap))
    for k in range(n + 1):
        u = k / max(n, 1); x, y = (x0 + (x1 - x0) * u) * S, (y0 + (y1 - y0) * u) * S
        dh.ellipse([x - r * S, y - r * S, x + r * S, y + r * S], fill=255)
        q = r * .42 * S; dh.rectangle([x - q, y - q, x + q, y + q], fill=0)


def crescents(dh, x0, y0, x1, y1, r, S, row_gap=None):
    row_gap = row_gap or r * 1.25; yy = y0; k = 0
    while yy < y1:
        xx = x0 + (r if k % 2 else 0)
        while xx < x1:
            dh.arc([(xx - r) * S, (yy - r) * S, (xx + r) * S, (yy + r) * S], 20, 160, fill=255, width=max(2, int(r * .35 * S)))
            xx += 2 * r
        yy += row_gap; k += 1


def lattice(dh, x0, y0, x1, y1, step, S, w=.28):
    for yy in np.arange(y0 + step / 2, y1, step):
        for xx in np.arange(x0 + step / 2 * ((yy // step) % 2), x1, step):
            q = step * (.5 - w / 2)
            dh.polygon([(xx * S, (yy - q) * S), ((xx + q) * S, yy * S), (xx * S, (yy + q) * S), ((xx - q) * S, yy * S)], fill=255)


def slits(dh, x0, y0, x1, y1, n, ln, S, ang=0., wid=2.2, seed=0):
    r = np.random.default_rng(seed)
    for _ in range(n):
        x, y = r.uniform(x0, x1), r.uniform(y0, y1); a = ang + r.normal(0, .1); l = ln * r.uniform(.6, 1.2)
        dh.line([((x - math.cos(a) * l / 2) * S, (y - math.sin(a) * l / 2) * S), ((x + math.cos(a) * l / 2) * S, (y + math.sin(a) * l / 2) * S)], fill=255, width=max(2, int(wid * S)))


def poly(d, pts, S, fill=255): d.polygon([(x * S, y * S) for x, y in pts], fill=fill)
def ell(d, cx, cy, rx, ry, S, fill=255): d.ellipse([(cx - rx) * S, (cy - ry) * S, (cx + rx) * S, (cy + ry) * S], fill=fill)
def rivet(dh, x, y, S, r=4.5): ell(dh, x, y, r, r, S); ell(dh, x, y, r * .45, r * .45, S, 0)


# dyes (transmisión)
RAW = (.98, .86, .64); OCHRE = (.96, .70, .30); VERM = (.92, .34, .20); MALA = (.40, .72, .52); INDIGO = (.40, .46, .74)
JADE = (.70, .86, .70); DARKH = (.20, .12, .08)


def build_pieces():
    P = {}
    # ── el viajero (perfil a la derecha) ──
    def head(dm, dh, dd, S):
        poly(dm, [(10, 62), (12, 28), (28, 8), (52, 4), (70, 14), (76, 30), (90, 46), (78, 50), (81, 58), (74, 62), (79, 70), (64, 92), (40, 94), (20, 86)], S)
        poly(dh, [(28, 26), (60, 20), (68, 32), (70, 44), (64, 58), (48, 72), (28, 64)], S)         # cara calada (abierta)
        poly(dh, [(56, 32), (66, 30), (68, 33), (58, 36)], S, 0)                                     # ceja
        ell(dh, 60, 40, 5, 2.6, S, 0)                                                               # ojo
        poly(dh, [(66, 36), (70, 44), (68, 54), (62, 56), (64, 46)], S, 0)                           # perfil de la nariz
        poly(dh, [(40, 56), (66, 54), (66, 58), (40, 61)], S, 0)                                     # bigote
        poly(dh, [(26, 26), (31, 26), (31, 68), (26, 64)], S, 0)                                     # pómulo
        for k in range(3): ell(dh, 52 + k * 7, 78 - k * 4, 2.6, 2.6, S)                             # barba calada
        rivet(dh, 34, 84, S, 4)
    P['cabeza'] = Piece(94, 98, (34, 84), RAW, head, 1)
    def hat(dm, dh, dd, S):
        poly(dm, [(0, 44), (130, 40), (118, 52), (12, 54)], S); poly(dm, [(34, 44), (40, 12), (64, 0), (88, 8), (96, 42)], S)
        poly(dm, [(70, 4), (110, -4 + 6), (96, 14)], S)                                           # pluma
        crescents(dh, 46, 18, 88, 38, 6, S); coin_row(dh, dm, 14, 48, 116, 46, 3.5, 13, S)
    P['sombrero'] = Piece(132, 58, (60, 48), (.34, .22, .16), hat, 2)
    def torso(dm, dh, dd, S):
        poly(dm, [(18, 0), (78, 0), (92, 40), (96, 120), (100, 190), (4, 190), (8, 110), (6, 40)], S)
        lattice(dh, 18, 40, 86, 175, 17, S); poly(dd, [(14, 0), (82, 0), (88, 26), (10, 26)], S, fill=(int(VERM[0] * 255), int(VERM[1] * 255), int(VERM[2] * 255)))
        coin_row(dh, dm, 16, 14, 80, 14, 4, 16, S); rivet(dh, 50, 182, S); rivet(dh, 50, 12, S)
    P['torso'] = Piece(104, 196, (50, 182), OCHRE, torso, 3)
    def cape(dm, dh, dd, S):
        poly(dm, [(30, 0), (60, 0), (64, 40), (70, 150), (54, 178), (20, 186), (0, 170), (8, 60)], S)
        slits(dh, 14, 40, 54, 168, 14, 22, S, math.pi / 2, 2.4, 9); rivet(dh, 45, 10, S)
    P['capa'] = Piece(72, 190, (45, 10), VERM, cape, 4)
    def uarm(dm, dh, dd, S):
        poly(dm, [(8, 0), (32, 0), (34, 70), (26, 88), (10, 86), (4, 66)], S); crescents(dh, 11, 16, 30, 64, 5, S); rivet(dh, 19, 9, S); rivet(dh, 19, 79, S)
    P['brazo'] = Piece(38, 90, (19, 9), MALA, uarm, 5)
    def farm(dm, dh, dd, S):
        poly(dm, [(8, 0), (26, 0), (28, 60), (36, 66), (36, 84), (12, 84), (6, 64)], S); slits(dh, 12, 12, 24, 54, 4, 12, S, math.pi / 2, 2.0, 3)
        poly(dd, [(8, 64), (36, 64), (36, 84), (12, 84)], S, fill=tuple(int(c * 255) for c in RAW)); rivet(dh, 17, 8, S)
    P['antebrazo'] = Piece(38, 86, (17, 8), MALA, farm, 6)
    def thigh(dm, dh, dd, S):
        poly(dm, [(4, 0), (40, 0), (36, 96), (26, 110), (10, 108), (6, 90)], S); lattice(dh, 8, 16, 36, 92, 13, S, .34); rivet(dh, 22, 10, S); rivet(dh, 20, 100, S)
    P['muslo'] = Piece(42, 112, (22, 10), INDIGO, thigh, 7)
    def shin(dm, dh, dd, S):
        poly(dm, [(6, 0), (28, 0), (28, 74), (52, 86), (54, 100), (4, 100), (4, 76)], S); coin_row(dh, dm, 16, 16, 16, 64, 4, 14, S)
        rivet(dh, 16, 8, S)
    P['pierna'] = Piece(56, 102, (16, 8), (.30, .20, .16), shin, 8)
    def book(dm, dh, dd, S):
        poly(dm, [(0, 10), (56, 0), (60, 4), (60, 50), (4, 58), (0, 54)], S); poly(dm, [(60, 4), (118, 12), (120, 58), (64, 50)], S)
        for k in range(6):
            dh.line([(8 * S, (18 + k * 6) * S), (52 * S, (10 + k * 6) * S)], fill=255, width=2 * S // 2 + 1)
            dh.line([(68 * S, (16 + k * 6) * S), (112 * S, (22 + k * 6) * S)], fill=255, width=2 * S // 2 + 1)
        poly(dd, [(0, 54), (60, 50), (120, 58), (120, 64), (60, 56), (0, 60)], S, fill=tuple(int(c * 255) for c in VERM)); poly(dm, [(0, 54), (60, 50), (120, 58), (120, 64), (60, 56), (0, 60)], S)
    P['libro'] = Piece(122, 66, (60, 30), RAW, book, 9)
    def page(dm, dh, dd, S):
        poly(dm, [(0, 0), (56, 8), (58, 54), (2, 46)], S)
        for k in range(5): dh.line([(8 * S, (12 + k * 7) * S), (50 * S, (18 + k * 7) * S)], fill=255, width=2)
    P['pagina'] = Piece(60, 56, (0, 28), RAW, page, 10)
    # ── pájaro de papel ──
    def bbody(dm, dh, dd, S):
        poly(dm, [(0, 14), (40, 6), (62, 0), (52, 12), (40, 20)], S); dh.line([(8 * S, 14 * S), (44 * S, 10 * S)], fill=255, width=2)
    P['pajaro'] = Piece(64, 22, (30, 12), (.97, .90, .78), bbody, 11, 3)
    def wing(dm, dh, dd, S):
        poly(dm, [(0, 40), (10, 0), (40, 40)], S); dh.line([(10 * S, 6 * S), (12 * S, 36 * S)], fill=255, width=2)
    P['ala'] = Piece(42, 42, (20, 40), (.95, .86, .70), wing, 12, 3)
    # ── escenografía del camino ──
    def house(dm, dh, dd, S):
        poly(dm, [(20, 230), (20, 110), (0, 110), (110, 20), (220, 110), (200, 110), (200, 230)], S); poly(dm, [(150, 60), (176, 60), (176, 100), (150, 80)], S)
        poly(dd, [(0, 110), (110, 20), (220, 110)], S, fill=tuple(int(c * 255) for c in VERM)); crescents(dh, 50, 60, 170, 104, 9, S)
        poly(dh, [(92, 160), (128, 160), (128, 226), (92, 226)], S); poly(dm, [(108, 160), (112, 160), (112, 226), (108, 226)], S)
        for wx in (44, 150): poly(dh, [(wx, 132), (wx + 30, 132), (wx + 30, 160), (wx, 160)], S); poly(dm, [(wx + 13, 132), (wx + 17, 132), (wx + 17, 160), (wx + 13, 160)], S)
        lattice(dh, 28, 172, 88, 222, 16, S); lattice(dh, 134, 172, 194, 222, 16, S)
    P['casa'] = Piece(222, 232, (110, 230), RAW, house, 20)
    def mill(dm, dh, dd, S):
        poly(dm, [(40, 330), (58, 90), (120, 90), (138, 330)], S); poly(dm, [(48, 96), (89, 52), (130, 96)], S)
        crescents(dh, 62, 120, 120, 300, 10, S); poly(dh, [(78, 262), (100, 262), (100, 330), (78, 330)], S); ell(dh, 89, 160, 10, 10, S)
        rivet(dh, 89, 80, S, 6)
    P['molino'] = Piece(180, 332, (89, 330), OCHRE, mill, 21)
    def sails(dm, dh, dd, S):
        c = 150
        for k in range(4):
            a = k * math.pi / 2; ca, sa = math.cos(a), math.sin(a)
            def R(u, v): return (c + u * ca - v * sa, c + u * sa + v * ca)
            poly(dm, [R(8, -4), R(146, -4), R(146, 4), R(8, 4)], S); poly(dm, [R(40, 4), R(146, 4), R(146, 34), R(40, 30)], S)
            for j in range(5): poly(dh, [R(46 + j * 20, 8), R(60 + j * 20, 8), R(60 + j * 20, 28), R(46 + j * 20, 27)], S)
        ell(dm, c, c, 12, 12, S); rivet(dh, c, c, S, 5)
    P['aspas'] = Piece(300, 300, (150, 150), RAW, sails, 22)
    def mountains(dm, dh, dd, S):
        poly(dm, [(0, 300), (90, 120), (130, 160), (200, 20), (300, 180), (340, 150), (380, 300)], S)
        for k in range(8):
            y = 70 + k * 30; dh.line([(150 * S, y * S), ((250 + k * 8) * S, (y + 24) * S)], fill=255, width=3 * S)
            dh.line([(40 * S, (220 + k * 10) * S), (120 * S, (200 + k * 10) * S)], fill=255, width=2 * S)
        poly(dd, [(178, 64), (200, 20), (226, 68), (212, 60), (200, 72), (190, 60)], S, fill=(250, 246, 236))
    P['montanas'] = Piece(382, 302, (190, 300), JADE, mountains, 23)
    def city(dm, dh, dd, S):
        poly(dm, [(0, 290), (0, 180), (40, 180), (40, 120), (60, 90), (80, 120), (80, 170), (120, 170), (120, 110), (150, 60), (180, 110),
                  (180, 160), (220, 160), (220, 40), (234, 20), (248, 40), (248, 150), (300, 150), (300, 200), (330, 200), (330, 290)], S)
        ell(dm, 150, 112, 30, 30, S)
        for wx, wy in [(14, 196), (52, 132), (130, 124), (160, 124), (226, 60), (226, 100), (260, 170), (306, 214)]:
            poly(dh, [(wx, wy), (wx + 10, wy), (wx + 10, wy + 22), (wx, wy + 22)], S)
        crescents(dh, 6, 230, 324, 284, 8, S); lattice(dh, 124, 176, 216, 226, 15, S)
    P['ciudad'] = Piece(332, 292, (165, 290), (.86, .56, .30), city, 24)
    # ── capas lejanas y suelo ──
    def hills(dm, dh, dd, S):
        xs = np.arange(0, 1081 + 720, 6); ys = 120 - 46 * (np.sin(xs / 720 * TAU * 1) * .5 + .5) - 26 * (np.sin(xs / 720 * TAU * 3 + 1) * .5 + .5)
        poly(dm, [(0, 200)] + list(zip(xs, ys)) + [(xs[-1], 200)], S)
        for k in range(30):
            x = k * 60 + 10; dh.line([(x * S, 150 * S), ((x + 40) * S, 135 * S)], fill=255, width=2 * S)
    P['cerros'] = Piece(1081 + 720, 200, (0, 200), (.80, .86, .80), hills, 25, 2)
    def ground(dm, dh, dd, S):
        poly(dm, [(0, 0), (1441, 0), (1441, 372), (0, 372)], S)
        poly(dd, [(0, 96), (1441, 96), (1441, 372), (0, 372)], S, fill=(124, 78, 48))
        for x0 in range(0, 1441, 360):
            crescents(dh, x0 + 6, 16, x0 + 354, 48, 9, S)
            for j in range(6): dh.line([((x0 + 20 + j * 56) * S, 70 * S), ((x0 + 60 + j * 56) * S, 64 * S)], fill=255, width=3 * S)
            coin_row(dh, dm, x0 + 10, 112, x0 + 350, 112, 6, 24, S)
            lattice(dh, x0, 150, x0 + 360, 210, 30, S, .5)
            for j in range(4): ell(dh, x0 + 45 + j * 90, 262, 16, 16, S); ell(dh, x0 + 45 + j * 90, 262, 7, 7, S, 0)
            crescents(dh, x0 + 6, 310, x0 + 354, 340, 12, S)
        poly(dm, [(0, 0), (1441, 0), (1441, 6), (0, 6)], S)
    P['suelo'] = Piece(1441, 372, (0, 0), (.74, .52, .30), ground, 26)
    def sun(dm, dh, dd, S):
        c = 80
        for k in range(12):
            a = TAU * k / 12; ca, sa = math.cos(a), math.sin(a)
            def R(u, v): return (c + u * ca - v * sa, c + u * sa + v * ca)
            poly(dm, [R(46, -11), R(66, -8), R(78, 2), R(68, 6), R(50, 11)], S)                  # lenguas de llama
        ell(dm, c, c, 50, 50, S); ell(dh, c, c, 30, 30, S); ell(dm, c, c, 18, 18, S); coin_row(dh, dm, c - 1, c - 40, c - 1, c - 40, 6, 10, S)
        for k in range(8):
            a = TAU * k / 8; ell(dh, c + 40 * math.cos(a), c + 40 * math.sin(a), 5, 5, S)
    P['sol'] = Piece(160, 160, (80, 80), (.98, .62, .24), sun, 27)
    def cloud(dm, dh, dd, S):
        for cx, cy, r in [(40, 50, 30), (80, 36, 38), (126, 46, 32), (160, 56, 24)]: ell(dm, cx, cy, r, r * .8, S)
        poly(dm, [(12, 60), (182, 60), (182, 78), (12, 78)], S)
        for cx, cy, r in [(40, 50, 18), (80, 36, 24), (126, 46, 20)]: dh.arc([(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S], 200, 340, fill=255, width=4 * S)
        coin_row(dh, dm, 30, 68, 170, 68, 4, 20, S)
    P['nube'] = Piece(186, 82, (93, 41), INDIGO, cloud, 28)
    def tuft(dm, dh, dd, S):
        r = np.random.default_rng(5)
        for k in range(9):
            x = 20 + k * 24 + r.uniform(-6, 6); h = r.uniform(140, 300); lean = r.uniform(-30, 30)
            poly(dm, [(x - 10, 320), (x + lean, 320 - h), (x + 10, 320)], S)
        ell(dm, 120, 330, 130, 40, S)
    P['matas'] = Piece(250, 372, (125, 372), (.34, .26, .20), tuft, 29)
    def post(dm, dh, dd, S):
        poly(dm, [(52, 360), (52, 40), (68, 40), (68, 360)], S); poly(dm, [(10, 40), (130, 50), (150, 76), (130, 100), (10, 92)], S)
        slits(dh, 24, 56, 120, 86, 4, 40, S, 0, 3, 3)
    P['poste'] = Piece(152, 362, (60, 360), (.36, .24, .18), post, 30)
    return P


# ═══════════════════ el viajero ═══════════════════
TX = 392.0                         # posición del viajero (camina en el sitio; el mundo pasa)


def ik(sh, tg, L1, L2, bend=1):
    d = np.array(tg) - np.array(sh); D = float(np.clip(np.linalg.norm(d), abs(L1 - L2) + 1, L1 + L2 - 1))
    a = math.atan2(d[1], d[0]); b = math.acos(np.clip((L1 * L1 + D * D - L2 * L2) / (2 * L1 * D), -1, 1))
    return np.array(sh) + L1 * np.array([math.cos(a + bend * b), math.sin(a + bend * b)])


TS = 1.24                          # escala del títere del viajero


def traveler_pose(t):
    g = STEPS / 2 * t / DUR                                                        # zancadas
    trem = 1.4 * math.sin(TAU * 7 * t / DUR) + .8 * math.sin(TAU * 13 * t / DUR + 1)
    bob = 5 * abs(math.sin(TAU * g))
    hip = np.array([TX + trem * .4, GROUND - TS * (202 - bob + 5)])
    lean = .07 + .012 * math.sin(TAU * 11 * t / DUR)
    legs = []
    for k in (0, 1):
        p = TAU * (g + .5 * k)
        th = .36 * math.sin(p)                                                     # adelante = positivo
        kn = .55 * max(0., math.sin(p + 1.9)) + .05
        legs.append((th, kn))
    return g, hip, lean, legs, trem


def draw_traveler(T, P, t, birth_page):
    g, hip, lean, legs, trem = traveler_pose(t)
    V = lambda x, y: np.array([x, y], float) * TS
    pl = lambda nm, p, a, sx=1., sy=1.: place(T, P[nm], p[0], p[1], a, sx=sx * TS, sy=sy * TS)
    neck = hip + V(math.sin(lean) * 176, -math.cos(lean) * 176)
    sh = hip + V(math.sin(lean) * 160 + 6, -math.cos(lean) * 160)
    hand = neck + V(112, 74 + 2 * math.sin(TAU * g))
    cape_a = -.10 - .06 * math.sin(TAU * g + .8) - .03 * math.sin(TAU * 2 * g)
    def leg(th, kn):
        a = -th + lean * .3
        pl('muslo', hip, a)
        pl('pierna', hip + V(-math.sin(a) * 92, math.cos(a) * 92), a + kn)
    def arm(s0, h0):
        el = ik(s0, h0, 70 * TS, 64 * TS, -1)
        pl('brazo', s0, math.atan2(el[1] - s0[1], el[0] - s0[0]) - math.pi / 2)
        pl('antebrazo', el, math.atan2(h0[1] - el[1], h0[0] - el[0]) - math.pi / 2)
    # brazo de atrás, pierna de atrás, capa, torso, pierna de delante, cabeza, sombrero, libro, brazo de delante
    arm(sh + V(-6, 4), hand + V(-10, 6))
    leg(*legs[1])
    pl('capa', sh + V(-22, -4), cape_a + lean)
    pl('torso', hip, lean)
    leg(*legs[0])
    hd = neck + V(2, 2); ha = .18 + .03 * math.sin(TAU * 3 * t / DUR)                          # mira el libro
    pl('cabeza', hd, ha)
    pl('sombrero', hd + V(math.sin(ha) * 70 + 12, -math.cos(ha) * 70), ha - .05)
    bk = hand + V(18, -10); ba = -.32 + .03 * math.sin(TAU * g)
    pl('libro', bk, ba)
    if birth_page is not None:                                                    # pasa una página (pieza que gira sobre el lomo)
        sx = math.cos(math.pi * birth_page)
        pl('pagina', bk + V(1, -2), ba, sx=sx if abs(sx) > .05 else .05)
    arm(sh, hand)
    return neck, hand, bk


def bird_path(u, bk):
    p0 = np.array(bk) + [0, -20]; p1 = np.array([880., 1060.]); p2 = np.array([1200., 640.])
    q = (1 - u) ** 2 * p0 + 2 * (1 - u) * u * p1 + u * u * p2
    d = 2 * (1 - u) * (p1 - p0) + 2 * u * (p2 - p1)
    return q, math.atan2(d[1], d[0])


# ═══════════════════ texto: placa de cuero con letras caladas ═══════════════════
def font(path, px, wght=None):
    f = ImageFont.truetype(path, px)
    if wght:
        try: f.set_variation_by_axes([wght])
        except Exception: pass
    return f


def layout_text():
    T = CFG['tipografia']; kw = (CFG.get('PALABRA_CLAVE') or '').lower()
    f_ph = font(F_ROM, T['frase_px'], 700); f_hook = font(F_SC, T['gancho_px']); f_sig = font(F_IT, T['firma_px'], 600)
    lines = [l.strip() for l in CFG['FRASE'].split('|')]
    base = Image.new('L', (W, H), 0); acc = Image.new('L', (W, H), 0)
    db, da = ImageDraw.Draw(base), ImageDraw.Draw(acc); items = []
    y = SAFE_TOP + 92; x = MARGIN_L; tr = .2 * T['gancho_px']
    for ch in CFG['GANCHO'].upper():
        db.text((x, y), ch, font=f_hook, fill=255, anchor='ls'); x += f_hook.getlength(ch) + tr
    items.append(((MARGIN_L, y - int(T['gancho_px'] * .72), int(x - tr), y + 4), 'gancho'))
    lh = int(T['frase_px'] * 1.04); y += 22 + lh
    for ln in lines:
        x = MARGIN_L
        for w in ln.split(' '):
            core = ''.join(c for c in w.lower() if c.isalpha())
            d = da if (kw and core == kw) else db
            d.text((x, y), w, font=f_ph, fill=255, anchor='ls')
            items.append((d.textbbox((x, y), w, font=f_ph, anchor='ls'), f'frase:{w}'))
            x += f_ph.getlength(w + ' ')
        y += lh
    y += int(T['firma_px'] * .3) - int(lh * .25)
    db.text((MARGIN_L, y), CFG['AUTOR'], font=f_sig, fill=255, anchor='ls')
    items.append((db.textbbox((MARGIN_L, y), CFG['AUTOR'], font=f_sig, anchor='ls'), 'firma'))
    return np.asarray(base, np.float32) / 255, np.asarray(acc, np.float32) / 255, items, lines


def validate_static(items, lines):
    errs = []
    words = [w for w in CFG['FRASE'].replace('|', ' ').split() if any(c.isalnum() for c in w)]
    if len(words) > 20: errs.append(f'la frase tiene {len(words)} palabras (máx. 20)')
    if not 3 <= len(lines) <= 4: errs.append(f'la frase ocupa {len(lines)} líneas (deben ser 3-4)')
    if CFG['tipografia']['frase_px'] < 64: errs.append('cuerpo de la frase < 64 px')
    for (x0, y0, x1, y1), name in items:
        if y0 < SAFE_TOP or y1 > SAFE_BOTTOM or x1 > SAFE_RIGHT or x0 < 0: errs.append(f'{name} fuera de la zona segura: {(x0, y0, x1, y1)}')
    return errs, len(words)


def build_plaque(tb, ta, items):
    """Placa de cuero oscuro con borde calado; las letras son calados (la de acento lleva un tinte ámbar)."""
    xs = [b[0][0] for b in items] + [b[0][2] for b in items]; ys = [b[0][1] for b in items] + [b[0][3] for b in items]
    x0, y0, x1, y1 = min(xs) - 52, min(ys) - 46, max(xs) + 56, max(ys) + 44
    mult = np.ones((HS, WS, 3), np.float32)
    m = Image.new('L', (WS, HS), 0); hl = Image.new('L', (WS, HS), 0); dm, dh = ImageDraw.Draw(m), ImageDraw.Draw(hl); S = SS
    poly(dm, [(x0 + 18, y0), (x1 - 18, y0), (x1, y0 + 18), (x1, y1 - 18), (x1 - 18, y1), (x0 + 18, y1), (x0, y1 - 18), (x0, y0 + 18)], S)
    coin_row(dh, dm, x0 + 18, y0 + 13, x1 - 18, y0 + 13, 5, 22, S); coin_row(dh, dm, x0 + 18, y1 - 13, x1 - 18, y1 - 13, 5, 22, S)
    coin_row(dh, dm, x0 + 13, y0 + 30, x0 + 13, y1 - 30, 5, 22, S); coin_row(dh, dm, x1 - 13, y0 + 30, x1 - 13, y1 - 30, 5, 22, S)
    for cx, cy in [(x0 + 30, y0 + 30), (x1 - 30, y0 + 30), (x0 + 30, y1 - 30), (x1 - 30, y1 - 30)]:
        dh.arc([(cx - 12) * S, (cy - 12) * S, (cx + 12) * S, (cy + 12) * S], 0, 300, fill=255, width=3 * S)
    dh.line([((x0 + 26) * S, (y0 + 26) * S), ((x1 - 26) * S, (y0 + 26) * S)], fill=255, width=2 * S)
    dh.line([((x0 + 26) * S, (y1 - 26) * S), ((x1 - 26) * S, (y1 - 26) * S)], fill=255, width=2 * S)
    a = (np.asarray(m) > 127) & ~(np.asarray(hl) > 127)
    tb2 = zoom(tb, SS, order=1) > .5; ta2 = zoom(ta, SS, order=1) > .5
    a &= ~(tb2 | ta2)
    pl = hx(CFG['colores']['placa']) * 1.0
    tex = hide_tex(HS, WS, 77)
    line = a & ~ero(a, 3)
    mult[a] = (.6 * pl[None, :] * tex[a][:, None]).astype(np.float32); mult[line] = INK * .7
    mult[ta2] = hx(CFG['colores']['acento'])                                       # la palabra clave: tinte ámbar en el calado
    # cordones a la viga
    img = Image.fromarray((mult * 255).astype(np.uint8)); d = ImageDraw.Draw(img)
    for cx in (x0 + 60, x1 - 60):
        d.line([(cx * S, 64 * S), (cx * S, y0 * S)], fill=(40, 26, 20), width=3 * S)
    mult = np.asarray(img, np.float32) / 255
    return mult, (x0, y0, x1, y1)


# ═══════════════════ la película ═══════════════════
class Film:
    def __init__(self):
        self.tb, self.ta, self.items, self.lines = layout_text(); self.tmask = np.maximum(self.tb, self.ta)
        self.P = build_pieces()
        self.plaque, self.pbox = build_plaque(self.tb, self.ta, self.items)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); self.xx, self.yy = xx, yy
        r = np.random.default_rng(9)
        weave = 1 + .022 * np.sin(TAU * xx / 3.3) * np.sin(TAU * yy / 3.1)
        blot = gaussian_filter(r.standard_normal((H // 16, W // 16)), 3); blot = zoom(blot, (H / blot.shape[0], W / blot.shape[1]), order=1)[:H, :W]; blot /= np.abs(blot).max()
        spk = gaussian_filter(r.standard_normal((H, W)), .7); spk /= np.abs(spk).max()
        edge = np.minimum(np.minimum(xx, W - xx), np.minimum(yy, H - yy))
        self.cloth = (weave * (1 + .05 * blot) * (1 + .03 * spk) * (.86 + .14 * c01(edge / 120))).astype(np.float32)
        r = np.random.default_rng(12); n = 46
        self.dust = (r.uniform(40, 1040, n), r.uniform(880, 1840, n), r.uniform(10, 40, n), r.integers(1, 3, n), r.uniform(0, TAU, n), r.uniform(2, 7, n))
        self.frame_mask = np.zeros((H, W), bool); self.frame_mask[:64] = True; self.frame_mask[:, :30] = True; self.frame_mask[:, -30:] = True; self.frame_mask[-40:] = True

    def lamps(self, t):
        c = lamp_col(t).astype(np.float32)
        d1 = (self.xx - 520) ** 2 + (self.yy - 1300) ** 2; d2 = (self.xx - 420) ** 2 + (self.yy - 420) ** 2
        L1 = (np.exp(-d1 / (2 * 640 ** 2)) + 1.1 * np.exp(-d1 / (2 * 240 ** 2))) * flicker(t, 1)
        L2 = (1.5 * np.exp(-d2 / (2 * 560 ** 2)) + .6 * np.exp(-d2 / (2 * 300 ** 2))) * flicker(t, 2) * (1 + .32 * flare(t))
        return (L1 + L2)[..., None] * c[None, None]

    def frame(self, phi, n=0):
        t = phi * DUR; P = self.P
        new = lambda: np.ones((HS, WS, 3), np.float32)
        # ── fondo (cielo y cerros): lejos de la tela → borroso y pálido ──
        Tb = new()
        s = .5 - .5 * math.cos(TAU * t / DUR)
        place(Tb, P['sol'], 958, 690 - 150 * s, .16 * math.sin(TAU * t / DUR) + .02 * math.sin(TAU * 5 * t / DUR))
        for i, (x0, y0, amp) in enumerate([(930, 930, 30), (690, 1010, 40), (160, 975, 26)]):
            place(Tb, P['nube'], x0 + amp * math.sin(TAU * t / DUR + i * 2.1), y0 + 4 * math.sin(TAU * 2 * t / DUR + i), .02 * math.sin(TAU * 3 * t / DUR + i))
        place(Tb, P['cerros'], -((V_FAR * t) % P_FAR), GROUND + 30)
        Tb = 1 - .72 * (1 - gaussian_filter(Tb, (2.6 * SS, 2.6 * SS, 0)))
        # ── plano medio: el camino que se arma (casa, molinos, montañas, ciudad) ──
        Tm = new()
        for k, (nm, x0, sc) in enumerate(MIDS):
            x = belt_x(x0, t, V_MID, BELT, 220); trem = 1.2 * math.sin(TAU * (5 + k) * t / DUR + k)
            if -280 < x < W + 280:
                place(Tm, P[nm], x, GROUND + 4 + trem * .3, .006 * math.sin(TAU * (3 + k) * t / DUR + k), sx=sc * .8, sy=sc * .8)
                if nm == 'molino':
                    place(Tm, P['aspas'], x, GROUND + 4 - 250 * sc * .8, TAU * 2 * t / DUR * (1 if k == 1 else -1) + k, sx=sc * .8, sy=sc * .8)
        Tm = 1 - .86 * (1 - gaussian_filter(Tm, (1.1 * SS, 1.1 * SS, 0)))
        # ── primer plano sobre la tela: suelo, viajero, pájaros, varillas ──
        T = new()
        place(T, P['suelo'], -((V_GR * t) % 360), GROUND)
        page = None
        for tb in BIRDS_T:
            u = ((t - tb + .35) % DUR) / .35
            if u < 1: page = u
        neck, hand, bk = draw_traveler(T, P, t, page)
        for tb in BIRDS_T:
            age = (t - tb) % DUR
            if age < BIRD_LIFE:
                u = age / BIRD_LIFE; q, a = bird_path(e_io(u) * .85 + u * .15, bk)
                sc = 1.75 * min(1., .25 + age / .45 * .75) * (1 - .25 * u); fl = math.sin(TAU * 3.2 * age)
                fy = sc * (.25 + .75 * abs(fl)) * (1 if fl >= 0 else -1)
                place(T, P['ala'], q[0] - 4 * sc, q[1] - 2 * sc, a * .3 - .5, sx=sc, sy=fy)
                place(T, P['pajaro'], q[0], q[1], a * .5, sx=sc, sy=sc)
                place(T, P['ala'], q[0] + 6 * sc, q[1] - 2 * sc, a * .3 - .3, sx=sc, sy=fy)
        img = Image.new('L', (WS, HS), 0); d = ImageDraw.Draw(img)
        for (px, py), (bx_, by_) in [(neck + [0, 20], (TX - 120, H + 40)), (hand, (TX + 180, H + 40))]:
            d.line([(px * SS, py * SS), (bx_ * SS, by_ * SS)], fill=255, width=2 * SS)
        rod = gaussian_filter(np.asarray(img, np.float32) / 255, 1.6)
        T *= (1 - .4 * rod)[..., None]
        T *= Tb * Tm
        # ── fuera de la tela, cerca de la lámpara: grande y borroso ──
        Tf = new()
        for k, (nm, x0, sc) in enumerate([('matas', 0, 1.3), ('poste', 1440, 1.2), ('matas', 2880, 1.6)]):
            x = belt_x(x0, t, V_FG, V_FG * DUR, 400)
            if -450 < x < W + 450: place(Tf, P[nm], x, H + 40, .02 * math.sin(TAU * 2 * t / DUR + k), sx=sc, sy=sc)
        y0 = 1200 * SS; Tf[y0:] = 1 - .8 * (1 - gaussian_filter(Tf[y0:], (16, 16, 0))); T *= Tf
        T *= self.plaque
        T = T.reshape(H, SS, W, SS, 3).mean((1, 3))
        # polvo en el haz de la lámpara: sombras suaves que flotan
        dx, dy, amp, m, ph, rr = self.dust; dm = np.zeros((H // 4, W // 4), np.float32)
        px = (dx + amp * np.sin(TAU * m * t / DUR + ph)) / 4; py = (dy + amp * .7 * np.cos(TAU * m * t / DUR + ph * 1.3)) / 4
        for i in range(len(px)):
            xi, yi = int(px[i]), int(py[i])
            if 0 <= xi < W // 4 and 0 <= yi < H // 4: dm[yi, xi] += 1
        dm = zoom(gaussian_filter(dm, 1.2), (H / dm.shape[0], W / dm.shape[1]), order=1)[:H, :W]
        T *= (1 - .55 * np.clip(dm, 0, 1))[..., None]
        hdr = 1.45 * self.lamps(t) * T * self.cloth[..., None]
        img = 1 - np.exp(-hdr)
        bright = np.clip(img - .55, 0, 1); bs = gaussian_filter(bright[::4, ::4], (6, 6, 0)); bloom = zoom(bs, (H / bs.shape[0], W / bs.shape[1], 1), order=1)[:H, :W]
        img = img + .22 * bloom * np.array([1., .8, .55], np.float32)
        vig = c01(np.hypot((self.xx - W / 2) / (W * .75), (self.yy - H * .55) / (H * .62)) - .45) ** 1.5
        img = img * (1 - .7 * vig[..., None]) + np.array([.16, .07, .03], np.float32) * (.7 * vig[..., None])
        img = np.clip(img, 0, 1)
        # el marco del teatro: laca oscura con la luz que se derrama en sus bordes
        fm = self.frame_mask; lc = lamp_col(t)
        img[fm] = np.array([.16, .07, .045], np.float32)
        edge = dil(fm, 4) & ~fm; img[edge] = img[edge] * .6 + (lc * .5).astype(np.float32) * .4
        g = np.random.default_rng(n % (N - 1)).normal(0, 1, (H // 2, W // 2)).astype(np.float32)
        img = img + np.repeat(np.repeat(g, 2, 0), 2, 1)[..., None] * .006
        return np.clip(img, 0, 1).astype(np.float32)

    def contrast_check(self, img):
        L = lum(img); worst = (99., '')
        for bb, name in self.items:
            x0, y0, x1, y1 = (int(round(v)) for v in bb)
            x0, y0 = max(x0 - 6, 0), max(y0 - 6, 0); x1, y1 = min(x1 + 6, W), min(y1 + 6, H)
            tm = self.tmask[y0:y1, x0:x1]; core = ero(tm, 1) > .95
            if not core.any(): core = tm > .9
            bgm = (dil(tm, 3) < .02) & (dil(tm, 6) > .02)
            lt, lb = L[y0:y1, x0:x1][core], L[y0:y1, x0:x1][bgm]
            if len(lt) and len(lb): worst = min(worst, (cratio(np.percentile(lt, 2), np.percentile(lb, 98)), name))
        return worst


def to8(img): return (np.clip(img, 0, 1) * 255 + .5).astype(np.uint8)


_FILM = None


def _work(n):
    phi = (n % (N - 1)) / (N - 1); img = _FILM.frame(phi, n % (N - 1)); b = to8(img)
    return n, b.tobytes(), _FILM.contrast_check(img), (hashlib.md5(b.tobytes()).hexdigest() if n in (0, N - 1) else None)


def main():
    global _FILM
    ap = argparse.ArgumentParser(); ap.add_argument('--stills', nargs='*', type=float); ap.add_argument('--jobs', type=int, default=4); a = ap.parse_args()
    film = Film(); _FILM = film
    errs, nw = validate_static(film.items, film.lines)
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
