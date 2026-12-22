#!/usr/bin/env python3
"""Alquimia Visual — renderizador en estilo Paper-cut Lightbox (caja de papel recortado iluminada desde atrás).

Lee config.json y:
  * valida las reglas de ALQUIMIA.md (palabras, líneas, tamaño, zona segura, contraste ≥ 7:1 en cada cuadro);
  * apila hojas de papel recortado, cada una de un color plano, con grano de fibra, borde de luz arriba y sombra abajo:
    cielo (estrella recortada que arde), lomas, pueblo de atrás, pueblo de delante, banca con dos figuras, primer plano;
  * la luz atraviesa el papel desde detrás de la estrella; respira y cambia de color; cada hoja proyecta su sombra
    sobre la de atrás; las ventanas son agujeros que arden; copos de papel en tres profundidades;
  * METAFORA "pueblo-de-papel": un adulto y una niña en una banca (articulados, solo rotan) junto a un regalo cerrado;
  * todo es cíclico: φ = (n mod (N-1)) / (N-1), el último cuadro es, bit a bit, el primero;
  * codifica en H.264 (-qp 14) y guarda la miniatura PNG del cuadro 0.
EVENTOS guarda los tiempos de los gestos: efectos.py los lee de aquí.
"""
import argparse, hashlib, json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, maximum_filter, minimum_filter, zoom, shift as ndshift

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
W, H, FPS, DUR = CFG['ANCHO'], CFG['ALTO'], CFG['FPS'], CFG['DURACION_S']
N = int(round(FPS * DUR))
BUILD = os.path.join(HERE, 'build'); os.makedirs(BUILD, exist_ok=True)
SAFE_TOP, SAFE_BOTTOM, SAFE_RIGHT = round(.12 * H), round(.80 * H), round(.85 * W)
TAU = 2 * math.pi

# ── calendario de los gestos (s): lo usan la imagen y los efectos ──
EVENTOS = {
    'levantan_cabeza': [2.2, 3.0],
    'senala': [3.0, 3.8],            # él señala la estrella
    'estrella': 3.6,                 # la estrella brilla más
    'baja_brazo': [6.4, 7.2],        # el brazo vuelve a rodearla
    'apoya_cabeza': [8.6, 9.6],
}


def hx(h): h = h.lstrip('#'); return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255


def lum(rgb):
    c = np.asarray(rgb, np.float64); c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    return c[..., 0] * .2126 + c[..., 1] * .7152 + c[..., 2] * .0722


