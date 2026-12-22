#!/usr/bin/env python3
"""Alquimia Visual — renderizador de Shorts en estilo Gilded Illumination (miniatura con pan de oro).

Lee config.json (FRASE, AUTOR, GANCHO, PALABRA_CLAVE, METAFORA, ...) y:
  * valida las reglas de ALQUIMIA.md (palabras, líneas, tamaño, zona segura y contraste ≥ 7:1 medido en cada cuadro,
    también sobre la palabra en pan de oro);
  * pinta la miniatura una vez (pigmento plano + borde interior + tinta + albayalde, oro en cuadrados de pan)
    y en cada cuadro solo cambia la luz sobre el oro; todo es función de φ = (n mod (N-1)) / (N-1),
    así que el último cuadro es, bit a bit, el primero;
  * codifica en H.264 (-qp 14, fotograma clave en el primero y el último) y guarda la miniatura PNG del cuadro 0.

Uso:  python render.py                      → build/video.mp4, <SALIDA>_miniatura.png, build/render.json
      python render.py --stills 0 .3 .6    → build/stills/
"""
import argparse, hashlib, json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, maximum_filter, minimum_filter, shift as nd_shift

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
W, H, FPS, DUR = CFG['ANCHO'], CFG['ALTO'], CFG['FPS'], CFG['DURACION_S']
N = int(round(FPS * DUR))
BUILD = os.path.join(HERE, 'build'); os.makedirs(BUILD, exist_ok=True)
SAFE_TOP, SAFE_BOTTOM, SAFE_RIGHT = round(.12 * H), round(.80 * H), round(.85 * W)   # 230, 1536, 918
SS = 2   # superpuesto para máscaras dibujadas


def hx(h): h = h.lstrip('#'); return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255


C = {k: hx(v) for k, v in CFG['colores'].items()}
INK = C['tinta']


def lum(rgb):
    c = np.asarray(rgb, np.float64)
    c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    return c[..., 0] * .2126 + c[..., 1] * .7152 + c[..., 2] * .0722


