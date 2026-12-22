#!/usr/bin/env python3
"""Alquimia Visual — renderizador en estilo Neon Tubes (tubos de vidrio con gas sobre tableros pintados, en una calle
mojada de noche).

Lee config.json y:
  * valida las reglas de ALQUIMIA.md (palabras, líneas, tamaño, zona segura, contraste ≥ 7:1 en cada cuadro);
  * la frase es un letrero: cada letra es un tubo de vidrio (sección de cilindro: columna de gas, núcleo casi blanco,
    borde de vidrio) sobre un tablero azul noche atornillado a la pared de ladrillo; «examen» va en otro gas (violeta);
  * METAFORA "gato-y-charco-de-neon" (protagonista: un animal; ALQUIMIA.md §9): un gato negro sentado junto a un
    charco mira su reflejo; una gota rompe el reflejo en ondas; el gato levanta la cabeza; la palabra «examen» falla,
    parpadea y se enciende de golpe; el letrero del ojo parpadea; el gato vuelve a mirarse y el agua queda quieta;
  * capas con profundidad: cielo y callejón del fondo con ventanas (paralaje lento), la fachada con los letreros,
    el letrero colgante del ojo (algo más cerca), el gato y la calle mojada con su charco, lluvia cercana desenfocada;
    lluvia fina, salpicaduras y niebla baja; una luz de letrero fuera de cuadro cambia de color en el ciclo;
  * la luz de los tubos ilumina el ladrillo, el tablero, el gato y la lluvia, y se dobla en el charco y el asfalto;
  * todo es cíclico: φ = (n mod (N-1)) / (N-1); el último cuadro es, bit a bit, el primero;
  * codifica en H.264 (-qp 14) y guarda la miniatura PNG del cuadro 0.
EVENTOS da los tiempos (gota, ondas, parpadeo, encendido, ojo, gato): efectos.py los lee de aquí.
"""
import argparse, hashlib, json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, minimum_filter, maximum_filter, zoom, distance_transform_edt, map_coordinates

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
W, H, FPS, DUR = CFG['ANCHO'], CFG['ALTO'], CFG['FPS'], CFG['DURACION_S']
N = int(round(FPS * DUR))
SS = 2
BUILD = os.path.join(HERE, 'build'); os.makedirs(BUILD, exist_ok=True)
SAFE_TOP, SAFE_BOTTOM, SAFE_RIGHT = round(.12 * H), round(.80 * H), round(.85 * W)
TAU = 2 * math.pi
FONTS = os.path.join(HERE, 'fonts')
F_TUBE, F_CAPS, F_SIG = (os.path.join(FONTS, f) for f in ('Quicksand-VF.ttf', 'BarlowCondensed-SemiBold.ttf', 'BarlowCondensed-MediumItalic.ttf'))
MARGIN_L = 104


def hx(h): h = h.lstrip('#'); return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255


def lum(rgb):
    c = np.asarray(rgb, np.float64); c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    return c[..., 0] * .2126 + c[..., 1] * .7152 + c[..., 2] * .0722


def cratio(a, b): return (max(a, b) + .05) / (min(a, b) + .05)
def c01(x): return np.clip(x, 0., 1.)
def ss(a, b, x): u = c01((np.asarray(x, np.float64) - a) / (b - a)); return u * u * (3 - 2 * u)
def sss(a, b, x): return float(ss(a, b, x))
def ero(m, r): return minimum_filter(m, size=2 * r + 1)
def dil(m, r): return maximum_filter(m, size=2 * r + 1)
def up4(a): return zoom(a, (H / a.shape[0], W / a.shape[1]) + ((1,) if a.ndim == 3 else ()), order=1)[:H, :W]


# ═══════════════════ la calle ═══════════════════
WALL_BASE = 1380                  # pie de la fachada: la calle refleja lo de arriba respecto a esta línea
FACADE_X1 = 930                   # a la derecha, el callejón
CORNICE = 150
BOARD = (48, 206, 902, 1004)      # tablero del letrero de la frase
SHOP = (60, 1060, 760, 1380)      # cierre metálico de la tienda
EYE_C = (918, 1150)               # letrero colgante del ojo (centro)
PUD_C, PUD_R = (600, 1700), (385, 135)
CAT_X, CAT_Y = 330, 1604          # el gato: pie de las patas

COL_TUBE, COL_ACC = hx(CFG['colores']['tubo']), hx(CFG['colores']['acento'])
COL_PALE = np.array([.93, .86, 1.0], np.float32)            # tubo que falla: blanco lavanda pálido
COL_EYE = np.array([.62, .36, 1.0], np.float32)
COL_HOOK = np.array([.80, 1.0, .97], np.float32)
WASH = [np.array([.12, .95, .85]), np.array([.55, .30, 1.0]), np.array([1.0, .25, .70])]   # turquesa → violeta → magenta


def wash_col(t):
    p = (t % DUR) / DUR * 3; i = int(p) % 3; u = p - int(p); u = u * u * (3 - 2 * u)
    return (WASH[i] * (1 - u) + WASH[(i + 1) % 3] * u).astype(np.float32)