def cratio(a, b): return (max(a, b) + .05) / (min(a, b) + .05)
def smooth(e0, e1, x): t = np.clip((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)
def ss(x): x = min(max(x, 0.), 1.); return x * x * (3 - 2 * x)
def ero(m, r): return minimum_filter(m, size=2 * r + 1)
def dil(m, r): return maximum_filter(m, size=2 * r + 1)
def rng(s): return np.random.default_rng(s)


INK = hx(CFG['colores']['tinta'])
MXF, MYF = 64, 28                       # margen de cada hoja para el paralaje (px)
CW, CH = W + 2 * MXF, H + 2 * MYF
SUP = 2                                 # supermuestreo de los cortes
STAR = (800, 935)                       # la estrella recortada (y el foco detrás de ella)

# ── la luz de la lámpara: respira y cambia de color ──
LIGHTS = [hx('#FFB862'), hx('#FF8FA0'), hx('#FFE6B0'), hx('#FFB862')]


def light(phi):
    k = phi * 3; i = min(int(k), 2); f = ss(k - i)
    col = LIGHTS[i] * (1 - f) + LIGHTS[i + 1] * f
    breath = 1 + .14 * math.sin(TAU * 2 * phi - math.pi / 2) * -1                 # dos respiraciones lentas
    return col, breath


# ═══════════════════ dibujo de hojas ═══════════════════
class Sheet:
    """Una hoja de papel: alfa recortado (supermuestreado), ventanas que arden."""
    def __init__(self, k=None):
        self.k = k                                                                # (escala, cx, cy): agranda un grupo alrededor de un punto
        self.a = Image.new('L', (CW * SUP, CH * SUP), 0); self.e = Image.new('L', (CW * SUP, CH * SUP), 0)
        self.da, self.de = ImageDraw.Draw(self.a), ImageDraw.Draw(self.e)

    def T(self, x, y):
        if not self.k: return x, y
        s, cx, cy = self.k; return cx + (x - cx) * s, cy + (y - cy) * s

    def P(self, pts): return [((self.T(x, y)[0] + MXF) * SUP, (self.T(x, y)[1] + MYF) * SUP) for x, y in pts]

    def poly(self, pts, fill=255, emis=False): (self.de if emis else self.da).polygon(self.P(pts), fill=fill)

    def rect(self, x0, y0, x1, y1, fill=255, emis=False): self.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], fill, emis)

    def disk(self, x, y, r, fill=255, emis=False):
        x, y = self.T(x, y); r = r * (self.k[0] if self.k else 1)
        (self.de if emis else self.da).ellipse([(x - r + MXF) * SUP, (y - r + MYF) * SUP, (x + r + MXF) * SUP, (y + r + MYF) * SUP], fill=fill)

    def window(self, x, y, w, h, arch=False, cross=True):
        """Ventana recortada: luz con parteluz y travesaño de papel."""
        self.rect(x, y, x + w, y + h, emis=True)
        if arch: self.disk(x + w / 2, y, w / 2, emis=True)
        if cross:
            self.rect(x + w / 2 - 1.5, y - (w / 2 if arch else 0), x + w / 2 + 1.5, y + h, fill=0, emis=True)
            self.rect(x, y + h * .45 - 1.5, x + w, y + h * .45 + 1.5, fill=0, emis=True)

    def arrays(self):
        a = np.asarray(self.a.resize((CW, CH), Image.LANCZOS), np.float32) / 255
        e = np.asarray(self.e.resize((CW, CH), Image.LANCZOS), np.float32) / 255
        return a, e * a


def house(S, x, base, w, h, roof, rng_, win=2, wsize=(18, 24), door=True, chimney=False):
    S.rect(x, base - h, x + w, base + 600)
    S.poly([(x - 8, base - h), (x + w / 2, base - h - roof), (x + w + 8, base - h)])
    if chimney: S.rect(x + w * .7, base - h - roof * .9, x + w * .7 + 14, base - h - roof * .3)
    ww, wh = wsize
    for k in range(win):
        wx = x + (k + .5) * w / win - ww / 2
        if rng_.random() < .85: S.window(wx, base - h + h * .2, ww, wh, arch=rng_.random() < .3)
    if door: S.window(x + w / 2 - ww * .4, base - wh * 1.35, ww * .8, wh * 1.35, cross=False)


def sky_sheet():
    S = Sheet(); S.rect(-MXF, -MYF, W + MXF, H + MYF)
    r = rng(3)
    for _ in range(110):                                                         # estrellitas perforadas
        x, y = r.uniform(-60, W + 60), r.uniform(-20, 1150)
        S.disk(x, y, r.uniform(1.2, 3.2), emis=True)
    cx, cy = STAR
    pts = [(cx + (50 if k % 2 == 0 else 20) * math.cos(-math.pi / 2 + k * math.pi / 5),
            cy + (50 if k % 2 == 0 else 20) * math.sin(-math.pi / 2 + k * math.pi / 5)) for k in range(10)]
    S.poly(pts, emis=True)
    return S


def far_sheet():
    S = Sheet(); xs = np.linspace(-MXF, W + MXF, 160)
    ys = 1135 + 42 * np.sin(xs / 170) + 26 * np.sin(xs / 71 + 2) - 40 * np.exp(-((xs - 820) / 160) ** 2)
    S.poly(list(zip(xs, ys)) + [(W + MXF, H + MYF), (-MXF, H + MYF)])
    r = rng(5)
    for _ in range(16):
        x = r.uniform(0, W); y = 1135 + 42 * math.sin(x / 170) + 26 * math.sin(x / 71 + 2) + r.uniform(40, 150)
        S.rect(x, y, x + 6, y + 8, emis=True)
    return S


