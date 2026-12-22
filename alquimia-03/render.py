#!/usr/bin/env python3
"""Alquimia Visual — renderizador de Shorts en estilo Copperplate Engraving (grabado a buril).

Lee config.json y:
  * valida las reglas de ALQUIMIA.md (palabras, líneas, tamaño, zona segura, contraste ≥ 7:1 en cada cuadro);
  * dibuja la lámina (papel verjurado, huella de plancha, filetes, letras romanas) una vez, y en cada cuadro
    la figura grabada: todo el tono es línea (familias de rayado que se encienden por umbrales de tono,
    cada línea se ensancha y afina), una sola luz desde arriba a la izquierda;
  * METAFORA "reloj-de-arena": la arena cae, el reloj se voltea 180° y la arena se asienta. El reloj y todo su
    rayado son simétricos respecto a su centro, así que tras el volteo la imagen es la del cuadro 0;
    φ = (n mod (N-1)) / (N-1): el último cuadro es, bit a bit, el primero;
  * codifica en H.264 (-qp 14, clave en el primero y el último) y guarda la miniatura PNG del cuadro 0
    y build/arena.json (flujo de arena y líneas talladas por cuadro, para sincronizar los efectos).
"""
import argparse, hashlib, json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, maximum_filter, minimum_filter

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
W, H, FPS, DUR = CFG['ANCHO'], CFG['ALTO'], CFG['FPS'], CFG['DURACION_S']
N = int(round(FPS * DUR))
BUILD = os.path.join(HERE, 'build'); os.makedirs(BUILD, exist_ok=True)
SAFE_TOP, SAFE_BOTTOM, SAFE_RIGHT = round(.12 * H), round(.80 * H), round(.85 * W)


def hx(h): h = h.lstrip('#'); return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255


PAPER, INK = hx(CFG['colores']['papel']), hx(CFG['colores']['tinta'])


def lum(rgb):
    c = np.asarray(rgb, np.float64); c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    return c[..., 0] * .2126 + c[..., 1] * .7152 + c[..., 2] * .0722