def camx(t): return 6 * math.sin(TAU * t / DUR) + 2 * math.sin(TAU * 2 * t / DUR + 1)


# ═══════════════════ calendario ═══════════════════
DROP = {'cae': 1.62, 'golpe': 2.00, 'xy': (346, 1744)}       # la gota grande rompe el reflejo del gato
FLICK = (2.7, 4.45)                                           # «examen» falla y parpadea
STRIKE = 4.45                                                 # arranque: 100 % 50 ms, bajo 70 ms, 70 %, bajo, sube 0,1 s
EYE_BLINK = [(4.50, 4.70), (8.20, 8.36), (8.52, 8.66)]        # el ojo cierra (circuito alterno)
CAT_UP = (2.15, 2.75)                                         # el gato levanta la cabeza hacia el letrero
CAT_DOWN = (8.9, 10.1)                                        # y vuelve a mirarse en el charco
DRIZZLE = (2.2, 9.4)                                          # sólo en esta ventana caen gotas en el charco


def _flicker_steps():
    r = np.random.default_rng(7); t = FLICK[0]; steps = []
    while t < FLICK[1] - .08:
        d = r.uniform(.04, .22); lvl = r.choice([.0, .25, .55, .9], p=[.35, .25, .25, .15]); steps.append((round(t, 3), float(lvl))); t += d
    return steps


FLICK_STEPS = _flicker_steps()


def examen_state(t):
    """(intensidad 0..1.2, palidez 0..1). Nunca baja de lo que mantiene la palabra legible (ver contrast_check)."""
    if FLICK[0] <= t < STRIKE:
        lvl = 0.
        for t0, l in FLICK_STEPS:
            if t >= t0: lvl = l
        return .62 + .2 * lvl, 1.0
    if STRIKE <= t < STRIKE + .45:
        u = t - STRIKE
        if u < .05: return 1.25, .1
        if u < .12: return .64, .7
        if u < .17: return .95, .3
        if u < .24: return .66, .6
        return .7 + .55 * sss(.24, .34, u) - .05 * sss(.34, .45, u), .5 * (1 - sss(.24, .45, u))
    if FLICK[0] - .6 <= t < FLICK[0]:                         # antes de fallar: se pone pálido y tiembla
        u = (t - FLICK[0] + .6) / .6; return 1 - .25 * u + .05 * math.sin(TAU * 31 * t), u
    return 1.0, 0.


def eye_open(t): return not any(a <= t < b for a, b in EYE_BLINK)


def cat_look(t):
    """0 = mira su reflejo, 1 = mira el letrero."""
    return sss(*CAT_UP, t) * (1 - sss(*CAT_DOWN, t))


def _drizzle_rings():
    r = np.random.default_rng(11); out = []; t = DRIZZLE[0]
    while t < DRIZZLE[1]:
        a = r.uniform(0, TAU); rr = math.sqrt(r.uniform(0, 1)) * .85
        x, y = PUD_C[0] + math.cos(a) * rr * PUD_R[0], PUD_C[1] + math.sin(a) * rr * PUD_R[1]
        out.append((round(t, 3), x, y, r.uniform(.35, .8))); t += r.exponential(.16)
    return out


RINGS = [(DROP['golpe'], DROP['xy'][0], DROP['xy'][1], 2.6)] + _drizzle_rings()

EVENTOS = {
    'brillo_letras': [0.30, 1.40],     # la corriente recorre los tubos de la frase (legibles desde el cuadro 0)
    'gota_cae': DROP['cae'], 'gota_golpe': DROP['golpe'],
    'parpadeo': [t for t, _ in FLICK_STEPS], 'parpadeo_ventana': list(FLICK), 'encendido': STRIKE,
    'ojo': [a for a, _ in EYE_BLINK] + [b for _, b in EYE_BLINK],
    'gato_sube': CAT_UP[0], 'gato_baja': CAT_DOWN[0],
    'ondas': [(t, x) for t, x, _, _ in RINGS],
}


# ═══════════════════ texto: tubos de vidrio ═══════════════════
def font(path, px, wght=None):
    f = ImageFont.truetype(path, px)
    if wght:
        try: f.set_variation_by_axes([wght])
        except Exception: pass
    return f