def village_back():
    S = Sheet(); r = rng(7); base = 1500
    x = -60
    while x < W + 60:
        w = r.uniform(90, 140); h = r.uniform(110, 170)
        if 250 < x < 360:                                                        # campanario
            S.rect(x, base - 300, x + 70, base + 600); S.poly([(x - 6, base - 300), (x + 35, base - 420), (x + 76, base - 300)])
            S.rect(x + 33, base - 450, x + 37, base - 415); S.rect(x + 27, base - 440, x + 43, base - 436)
            S.window(x + 20, base - 260, 30, 40, arch=True); S.window(x + 23, base - 170, 24, 34)
            x += 76; continue
        house(S, x, base - r.uniform(0, 40), w, h, r.uniform(45, 70), r, win=int(r.integers(1, 3)), wsize=(16, 22), chimney=r.random() < .5)
        x += w + r.uniform(4, 16)
    return S


def village_front():
    S = Sheet(); r = rng(11)
    house(S, -70, 1660, 230, 300, 120, r, win=2, wsize=(28, 38), chimney=True)
    house(S, 150, 1640, 150, 220, 90, r, win=1, wsize=(26, 34))
    house(S, 790, 1650, 180, 260, 110, r, win=2, wsize=(28, 38))
    house(S, 950, 1630, 200, 330, 130, r, win=2, wsize=(28, 38), chimney=True)
    return S


# banca y regalo (estáticos) + suelo nevado
BENCH = dict(x0=372, x1=722, seat=1592)
GROUP = (1.32, 548, 1662)                 # el grupo de la banca, más grande


def bench_sheet():
    S = Sheet(); xs = np.linspace(-MXF, W + MXF, 120)
    ys = 1648 + 14 * np.sin(xs / 140) + 8 * np.sin(xs / 53 + 1)
    S.poly(list(zip(xs, ys)) + [(W + MXF, H + MYF), (-MXF, H + MYF)])
    b = BENCH; S.k = GROUP
    S.rect(b['x0'], b['seat'], b['x1'], b['seat'] + 12)                          # asiento
    for lx in (b['x0'] + 14, b['x1'] - 26): S.rect(lx, b['seat'], lx + 12, 1660)  # patas
    S.rect(b['x0'] + 6, 1512, b['x1'] - 6, 1522); S.rect(b['x0'] + 6, 1545, b['x1'] - 6, 1554)  # respaldo
    S.rect(b['x0'] + 10, 1505, b['x0'] + 20, b['seat']); S.rect(b['x1'] - 20, 1505, b['x1'] - 10, b['seat'])
    return S


def gift_patch():
    """El regalo cerrado: el único acento rojo (su propia hoja, delante del respaldo)."""
    S = Sheet(GROUP)
    S.rect(392, 1540, 452, 1592); S.rect(386, 1530, 458, 1544)
    S.poly([(422, 1530), (404, 1512), (400, 1526)]); S.poly([(422, 1530), (440, 1512), (444, 1526)])
    rib = Sheet(GROUP); rib.rect(418, 1530, 426, 1592); rib.rect(386, 1534, 458, 1540)
    return S.arrays()[0], rib.arrays()[0]


def front_sheet():
    S = Sheet(); xs = np.linspace(-MXF, W + MXF, 120)
    ys = 1790 + 40 * np.sin(xs / 210 + .5) + 18 * np.sin(xs / 77)
    S.poly(list(zip(xs, ys)) + [(W + MXF, H + MYF), (-MXF, H + MYF)])
    for cx, top, wd, tiers in [(40, 1230, 250, 6), (1060, 1330, 230, 5), (-40, 1450, 200, 4)]:
        S.rect(cx - 10, top + 60, cx + 10, H + 40)
        for k in range(tiers):
            y = top + k * 95; half = wd * (.35 + .65 * (k + 1) / tiers) / 2
            S.poly([(cx, y), (cx + half, y + 130), (cx + half * .55, y + 118), (cx + half * .8, y + 150), (cx - half * .8, y + 150), (cx - half * .55, y + 118), (cx - half, y + 130)])
    return S