def cratio(la, lb): return (max(la, lb) + .05) / (min(la, lb) + .05)
def smooth(e0, e1, x): t = np.clip((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)
def seg(phi, a, b): return float(np.clip((phi - a) / (b - a), 0, 1))
def ease_out(t): return 1 - (1 - t) ** 3


def fnoise(shape, sigma, seed):
    r = np.random.default_rng(seed).standard_normal(shape).astype(np.float32)
    n = gaussian_filter(r, sigma, mode='wrap'); n -= n.mean(); return n / (n.std() + 1e-9)


# ═══════════════════ máscaras (dibujo en 2x, bajado a 1x) ═══════════════════
def mask(draw_fn, size=(W, H)):
    im = Image.new('L', (size[0] * SS, size[1] * SS), 0)
    draw_fn(ImageDraw.Draw(im), SS)
    return np.asarray(im.resize(size, Image.LANCZOS), np.float32) / 255


def dil(m, r): return maximum_filter(m, size=2 * r + 1) if r > 0 else m
def ero(m, r): return minimum_filter(m, size=2 * r + 1) if r > 0 else m


def over(img, m, col):
    """Pinta col (RGB o imagen) sobre img con alfa m."""
    m = np.clip(m, 0, 1)[..., None]
    img *= 1 - m; img += m * (col if np.ndim(col) == 3 else np.asarray(col)[None, None, :])


def pigment(img, m, body, rim, rim_w=8, line=4, hi=True, hi_col=None):
    """La receta del estilo: color plano + banda más oscura dentro del contorno + contorno de tinta + albayalde."""
    over(img, m, body)
    over(img, m - ero(m, rim_w), rim)
    if hi:
        lit = m * (1 - nd_shift(m, (5, 5), order=0, mode='constant'))            # bordes que miran a la luz (arriba-izquierda)
        lit = ero(lit, 0) * ero(m, 2)
        over(img, gaussian_filter(np.clip(lit * 1.6, 0, 1), .5) * .85, hi_col if hi_col is not None else C['albayalde'])
    over(img, np.clip(dil(m, line) - m, 0, 1), INK)


def dots(img, pts, r, col=None):
    m = mask(lambda d, s: [d.ellipse([(x - r) * s, (y - r) * s, (x + r) * s, (y + r) * s], fill=255) for x, y in pts])
    over(img, m, col if col is not None else C['albayalde'])


# ═══════════════════ pan de oro ═══════════════════
LEAF = 26


class Leaf:
    """Pan de oro en cuadrados: tono propio, juntas oscuras con arista clara, grietas, motas de bol.
    sq: índice de cuadrado por píxel; tilt/rank por cuadrado."""
    def __init__(self):
        rng = np.random.default_rng(12)
        gy, gx = np.mgrid[0:H, 0:W]
        off = (np.arange(H) // LEAF % 2) * (LEAF // 2)                       # hileras desplazadas, como el pan puesto a mano
        col = (gx + off[:, None]) // LEAF; row = gy // LEAF
        ncol = W // LEAF + 2
        self.sq = (row * ncol + col).astype(np.int32)
        nsq = int(self.sq.max()) + 1
        self.cy = (np.arange(nsq) // ncol) * LEAF + LEAF / 2
        self.cx = (np.arange(nsq) % ncol) * LEAF + LEAF / 2 - ((np.arange(nsq) // ncol) % 2) * (LEAF // 2)
        self.tilt = rng.uniform(0, 1, nsq).astype(np.float32)
        tone = rng.normal(0, .06, nsq).astype(np.float32)
        lx = (gx + off[:, None]) % LEAF; ly = gy % LEAF
        seam = ((lx == 0) | (ly == 0)).astype(np.float32)
        ridge = ((lx == 1) | (ly == 1)).astype(np.float32)
        crack = (fnoise((H, W), (.6, 6), 13) > 2.6).astype(np.float32) * (fnoise((H, W), 20, 14) > .8)
        bole = (fnoise((H, W), .8, 15) > 3.0).astype(np.float32)
        grain = fnoise((H, W), .7, 16) * .025
        self.shade = (1 + tone[self.sq] + grain - .28 * seam + .10 * ridge - .35 * crack).astype(np.float32)
        self.bole = np.clip(bole + seam * (fnoise((H, W), 3, 17) > 1.6), 0, 1).astype(np.float32)

    def color(self, L, base_dim, base_lit, tex=None):
        """L: luz por píxel 0..1. El oro sube hacia el tono encendido con tope del 82 % (nunca a blanco).
        tex: fuerza de la textura del pan por píxel (1 = completa; menos en letras pequeñas, para que se lean)."""
        k = (.82 * np.clip(L, 0, 1))[..., None]
        c = base_dim[None, None, :] * (1 - k) + base_lit[None, None, :] * k
        t = 1.0 if tex is None else tex[..., None]
        c = c * (1 + (self.shade[..., None] - 1) * t)
        b = self.bole[..., None] * .7 * t
        c = c * (1 - b) + C['bol'][None, None, :] * b
        return np.clip(c, 0, 1)


# ═══════════════════ texto ═══════════════════
F_HOOK = os.path.join(HERE, 'fonts', 'UncialAntiqua-Regular.ttf')
F_TXT = os.path.join(HERE, 'fonts', 'IMFellEnglish.ttf')
F_IT = os.path.join(HERE, 'fonts', 'IMFellEnglish-Italic.ttf')
MARGIN_L = 118
PLAQUE = (66, 236, 1014, 1010)          # placa de vitela (x0, y0, x1, y1)
PANEL = (250, 1080, 830, 1660)          # capital iluminada


def layout_text():
    T = CFG['tipografia']; key = CFG.get('PALABRA_CLAVE', '').lower()
    frase = CFG['FRASE']
    f_ph, f_hook, f_sig = ImageFont.truetype(F_TXT, T['frase_px']), ImageFont.truetype(F_HOOK, T['gancho_px']), ImageFont.truetype(F_IT, T['firma_px'])
    maxw = SAFE_RIGHT - MARGIN_L - 6
    if '|' in frase: lines = [l.strip() for l in frase.split('|')]
    else:
        lines, cur = [], ''
        for w in frase.split():
            t = (cur + ' ' + w).strip()
            if f_ph.getlength(t) <= maxw: cur = t
            else: lines.append(cur); cur = w
        lines.append(cur)
    ink = Image.new('L', (W, H), 0); di = ImageDraw.Draw(ink)          # tinta
    gold = Image.new('L', (W, H), 0); dg = ImageDraw.Draw(gold)         # palabra en pan de oro
    items = []                                                          # (bbox, capa, nombre)
    y = PLAQUE[1] + 96; x = MARGIN_L; tr = .2 * T['gancho_px']
    for ch in CFG['GANCHO'].lower():                                    # Uncial en minúscula = versalitas
        di.text((x, y), ch, font=f_hook, fill=255, anchor='ls'); x += f_hook.getlength(ch) + tr
    items.append(((MARGIN_L, y - int(T['gancho_px'] * .62), int(x - tr), y + 6), 'tinta', 'gancho'))
    rule_y = y + 26
    lh = int(T['frase_px'] * 1.18); y = rule_y + 26 + int(T['frase_px'] * .9)
    cart = []
    for ln in lines:
        x = MARGIN_L; ws = ln.split(' ')
        for i, w in enumerate(ws):
            core = w.strip('.,;:¡!¿?«»"\'').lower()
            bb = di.textbbox((x, y), w, font=f_ph, anchor='ls')
            if key and core == key:
                wd = w[:len(w) - len(w.lstrip('¡¿«"\''))] if False else w
                lead = w[:w.lower().index(core)]; tail = w[w.lower().index(core) + len(core):]
                xk = x + f_ph.getlength(lead); word = w[len(lead):len(lead) + len(core)]
                dg.text((xk, y), word, font=f_ph, fill=255, anchor='ls')
                kb = dg.textbbox((xk, y), word, font=f_ph, anchor='ls'); items.append((kb, 'oro', f'frase:{word}'))
                cart.append(kb)
                if lead: di.text((x, y), lead, font=f_ph, fill=255, anchor='ls')
                if tail: di.text((xk + f_ph.getlength(word), y), tail, font=f_ph, fill=255, anchor='ls')
            else:
                di.text((x, y), w, font=f_ph, fill=255, anchor='ls'); items.append((bb, 'tinta', f'frase:{w}'))
            x += f_ph.getlength(w + (' ' if i < len(ws) - 1 else ''))
        y += lh
    y += int(T['firma_px'] * .2)
    di.text((MARGIN_L, y), CFG['AUTOR'], font=f_sig, fill=255, anchor='ls')
    items.append((di.textbbox((MARGIN_L, y), CFG['AUTOR'], font=f_sig, anchor='ls'), 'tinta', 'firma'))
    return (np.asarray(ink, np.float32) / 255, np.asarray(gold, np.float32) / 255, items, lines, rule_y, cart)


def validate_static(items, lines):
    errs = []
    words = [w for w in CFG['FRASE'].replace('|', ' ').split() if any(c.isalnum() for c in w)]
    if len(words) > 20: errs.append(f'la frase tiene {len(words)} palabras (máx. 20)')
    if not 3 <= len(lines) <= 4: errs.append(f'la frase ocupa {len(lines)} líneas (deben ser 3-4)')
    if CFG['tipografia']['frase_px'] < 64: errs.append('cuerpo de la frase < 64 px')
    for (x0, y0, x1, y1), _, name in items:
        if y0 < SAFE_TOP or y1 > SAFE_BOTTOM or x1 > SAFE_RIGHT or x0 < 0: errs.append(f'{name} fuera de la zona segura: {(x0, y0, x1, y1)}')
        if y1 > PLAQUE[3] - 24: errs.append(f'{name} se sale de la placa de vitela (y={y1})')
    return errs, len(words)


# ═══════════════════ la miniatura (estática) ═══════════════════
def star_pts(cx, cy, r1, r2, n=8, rot=0.):
    return [(cx + (r1 if k % 2 == 0 else r2) * math.cos(rot + k * math.pi / n), cy + (r1 if k % 2 == 0 else r2) * math.sin(rot + k * math.pi / n)) for k in range(2 * n)]


def ivy_leaf(cx, cy, s, ang):
    pts = []
    for k in range(40):
        t = k / 40 * 2 * math.pi
        r = s * (.62 + .38 * abs(math.cos(1.5 * t)) ** .7)
        pts.append((r * math.cos(t), r * math.sin(t) * .95))
    ca, sa = math.cos(ang), math.sin(ang)
    return [(cx + x * ca - y * sa, cy + x * sa + y * ca) for x, y in pts]


def bezier(p0, p1, p2, p3, n=60):
    out = []
    for i in range(n + 1):
        t = i / n; a, b, c, d = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3
        out.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return out


class Picture:
    def __init__(self):
        rng = np.random.default_rng(3)
        self.leaf = Leaf()
        img = np.zeros((H, W, 3), np.float32)
        G = {}                                                          # máscaras de oro por grupo

        # — fondo de ultramar granulado (granos gruesos, no ruido) —
        g = np.clip(.5 + .2 * fnoise((H, W), 1.3, 21) + .2 * fnoise((H, W), 6, 22), 0, 1)
        g = np.round(g * 5) / 5
        img[:] = C['ultramar_osc'] * (1 - g[..., None]) + C['ultramar'] * g[..., None]

        # — estrellas de oro sobre el ultramar —
        stars = []
        while len(stars) < 34:
            x, y = rng.uniform(80, W - 80), rng.uniform(70, H - 70)
            if PLAQUE[0] - 30 < x < PLAQUE[2] + 30 and PLAQUE[1] - 30 < y < PLAQUE[3] + 30: continue
            if PANEL[0] - 50 < x < PANEL[2] + 50 and PANEL[1] - 50 < y < PANEL[3] + 50: continue
            if any((x - a) ** 2 + (y - b) ** 2 < 110 ** 2 for a, b, _ in stars): continue
            stars.append((x, y, rng.uniform(9, 15)))
        self.stars = stars
        G['estrellas'] = mask(lambda d, s: [d.polygon([(px * s, py * s) for px, py in star_pts(x, y, r, r * .45, 8, rng.uniform(0, .4))], fill=255) for x, y, r in stars])

        # — marco exterior: tinta, bermellón con perlas, filete de oro —
        def frame(d, s, a, b):
            d.rectangle([a * s, a * s, (W - a) * s, (H - a) * s], fill=255); d.rectangle([b * s, b * s, (W - b) * s, (H - b) * s], fill=0)
        verm = mask(lambda d, s: frame(d, s, 16, 44))
        pigment(img, verm, C['bermellon'], C['bermellon_osc'], rim_w=5, line=3, hi=False)
        pearls = [(x, 30) for x in range(46, W - 30, 34)] + [(x, H - 30) for x in range(46, W - 30, 34)] + \
                 [(30, y) for y in range(62, H - 40, 34)] + [(W - 30, y) for y in range(62, H - 40, 34)]
        dots(img, pearls, 4.2)
        G['marco'] = mask(lambda d, s: frame(d, s, 48, 60))
        over(img, np.clip(dil(G['marco'], 3) - G['marco'], 0, 1), INK)
        for cx, cy in [(54, 54), (W - 54, 54), (54, H - 54), (W - 54, H - 54)]:      # bosses de las esquinas
            m = mask(lambda d, s: d.ellipse([(cx - 22) * s, (cy - 22) * s, (cx + 22) * s, (cy + 22) * s], fill=255))
            G['marco'] = np.maximum(G['marco'], m); over(img, np.clip(dil(m, 3) - m, 0, 1), INK)

        # — hiedra que sale del panel por las esquinas —
        stems, leaves, gleaves, wdots = [], [], [], []
        x0, y0, x1, y1 = PANEL
        for (sx, sy, dx, dy) in [(x0, y1, -1, 1), (x1, y1, 1, 1)]:
            p = bezier((sx, sy), (sx + dx * 40, sy + dy * 130), (sx + dx * 190, sy + dy * 40), (sx + dx * 205, sy + dy * 150), 50)
            q = bezier((sx, sy), (sx + dx * 130, sy - dy * 10), (sx + dx * 90, sy + dy * 200), (sx + dx * 165, sy + dy * 235), 50)
            stems += [p, q]
            for path in (p, q):
                for i, t in enumerate((.35, .6, .85, 1.0)):
                    px, py = path[int(t * (len(path) - 1))]
                    a = math.atan2(dy, dx) + (i % 2 - .5) * 1.4
                    (gleaves if t == 1.0 else leaves).append((px + 18 * math.cos(a), py + 18 * math.sin(a), 19 if t < 1 else 24, a, i))
                    wdots += [(px + 34 * math.cos(a + .4), py + 34 * math.sin(a + .4)), (px + 40 * math.cos(a + .1), py + 40 * math.sin(a + .1)), (px + 36 * math.cos(a - .25), py + 36 * math.sin(a - .25))]
        stem_m = mask(lambda d, s: [d.line([(x * s, y * s) for x, y in st], fill=255, width=7 * s, joint='curve') for st in stems])
        pigment(img, stem_m, C['verdete'], C['verdete_osc'], rim_w=2, line=3, hi=False)
        for (x, y, r, a, i) in leaves:
            m = mask(lambda d, s: d.polygon([(px * s, py * s) for px, py in ivy_leaf(x, y, r, a)], fill=255))
            pigment(img, m, C['verdete'] if i % 2 == 0 else C['rosa'], C['verdete_osc'] if i % 2 == 0 else C['rosa_osc'], rim_w=4, line=3)
        G['hojas'] = mask(lambda d, s: [d.polygon([(px * s, py * s) for px, py in ivy_leaf(x, y, r, a)], fill=255) for (x, y, r, a, i) in gleaves])
        over(img, np.clip(dil(G['hojas'], 3) - G['hojas'], 0, 1), INK)
        dots(img, wdots, 3.2)

        # — panel de la capital: filete de oro, marco bermellón con perlas, fondo rosa con filigrana —
        fil = mask(lambda d, s: (d.rectangle([(x0 - 30) * s, (y0 - 30) * s, (x1 + 30) * s, (y1 + 30) * s], fill=255),
                                 d.rectangle([(x0 - 16) * s, (y0 - 16) * s, (x1 + 16) * s, (y1 + 16) * s], fill=0)))
        G['panel'] = fil; over(img, np.clip(dil(fil, 3) - fil, 0, 1), INK)
        vm = mask(lambda d, s: (d.rectangle([(x0 - 16) * s, (y0 - 16) * s, (x1 + 16) * s, (y1 + 16) * s], fill=255),
                                d.rectangle([(x0 + 14) * s, (y0 + 14) * s, (x1 - 14) * s, (y1 - 14) * s], fill=0)))
        pigment(img, vm, C['bermellon'], C['bermellon_osc'], rim_w=5, line=3, hi=False)
        dots(img, [(x, y0 - 1) for x in range(x0 + 10, x1 - 4, 26)] + [(x, y1 + 1) for x in range(x0 + 10, x1 - 4, 26)] +
             [(x0 - 1, y) for y in range(y0 + 10, y1 - 4, 26)] + [(x1 + 1, y) for y in range(y0 + 10, y1 - 4, 26)], 3.6)
        inner = mask(lambda d, s: d.rectangle([(x0 + 14) * s, (y0 + 14) * s, (x1 - 14) * s, (y1 - 14) * s], fill=255))
        pigment(img, inner, C['rosa'], C['rosa_osc'], rim_w=14, line=3, hi=False)
        def filigree(d, s):                                                              # zarcillos de albayalde
            for k in range(14):
                cx, cy = rng.uniform(x0 + 50, x1 - 50), rng.uniform(y0 + 50, y1 - 50); r = rng.uniform(18, 40); a0 = rng.uniform(0, 360)
                d.arc([(cx - r) * s, (cy - r) * s, (cx + r) * s, (cy + r) * s], a0, a0 + 250, fill=255, width=int(2.4 * s))
                d.ellipse([(cx - 4) * s, (cy - 4) * s, (cx + 4) * s, (cy + 4) * s], fill=255)
        over(img, mask(filigree) * .75, C['albayalde'])

        # — la capital N, en pan de oro con bol y sombra de gesso —
        letter = CFG.get('CAPITAL') or CFG['FRASE'].strip()[0]
        fN = ImageFont.truetype(F_HOOK, 560)
        def cap(d, s):
            f = ImageFont.truetype(F_HOOK, 560 * s)
            d.text(((x0 + x1) / 2 * s, (y0 + y1) / 2 * s + 30 * s), letter.upper(), font=f, fill=255, anchor='mm')
        Nm = mask(cap)
        shadow = gaussian_filter(nd_shift(Nm, (7, 7), order=0), 2.5) * (1 - Nm)
        over(img, shadow * .45, C['rosa_osc'] * .5)
        G['capital'] = Nm
        over(img, np.clip(dil(Nm, 6) - Nm, 0, 1), INK)

        # — placa de vitela con el texto —
        px0, py0, px1, py1 = PLAQUE; cut = 26
        poly = [(px0 + cut, py0), (px1 - cut, py0), (px1, py0 + cut), (px1, py1 - cut), (px1 - cut, py1), (px0 + cut, py1), (px0, py1 - cut), (px0, py0 + cut)]
        gfr = mask(lambda d, s: d.polygon([((x + (12 if x > W / 2 else -12)) * s, (y + (12 if y > (py0 + py1) / 2 else -12)) * s) for x, y in poly], fill=255))
        pm = mask(lambda d, s: d.polygon([(x * s, y * s) for x, y in poly], fill=255))
        G['placa'] = np.clip(gfr - pm, 0, 1); over(img, np.clip(dil(gfr, 3) - gfr, 0, 1), INK)
        vel = np.clip(1 + .025 * fnoise((H, W), 1, 31) + .03 * fnoise((H, W), 30, 32) - .05 * np.clip(fnoise((H, W), 60, 33) - 1, 0, 1), 0, 1.1)
        over(img, pm, C['vitela'][None, None, :] * vel[..., None])
        over(img, pm - ero(pm, 10), C['vitela_osc'])
        over(img, np.clip(dil(pm, 3) - pm, 0, 1), INK)
        self.ink_t, self.gold_t, self.items, self.lines, rule_y, cart = layout_text()
        rule = mask(lambda d, s: d.line([(MARGIN_L * s, rule_y * s), ((MARGIN_L + 150) * s, rule_y * s)], fill=255, width=3 * s))
        over(img, rule, C['bermellon'])
        # cartela de lapislázuli bajo la palabra de oro
        cm = mask(lambda d, s: [d.rounded_rectangle([(a - 7) * s, (b - 8) * s, (c + 7) * s, (e + 10) * s], radius=9 * s, fill=255) for a, b, c, e in cart])
        over(img, cm, C['lapis']); over(img, np.clip(dil(cm, 3) - cm, 0, 1), INK)
        for a, b, c, e in cart: dots(img, [((a + c) / 2 + k * 9, e + 18) for k in (-1, 0, 1)], 2.6, C['albayalde'])   # tríada de albayalde
        self.cart = cm
        over(img, self.ink_t, INK)                                    # tinta ferrogálica
        G['clave'] = self.gold_t
        over(img, np.clip(dil(self.gold_t, 2) - self.gold_t, 0, 1) * (1 - self.gold_t), C['lapis'] * .6)

        # — oro: máscaras, luz por cuadrado —
        self.G = G
        allg = np.zeros((H, W), np.float32)
        for k, m in G.items(): allg = np.maximum(allg, m)
        self.allg = allg
        # oro "apagado" ya pintado en la imagen base (luz 0, y la clave en su tono propio)
        self.base = img
        self.tex = np.where(G['clave'] > .02, .3, 1.0).astype(np.float32)
        self.dim_all = self.leaf.color(np.zeros((H, W), np.float32), C['oro_osc'], C['oro_luz'], self.tex)
        over(self.base, allg, self.dim_all)
        # geometría por cuadrado para la luz
        lf = self.leaf
        N0x, N0y = PANEL[0] + 120, PANEL[1] + 110                         # el toque: esquina superior izquierda de la capital
        self.d_touch = np.hypot(lf.cx - N0x, lf.cy - N0y).astype(np.float32)
        self.touch = (N0x, N0y)
        jitter = np.random.default_rng(41).uniform(-1, 1, len(lf.cx)).astype(np.float32)
        self.rank_off = np.clip((lf.cy - PANEL[1]) / (PANEL[3] - PANEL[1]), 0, 1) * .85 + .15 * (jitter * .5 + .5)   # de arriba abajo, como arena
        self.diag = ((lf.cx + lf.cy) / (W + H)).astype(np.float32)
        Rm = float(self.d_touch[np.unique(lf.sq[G['capital'] > .5])].max()) if (G['capital'] > .5).any() else 600
        self.Rcap = Rm + 30
        self.Rall = float(np.hypot(W, H))
        # los grupos fuera de la capital (estrellas, marco, hojas, placa) siguen al estado global, con desfase por cuadrado
        self.group = np.zeros((H, W), np.int8)
        for i, k in enumerate(['estrellas', 'marco', 'hojas', 'panel', 'placa', 'capital', 'clave']): self.group[G[k] > .02] = i

    # luz por cuadrado (vector) para la fase φ
    def light(self, phi):
        lf = self.leaf; n = len(lf.cx)
        T_OFF0, T_OFF1, T_ON0, T_ON1 = .29, .515, .71, .885
        # base encendida con un brillo diagonal que recorre el oro (cíclico; activo de .90 a .28 pasando por 0)
        u = (phi - .90) % 1.0
        band = -.3 + 1.6 * (u / .38) if u < .38 else 9.0
        sheen = np.exp(-((self.diag - band) / .06) ** 2) * (.6 + .4 * np.cos(lf.tilt * 6.283 + 2.0))
        lit = .62 + .22 * np.cos(lf.tilt * 6.283) * .5 + .38 * sheen
        # apagado: cuadrado a cuadrado, de arriba abajo
        t_off = T_OFF0 + (T_OFF1 - T_OFF0 - .03) * self.rank_off
        f_off = smooth(t_off, t_off + .03, phi) if T_OFF0 <= phi < T_ON0 else 0.   # fuera del apagado: encendido
        flick = np.exp(-((phi - t_off) / .008) ** 2) * .35 * lf.tilt if T_OFF0 <= phi < T_OFF1 else 0
        level = lit * (1 - f_off) + flick
        # encendido: anillos que salen del toque
        if T_ON0 <= phi < T_ON1:
            r = self.Rcap * ease_out(seg(phi, T_ON0, T_ON1 - .03))
            on = smooth(self.d_touch - 30, self.d_touch, r)
            ring = np.exp(-((r - self.d_touch) / 22) ** 2) + .6 * np.exp(-((r * .78 - self.d_touch) / 18) ** 2)
            level = (.62 + .11 * np.cos(lf.tilt * 6.283)) * on + .55 * ring * (.5 + .5 * lf.tilt)
        return np.clip(level, 0, 1.2).astype(np.float32)

    def global_state(self, phi):
        """0 (apagado) .. 1 (encendido) para estrellas, marco y hojas."""
        if phi < .29: return 1.0
        if phi < .55: return 1 - smooth(.29, .55, phi)
        if phi < .71: return 0.0
        return float(smooth(.74, .93, phi))

    def frame(self, phi):
        lf = self.leaf
        Lsq = self.light(phi)
        Lcap = Lsq[lf.sq]                                                   # capital y panel
        gs = self.global_state(phi)
        # resto del oro: estado global, con un leve centelleo desfasado por cuadrado (cíclico)
        tw = .5 + .5 * np.cos(2 * math.pi * (phi * 3) + lf.tilt * 6.283)
        Lrest = (gs * (.45 + .2 * tw))[lf.sq]
        L = np.where((self.group == 5) | (self.group == 3), Lcap, Lrest)
        # la palabra clave: siempre bruñida (≥ 7:1 sobre la cartela), sube un poco con la luz
        Lk = 1.0 + .1 * gs
        L = np.where(self.group == 6, Lk, L)
        gold = lf.color(L, C['oro_osc'], C['oro_luz'], self.tex)
        img = self.base + self.allg[..., None] * (gold - self.dim_all)
        # destellos en estrella donde el oro de la capital está más encendido (pequeños, sin velo)
        img = self.glints(img, Lsq, phi)
        return np.clip(img, 0, 1)

    def glints(self, img, Lsq, phi):
        lf = self.leaf
        capsq = np.unique(lf.sq[self.G['capital'] > .9])
        strong = capsq[Lsq[capsq] > .95]
        if len(strong) == 0: return img
        sel = strong[np.argsort(-(Lsq[strong] + .1 * lf.tilt[strong]))[:5]]
        out = img
        for i in sel:
            x, y = int(lf.cx[i]), int(lf.cy[i]); a = float(min(Lsq[i] - .95, .25) / .25)
            r = 22; ys, xs = slice(max(y - r, 0), y + r + 1), slice(max(x - r, 0), x + r + 1)
            Y, X = np.mgrid[ys, xs]; dx, dy = np.abs(X - x), np.abs(Y - y)
            st = (np.exp(-dx / 1.4) * np.exp(-dy / 9) + np.exp(-dy / 1.4) * np.exp(-dx / 9)) * a * .55
            out[ys, xs] = np.clip(out[ys, xs] + st[..., None] * (C['oro_luz'] - out[ys, xs]) * 1.2, 0, 1)
        return out

    def contrast_check(self, img):
        """Contraste ≥ 7:1 por elemento de texto: el píxel de texto menos favorable contra el fondo menos favorable."""
        L = lum(img); worst = (99., '')
        for bb, layer, name in self.items:
            x0, y0, x1, y1 = (int(round(v)) for v in bb)
            tm = (self.ink_t if layer == 'tinta' else self.gold_t)[y0:y1, x0:x1]
            core = ero(tm, 1) > .95
            if not core.any(): core = tm > .9
            bgm = dil(tm, 2) < .02
            l_t, l_b = L[y0:y1, x0:x1][core], L[y0:y1, x0:x1][bgm]
            if not len(l_t) or not len(l_b): continue
            if np.median(l_t) < np.median(l_b): c = cratio(np.percentile(l_t, 98), np.percentile(l_b, 2))
            else: c = cratio(np.percentile(l_t, 2), np.percentile(l_b, 98))
            worst = min(worst, (float(c), name))
        return worst


def to8(img): return (np.clip(img, 0, 1) * 255 + .5).astype(np.uint8)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--stills', nargs='*', type=float); a = ap.parse_args()
    pic = Picture()
    errs, nw = validate_static(pic.items, pic.lines)
    if errs: sys.exit('✗ reglas de ALQUIMIA.md:\n  ' + '\n  '.join(errs))
    print(f'✓ texto: {nw} palabras, {len(pic.lines)} líneas, {CFG["tipografia"]["frase_px"]} px, dentro de la zona segura')
    if a.stills is not None:
        os.makedirs(os.path.join(BUILD, 'stills'), exist_ok=True)
        for phi in a.stills:
            img = pic.frame(phi); p = os.path.join(BUILD, 'stills', f'phi_{phi:.3f}.png'); Image.fromarray(to8(img)).save(p)
            print(p, 'contraste mín. %.2f (%s)' % pic.contrast_check(img))
        return
    out = os.path.join(BUILD, 'video.mp4')
    ff = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS),
                           '-i', '-', '-c:v', 'libx264', '-preset', 'slow', '-qp', '14', '-pix_fmt', 'yuv420p',
                           '-force_key_frames', f'expr:eq(n,0)+eq(n,{N - 1})', '-x264-params', 'keyint=400:min-keyint=1:scenecut=0',
                           '-r', str(FPS), '-movflags', '+faststart', out], stdin=subprocess.PIPE)
    md5 = {}; cmin = (99., '')
    for n in range(N):
        phi = (n % (N - 1)) / (N - 1)
        img = pic.frame(phi); b = to8(img)
        if n in (0, N - 1):
            md5[n] = hashlib.md5(b.tobytes()).hexdigest()
            if n == 0: Image.fromarray(b).save(os.path.join(HERE, f'{CFG["SALIDA"]}_miniatura.png'))
        cmin = min(cmin, pic.contrast_check(img))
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