def layout_text():
    T = CFG['tipografia']; kw = (CFG.get('PALABRA_CLAVE') or '').lower()
    f_ph = font(F_TUBE, T['frase_px'] * SS, 700); f_hook = font(F_CAPS, T['gancho_px'] * SS); f_sig = font(F_SIG, T['firma_px'] * SS)
    lines = [l.strip() for l in CFG['FRASE'].split('|')]
    groups = {k: Image.new('L', (W * SS, H * SS), 0) for k in ('gancho', 'frase', 'clave', 'firma')}
    D = {k: ImageDraw.Draw(v) for k, v in groups.items()}; items = []
    y = SAFE_TOP + 86; x = MARGIN_L; tr = .22 * T['gancho_px']
    for ch in CFG['GANCHO'].upper():
        D['gancho'].text((x * SS, y * SS), ch, font=f_hook, fill=255, anchor='ls'); x += f_hook.getlength(ch) / SS + tr
    items.append(((MARGIN_L, y - int(T['gancho_px'] * .72), int(x - tr), y + 4), 'gancho'))
    lh = int(T['frase_px'] * 1.08); y += 34 + int(lh * .82)
    for ln in lines:
        x = MARGIN_L
        for w in ln.split(' '):
            core = ''.join(c for c in w.lower() if c.isalpha())
            g = 'clave' if (kw and core == kw) else 'frase'
            D[g].text((x * SS, y * SS), w, font=f_ph, fill=255, anchor='ls')
            bb = D[g].textbbox((x * SS, y * SS), w, font=f_ph, anchor='ls')
            items.append((tuple(v / SS for v in bb), f'frase:{w}'))
            x += f_ph.getlength(w + ' ') / SS
        y += lh
    y += int(T['firma_px'] * .2) - int(lh * .18)
    D['firma'].text((MARGIN_L * SS, y * SS), CFG['AUTOR'], font=f_sig, fill=255, anchor='ls')
    bb = D['firma'].textbbox((MARGIN_L * SS, y * SS), CFG['AUTOR'], font=f_sig, anchor='ls')
    items.append((tuple(v / SS for v in bb), 'firma'))
    tubes = {}
    for k, im in groups.items():
        m2 = np.asarray(im, np.float32) / 255
        d = distance_transform_edt(m2 > .5).astype(np.float32)
        hw = max(2., np.percentile(d[d > 0], 97)) if (d > 0).any() else 2.
        r = c01(d / hw)                                                         # 0 en el borde, 1 en el eje
        h = np.sqrt(c01(1 - (1 - r) ** 2))                                     # altura del cilindro
        core = c01((r - .45) / .5) ** 1.5
        def down(a): return a.reshape(H, SS, W, SS).mean((1, 3))
        tubes[k] = (down(m2), down(m2 * h), down(m2 * core))
    return tubes, items, lines


def validate_static(items, lines):
    errs = []
    words = [w for w in CFG['FRASE'].replace('|', ' ').split() if any(c.isalnum() for c in w)]
    if len(words) > 20: errs.append(f'la frase tiene {len(words)} palabras (máx. 20)')
    if not 3 <= len(lines) <= 4: errs.append(f'la frase ocupa {len(lines)} líneas (deben ser 3-4)')
    if CFG['tipografia']['frase_px'] < 64: errs.append('cuerpo de la frase < 64 px')
    for (x0, y0, x1, y1), name in items:
        if y0 < SAFE_TOP or y1 > SAFE_BOTTOM or x1 > SAFE_RIGHT or x0 < 0: errs.append(f'{name} fuera de la zona segura: {(x0, y0, x1, y1)}')
    return errs, len(words)


# ═══════════════════ piezas dibujadas ═══════════════════
def tube_from_poly(polys, width, S=SS):
    """Tubos desde polilíneas (en px 1×): máscara, altura del cilindro y núcleo, a 1×."""
    im = Image.new('L', (W * S, H * S), 0); d = ImageDraw.Draw(im)
    for p in polys:
        pts = [(x * S, y * S) for x, y in p]
        d.line(pts, fill=255, width=int(width * S), joint='curve')
        r = width * S / 2
        for x, y in (pts[0], pts[-1]): d.ellipse([x - r, y - r, x + r, y + r], fill=255)
    m2 = np.asarray(im, np.float32) / 255; dd = distance_transform_edt(m2 > .5).astype(np.float32); r = c01(dd / (width * S / 2))
    h = np.sqrt(c01(1 - (1 - r) ** 2)); core = c01((r - .45) / .5) ** 1.5
    dn = lambda a: a.reshape(H, S, W, S).mean((1, 3))
    return dn(m2), dn(m2 * h), dn(m2 * core)


def eye_polys(open_):
    cx, cy = EYE_C; a = 92; b = 50
    th = np.linspace(0, math.pi, 40)
    upper = [(cx - a * math.cos(u), cy - b * math.sin(u)) for u in th]
    lower = [(cx - a * math.cos(u), cy + b * math.sin(u) * (1 if open_ else .12)) for u in th]
    polys = [upper, lower] if open_ else [[(cx - a * math.cos(u), cy + 10 + b * .5 * math.sin(u)) for u in th]]
    if open_:
        iris = [(cx + 30 * math.cos(u), cy + 30 * math.sin(u)) for u in np.linspace(0, TAU, 50)]
        polys.append(iris)
    lashes = [[(cx + 92 * math.cos(u) * .9, cy + (b if open_ else 22) * math.sin(u) * .9 + 6), (cx + 112 * math.cos(u), cy + (b + 22 if open_ else 40) * math.sin(u) + 6)] for u in np.linspace(.5, math.pi - .5, 5)]
    return polys + lashes