# ═══════════════════ las figuras: papel articulado (solo rotan) ═══════════════════
def rot(v, deg):
    a = math.radians(deg); return (v[0] * math.cos(a) - v[1] * math.sin(a), v[0] * math.sin(a) + v[1] * math.cos(a))


def add(p, v): return (p[0] + v[0], p[1] + v[1])


def poses(t, phi):
    """Ángulos de las articulaciones en el tiempo t (interpolados con suavidad: papel en una varilla)."""
    E = EVENTOS
    up = ss((t - E['levantan_cabeza'][0]) / .8) * (1 - ss((t - E['apoya_cabeza'][0]) / 1.0))
    point = ss((t - E['senala'][0]) / .8) * (1 - ss((t - E['baja_brazo'][0]) / .8))
    around = 1 - point
    swing = 16 * math.sin(TAU * 6 * phi)                                          # las piernas de la niña
    return dict(
        a_lean=8 * (1 - up), a_look=14 * (1 - up) - 22 * up,
        b_lean=-34 * (1 - up), b_look=14 * (1 - up) - 26 * up,
        a_up=8 * around - 58 * point, a_fore=8 * around - 64 * point,
        swing=swing)


def draw_figures(t, phi):
    S = Sheet(GROUP); d = S.da
    def cap(p, q, w):
        dx, dy = q[0] - p[0], q[1] - p[1]; L = math.hypot(dx, dy) or 1; nx, ny = -dy / L * w / 2, dx / L * w / 2
        S.poly([(p[0] + nx, p[1] + ny), (q[0] + nx, q[1] + ny), (q[0] - nx, q[1] - ny), (p[0] - nx, p[1] - ny)])
        S.disk(p[0], p[1], w / 2); S.disk(q[0], q[1], w / 2)
    def shape(center, look, pts): S.poly([add(center, rot(v, look)) for v in pts])
    k = poses(t, phi); seat = BENCH['seat']
    # ── él (adulto), mirando a la derecha ──
    hip = (522, seat); sh = (520, 1478); neck = (526, 1462)
    S.poly([(488, seat + 4), (556, seat + 4), (552, 1492), (530, 1470), (498, 1472), (484, 1500)])   # abrigo
    cap((530, seat - 4), (606, seat - 2), 40); cap((606, seat - 2), (612, 1668), 30); cap((612, 1668), (640, 1668), 16)
    hc = add(neck, rot((4, -27), k['a_lean']))
    S.disk(*hc, 25)
    shape(hc, k['a_look'], [(22, -6), (32, 2), (22, 6)])                          # nariz
    shape(hc, k['a_look'], [(-27, -6), (-22, -24), (0, -33), (22, -24), (27, -6)])  # gorro de lana
    pa = (530, 1490); e = add(pa, rot((70, 0), k['a_up'])); hnd = add(e, rot((60, 0), k['a_fore']))
    cap(pa, e, 20); cap(e, hnd, 17); S.disk(*hnd, 10)
    # ── ella (niña), mirando a la derecha ──
    neck_b = (614, 1504)
    S.poly([(586, seat + 4), (642, seat + 4), (638, 1520), (622, 1504), (600, 1506), (584, 1530)])
    cap((612, seat - 2), (664, seat), 28)
    knee = (664, seat); foot = add(knee, rot((0, 48), -k['swing'])); cap(knee, foot, 22); cap(foot, add(foot, (18, 0)), 14)
    hcb = add(neck_b, rot((4, -22), k['b_lean']))
    S.disk(*hcb, 21)
    shape(hcb, k['b_look'], [(17, -4), (25, 2), (17, 5)])
    shape(hcb, k['b_look'], [(-21, -4), (-17, -19), (0, -26), (17, -19), (21, -4)])
    pom = add(hcb, rot((0, -31), k['b_look'])); S.disk(*pom, 9)
    cap((618, 1522), (630, 1566), 16); cap((630, 1566), (658, 1576), 14)
    return S.arrays()[0]