def cratio(a, b): return (max(a, b) + .05) / (min(a, b) + .05)
def smooth(e0, e1, x): t = np.clip((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)
def seg(phi, a, b): return float(np.clip((phi - a) / (b - a), 0, 1))
def ease_io(t): return t * t * (3 - 2 * t)
def ero(m, r): return minimum_filter(m, size=2 * r + 1)
def dil(m, r): return maximum_filter(m, size=2 * r + 1)


def fnoise(shape, sigma, seed):
    r = np.random.default_rng(seed).standard_normal(shape).astype(np.float32)
    n = gaussian_filter(r, sigma, mode='wrap'); n -= n.mean(); return n / (n.std() + 1e-9)


# ═══════════════════ la lámina: papel, huella de plancha, filetes ═══════════════════
PLATE = (46, 58, W - 46, H - 58)


def make_sheet():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    laid = .012 * np.cos(2 * np.pi * y / 7.5)                                   # líneas de verjurado
    chain = -.018 * np.exp(-(((x + 20) % 132) - 66) ** 2 / 8)                   # corondeles
    fib = .02 * fnoise((H, W), (.6, 5), 2) + .015 * fnoise((H, W), 25, 3)
    fox = -.06 * np.clip(fnoise((H, W), 9, 4) - 2.8, 0, 1)                      # manchas de óxido, escasas
    sh = 1 + laid + chain + fib + fox
    x0, y0, x1, y1 = PLATE
    inside = ((x > x0) & (x < x1) & (y > y0) & (y < y1)).astype(np.float32)
    inside = gaussian_filter(inside, 1.2)
    sh += .012 * inside                                                          # el papel prensado queda más liso
    # bisel de la huella: sombra a la derecha/abajo, luz a la izquierda/arriba
    edge_l = np.exp(-((x - x0) / 2.2) ** 2) * ((y > y0) & (y < y1)); edge_t = np.exp(-((y - y0) / 2.2) ** 2) * ((x > x0) & (x < x1))
    edge_r = np.exp(-((x - x1) / 2.2) ** 2) * ((y > y0) & (y < y1)); edge_b = np.exp(-((y - y1) / 2.2) ** 2) * ((x > x0) & (x < x1))
    sh += .05 * (edge_l + edge_t) - .09 * (edge_r + edge_b)
    img = np.clip(PAPER[None, None] * sh[..., None], 0, 1).astype(np.float32)
    # filete + hilo, dentro de la huella
    im = Image.new('L', (W * 2, H * 2), 0); d = ImageDraw.Draw(im)
    a = 22; d.rectangle([(x0 + a) * 2, (y0 + a) * 2, (x1 - a) * 2, (y1 - a) * 2], outline=255, width=5)
    b = 31; d.rectangle([(x0 + b) * 2, (y0 + b) * 2, (x1 - b) * 2, (y1 - b) * 2], outline=255, width=2)
    m = np.asarray(im.resize((W, H), Image.LANCZOS), np.float32) / 255
    img = img * (1 - m[..., None]) + INK * m[..., None]
    return img


# ═══════════════════ letras grabadas ═══════════════════
F_ROM = os.path.join(HERE, 'fonts', 'BodoniModa-VF.ttf')
F_IT = os.path.join(HERE, 'fonts', 'BodoniModa-Italic-VF.ttf')
MARGIN_L = 118


def bodoni(path, px, wght=500, opsz=28):
    f = ImageFont.truetype(path, px)
    try: f.set_variation_by_axes([wght, opsz])
    except Exception: pass
    return f


def layout_text():
    T = CFG['tipografia']; frase = CFG['FRASE']
    f_ph = bodoni(F_ROM, T['frase_px'], 500, 28); f_hook = bodoni(F_ROM, T['gancho_px'], 600, 18); f_sig = bodoni(F_IT, T['firma_px'], 500, 18)
    maxw = SAFE_RIGHT - MARGIN_L - 6
    if '|' in frase: lines = [l.strip() for l in frase.split('|')]
    else:
        lines, cur = [], ''
        for w in frase.split():
            t = (cur + ' ' + w).strip()
            if f_ph.getlength(t) <= maxw: cur = t
            else: lines.append(cur); cur = w
        lines.append(cur)
    im = Image.new('L', (W, H), 0); d = ImageDraw.Draw(im); items = []
    y = SAFE_TOP + 78; x = MARGIN_L; tr = .16 * T['gancho_px']                  # mayúsculas pequeñas, muy espaciadas
    for ch in CFG['GANCHO'].upper():
        d.text((x, y), ch, font=f_hook, fill=255, anchor='ls'); x += f_hook.getlength(ch) + tr
    items.append(((MARGIN_L, y - int(T['gancho_px'] * .75), int(x - tr), y + 4), 'gancho'))
    d.line([(MARGIN_L, y + 24), (MARGIN_L + 140, y + 24)], fill=255, width=2)
    lh = int(T['frase_px'] * 1.2); y += 34 + lh
    for ln in lines:
        d.text((MARGIN_L, y), ln, font=f_ph, fill=255, anchor='ls')
        for w, bb in zip(ln.split(' '), words_bbox(d, ln, f_ph, MARGIN_L, y)): items.append((bb, f'frase:{w}'))
        y += lh
    y += int(T['firma_px'] * .2)
    d.text((MARGIN_L, y), CFG['AUTOR'], font=f_sig, fill=255, anchor='ls')
    items.append((d.textbbox((MARGIN_L, y), CFG['AUTOR'], font=f_sig, anchor='ls'), 'firma'))
    if CFG.get('ROTULO'):                                                         # "Fig. I." de lámina, junto a la figura
        f_lab = bodoni(F_IT, 30, 500, 14); ly = SAFE_BOTTOM - 40
        d.text((MARGIN_L, ly), CFG['ROTULO'], font=f_lab, fill=255, anchor='ls')
        items.append((d.textbbox((MARGIN_L, ly), CFG['ROTULO'], font=f_lab, anchor='ls'), 'rotulo'))
    return np.asarray(im, np.float32) / 255, items, lines, y


def words_bbox(d, ln, f, x, y):
    out = []
    for i, w in enumerate(ln.split(' ')):
        out.append(d.textbbox((x, y), w, font=f, anchor='ls')); x += f.getlength(w + ' ')
    return out


def validate_static(items, lines, text_bottom):
    errs = []
    words = [w for w in CFG['FRASE'].replace('|', ' ').split() if any(c.isalnum() for c in w)]
    if len(words) > 20: errs.append(f'la frase tiene {len(words)} palabras (máx. 20)')
    if not 3 <= len(lines) <= 4: errs.append(f'la frase ocupa {len(lines)} líneas (deben ser 3-4)')
    if CFG['tipografia']['frase_px'] < 64: errs.append('cuerpo de la frase < 64 px')
    for (x0, y0, x1, y1), name in items:
        if y0 < SAFE_TOP or y1 > SAFE_BOTTOM or x1 > SAFE_RIGHT or x0 < 0: errs.append(f'{name} fuera de la zona segura: {(x0, y0, x1, y1)}')
    return errs, len(words)


# ═══════════════════ el buril: rayado que se ensancha y afina ═══════════════════
def hatch(F, G, tone, thr, sp, wmax, seed, Ls=1.0):
    """Una familia de líneas: isolíneas de F cada sp px. El ancho crece con el tono por encima de thr; cada línea
    se corta en tramos (de |G|) que entran finos, muerden en medio y salen en punta. Simétrico ante (F,G)→(−F,−G)."""
    q = F / sp; k = np.round(q); d = np.abs(q - k) * sp
    ka = np.abs(k)
    L = Ls * (70 + 50 * ((ka * 0.618 + seed) % 1))                                   # largo del tramo por línea
    u = ((np.abs(G) + 97 * ((ka * 0.381 + seed * .7) % 1)) % L) / L
    swell = .2 + .8 * np.abs(np.sin(np.pi * u)) ** .7
    swell *= smooth(0, .22, u) * smooth(0, .22, 1 - u) * .7 + .3
    w = wmax * np.clip((tone - thr) / (1 - thr), 0, 1) ** .7 * swell
    return np.clip(w / 2 + .5 - d, 0, 1) * np.clip(w * 1.4, 0, 1)


def engrave(tone, F1, G1, F2, G2, F3, G3, sp=6.0, seed=.1):
    a = hatch(F1, G1, tone, .14, sp, 2.6, seed)
    b = hatch(F2, G2, tone, .50, sp * 1.12, 2.0, seed + .3)
    c = hatch(F3, G3, tone, .75, sp * 1.25, 1.5, seed + .6)
    return 1 - (1 - a) * (1 - b) * (1 - c)


def contour(sdf, wbase, facing_away):
    """Contorno cortado: más grueso donde la forma se aparta de la luz (×0.45–1.35)."""
    w = wbase * (.45 + .9 * np.clip(facing_away, 0, 1))
    return np.clip(w / 2 + .5 - np.abs(sdf), 0, 1)


# ═══════════════════ METÁFORA: reloj de arena que se voltea ═══════════════════
class RelojDeArena:
    HH = 360                      # media altura
    CAP_W, CAP_Y0 = 232, 314      # tapas
    POST_X = 197
    GLASS_H = 300
    LIGHT = np.array([-.62, -.78])  # hacia la luz (arriba a la izquierda), en el mundo

    def __init__(self):
        self.c = (540.0, 1300.0)
        self.S = 960                                                            # lienzo cuadrado de la figura
        r = self.S // 2
        yy, xx = np.mgrid[-r:r, -r:r].astype(np.float32)
        self.xx, self.yy = xx + .5, yy + .5
        # perfil del vidrio y tablas de área para conservar el volumen de arena
        self.ty = np.linspace(0, self.GLASS_H, 1201)
        self.Rt = self.R(self.ty)
        self.slope, self.slope_top = .42, .32
        self.vol = self._area_lower(-1e9)
        self.hs = np.linspace(0, self.GLASS_H, 601)
        self.areas_low = np.array([self._area_lower(h) for h in self.hs])          # área del montón con cima en h
        self.areas_top = np.array([self._area_top(a) for a in -self.hs])          # área arriba con superficie en a
        self.full = self.areas_low[0] * .62                                       # cuánta arena hay (62 % del bulbo)
        rng = np.random.default_rng(9)
        pts = rng.uniform(-160, 160, (2600, 2)) * [1, 1.9]
        self.grains = np.concatenate([pts, -pts]).astype(np.float32)              # granos simétricos respecto al centro

    def R(self, y):
        t = np.clip(np.abs(y) / self.GLASS_H, 0, 1)
        return 9 + 142 * np.sin(np.pi * np.minimum(t, .999)) ** .8 + 38 * smooth(.84, 1, t)

    def _area_lower(self, h):
        """Área de arena en el bulbo de abajo si la cima del cono está en y=h (y crece hacia abajo, base en GLASS_H)."""
        y = self.ty; R = self.Rt; area = 0.
        xs = np.linspace(-1, 1, 201)
        for yi, Ri in zip(y[::6], R[::6]):
            x = xs * Ri; area += np.sum(yi >= h + self.slope * np.abs(x)) * (2 * Ri / 201) * (y[6] - y[0])
        return area

    def _area_top(self, a):
        """Área de arena en el bulbo de arriba con superficie y = a − slope_top·|x| (la arena sube por las paredes)."""
        y = -self.ty; R = self.Rt; area = 0.
        xs = np.linspace(-1, 1, 201)
        for yi, Ri in zip(y[::6], R[::6]):
            x = xs * Ri; area += np.sum(yi >= a - self.slope_top * np.abs(x)) * (2 * Ri / 201) * (self.ty[6] - self.ty[0])
        return area

    def h_for(self, amount):          # cima del montón para esa cantidad
        return float(np.interp(amount, self.areas_low[::-1], self.hs[::-1]))

    def a_for(self, amount):          # superficie de arriba para esa cantidad
        return float(np.interp(amount, self.areas_top, -self.hs))

    # — calendario (fases) —
    T_FLOW0, T_FLOW1, T_FLIP0, T_FLIP1 = .012, .80, .84, .955

    def state(self, phi):
        f = seg(phi, self.T_FLOW0, self.T_FLOW1)                                 # fracción caída (ritmo constante)
        theta = math.pi * ease_io(seg(phi, self.T_FLIP0, self.T_FLIP1)) if phi >= self.T_FLIP0 else 0.
        settle = ease_io(seg(phi, self.T_FLIP1 + .005, .995)) if phi >= self.T_FLIP1 else 0.
        return f, theta, settle

    def flow(self, phi):
        """Arena que cae (0..1) y líneas talladas nuevas: para los efectos."""
        f, _, _ = self.state(phi)
        return 1.0 if self.T_FLOW0 < phi < self.T_FLOW1 else 0.0

    def draw(self, phi):
        f, theta, settle = self.state(phi)
        ct, st = math.cos(theta), math.sin(theta)
        X = ct * self.xx + st * self.yy; Y = -st * self.xx + ct * self.yy        # coords locales del reloj
        Lw = self.LIGHT / np.linalg.norm(self.LIGHT)
        def lit(nx, ny):                                                         # normal local → luz en el mundo
            wx, wy = ct * nx - st * ny, st * nx + ct * ny
            return wx * Lw[0] + wy * Lw[1]
        ink = np.zeros_like(X)
        def add(a): nonlocal ink; ink = 1 - (1 - ink) * (1 - np.clip(a, 0, 1))
        aY, aX = np.abs(Y), np.abs(X)

        # — vidrio —
        Ry = self.R(Y); inG = (aY <= self.GLASS_H)
        sdf_g = np.where(inG, aX - Ry, 1e3)
        glass = np.clip(.5 - sdf_g, 0, 1) * inG
        occ = np.zeros_like(X)                                                    # lo que tapa el fondo grabado

        # — arena (local): montón abajo, arena arriba; al asentarse, el montón (ya volteado) se convierte en la de arriba reflejada —
        amt_low = self.full * f; amt_top = self.full * (1 - f)
        h = self.h_for(amt_low) if amt_low > 1 else self.GLASS_H + 50
        sd_low = (h + self.slope * aX - Y) / math.hypot(1, self.slope)            # >0 fuera
        sd_low = np.where(Y > 0, sd_low, 1e3)
        a = self.a_for(amt_top) if amt_top > 1 else 1e3
        sd_top = np.where(Y < 0, (a - self.slope_top * aX - Y) / math.hypot(1, self.slope_top), 1e3)
        sd_top = np.maximum(sd_top, Y)                                           # no pasa del cuello
        if settle > 0:                                                            # el montón lleno, del revés, cae al cuello
            a1 = self.a_for(self.full)
            sd_ref = np.where(Y > 0, (a1 - self.slope_top * aX + Y) / math.hypot(1, self.slope_top), 1e3)
            sd_ref = np.maximum(sd_ref, -Y)
            sd_low = (1 - settle) * sd_low + settle * sd_ref
        sand = np.clip(.5 - np.maximum(np.minimum(sd_low, sd_top), sdf_g), 0, 1) * inG
        occ = np.maximum(occ, sand)
        # chorro: solo mientras cae
        if self.T_FLOW0 < phi < self.T_FLOW1 and h > 4:
            yy = Y
            drops = (np.sin(yy * .9 - phi * 900) > -.2) * (np.sin(yy * .37 + phi * 520) > -.6)
            stream = np.clip(1.4 - aX, 0, 1) * (yy > 0) * (yy < h + .4 * 0) * drops
            add(stream * .95)
        # tono de la arena: más oscuro a la derecha y abajo (mundo) + punteado
        wx = ct * X - st * Y; wy = st * X + ct * Y
        tone_s = np.clip(.62 + .2 * np.tanh(wx / 120) + .1 * np.tanh(wy / 200), 0, 1)
        Fs = Y + .18 * X; Gs = X - .18 * Y
        add(sand * hatch(Fs, Gs, tone_s, .14, 5.5, 2.2, .2))
        add(sand * hatch(X - .55 * Y, Y + .55 * X, tone_s, .55, 6.5, 1.4, .45))
        add(sand * self.stipple(X, Y, tone_s))
        add(contour(np.minimum(sd_low, sd_top), 1.7, .6) * inG * (np.minimum(sd_low, sd_top) > -3) * (sdf_g < -1))

        # — vidrio: rayado paralelo a la silueta en el lado en sombra, reflejos en blanco del papel —
        dist_edge = Ry - aX
        nxg = np.sign(X)
        away = -lit(nxg, 0 * X)
        tone_g = glass * smooth(.3, 1, away) * .62 * (1 - smooth(4, 46, dist_edge)) * (1 - sand)
        add(hatch(dist_edge, Y, tone_g, .05, 4.2, 1.4, .5))
        add(contour(sdf_g, 2.6, away * .5 + .4) * inG)

        # — columnas torneadas (perspectiva desde el centro: arcos simétricos) —
        for side in (-1, 1):
            dx = X - side * self.POST_X
            r = 12 + 6 * np.exp(-((aY - 282) / 9) ** 2) + 7 * np.exp(-((aY - 150) / 13) ** 2) + 5 * np.exp(-(Y / 15) ** 2)
            inside = (aY <= self.CAP_Y0) & (np.abs(dx) <= r + 2)
            nx = np.clip(dx / r, -1, 1)
            tone = np.clip(1 - (.25 + .75 * np.clip(lit(nx, 0 * nx), 0, 1)) * 1.05, 0, 1) * (np.abs(dx) <= r)
            cur = np.sqrt(np.clip(1 - nx ** 2, 0, 1))
            F = Y * (1 + .05 * cur) ; Gp = dx
            post = engrave(tone, F, Gp, F + .8 * dx, Gp, F - .8 * dx, Gp, 5.5, .3 + .2 * (side > 0)) * inside
            occ = np.maximum(occ, np.clip(r + 1.5 - np.abs(dx), 0, 1) * (aY <= self.CAP_Y0))
            add(post)
            add(contour(np.abs(dx) - r, 2.2, -lit(np.sign(dx), 0 * dx) * .5 + .5) * (aY <= self.CAP_Y0))

        # — tapas (cilindros de eje vertical, con moldura) —
        for (y0, y1, wcap) in [(self.CAP_Y0, self.HH, self.CAP_W), (self.CAP_Y0 - 14, self.CAP_Y0, self.CAP_W - 18)]:
            inside = (aY >= y0) & (aY <= y1) & (aX <= wcap)
            nx = np.clip(X / wcap, -1, 1)
            tone = np.clip(1 - (.3 + .7 * np.clip(lit(nx, 0 * nx), 0, 1)), 0, 1) + .12
            tone = tone + .18 * smooth(y1 - 8, y1, aY)                           # borde de la tapa
            cur = np.sqrt(np.clip(1 - nx ** 2, 0, 1))
            F = Y * (1 + .06 * cur); Gc = X
            add(engrave(np.clip(tone, 0, 1), F, Gc, X * .9 + Y * .45, Y, X * .9 - Y * .45, Y, 5.0, .7) * inside)
            occ = np.maximum(occ, inside.astype(np.float32))
            sdb = np.maximum(np.maximum(y0 - aY, aY - y1), aX - wcap)
            add(contour(sdb, 2.6, np.clip(-lit(np.sign(X) * (aX > wcap - 3), np.sign(Y) * (aY > y1 - 3)), 0, 1) * .7 + .3))
        return ink, occ, glass

    def stipple(self, X, Y, tone):
        """Punteado de arena: granos fijos al reloj (simétricos), más donde hay más sombra."""
        g = self.grains
        out = np.zeros_like(X)
        # rasteriza granos en coords locales → muestreo inverso aproximado: distancia al grano más cercano en una rejilla
        cell = 6.0
        ix = np.floor(X / cell).astype(np.int64); iy = np.floor(Y / cell).astype(np.int64)
        kx = np.where(ix >= 0, ix, -ix - 1); ky = np.where(iy >= 0, iy, -iy - 1)          # celda y su espejo: misma clave
        hs = lambda a, b, c: ((kx * a + 7919) ^ (ky * b + 104729)) * c % 100003 / 100003.0
        h = hs(73856093, 19349663, 2654435) ; ox = hs(83492791, 40503, 97) * cell; oy = hs(1640531, 2246822, 13) * cell
        cx = np.where(ix >= 0, ix * cell + ox, (ix + 1) * cell - ox)
        cy = np.where(iy >= 0, iy * cell + oy, (iy + 1) * cell - oy)
        d = np.hypot(X - cx, Y - cy)
        on = h < np.clip((tone - .25) * 1.6, 0, .9)
        return np.clip(1.25 - d, 0, 1) * on


METAFORAS = {'reloj-de-arena': RelojDeArena}


class Film:
    def __init__(self):
        self.sheet = make_sheet()
        self.text, self.items, self.lines, self.text_bottom = layout_text()
        self.base = self.sheet * (1 - self.text[..., None]) + INK * self.text[..., None]
        m = CFG['METAFORA']
        if m not in METAFORAS: sys.exit(f'METAFORA desconocida: {m!r} (disponibles: {", ".join(METAFORAS)})')
        self.fig = METAFORAS[m]()
        self.bg = self.vignette()

    def vignette(self):
        """Fondo de lámina: óvalo de líneas horizontales, más denso abajo a la derecha (lejos de la luz);
        se desvanece adelgazando las líneas, nunca con transparencia. Estático: no rompe el loop."""
        S = self.fig.S; r = S // 2
        yy, xx = np.mgrid[-r:r, -r:r].astype(np.float32) + .5
        e = np.sqrt((xx / 445) ** 2 + (yy / 468) ** 2)
        tone = (.46 + .16 * np.tanh(xx / 300) + .2 * np.tanh(yy / 300)) * (1 - smooth(.55, 1.0, e))
        a = hatch(yy, xx, tone, .04, 5.0, 2.0, .37, 6.0)
        b = hatch(yy * .5 + xx * .866, xx * .5 - yy * .866, tone, .45, 6.0, 1.3, .71, 4.0)
        return 1 - (1 - a) * (1 - b)

    def frame(self, phi):
        img = self.base.copy()
        ink, occ, glass = self.fig.draw(phi)
        bg = self.bg * (1 - occ) * (1 - .45 * glass)                            # el fondo se ve a través del vidrio, más claro
        ink = 1 - (1 - ink) * (1 - bg)
        cx, cy = self.fig.c; r = self.fig.S // 2
        y0, x0 = int(cy - r), int(cx - r)
        ys, xs = slice(max(y0, 0), min(y0 + 2 * r, H)), slice(max(x0, 0), min(x0 + 2 * r, W))
        sub = ink[ys.start - y0: ys.stop - y0, xs.start - x0: xs.stop - x0]
        img[ys, xs] = img[ys, xs] * (1 - sub[..., None]) + INK * sub[..., None]
        return img

    def contrast_check(self, img):
        L = lum(img); worst = (99., '')
        for bb, name in self.items:
            x0, y0, x1, y1 = (int(round(v)) for v in bb)
            tm = self.text[y0:y1, x0:x1]; core = ero(tm, 1) > .95
            if not core.any(): core = tm > .9
            bgm = dil(tm, 2) < .02
            lt, lb = L[y0:y1, x0:x1][core], L[y0:y1, x0:x1][bgm]
            if len(lt) and len(lb): worst = min(worst, (cratio(np.percentile(lt, 98), np.percentile(lb, 2)), name))
        return worst


def to8(img): return (np.clip(img, 0, 1) * 255 + .5).astype(np.uint8)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--stills', nargs='*', type=float); a = ap.parse_args()
    film = Film()
    errs, nw = validate_static(film.items, film.lines, film.text_bottom)
    top_fig = film.fig.c[1] - math.hypot(film.fig.CAP_W, film.fig.HH)
    if film.text_bottom + 10 > top_fig - 8: errs.append(f'el texto (y={film.text_bottom}) choca con la figura al voltearse (y={top_fig:.0f})')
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
    md5 = {}; cmin = (99., ''); prev = None; events = []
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
    fg = film.fig
    json.dump({'flujo': [fg.T_FLOW0 * DUR, fg.T_FLOW1 * DUR], 'volteo': [fg.T_FLIP0 * DUR, fg.T_FLIP1 * DUR],
               'asiento': [fg.T_FLIP1 * DUR, .995 * DUR]}, open(os.path.join(BUILD, 'tiempos.json'), 'w'), indent=2)
    rep = {'cuadros': N, 'md5_primero': md5[0], 'md5_ultimo': md5[N - 1], 'identicos': md5[0] == md5[N - 1],
           'contraste_min': round(cmin[0], 2), 'contraste_min_en': cmin[1]}
    json.dump(rep, open(os.path.join(BUILD, 'render.json'), 'w'), indent=2, ensure_ascii=False)
    print(json.dumps(rep, ensure_ascii=False))
    if not rep['identicos']: sys.exit('✗ el primer y el último cuadro renderizados no son idénticos')
    if cmin[0] < 7: sys.exit(f'✗ contraste {cmin[0]:.2f}:1 < 7:1 en {cmin[1]}')


if __name__ == '__main__':
    main()