# ═══════════════════ el gato ═══════════════════
def cat_mask(look, tail_ph, ear):
    """Silueta del gato sentado, mirando a la derecha (2×). look: 0 abajo (charco) … 1 arriba (letrero)."""
    S = SS; im = Image.new('L', (520 * S, 420 * S), 0); d = ImageDraw.Draw(im)
    ox, oy = 200, 380                                                           # pie en (ox, oy) del lienzo local
    def P(x, y): return ((ox + x) * S, (oy + y) * S)
    def E(cx, cy, rx, ry): d.ellipse([P(cx - rx, cy - ry), P(cx + rx, cy + ry)], fill=255)
    E(-18, -48, 64, 50)                                                         # muslo
    E(0, -98, 50, 82)                                                           # cuerpo
    E(22, -130, 36, 52)                                                         # pecho
    d.polygon([P(18, -112), P(44, -112), P(48, -4), P(28, -4)], fill=255)       # pata delantera
    d.polygon([P(4, -100), P(24, -100), P(30, -4), P(12, -4)], fill=255)
    E(40, -6, 16, 7); E(22, -6, 15, 7)                                          # patas
    # cola: rodea el cuerpo por el suelo y sube con la punta
    sw = math.sin(tail_ph)
    tail = [(-70, -14), (-40, -2), (0, 4), (40, 2), (66, -8), (80 + 6 * sw, -26 - 8 * sw), (84 + 12 * sw, -40 - 10 * sw)]
    d.line([P(x, y) for x, y in tail], fill=255, width=17 * S, joint='curve'); d.ellipse([P(tail[-1][0] - 8, tail[-1][1] - 8), P(tail[-1][0] + 8, tail[-1][1] + 8)], fill=255)
    # cuello y cabeza
    neck = np.array([30., -168.]); ang = .62 - 1.15 * look                     # + mira abajo-derecha, − mira arriba
    ca, sa = math.cos(ang), math.sin(ang)
    def R(x, y): return neck + np.array([x * ca - y * sa, x * sa + y * ca])
    hc = R(30, -14)
    d.polygon([P(*R(-26, 18)), P(*R(-10, -26)), P(*R(30, -30)), P(*R(40, 20)), P(-6, -150), P(50, -140)], fill=255)
    E(hc[0], hc[1], 37, 33)
    mz = R(62, 2); E(mz[0], mz[1], 15, 13)                                       # hocico
    for ex, ey, tw in [(6, -28, ear), (36, -30, ear * .6)]:                     # orejas
        b0, b1, tip = R(ex - 13, ey + 8), R(ex + 13, ey + 8), R(ex + 2 + 4 * tw, ey - 34 + 3 * abs(tw))
        d.polygon([P(*b0), P(*b1), P(*tip)], fill=255)
    eye = R(46, -12)
    m = np.asarray(im, np.float32) / 255
    m = m.reshape(420, S, 520, S).mean((1, 3))
    return m, (ox, oy), (eye[0] + ox, eye[1] + oy), ang


# ═══════════════════ la película ═══════════════════
def periodic_noise_2d(h, w, sy, sx, seed):
    r = np.random.default_rng(seed); X = np.fft.rfft2(r.standard_normal((h, w)))
    fy = np.fft.fftfreq(h)[:, None] * h; fx = np.arange(X.shape[1])[None, :]
    X *= np.exp(-(fy / sy) ** 2 - (fx / sx) ** 2); X[0, 0] = 0; x = np.fft.irfft2(X, (h, w)); return x / (np.abs(x).max() + 1e-9)