# ═══════════════════ copos de papel ═══════════════════
def flake_sprite(r_, seed):
    s = int(r_ * 2 + 4); im = Image.new('L', (s * 4, s * 4), 0); d = ImageDraw.Draw(im); c = s * 2
    rr = rng(seed); bl = rr.uniform(.3, .6)
    for k in range(6):
        a = k * math.pi / 3; ex, ey = c + math.cos(a) * r_ * 2, c + math.sin(a) * r_ * 2
        d.line([(c, c), (ex, ey)], fill=255, width=max(int(r_ * .35), 2))
        for sgn in (-1, 1):
            bx, by = c + math.cos(a) * r_ * 2 * bl, c + math.sin(a) * r_ * 2 * bl
            d.line([(bx, by), (bx + math.cos(a + sgn * .8) * r_ * .7, by + math.sin(a + sgn * .8) * r_ * .7)], fill=255, width=max(int(r_ * .25), 2))
    d.ellipse([c - r_ * .4, c - r_ * .4, c + r_ * .4, c + r_ * .4], fill=255)
    return im


# ═══════════════════ texto (tiras de papel) ═══════════════════
F_SC = os.path.join(HERE, 'fonts', 'CormorantSC-SemiBold.ttf')
F_ROM = os.path.join(HERE, 'fonts', 'CormorantGaramond-VF.ttf')
F_IT = os.path.join(HERE, 'fonts', 'CormorantGaramond-Italic-VF.ttf')
MARGIN_L = 88


def font(path, px, wght=None):
    f = ImageFont.truetype(path, px)
    if wght:
        try: f.set_variation_by_axes([wght])
        except Exception: pass
    return f


def layout_text():
    T = CFG['tipografia']; frase = CFG['FRASE']; kw = (CFG.get('PALABRA_CLAVE') or '').lower()
    f_ph = font(F_ROM, T['frase_px'], 600); f_hook = font(F_SC, T['gancho_px']); f_sig = font(F_IT, T['firma_px'], 500)
    lines = [l.strip() for l in frase.split('|')]
    base = Image.new('L', (W, H), 0); acc = Image.new('L', (W, H), 0)
    db, da = ImageDraw.Draw(base), ImageDraw.Draw(acc); items = []
    y = SAFE_TOP + 100; x = MARGIN_L; tr = .2 * T['gancho_px']
    for ch in CFG['GANCHO'].upper():
        db.text((x, y), ch, font=f_hook, fill=255, anchor='ls'); x += f_hook.getlength(ch) + tr
    items.append(((MARGIN_L, y - int(T['gancho_px'] * .72), int(x - tr), y + 4), 'gancho'))
    db.rectangle([MARGIN_L, y + 20, MARGIN_L + 120, y + 22], fill=230)
    lh = int(T['frase_px'] * 1.13); y += 30 + lh
    for ln in lines:
        x = MARGIN_L
        for w in ln.split(' '):
            core = ''.join(c for c in w.lower() if c.isalpha())
            d = da if (kw and core == kw) else db
            d.text((x, y), w, font=f_ph, fill=255, anchor='ls')
            items.append((d.textbbox((x, y), w, font=f_ph, anchor='ls'), f'frase:{w}'))
            x += f_ph.getlength(w + ' ')
        y += lh
    y += int(T['firma_px'] * .05)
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


# ═══════════════════ la caja ═══════════════════
CAM = 26.0


def cam(phi): return CAM * math.sin(TAU * phi), 7.0 * math.sin(2 * TAU * phi)