class Film:
    def __init__(self):
        self.tubes, self.items, self.lines = layout_text()
        self.tmask = np.maximum.reduce([self.tubes[k][0] for k in self.tubes])
        # pintura de bloqueo: banda oscura alrededor de cada tubo (como en los letreros reales)
        self.gap = c01(gaussian_filter(dil((self.tmask > .05).astype(np.float32), 8), 2.0)) * (1 - self.tmask)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); self.xx, self.yy = xx, yy
        r = np.random.default_rng(3)
        # ── fachada: ladrillo húmedo ──
        alb = np.zeros((H, W, 3), np.float32)
        bh, bw = 24, 58; row = (yy // bh).astype(int); off = (row % 2) * bw / 2; col = ((xx + off) // bw).astype(int)
        mort = ((yy % bh) < 3) | (((xx + off) % bw) < 3)
        brick_v = r.uniform(.75, 1.25, (100, 40))[row % 100, col % 40]
        tex = gaussian_filter(r.standard_normal((H, W)), 1.2).astype(np.float32); tex /= np.abs(tex).max()
        brick = np.array([.20, .13, .11], np.float32)[None, None] * (brick_v * (1 + .2 * tex))[..., None]
        alb[:] = np.where(mort[..., None], np.array([.10, .10, .10], np.float32), brick)
        self.relief = np.where(mort, -1., 1.).astype(np.float32)
        self.glint = (c01((gaussian_filter(r.standard_normal((H, W)), .8) - .9) * 3) * ~mort).astype(np.float32)
        fac = (xx < FACADE_X1) & (yy >= CORNICE) & (yy < WALL_BASE)
        # cornisa, bajante, tablero, cierre metálico
        alb[(yy >= CORNICE) & (yy < CORNICE + 26) & (xx < FACADE_X1)] = [.16, .15, .15]
        pipe = (xx > 12) & (xx < 32) & (yy > CORNICE) & (yy < WALL_BASE)
        alb[pipe] = [.22, .23, .24]
        x0, y0, x1, y1 = BOARD; brd = (xx >= x0) & (xx < x1) & (yy >= y0) & (yy < y1)
        brd_alb = hx(CFG['colores']['tablero']) * .55
        alb[brd] = brd_alb
        edge = brd & ~((xx >= x0 + 10) & (xx < x1 - 10) & (yy >= y0 + 10) & (yy < y1 - 10))
        alb[edge] = [.05, .07, .10]
        for sx_, sy_ in [(x0 + 22, y0 + 22), (x1 - 22, y0 + 22), (x0 + 22, y1 - 22), (x1 - 22, y1 - 22)]:
            alb[(xx - sx_) ** 2 + (yy - sy_) ** 2 < 25] = [.35, .35, .36]
        s0, s1, s2, s3 = SHOP
        shop = (xx >= s0) & (xx < s2) & (yy >= s1) & (yy < s3)
        slat = ((yy - s1) % 16 < 2)
        alb[shop] = np.where(slat[shop][:, None], np.array([.07, .07, .08], np.float32), np.array([.20, .21, .22], np.float32))
        alb[(xx >= s0 - 14) & (xx < s2 + 14) & (yy >= s1 - 26) & (yy < s1)] = [.06, .06, .06]
        self.board = brd
        # el cierre está a medio subir: luz del interior bajo el borde y entre las lamas
        opening = (xx >= s0 + 6) & (xx < s2 - 6) & (yy >= s3 - 84) & (yy < s3)
        alb[opening] = [.0, .0, .0]
        glow_in = opening * (.55 + .45 * c01((yy - (s3 - 84)) / 84)) * (.85 + .15 * np.sin(xx / 37))
        leaks = shop * slat * (yy > s1 + 200) * c01((yy - (s1 + 200)) / 120) * .35
        # siluetas del interior: patas de un mostrador, cajas, una planta
        inner = np.zeros((H, W), bool)
        for px0, px1, py0 in [(120, 128, s3 - 60), (300, 308, s3 - 60), (128, 300, s3 - 64), (420, 500, s3 - 40), (470, 540, s3 - 28), (640, 700, s3 - 52)]:
            inner |= (xx >= px0) & (xx < px1) & (yy >= py0) & (yy < s3)
        glow_in = glow_in * np.where(inner, .12, 1.)
        self.shopglow = (glow_in + leaks).astype(np.float32)
        alb[(xx >= s0) & (xx < s2) & (yy >= s3 - 92) & (yy < s3 - 84)] = [.30, .30, .32]          # borde inferior del cierre
        # ── el callejón y el cielo (capa lejana, más ancha para el paralaje) ──
        FW = 260; far = np.zeros((H, FW, 3), np.float32)
        fy, fx = np.mgrid[0:H, 0:FW].astype(np.float32)
        far[:] = np.array([.010, .010, .020], np.float32)
        bld = fy > 260 + 60 * np.sin(fx / 40)
        far[bld] = [.016, .016, .024]
        win = np.zeros((H, FW), np.float32)
        for k in range(26):
            wx, wy = r.uniform(10, FW - 20), r.uniform(320, 1300); ww, wh = r.uniform(8, 16), r.uniform(12, 20)
            win[int(wy):int(wy + wh), int(wx):int(wx + ww)] = r.uniform(.2, 1) * (r.uniform() < .6)
        self.far, self.win = far, gaussian_filter(win, .8)
        self.far_sign = (int(r.uniform(60, 200)), 640)
        self.sky_y = CORNICE
        # ── calle: asfalto mojado con árido ──
        g = (yy >= WALL_BASE)
        asph = (.030 + .012 * gaussian_filter(r.standard_normal((H, W)), 2)).astype(np.float32)
        self.agg = c01((gaussian_filter(r.standard_normal((H, W)), .7) - 1.1) * 2).astype(np.float32)
        alb[g] = np.stack([asph, asph, asph * 1.1], -1)[g]
        kerb = (yy >= WALL_BASE) & (yy < WALL_BASE + 46)
        alb[kerb] = [.09, .09, .10]
        self.alb = alb; self.fac = fac
        # charco: borde irregular
        ang = np.arctan2((yy - PUD_C[1]) / PUD_R[1], (xx - PUD_C[0]) / PUD_R[0])
        rr = np.hypot((xx - PUD_C[0]) / PUD_R[0], (yy - PUD_C[1]) / PUD_R[1])
        wob = 1 + .08 * np.sin(3 * ang + 1) + .05 * np.sin(7 * ang + 2) + .03 * np.sin(13 * ang)
        self.puddle = ss(1.0, .93, rr / wob).astype(np.float32) * (yy > WALL_BASE + 60)
        # tubos del ojo (abierto / cerrado) y soporte
        self.eye = {True: tube_from_poly(eye_polys(True), 9), False: tube_from_poly(eye_polys(False), 9)}
        ex, ey = EYE_C; self.eye_board = (ex - 140, ey - 100, ex + 140, ey + 100)
        # niebla baja (textura periódica)
        self.fog = periodic_noise_2d(320, W, 5, 8, 21).astype(np.float32)
        # lluvia: tres capas, períodos exactos de 12 s
        r = np.random.default_rng(31)
        self.rain = []
        for n_, k_, ln_, wd_, a_, wrap_ in [(520, 7, 30, 1, .10, 2300), (160, 10, 64, 2, .16, 2300), (34, 13, 150, 5, .22, 2600)]:
            self.rain.append((r.uniform(-200, W + 200, n_), r.uniform(0, wrap_, n_), k_ * wrap_ / DUR, ln_, wd_, a_, wrap_, r.uniform(.5, 1, n_)))
        # salpicaduras en el asfalto (horario fijo por ciclo)
        self.splash = [(r.uniform(0, DUR), r.uniform(20, W - 20), r.uniform(WALL_BASE + 60, H - 20)) for _ in range(300)]

    # ── luz ──
    def emissive(self, t):
        """Emisión de todos los tubos y luces (1×) y su color."""
        E = np.zeros((H, W, 3), np.float32); shim = 1 + .025 * math.sin(TAU * 60 * t)    # rizado de la red
        a0, a1 = EVENTOS['brillo_letras']
        sweep = 0.
        if a0 < t < a1:
            u = (t - a0) / (a1 - a0); xg = -150 + u * (W + 300)
            sweep = np.exp(-((self.xx - xg) / 110) ** 2) * math.sin(math.pi * u) * .5
        I_e, pale = examen_state(t)
        ce = COL_ACC * (1 - pale) + COL_PALE * pale
        parts = [('frase', COL_TUBE, shim * (1 + sweep)), ('gancho', COL_HOOK, shim * .85), ('firma', COL_HOOK, shim * .8), ('clave', ce, I_e * shim)]
        for k, col, I in parts:
            m, h, core = self.tubes[k]
            E += (m * (.45 + .55 * h) * I)[..., None] * col[None, None, :]
        eo = eye_open(t); m, h, core = self.eye[eo]
        E += (m * (.45 + .55 * h) * shim)[..., None] * COL_EYE[None, None, :]
        E += self.shopglow[..., None] * self.shop_col(t)[None, None, :]
        return E, ce, I_e, eo

    def shop_col(self, t):
        return (np.array([.95, .62, .78], np.float32) * .55 + wash_col(t).astype(np.float32) * .45) * .8

    def frame(self, phi, n=0):
        t = phi * DUR; xx, yy = self.xx, self.yy; cx = camx(t); wc = wash_col(t)
        E, ce, I_e, eo = self.emissive(t)
        # luz sobre superficies: pirámide de desenfoque a 1/4
        q = E.reshape(H // 4, 4, W // 4, 4, 3).mean((1, 3))
        Lq = gaussian_filter(q, (2, 2, 0)) * .9 + gaussian_filter(q, (8, 8, 0)) * 2.4 + gaussian_filter(q, (26, 26, 0)) * 6.0
        L = up4(Lq)
        # luz de un letrero fuera de cuadro (arriba a la derecha) que cambia de color
        wash = (np.exp(-((xx - 1150) ** 2 + (yy - 200) ** 2) / (2 * 700 ** 2)) * .34 + .03)[..., None] * wc[None, None, :]
        amb = np.array([.025, .028, .045], np.float32)
        light = L + wash + amb
        img = self.alb * light
        # ladrillo húmedo: brillos donde llega la luz
        img += (self.glint * (.4 + .3 * self.relief))[..., None] * light * .35 * self.fac[..., None]
        img += self.shopglow[..., None] * self.shop_col(t)[None, None, :] * .75
        # ── capa lejana: callejón y cielo (paralaje) ──
        sh = int(round(-cx * .6)); FW = self.far.shape[1]
        far = self.far[:, 40 + sh:40 + sh + (W - FACADE_X1)] if 40 + sh >= 0 else self.far[:, :W - FACADE_X1]
        win = self.win[:, 40 + sh:40 + sh + (W - FACADE_X1)]
        fl = far + win[..., None] * np.array([1.0, .62, .30], np.float32) * .55
        img[:WALL_BASE, FACADE_X1:] = fl[:WALL_BASE] + wash[:WALL_BASE, FACADE_X1:] * .25
        sky = yy < CORNICE
        skyc = (np.array([.02, .015, .04], np.float32) + wc * .06 * c01(1 - yy / CORNICE)[..., None])
        img = np.where(sky[..., None], skyc, img)
        # neblina rosada lejana sobre el callejón (un letrero lejano)
        fxs, fys = FACADE_X1 + self.far_sign[0] * .5 - cx * .6, self.far_sign[1]
        glow = np.exp(-((xx - fxs) ** 2 + (yy - fys) ** 2) / (2 * 30 ** 2)) * (xx > FACADE_X1)
        img += glow[..., None] * np.array([1.0, .25, .12], np.float32) * .5
        # ── tubos: vidrio con gas ──
        for k, col, I in [('frase', COL_TUBE, 1.), ('gancho', COL_HOOK, .85), ('firma', COL_HOOK, .8), ('clave', ce, I_e)]:
            m, h, core = self.tubes[k]
            gas = col[None, None, :] * ((1.05 if k == 'clave' else .8) + .9 * h[..., None]) * I + (core * I)[..., None] * (1.0 if k == 'clave' else .6)
            img = img * (1 - m[..., None]) + gas * m[..., None]
        # el ojo colgante (plano algo más cercano): tablero, cadenas y tubos
        ex0, ey0, ex1, ey1 = self.eye_board; dx = int(round(cx * .25))
        bm = ((xx >= ex0 + dx) & (xx < ex1 + dx) & (yy >= ey0) & (yy < ey1)).astype(np.float32)
        img = img * (1 - bm[..., None] * .85) + bm[..., None] * np.array([.03, .015, .05], np.float32) * (light * 1.2 + .15)
        for ccx in (ex0 + 40 + dx, ex1 - 40 + dx):
            chain = (np.abs(xx - ccx) < 1.5) & (yy > 1010) & (yy < ey0)
            img[chain] = [.25, .25, .27]
        img[(yy >= 1006) & (yy < 1013) & (xx > 880) & (xx < ex1 + dx + 10)] = [.2, .2, .22]
        m, h, core = self.eye[eo]
        m, h, core = (np.roll(a, dx, axis=1) for a in (m, h, core))
        img = img * (1 - m[..., None]) + (COL_EYE[None, None, :] * (.55 + .75 * h[..., None]) + core[..., None] * .5) * m[..., None]
        # ── reflejos en la calle ──
        F = img[:WALL_BASE].copy()
        g0 = WALL_BASE; rows = np.arange(g0, H); src = 2 * WALL_BASE - rows                                   # espejo
        src = np.clip(src, 0, WALL_BASE - 1)
        srcp = np.clip(WALL_BASE - (rows - WALL_BASE) * 2.6, 0, WALL_BASE - 1).astype(np.float32)   # el charco, visto en escorzo, refleja más alto
        refl_sharp = F[src]                                                                                  # (H-g0, W, 3)
        refl_smear = gaussian_filter(refl_sharp, (48, 3, 0))
        # ondas en el charco
        disp = np.zeros((H - g0, W), np.float32); crest = np.zeros_like(disp)
        Y, X = yy[g0:], xx[g0:]
        for t0, rx, ry, amp in RINGS:
            age = t - t0
            if age < 0: age += DUR
            if age > 2.6: continue
            rad = 30 + 115 * age; decay = math.exp(-age / (.75 if amp < 2 else 1.1)) * amp
            ys0, ys1 = int(max(ry - rad * .4 - 40, g0)), int(min(ry + rad * .4 + 40, H))
            xs0, xs1 = int(max(rx - rad - 40, 0)), int(min(rx + rad + 40, W))
            if ys1 <= ys0 or xs1 <= xs0: continue
            sx_ = X[ys0 - g0:ys1 - g0, xs0:xs1] - rx; sy_ = (Y[ys0 - g0:ys1 - g0, xs0:xs1] - ry) / .36
            rr = np.sqrt(sx_ ** 2 + sy_ ** 2)
            wv = np.exp(-((rr - rad) / 16) ** 2) * np.sin((rr - rad) / 5) * decay
            for k_ in (1, 2):                                                      # anillos interiores
                wv += np.exp(-((rr - rad * (1 - .28 * k_)) / 12) ** 2) * np.sin((rr - rad * (1 - .28 * k_)) / 4) * decay * .5 ** k_
            disp[ys0 - g0:ys1 - g0, xs0:xs1] += wv * 9
            crest[ys0 - g0:ys1 - g0, xs0:xs1] += c01(wv) * .35
        pud = self.puddle[g0:]
        if np.abs(disp).max() > 0:
            ry_, rx_ = np.mgrid[0:H - g0, 0:W].astype(np.float32)
            sy2 = np.clip(srcp[:, None] + disp * 3.0, 0, WALL_BASE - 1); sx2 = np.clip(rx_ + disp * .5, 0, W - 1)
            refl_p = np.stack([map_coordinates(F[..., c], [sy2, sx2], order=1, mode='nearest') for c in range(3)], -1)
        else:
            refl_p = F[srcp.astype(int)]
        street = img[g0:]
        wet = .30 + .15 * self.agg[g0:]
        street = street + refl_smear * wet[..., None] * 1.1
        refl_p = gaussian_filter(refl_p, (2.2, 1.6, 0))                                    # agua no es espejo perfecto
        street = street * (1 - pud[..., None] * .9) + pud[..., None] * (refl_p * .42 + .012 + crest[..., None] * (L[g0:] + wash[g0:]) * .6)
        # brillos del árido mojado
        street += (self.agg[g0:] * .25)[..., None] * (L[g0:] + wash[g0:]) * (1 - pud[..., None])
        img[g0:] = street
        # ── el gato y su reflejo ──
        look = cat_look(t); tail_ph = TAU * 2 * t / DUR + .3; ear = .0
        for a, b in [(2.02, 2.18), (6.4, 6.52)]:                                  # la oreja se sacude
            if a <= t < b: ear = math.sin(math.pi * (t - a) / (b - a)) * 1.2
        cm, (ox, oy), eye_xy, ang = cat_mask(look, tail_ph, ear)
        X0, Y0 = int(CAT_X - ox), int(CAT_Y - oy); hgt, wid = cm.shape
        catm = np.zeros((H, W), np.float32); catm[Y0:Y0 + hgt, X0:X0 + wid] = cm
        rim = c01(catm - np.roll(np.roll(gaussian_filter(catm, 2), 4, 0), 1, 1)) * 2.2               # borde hacia arriba
        catcol = np.array([.008, .008, .012], np.float32) + rim[..., None] * (L + wash) * .9
        # reflejo del gato (espejo respecto a la línea de sus patas, sólo dentro del charco)
        cr = np.zeros((H, W), np.float32); rows_c = np.arange(CAT_Y, min(H, CAT_Y + hgt))
        srcc = 2 * CAT_Y - rows_c
        cr[rows_c] = catm[srcc]
        if np.abs(disp).max() > 0:
            ddy = np.zeros((H, W), np.float32); ddy[g0:] = disp
            crw = map_coordinates(cr, [np.clip(yy - ddy * 1.2, 0, H - 1), np.clip(xx + ddy * .5, 0, W - 1)], order=1)
        else:
            crw = cr
        crw *= self.puddle
        img = img * (1 - .9 * crw[..., None])
        img = img * (1 - catm[..., None]) + catcol * catm[..., None]
        # ojos del gato: brillo de neón
        exy = (X0 + eye_xy[0], Y0 + eye_xy[1])
        eg = np.exp(-((xx - exy[0]) ** 2 / (2 * 3.2 ** 2) + (yy - exy[1]) ** 2 / (2 * 2.2 ** 2)))
        img += eg[..., None] * (COL_TUBE * .7 + .3)[None, None, :] * (.8 + .5 * look)
        # ── la gota grande que cae ──
        if DROP['cae'] <= t < DROP['golpe']:
            u = (t - DROP['cae']) / (DROP['golpe'] - DROP['cae']); dyy = 1100 + (DROP['xy'][1] - 1100) * u * u
            dxx = DROP['xy'][0]
            dm = np.exp(-((xx - dxx) / 2.2) ** 2 - ((yy - dyy + 14) / 16) ** 2)
            img += dm[..., None] * (L + wash + .25) * .9
        # ── lluvia (lit por la luz local) ──
        Rl = np.zeros((H, W), np.float32)
        Rimg = Image.new('L', (W, H), 0); dr = ImageDraw.Draw(Rimg)
        Rn = Image.new('L', (W, H), 0); drn = ImageDraw.Draw(Rn)
        for li, (rx0, ry0, v, ln, wd, a_, wrap, bri) in enumerate(self.rain):
            par = cx * (.3, .8, 2.6)[li]
            y = (ry0 + v * t) % wrap - 150; x = rx0 + .14 * (y) + par
            for xi, yi, b in zip(x, y, bri):
                if -ln < yi < H and -20 < xi < W + 20:
                    (drn if li == 2 else dr).line([(xi, yi), (xi + .14 * ln, yi + ln)], fill=int(255 * a_ * b * 4 if li < 2 else 255 * a_ * b * 2.5), width=wd)
        Rl = np.asarray(Rimg, np.float32) / 255
        Rn_ = gaussian_filter(np.asarray(Rn, np.float32) / 255, 3.0)
        img += (Rl * .55)[..., None] * (L * .9 + wash + .05) + (Rn_ * .8)[..., None] * (L * .6 + wash * .8 + .03)
        # salpicaduras
        sp = np.zeros((H, W), np.float32)
        for t0, sx_, sy_ in self.splash:
            age = (t - t0) % DUR
            if age < .09:
                sp[int(sy_) - 1:int(sy_) + 2, int(sx_) - 3:int(sx_) + 4] += 1 - age / .09
        sp = gaussian_filter(sp, 1.0) * 2.5
        img += sp[..., None] * (L + wash + .05)
        # niebla baja que corre
        fsh = int(round(W * t / DUR)) % W
        fog = np.zeros((H, W), np.float32); fog[1200:1520] = .5 + .5 * np.roll(self.fog, fsh, axis=1)
        fog *= np.exp(-((yy - 1380) / 90) ** 2)
        img += fog[..., None] * (L * .25 + wash * .5 + .02) * .5
        # ── bloom de los tubos, curva, viñeta, grano ──
        bq = gaussian_filter(q, (1.5, 1.5, 0)) * 1.2 + gaussian_filter(q, (5, 5, 0)) * 1.4
        bloom = up4(bq)
        img += bloom * .45 * (1 - self.tmask[..., None])
        img = img * (1 - .97 * self.gap[..., None])
        img = 1 - np.exp(-img * 1.35)
        vig = c01(np.hypot((xx - W / 2) / (W * .75), (yy - H * .52) / (H * .62)) - .5)
        img *= (1 - .55 * vig)[..., None]
        gr = np.random.default_rng(n % (N - 1)).normal(0, 1, (H // 2, W // 2)).astype(np.float32)
        img += np.repeat(np.repeat(gr, 2, 0), 2, 1)[..., None] * .006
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