class Layer:
    def __init__(self, sheet_or_arrays, color, trans, par, shadow_d, blur=0., rimk=1.):
        a, e = sheet_or_arrays.arrays() if isinstance(sheet_or_arrays, Sheet) else sheet_or_arrays
        self.a, self.e, self.par, self.trans = a, e, par, trans
        r = rng(int(par * 1000) + 1)
        grain = gaussian_filter(r.standard_normal((CH, CW)).astype(np.float32), (.7, 5)); grain /= grain.std() + 1e-9
        self.mottle = (.55 + .45 * np.clip(.5 + .5 * gaussian_filter(r.standard_normal((CH, CW)).astype(np.float32), 26) * 8, 0, 1)).astype(np.float32)
        top = self.a * (1 - np.roll(self.a, 3, 0)); bot = self.a * (1 - np.roll(self.a, -4, 0))
        top = gaussian_filter(top, 1.2); bot = gaussian_filter(bot, 2)
        c = hx(color)
        self.flat = c
        self.base = (c[None, None] * (1 + .035 * grain)[..., None] * (1 - .4 * bot)[..., None]
                     + hx('#FFD9A0')[None, None] * (.22 * rimk * top)[..., None]).astype(np.float32)
        self.shadow = gaussian_filter(np.roll(np.roll(self.a, int(shadow_d), 0), int(shadow_d * .35), 1), 9 + shadow_d * .4) if shadow_d else None
        self.blur = blur
        if blur:
            self.a = gaussian_filter(self.a, blur); self.base = gaussian_filter(self.base, (blur, blur, 0)); self.e = gaussian_filter(self.e, blur)

    def crop(self, arr, phi):
        cx, cy = cam(phi); x0 = MXF + int(round(self.par * cx)); y0 = MYF + int(round(self.par * cy))
        return arr[y0:y0 + H, x0:x0 + W]


class Film:
    def __init__(self):
        self.sky = Layer(sky_sheet(), '#0C1534', .55, .08, 0, rimk=0)
        self.layers = [
            Layer(far_sheet(), '#6A86C2', .55, .22, 10),
            Layer(village_back(), '#4A66A0', .40, .38, 14),
            Layer(village_front(), '#34508A', .28, .52, 16),
        ]
        self.bench = Layer(bench_sheet(), '#1A2550', .10, .68, 16)
        ga, gr = gift_patch()
        self.gift = Layer((ga, np.zeros_like(ga)), CFG['colores']['regalo'], .2, .68, 10)
        self.ribbon = Layer((gr, np.zeros_like(gr)), '#E2B04A', .2, .68, 0)
        self.front = Layer(front_sheet(), '#0B1230', .04, 1.0, 18, blur=5)
        self.text, self.acc, self.items, self.lines = layout_text()
        self.tmask = np.maximum(self.text, self.acc)
        zone = np.zeros((H, W), np.float32)
        for (x0, y0, x1, y1), _ in self.items: zone[max(int(y0) - 30, 0):int(y1) + 30, max(int(x0) - 30, 0):int(x1) + 30] = 1
        self.zone = gaussian_filter(zone, 22)
        self.tshadow = gaussian_filter(np.roll(np.roll(dil(self.tmask, 1), 9, 0), 6, 1), 5)   # la tira de papel proyecta sombra
        r = rng(17)
        self.flakes = []
        for depth, n, (r0, r1), k in [('back', 26, (6, 10), 1), ('mid', 22, (10, 15), 1), ('front', 9, (20, 30), 2)]:
            for i in range(n):
                rad = r.uniform(r0, r1); spr = flake_sprite(rad, int(r.integers(0, 1 << 30)))
                self.flakes.append(dict(depth=depth, spr=spr, x=r.uniform(-40, W + 40), y=r.uniform(0, 1), k=k,
                                        sway=r.uniform(10, 30), sk=int(r.integers(1, 3)), ph=r.uniform(0, 1), spin=int(r.integers(-1, 2)) or 1, rad=rad))
        yy, xx = np.mgrid[0:H, 0:W]
        self.vign = (1 - .5 * smooth(.5, 1.2, np.hypot((xx - W / 2) / (W * .6), (yy - H * .55) / (H * .62)))).astype(np.float32)
        self.fx = np.arange(W, dtype=np.float32); self.fy = np.arange(H, dtype=np.float32)

    def falloff(self, phi, sx, sy):
        cx, cy = cam(phi); lx, ly = STAR[0] + .08 * cx, STAR[1] + .08 * cy
        return np.exp(-((self.fy - ly) / sy) ** 2)[:, None] * np.exp(-((self.fx - lx) / sx) ** 2)[None, :]

    def paint(self, img, L, phi, lc, br, fall, flick, a_override=None):
        a = L.crop(L.a, phi) if a_override is None else a_override
        if L.shadow is not None: img = img * (1 - .5 * L.crop(L.shadow, phi))[..., None]
        col = L.crop(L.base, phi) * .8 + (L.flat * lc)[None, None] * (L.trans * br * L.crop(L.mottle, phi) * fall)[..., None]
        e = L.crop(L.e, phi)
        col = col * (1 - e[..., None]) + (lc * 1.9 * flick)[None, None] * e[..., None]
        return img * (1 - a[..., None]) + col * a[..., None]

    def flakes_draw(self, img, phi, depth, lc):
        cx, _ = cam(phi); par = dict(back=.3, mid=.6, front=1.1)[depth]
        for f in self.flakes:
            if f['depth'] != depth: continue
            span = H + 160
            y = -80 + ((f['y'] + f['k'] * phi) % 1.0) * span
            x = f['x'] + f['sway'] * math.sin(TAU * (f['sk'] * phi + f['ph'])) + par * cx
            ang = 360 * f['spin'] * phi + f['ph'] * 360
            spr = np.asarray(f['spr'].rotate(ang, resample=Image.BICUBIC).resize((f['spr'].width // 2, f['spr'].height // 2), Image.LANCZOS), np.float32) / 255
            if depth == 'front': spr = gaussian_filter(spr, 3)
            h_, w_ = spr.shape; x0, y0 = int(x - w_ / 2), int(y - h_ / 2)
            ys0, xs0 = max(y0, 0), max(x0, 0); ys1, xs1 = min(y0 + h_, H), min(x0 + w_, W)
            if ys1 <= ys0 or xs1 <= xs0: continue
            s = spr[ys0 - y0:ys1 - y0, xs0 - x0:xs1 - x0] * (1 - self.zone[ys0:ys1, xs0:xs1])
            col = (hx('#0A0E22') if depth == 'front' else hx('#E6ECF6') * (.72 if depth == 'back' else .9) + lc * .12)
            a_ = s[..., None] * (.75 if depth == 'back' else .95)
            img[ys0:ys1, xs0:xs1] = img[ys0:ys1, xs0:xs1] * (1 - a_) + col * a_
        return img

    def frame(self, phi):
        t = phi * DUR; lc, br = light(phi)
        flick = (1 + .05 * math.sin(TAU * 7 * phi) * math.sin(TAU * 3 * phi)) * br
        fall_sky = self.falloff(phi, 230, 260); fall = self.falloff(phi, 620, 700)
        # cielo: papel azul noche, translúcido junto a la estrella
        img = self.paint(np.zeros((H, W, 3), np.float32), self.sky, phi, lc, br, fall_sky, flick)
        star = math.exp(-((t - EVENTOS['estrella']) / .9) ** 2) * .6 + .25 * (.5 + .5 * math.sin(TAU * 3 * phi))
        cx, cy = cam(phi); sx, sy = STAR[0] + .08 * cx, STAR[1] + .08 * cy
        halo = np.exp(-((self.fy - sy) / 90) ** 2)[:, None] * np.exp(-((self.fx - sx) / 90) ** 2)[None, :]
        img += (lc * (.35 + star) * .55)[None, None] * halo[..., None]
        img *= (1 - .5 * self.zone)[..., None]                                     # el cielo detrás del texto, más hondo
        # copos lejanos, lomas, pueblo
        img = self.paint(img, self.layers[0], phi, lc, br, fall, flick)
        img = self.flakes_draw(img, phi, 'back', lc)
        for L in self.layers[1:]: img = self.paint(img, L, phi, lc, br, fall, flick)
        img = self.flakes_draw(img, phi, 'mid', lc)
        # banca + figuras + regalo
        fig = draw_figures(t, phi)
        fa = np.maximum(self.bench.crop(self.bench.a, phi), self.bench.crop(fig, phi))
        fsh = gaussian_filter(np.roll(np.roll(self.bench.crop(fig, phi), 16, 0), 6, 1), 14)
        img = img * (1 - .5 * fsh)[..., None]
        img = self.paint(img, self.bench, phi, lc, br, fall, flick, a_override=fa)
        img = self.paint(img, self.gift, phi, lc, br, fall, flick)
        img = self.paint(img, self.ribbon, phi, lc, br, fall, flick)
        # primer plano (desenfocado) y copos cercanos
        img = self.paint(img, self.front, phi, lc, br, fall, flick)
        img = self.flakes_draw(img, phi, 'front', lc)
        # lente: bloom, viñeta, tono
        small = img.reshape(H // 4, 4, W // 4, 4, 3).mean((1, 3))
        b = np.clip(small - .7, 0, None)
        bl = gaussian_filter(b, (3, 3, 0)) * .8 + gaussian_filter(b, (12, 12, 0)) * .7
        img = img + zoom(bl, (4, 4, 1), order=1)
        img = img * self.vign[..., None]
        img = np.clip(img, 0, None); img = img / (1 + .3 * img) * 1.3
        # texto de papel: sombra sobre el cielo; recibe la luz de la lámpara
        img = img * (1 - .6 * self.tshadow)[..., None]
        tc = hx(CFG['colores']['texto']) * (.9 + .05 * br) + (lc - .8) * .08
        ac = hx(CFG['colores']['acento']) * .85 + lc * .15
        img = img * (1 - self.tmask[..., None]) + tc * self.text[..., None] + ac * self.acc[..., None]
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


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--stills', nargs='*', type=float); a = ap.parse_args()
    film = Film()
    errs, nw = validate_static(film.items, film.lines)
    if errs: sys.exit('✗ reglas de ALQUIMIA.md:\n  ' + '\n  '.join(errs))
    print(f'✓ texto: {nw} palabras, {len(film.lines)} líneas, {CFG["tipografia"]["frase_px"]} px, dentro de la zona segura')
    if a.stills is not None:
        os.makedirs(os.path.join(BUILD, 'stills'), exist_ok=True)
        for phi in a.stills:
            img = film.frame(phi); p = os.path.join(BUILD, 'stills', f'phi_{phi:.3f}.png'); Image.fromarray(to8(img)).save(p)
            print(p, 'contraste mín. %.2f (%s)' % film.contrast_check(img))
        return
    out = os.path.join(BUILD, 'video.mp4')
    ff = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS),
                           '-i', '-', '-c:v', 'libx264', '-preset', 'slow', '-qp', '14', '-pix_fmt', 'yuv420p',
                           '-force_key_frames', f'expr:eq(n,0)+eq(n,{N - 1})', '-x264-params', 'keyint=400:min-keyint=1:scenecut=0',
                           '-r', str(FPS), '-movflags', '+faststart', out], stdin=subprocess.PIPE)
    md5 = {}; cmin = (99., '')
    for n in range(N):
        phi = (n % (N - 1)) / (N - 1)
        img = film.frame(phi); b = to8(img)
        if n in (0, N - 1):
            md5[n] = hashlib.md5(b.tobytes()).hexdigest()
            if n == 0: Image.fromarray(b).save(os.path.join(HERE, f'{CFG["SALIDA"]}_miniatura.png'))
        cmin = min(cmin, film.contrast_check(img))
        ff.stdin.write(b.tobytes())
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
