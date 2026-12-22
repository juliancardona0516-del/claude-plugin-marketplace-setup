#!/usr/bin/env python3
"""Alquimia Visual — renderizador en estilo Firefly Pointillism (miles de puntos de luz que respiran sobre negro).

Lee config.json y:
  * valida las reglas de ALQUIMIA.md (palabras, líneas, tamaño, zona segura, contraste ≥ 7:1 en cada cuadro);
  * todo lo que se ve son puntos del mismo tipo, salpicados en una pirámide de cinco niveles de desenfoque
    (σ 1 / 2,1 / 4,8 / 10,5 / 23 px): estrellas, pueblo lejano, calle empedrada, faroles de papel con su vela,
    el niño (silueta de puntos con esqueleto 2D), luciérnagas, chispas y bokeh cercano;
  * METAFORA "farol-de-luciernagas": el niño, agachado, sostiene el fósforo junto a su farol encendido; el farol se
    deshace en luciérnagas (los mismos puntos: nunca se crean ni se destruyen) que suben al cielo estrellado, destellan
    juntas, bajan despacio y vuelven a ser el farol justo cuando el niño, agachado otra vez, acerca un fósforo nuevo;
  * la luz de las velas cambia de color en el ciclo (ámbar → rosa → oro → ámbar) y tiñe la calle y el texto;
  * cámara con deriva lateral y paralaje por profundidad (cielo, pueblo, calle, primer plano);
  * todo es cíclico: φ = (n mod (N-1)) / (N-1); el último cuadro es, bit a bit, el primero;
  * codifica en H.264 (-qp 14) y guarda la miniatura PNG del cuadro 0.
EVENTOS y chispas() dan los tiempos de cada gesto y de cada chisporroteo: efectos.py los lee de aquí.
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
TAU = 2 * math.pi
FONTS = os.path.join(HERE, 'fonts')
F_ROM, F_IT, F_SC = (os.path.join(FONTS, f) for f in ('CormorantGaramond-VF.ttf', 'CormorantGaramond-Italic-VF.ttf', 'CormorantSC-SemiBold.ttf'))
MARGIN_L = 78


def hx(h): h = h.lstrip('#'); return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255


def lum(rgb):
    c = np.asarray(rgb, np.float64); c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    return c[..., 0] * .2126 + c[..., 1] * .7152 + c[..., 2] * .0722


def cratio(a, b): return (max(a, b) + .05) / (min(a, b) + .05)
def c01(x): return np.clip(x, 0., 1.)
def sst(a, b, x): t = c01((x - a) / (b - a)); return t * t * (3 - 2 * t)
def e_io(u): u = c01(u); return u * u * u * (u * (u * 6 - 15) + 10)
def ero(m, r): return minimum_filter(m, size=2 * r + 1)
def dil(m, r): return maximum_filter(m, size=2 * r + 1)
def pulse(x, w=.09): f = np.mod(x, 1.) - .5; return np.exp(-(f * f) / (2 * w * w))


def key(t, ks):
    """Interpolación suave entre llaves (t, valor); valor escalar o tupla."""
    if t <= ks[0][0]: return np.array(ks[0][1], np.float64)
    for (t0, v0), (t1, v1) in zip(ks, ks[1:]):
        if t <= t1: return np.array(v0, np.float64) + (np.array(v1, np.float64) - np.array(v0, np.float64)) * float(e_io((t - t0) / (t1 - t0)))
    return np.array(ks[-1][1], np.float64)


# ═══════════════════ calendario (s): lo usan la imagen y los efectos ═══════════════════
EVENTOS = {
    'fosforo_se_apaga': 1.3,
    'farol_se_deshace': [1.5, 4.6],      # las luciérnagas salen del farol y suben
    'nino_se_levanta': [1.6, 2.6],
    'nino_alza_la_mano': [6.0, 7.0],
    'destello': 6.4,                     # destello sincronizado: luciérnagas y estrellas
    'baja_la_mano': [7.4, 8.4],
    'bajan': [7.8, 11.25],               # las luciérnagas bajan y se juntan
    'nino_se_agacha': [8.6, 9.6],
    'fosforo': 9.55,                     # enciende un fósforo nuevo
    'llama': 11.25,                      # las luciérnagas vuelven a ser el farol
}

# ── la luz de las velas cambia de color en el ciclo ──
AMBER, ROSE, GOLD = np.array([1., .60, .24]), np.array([1., .52, .46]), np.array([1., .80, .40])


def ambient(t):
    p = (t % DUR) / DUR * 3
    a, b = [(AMBER, ROSE), (ROSE, GOLD), (GOLD, AMBER)][int(p) % 3]
    return a + (b - a) * float(e_io(p - int(p)))


# ═══════════════════ cámara y mundo ═══════════════════
F_ = 1400.0; HOR = 1250.0; CAMH = 1.0; VPX = 300.0


def cam_x(t): return .08 * math.sin(TAU * t / DUR)


def proj(X, Y, Z, t):
    return VPX + F_ * (X - cam_x(t)) / Z, HOR - F_ * (Y - CAMH) / Z


# ═══════════════════ pirámide de desenfoque (Firefly Pointillism §2) ═══════════════════
LV_SIG = [1.0, 2.1, 4.8, 10.5, 23.0]
LV_RES = [1, 1, 2, 4, 8]
LV_GAIN = [1.0, 1.55, 2.7, 5.2, 10.0]
EXPO = 11.0
HALO = .16


def splat(h, w, xs, ys, ws, cols):
    x0 = np.floor(xs).astype(np.int64); y0 = np.floor(ys).astype(np.int64)
    m = (x0 >= 0) & (x0 < w - 1) & (y0 >= 0) & (y0 < h - 1)
    x0, y0, fx, fy, ws, cols = x0[m], y0[m], (xs - np.floor(xs))[m], (ys - np.floor(ys))[m], ws[m], cols[m]
    idx = y0 * w + x0
    I = np.concatenate([idx, idx + 1, idx + w, idx + w + 1])
    Wt = np.concatenate([(1 - fx) * (1 - fy), fx * (1 - fy), (1 - fx) * fy, fx * fy]) * np.tile(ws, 4)
    out = np.empty((h, w, 3), np.float32)
    for c in range(3): out[:, :, c] = np.bincount(I, Wt * np.tile(cols[:, c], 4), minlength=h * w).reshape(h, w)
    return out


def up2(a):
    ap = np.concatenate([a[:1], a, a[-1:]], 0)
    b = np.empty((a.shape[0] * 2,) + a.shape[1:], np.float32)
    b[0::2] = .75 * ap[1:-1] + .25 * ap[:-2]; b[1::2] = .75 * ap[1:-1] + .25 * ap[2:]
    bp = np.concatenate([b[:, :1], b, b[:, -1:]], 1)
    c = np.empty((b.shape[0], b.shape[1] * 2) + a.shape[2:], np.float32)
    c[:, 0::2] = .75 * bp[:, 1:-1] + .25 * bp[:, :-2]; c[:, 1::2] = .75 * bp[:, 1:-1] + .25 * bp[:, 2:]
    return c


def pyramid(p0, p1, lvl, lu, col):
    keep = lu > 1e-4
    p0, p1, lvl, lu, col = p0[keep], p1[keep], lvl[keep], lu[keep], col[keep]
    L0 = np.floor(lvl).astype(int); fr = lvl - L0; bufs = []
    for k in range(5):
        res = LV_RES[k]; h, w = H // res, W // res
        wk = np.where(L0 == k, 1 - fr, 0) + np.where(L0 + 1 == k, fr, 0)
        wk = wk + HALO * (np.where(np.minimum(L0 + 2, 4) == k, 1 - fr, 0) + np.where(np.minimum(L0 + 3, 4) == k, fr, 0))
        m = wk > 1e-5
        if not m.any(): bufs.append(None); continue
        q0, q1, ww, cc = p0[m] / res, p1[m] / res, (wk * lu)[m] * LV_GAIN[k] / (res * res), col[m]
        ln = np.linalg.norm(q1 - q0, axis=1); ns = np.clip(np.ceil(ln / 1.1), 1, 40).astype(int)
        rep = np.repeat(np.arange(len(ns)), ns); start = np.repeat(np.cumsum(ns) - ns, ns); j = np.arange(rep.size) - start
        f = (j + .5) / ns[rep]; q = q0[rep] + (q1[rep] - q0[rep]) * f[:, None]
        bufs.append(splat(h, w, q[:, 0], q[:, 1], ww[rep] / ns[rep], cc[rep]))
    acc = None
    for k in (4, 3, 2):
        res = LV_RES[k]; s = LV_SIG[k] / res
        cur = gaussian_filter(bufs[k], (s, s, 0), truncate=2.6) if bufs[k] is not None else np.zeros((H // res, W // res, 3), np.float32)
        acc = cur if acc is None else cur + up2(acc)
    acc = up2(acc)
    if bufs[1] is not None: acc += gaussian_filter(bufs[1], (LV_SIG[1], LV_SIG[1], 0), truncate=2.6)
    if bufs[0] is not None: acc += gaussian_filter(bufs[0], (LV_SIG[0], LV_SIG[0], 0), truncate=2.8)
    return acc


def background():
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); v = yy / H
    top = np.array([.00016, .00034, .00052], np.float32); bot = np.array([.00030, .00062, .00040], np.float32)
    bg = top[None, None] * (1 - v[..., None]) + bot[None, None] * v[..., None]
    r = np.sqrt(((xx - W / 2) / (W * .7)) ** 2 + ((yy - H * .6) / (H * .7)) ** 2)
    return (bg * (1.25 - .55 * np.clip(r, 0, 1.4)[..., None])).astype(np.float32)


# ═══════════════════ texto ═══════════════════
def font(path, px, wght=None):
    f = ImageFont.truetype(path, px)
    if wght:
        try: f.set_variation_by_axes([wght])
        except Exception: pass
    return f


def layout_text():
    T = CFG['tipografia']; kw = (CFG.get('PALABRA_CLAVE') or '').lower()
    f_ph = font(F_ROM, T['frase_px'], 600); f_hook = font(F_SC, T['gancho_px']); f_sig = font(F_IT, T['firma_px'], 500)
    lines = [l.strip() for l in CFG['FRASE'].split('|')]
    base = Image.new('L', (W, H), 0); acc = Image.new('L', (W, H), 0)
    db, da = ImageDraw.Draw(base), ImageDraw.Draw(acc); items = []
    y = SAFE_TOP + 62; x = MARGIN_L; tr = .2 * T['gancho_px']
    for ch in CFG['GANCHO'].upper():
        db.text((x, y), ch, font=f_hook, fill=255, anchor='ls'); x += f_hook.getlength(ch) + tr
    items.append(((MARGIN_L, y - int(T['gancho_px'] * .72), int(x - tr), y + 4), 'gancho'))
    lh = int(T['frase_px'] * 1.1); y += 26 + lh
    for ln in lines:
        x = MARGIN_L
        for w in ln.split(' '):
            core = ''.join(c for c in w.lower() if c.isalpha())
            d = da if (kw and core == kw) else db
            d.text((x, y), w, font=f_ph, fill=255, anchor='ls')
            items.append((d.textbbox((x, y), w, font=f_ph, anchor='ls'), f'frase:{w}'))
            x += f_ph.getlength(w + ' ')
        y += lh
    y += int(T['firma_px'] * .05) - int(lh * .3)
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


# ═══════════════════ grupos de puntos ═══════════════════
R0 = np.random.default_rng(20261211)
STAR_COL, FIREFLY_COL, CHILD_COL = np.array([.86, .90, 1.0]), np.array([.86, 1.0, .40]), np.array([1.0, .74, .34])
PAPERS = [np.array(c) for c in [(1., .62, .26), (1., .46, .36), (1., .80, .40), (.78, 1., .46), (1., .70, .50), (1., .56, .30), (.95, .86, .45)]]


def per(m, t, ph=0.): return np.sin(TAU * m * t / DUR + ph)          # periódica en 12 s (m entero)


class Stars:
    def __init__(self, n=950):
        r = R0; self.n = n
        self.x = r.uniform(-30, W + 30, n); self.y = (r.uniform(0, 1, n) ** 1.5) * (HOR - 60)
        self.l = .015 + .22 * r.uniform(0, 1, n) ** 3.5
        self.m = r.integers(3, 14, n); self.ph = r.uniform(0, TAU, n); self.lv = np.where(r.uniform(0, 1, n) < .1, 1.2, .15)

    def state(self, t, flash):
        d = np.hypot(self.x - VPX, self.y - 1000)
        fl = 1 + 1.6 * np.exp(-((t - EVENTOS['destello'] - d / 1400) / .1) ** 2) * flash
        tw = .75 + .25 * np.sin(TAU * self.m * t / DUR + self.ph)
        pos = np.stack([self.x + 4 * math.sin(TAU * t / DUR), self.y + 1.5 * math.sin(TAU * t / DUR)], 1)
        return pos, self.lv.copy(), self.l * tw * fl, np.tile(STAR_COL, (self.n, 1))


class Village:
    """Pueblo lejano: tejados, campanario, ventanas tibias (contornos de puntos de bajo brillo)."""
    def __init__(self):
        r = R0; pts, lu, cols = [], [], []
        def line(a, b, dens=.55, l=.05, col=(.62, .66, .55)):
            L = math.hypot(b[0] - a[0], b[1] - a[1]); k = max(2, int(L * dens))
            s = np.sort(r.uniform(0, 1, k)); pts.append(np.stack([a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s], 1) + r.normal(0, .6, (k, 2)))
            lu.append(np.full(k, l) * r.uniform(.6, 1.3, k)); cols.append(np.tile(col, (k, 1)))
        x = -40; base = HOR + 4
        while x < W + 40:
            w = r.uniform(70, 150); h = r.uniform(30, 70); roof = r.uniform(18, 34)
            if 600 < x < 760 and not hasattr(self, 'tower'):
                self.tower = True; tw = 44; th = 210
                line((x, base), (x, base - th)); line((x + tw, base), (x + tw, base - th)); line((x, base - th), (x + tw / 2, base - th - 60)); line((x + tw / 2, base - th - 60), (x + tw, base - th))
                line((x + tw / 2, base - th - 60), (x + tw / 2, base - th - 85)); line((x + tw / 2 - 9, base - th - 76), (x + tw / 2 + 9, base - th - 76))
                for wy in (base - th + 30, base - th + 90): line((x + 14, wy), (x + 30, wy), 1.2, .16, (1., .75, .4))
                x += tw + 6; continue
            line((x, base - h), (x + w / 2, base - h - roof)); line((x + w / 2, base - h - roof), (x + w, base - h)); line((x, base - h), (x, base), .3)
            for _ in range(r.integers(1, 3)):
                wx = x + r.uniform(.15, .7) * w; wy = base - h * r.uniform(.3, .7)
                for j in range(5): pts.append(np.array([[wx + j * 3.2, wy], [wx + j * 3.2, wy + 7]])); lu.append(np.full(2, .2 * r.uniform(.5, 1))); cols.append(np.tile((1., .72, .38), (2, 1)))
            x += w + r.uniform(-10, 20)
        self.p = np.concatenate(pts); self.l = np.concatenate(lu); self.c = np.concatenate(cols); self.n = len(self.p)
        self.m = r.integers(1, 6, self.n); self.ph = r.uniform(0, TAU, self.n)

    def state(self, t):
        pos = self.p + np.array([9 * math.sin(TAU * t / DUR), 0])
        return pos, np.full(self.n, .55), self.l * (.85 + .15 * np.sin(TAU * self.m * t / DUR + self.ph)), self.c.copy()


# ── faroles ──
LH, LR = .32, .11          # alto y radio del farol (m)


def lantern_local(r, n_out, n_fill, n_flame):
    """Puntos del farol en coordenadas locales (m; x a lo ancho, y hacia arriba desde el suelo) y su papel."""
    def rad(y): return LR * (1 - .07 * (2 * y / LH - 1) ** 2)
    out = []; kind = []
    k_side = int(n_out * .42); k_rim = int(n_out * .3); k_rib = n_out - k_side - k_rim
    for i in range(k_side):
        y = r.uniform(0, LH); s = 1 if i % 2 else -1; out.append((s * rad(y), y)); kind.append(0)
    for i in range(k_rim):
        a = r.uniform(0, TAU); y = LH if i % 2 else .0; out.append((rad(y) * math.cos(a), y + .022 * math.sin(a))); kind.append(0)
    for i in range(k_rib):
        y = r.uniform(0, LH); f = (-.8, -.45, 0, .45, .8)[i % 5]; out.append((f * rad(y), y)); kind.append(1)
    for i in range(n_fill):
        y = r.uniform(.02, LH - .02); out.append((r.uniform(-.9, .9) * rad(y), y)); kind.append(2)
    for i in range(n_flame):
        a = r.uniform(0, TAU); rr = r.uniform(0, 1) ** .7
        out.append((.016 * rr * math.cos(a), .10 + .035 * rr * (1 + math.sin(a)) * .8)); kind.append(3)
    return np.array(out), np.array(kind)


class Lanterns:
    """Faroles a lo largo del andén (perspectiva real); el n.º 2 es el del niño (sus puntos son las luciérnagas)."""
    ROW = [(.62, z) for z in (3.2, 4.6, 6.3, 8.5, 11.5, 15.5, 21., 28., 37.)] + [(-1.9, z) for z in (10., 14., 19., 26., 35.)]
    HERO = 0

    def __init__(self):
        r = np.random.default_rng(7); self.items = []
        for i, (X, Z) in enumerate(self.ROW):
            s = F_ / Z
            n_out = int(np.clip(2.6 * LH * s * .7 * 1.6, 24, 520)); n_fill = int(np.clip(LH * 2 * LR * s * s * .006, 10, 260)); n_flame = int(np.clip(s * .1, 8, 44))
            loc, kind = lantern_local(r, n_out, n_fill, n_flame)
            paper = PAPERS[(i * 3 + 1) % len(PAPERS)] if i != self.HERO else np.array([1., .62, .30])
            self.items.append(dict(X=X, Z=Z, loc=loc, kind=kind, paper=paper, ph=r.uniform(0, TAU), m=r.integers(29, 61, 3)))

    def flicker(self, it, t):
        return 1 + .07 * math.sin(TAU * it['m'][0] * t / DUR + it['ph']) + .05 * math.sin(TAU * it['m'][1] * t / DUR + 2 * it['ph']) + .04 * math.sin(TAU * it['m'][2] * t / DUR)

    def one(self, it, t, amb):
        X, Z = it['X'], it['Z']; s = F_ / Z; fl = self.flicker(it, t)
        loc = it['loc'].copy(); k = it['kind']
        fm = k == 3; loc[fm, 0] += .004 * math.sin(TAU * it['m'][1] * t / DUR) * (loc[fm, 1] - .14) / .04
        cx, cy = proj(X, 0, Z, t)
        pos = np.stack([cx + loc[:, 0] * s, cy - loc[:, 1] * s], 1)
        lu = np.select([k == 0, k == 1, k == 2, k == 3], [.26, .17, .13, 1.4]) * fl * min(1., s / 437.) ** .8
        paper = it['paper'] * .7 + amb * .3
        col = np.where((k == 3)[:, None], np.array([1., .86, .6]) * .5 + amb * .5, paper[None])
        zr = math.log(Z / 3.2); foc = 3.4 * -zr if zr < 0 else .95 * zr                    # foco en el farol del niño
        lv = np.clip(np.full(len(k), foc) + np.where(k == 2, .5, 0), 0, 3.95)
        return pos, lv, lu, col

    def lights(self, t):
        """(X, Z, intensidad, color) de cada vela, para iluminar la calle."""
        out = []
        for i, it in enumerate(self.items):
            out.append((it['X'], it['Z'], self.flicker(it, t), it['paper'] * .5 + ambient(t) * .5))
        return out


def sparks_def():
    """Chispas de las velas (chisporroteo): ranuras fijas, periódicas en 12 s."""
    r = np.random.default_rng(31); S = []
    for li in range(8):
        for j in range(3):
            m = int(r.integers(2, 6)); S.append(dict(li=li, m=m, ph=r.uniform(0, 1), dx=r.normal(0, .5), up=r.uniform(.6, 1.2)))
    return S


SPARKS = sparks_def()


def chispas():
    """Tiempos reales de cada chispa (para efectos.py): (t, farol, X, Z)."""
    out = []
    for sp in SPARKS:
        X, Z = Lanterns.ROW[sp['li']]
        for k in range(sp['m']):
            t = ((k + sp['ph']) / sp['m']) * DUR
            if sp['li'] == Lanterns.HERO and not hero_lit(t): continue
            out.append((t, sp['li'], X, Z))
    return sorted(out)


def hero_lit(t):
    a, b = EVENTOS['farol_se_deshace'][0], EVENTOS['llama']
    return not (a + .2 < t < b)


# ── el niño: esqueleto 2D, puntos ligados a coordenadas locales de cada parte ──
CH_X, CH_Z = 1.10, 3.2; FACE = -1          # el niño mira a la izquierda, hacia su farol          # pies del niño (m)
BONES = dict(thigh=.25, shin=.25, torso=.34, neck=.06, uarm=.17, farm=.16)


def ik2(hip, ank, L1, L2, fwd=1):
    d = np.array(ank) - np.array(hip); D = min(np.linalg.norm(d), L1 + L2 - 1e-4)
    a = math.atan2(d[1], d[0]); c = (L1 ** 2 + D ** 2 - L2 ** 2) / (2 * L1 * D); b = math.acos(np.clip(c, -1, 1))
    k = np.array(hip) + L1 * np.array([math.cos(a + fwd * b), math.sin(a + fwd * b)])
    return k


def ik_hint(A, T, L1, L2, hint):
    d = T - A; D = float(np.clip(np.linalg.norm(d), abs(L1 - L2) + 1e-4, L1 + L2 - 1e-4))
    a = math.atan2(d[1], d[0]); b = math.acos(np.clip((L1 ** 2 + D ** 2 - L2 ** 2) / (2 * L1 * D), -1, 1))
    ks = [A + L1 * np.array([math.cos(a + sg * b), math.sin(a + sg * b)]) for sg in (1, -1)]
    return max(ks, key=lambda k: float((k - A) @ hint))


POSE_KEYS = {   # manos en coordenadas del niño (m; pies en x≈0, y hacia arriba); hint = hacia dónde dobla el codo
    'agachado': dict(hip=(-.10, .25), lean=.66, head=-.35, hand_n=(.37, .37), hint_n=(-.2, -1), hand_f=(.17, .34), hint_f=(-.5, -1)),
    'mira': dict(hip=(-.02, .535), lean=-.05, head=.6, hand_n=(.07, .51), hint_n=(-.3, -1), hand_f=(-.08, .51), hint_f=(-.3, -1)),
    'alza': dict(hip=(-.02, .54), lean=-.08, head=.75, hand_n=(.20, 1.2), hint_n=(1, -.2), hand_f=(-.07, .52), hint_f=(-.3, -1)),
}


def pose_at(t):
    E = EVENTOS
    seq = [(0, 'agachado'), (E['nino_se_levanta'][0], 'agachado'), (E['nino_se_levanta'][1], 'mira'), (E['nino_alza_la_mano'][0], 'mira'),
           (E['nino_alza_la_mano'][1], 'alza'), (E['baja_la_mano'][0], 'alza'), (E['baja_la_mano'][1], 'mira'),
           (E['nino_se_agacha'][0], 'mira'), (E['nino_se_agacha'][1], 'agachado'), (DUR, 'agachado')]
    out = {}
    for k in POSE_KEYS['agachado']:
        out[k] = key(t, [(tt, POSE_KEYS[nm][k]) for tt, nm in seq])
    out['breath'] = .006 * math.sin(TAU * 4 * t / DUR)
    return out


def child_parts(t):
    """Partes (cápsulas) del niño en metros, mirando a la derecha; los pies quedan plantados."""
    p = pose_at(t); hip = np.array(p['hip']) + np.array([0, p['breath']])
    ank_n, ank_f = np.array([.04, .07]), np.array([-.07, .07])
    kn_n = ik2(hip, ank_n, BONES['thigh'], BONES['shin'], 1); kn_f = ik2(hip + [-.03, 0], ank_f, BONES['thigh'], BONES['shin'], 1)
    lean = float(p['lean']); up = np.array([math.sin(lean), math.cos(lean)])
    neck = hip + up * BONES['torso']; sh = hip + up * (BONES['torso'] - .05)
    hd = float(p['head']); hdir = np.array([math.sin(lean - hd * .6), math.cos(lean - hd * .6)])
    head = neck + hdir * .15
    def arm(hand, hint):
        el = ik_hint(sh, np.array(hand), BONES['uarm'], BONES['farm'], np.array(hint))
        d = np.array(hand) - el; wr = el + d / (np.linalg.norm(d) + 1e-9) * BONES['farm']
        return el, wr
    el_n, wr_n = arm(p['hand_n'], p['hint_n']); el_f, wr_f = arm(p['hand_f'], p['hint_f'])
    parts = [  # (nombre, A, B, ra, rb, capa: 0 = cerca, 1 = lejos)
        ('thigh_f', hip + [-.03, 0], kn_f, .055, .044, 1), ('shin_f', kn_f, ank_f, .048, .036, 1), ('foot_f', ank_f, ank_f + [.13, -.045], .034, .03, 1),
        ('uarm_f', sh, el_f, .036, .032, 1), ('farm_f', el_f, wr_f, .031, .027, 1),
        ('torso', hip, neck - up * .02, .088, .078, 0), ('neck', neck - up * .03, neck + hdir * .05, .035, .035, 0),
        ('head', head, head + hdir * .001, .10, .10, 0), ('hair', head + hdir * .06 + np.array([-hdir[1], hdir[0]]) * .02, head + hdir * .06 + np.array([-hdir[1], hdir[0]]) * .02 + [-.001, 0], .07, .07, 0),
        ('thigh_n', hip, kn_n, .058, .046, 0), ('shin_n', kn_n, ank_n, .05, .038, 0), ('foot_n', ank_n, ank_n + [.14, -.045], .035, .031, 0),
        ('uarm_n', sh, el_n, .038, .033, 0), ('farm_n', el_n, wr_n, .032, .028, 0), ('hand_n', wr_n, wr_n + (wr_n - el_n) * .25, .03, .026, 0),
    ]
    return parts, wr_n, el_n


class Child:
    def __init__(self):
        r = np.random.default_rng(5); parts, _, _ = child_parts(0.)
        self.bind = []
        s = F_ / CH_Z
        for nm, A, B, ra, rb, layer in parts:
            L = np.linalg.norm(np.array(B) - np.array(A)); per_px = (2 * L + math.pi * (ra + rb)) * s
            n_o = int(per_px * .8); n_f = int((L + ra) * 2 * (ra + rb) * s * s * .012) + 4
            self.bind.append((nm, r.uniform(0, 1, n_o), r.uniform(0, 1, n_f), r.uniform(-1, 1, n_f), layer))
        self.n = sum(len(b[1]) + len(b[2]) for b in self.bind)
        self.br = np.random.default_rng(6).uniform(0, 1, self.n); self.ph = np.random.default_rng(8).uniform(0, TAU, self.n)

    @staticmethod
    def cap_outline(A, B, ra, rb, u):
        """Punto del contorno de la cápsula en la fracción u ∈ [0,1) (lado, tapa B, lado, tapa A)."""
        A, B = np.array(A), np.array(B); d = B - A; L = np.linalg.norm(d) + 1e-9; e = d / L; nrm = np.array([-e[1], e[0]])
        per_ = [L, math.pi * rb, L, math.pi * ra]; tot = sum(per_); s = u * tot; out = np.empty((len(u), 2))
        a = s < per_[0]; f = s[a] / L; out[a] = A + e * (f * L)[:, None] + nrm * (ra + (rb - ra) * f)[:, None]
        b = (s >= per_[0]) & (s < per_[0] + per_[1]); th = (s[b] - per_[0]) / rb + math.atan2(nrm[1], nrm[0]); th0 = th
        out[b] = B + np.stack([np.cos(th0), np.sin(th0)], 1) * rb * 1.0
        out[b] = B + np.stack([np.cos(math.atan2(nrm[1], nrm[0]) - (s[b] - per_[0]) / rb), np.sin(math.atan2(nrm[1], nrm[0]) - (s[b] - per_[0]) / rb)], 1) * rb
        c = (s >= per_[0] + per_[1]) & (s < 2 * per_[0] + per_[1]); f = 1 - (s[c] - per_[0] - per_[1]) / L
        out[c] = A + e * (f * L)[:, None] - nrm * (ra + (rb - ra) * f)[:, None]
        d_ = s >= 2 * per_[0] + per_[1]; th = math.atan2(-nrm[1], -nrm[0]) - (s[d_] - 2 * per_[0] - per_[1]) / ra
        out[d_] = A + np.stack([np.cos(th), np.sin(th)], 1) * ra
        return out

    def state(self, t, amb, light):
        parts, wr, el = child_parts(t); s = F_ / CH_Z; P, Lu, Lay = [], [], []
        def inside(pt, A, B, ra, rb):
            A, B = np.array(A), np.array(B); d = B - A; L2 = d @ d + 1e-12
            h = np.clip(((pt - A) @ d) / L2, 0, 1); q = A + h[:, None] * d
            return np.linalg.norm(pt - q, axis=1) < (ra + (rb - ra) * h) * .97
        for (nm, uo, sf, vf, layer), (_, A, B, ra, rb, _) in zip(self.bind, parts):
            po = self.cap_outline(A, B, ra, rb, uo)
            A_, B_ = np.array(A), np.array(B); d = B_ - A_; L = np.linalg.norm(d) + 1e-9; e = d / L; nrm = np.array([-e[1], e[0]])
            rr = ra + (rb - ra) * sf; pf = A_ + e * ((sf * (L + ra + rb) - ra))[:, None] + nrm * (vf * rr * .85)[:, None]
            lo = np.full(len(po), .55 if layer == 0 else .34); lf = np.full(len(pf), .07 if layer == 0 else .045)
            for (nm2, A2, B2, ra2, rb2, layer2) in parts:                                       # silueta unida
                if nm2 == nm or layer2 > layer: continue
                lo[inside(po, A2, B2, ra2, rb2)] *= .05
            P += [po, pf]; Lu += [lo, lf]
        P = np.concatenate(P); Lu = np.concatenate(Lu)
        X = CH_X + FACE * P[:, 0]; Y = P[:, 1]
        x, y = proj(X, Y, CH_Z, t)
        pos = np.stack([x, y], 1)
        br = (1 + .22 * np.sin(TAU * 5 * t / DUR + self.ph)) * np.where(self.br > .97, 2.2, 1)
        col = np.tile(CHILD_COL * .82 + amb * .18, (len(pos), 1))
        return pos, np.full(len(pos), .2), Lu * br * (.8 + .4 * light), col, (wr, el)


# ── las luciérnagas (= los puntos del farol del niño) ──
class Fireflies:
    def __init__(self, hero):
        r = np.random.default_rng(11); self.hero = hero; n = len(hero['kind']); self.n = n
        # casa en el cielo: banda entre el texto y los tejados, y algunas más arriba a la derecha
        self.hx = r.uniform(60, 1040, n); self.hy = 850 + 290 * r.uniform(0, 1, n) ** 1.3
        hi = r.uniform(0, 1, n) < .12; self.hx[hi] = r.uniform(760, 1060, hi.sum()); self.hy[hi] = r.uniform(250, 760, hi.sum())
        self.d1 = np.where(hero['kind'] == 3, 0, .15) + r.uniform(0, 1.0, n); self.d2 = r.uniform(0, .95, n)
        self.cv = r.normal(0, 1, n) * 170; self.cv2 = r.normal(0, 1, n) * 150
        self.rate = r.integers(6, 16, n); self.ph = r.uniform(0, 1, n); self.lv = .25 + 2.2 * r.uniform(0, 1, n) ** 3
        self.mx = r.integers(1, 4, n); self.my = r.integers(1, 4, n); self.px = r.uniform(0, TAU, n); self.py = r.uniform(0, TAU, n)
        self.amp = 18 + 40 * r.uniform(0, 1, n)

    def sky(self, t):
        x = self.hx + self.amp * np.sin(TAU * self.mx * t / DUR + self.px) + 25 * math.sin(TAU * t / DUR)
        y = self.hy + self.amp * .7 * np.sin(TAU * self.my * t / DUR + self.py)
        return np.stack([x, y], 1)

    def state(self, t, lan_pos, lan_lv, lan_lu, lan_col):
        E = EVENTOS; t0, t1 = E['farol_se_deshace']; b0, b1 = E['bajan']
        sky = self.sky(t)
        u_up = e_io((t - t0 - self.d1) / (t1 - t0 - 1.0)); u_dn = e_io((t - b0 - self.d2) / (b1 - b0 - .95))
        u = np.where(t < (t1 + b0) / 2, u_up, 1 - u_dn)                                    # 0 = farol, 1 = cielo
        A, B = lan_pos, sky; d = B - A; L = np.linalg.norm(d, axis=1, keepdims=True) + 1e-6; nrm = np.stack([-d[:, 1], d[:, 0]], 1) / L
        cv = np.where(t < (t1 + b0) / 2, self.cv, self.cv2)
        # vuelo en curva (con un giro alrededor del farol al juntarse)
        sw = (np.sin(np.pi * u) * cv)[:, None] * nrm
        pos = A + d * u[:, None] + sw
        blink = .1 + 1.7 * pulse(self.rate * t / DUR * 3 + self.ph, .09)
        fly_lu = .30 * blink
        k = sst(0, .25, u) * (1 - sst(.75, 1, u)) * 0 + u                                 # mezcla de brillo y color
        lu = lan_lu * (1 - k) + fly_lu * k
        land = 1 + 1.2 * np.exp(-((t - E['llama']) / .09) ** 2)                            # destello al posarse
        lu = lu * land
        flash = 1 + 2.6 * np.exp(-((t - E['destello'] - np.hypot(pos[:, 0] - VPX, pos[:, 1] - 1000) / 1400) / .08) ** 2)
        lu = lu * np.where(u > .5, flash, 1)
        col = lan_col * (1 - k[:, None]) + FIREFLY_COL[None] * k[:, None]
        lv = lan_lv * (1 - k) + self.lv * k
        return pos, lv, lu, col, u


class Ground:
    """Empedrado de la calle y bordillo: iluminados por las velas (los charcos de luz cambian de color con ellas)."""
    def __init__(self, n=6500):
        r = np.random.default_rng(13)
        Z = 1.25 * (40 / 1.25) ** (r.uniform(0, 1, n) ** 1.3); X = r.uniform(-2.6, 2.6, n) * (1 + Z / 10)
        curb = r.uniform(0, 1, n) < .06; X[curb] = .80 + r.normal(0, .008, curb.sum())
        self.X, self.Z, self.curb = X, Z, curb; self.n = n; self.b = r.uniform(.5, 1.2, n)

    def state(self, t, lights, hero_on):
        x, y = proj(self.X, 0, self.Z, t); lu = np.full(self.n, .006) + .002 * self.curb; col = np.zeros((self.n, 3)) + .0
        acc = np.zeros((self.n, 3))
        for i, (X, Z, I, c) in enumerate(lights):
            on = hero_on if i == Lanterns.HERO else 1.
            d2 = (self.X - X) ** 2 + (self.Z - Z) ** 2
            acc += (I * on * .30 * np.exp(-d2 / (2 * .5 ** 2)))[:, None] * c[None]
        lu = lu + acc.max(1); col = (acc + .004) / (acc.max(1, keepdims=True) + .004 + 1e-9)
        col = col * .7 + np.array([.55, .6, .5]) * .3
        zr = np.log(self.Z / 3.2); lv = np.clip(np.where(zr < 0, -2.6 * zr, .8 * zr), 0, 3.6)
        return np.stack([x, y], 1), lv, lu * self.b, col


class Ambient:
    """Luciérnagas lejanas que parpadean, y polvo dorado cerca de la cámara (bokeh)."""
    def __init__(self):
        r = np.random.default_rng(17); n = 110; self.n = n
        self.x = r.uniform(0, W, n); self.y = r.uniform(1150, 1900, n); self.lv = np.where(r.uniform(0, 1, n) < .3, 3.2, .8)
        self.y[self.lv > 3] = r.uniform(1450, 1900, (self.lv > 3).sum())
        self.rate = r.integers(4, 11, n); self.ph = r.uniform(0, 1, n); self.mx = r.integers(1, 3, n); self.p = r.uniform(0, TAU, n)

    def state(self, t):
        par = np.where(self.lv > 3, 70, 20)
        x = self.x + 30 * np.sin(TAU * self.mx * t / DUR + self.p) + par * math.sin(TAU * t / DUR)
        y = self.y + 18 * np.sin(TAU * 2 * t / DUR + self.p * 1.7)
        lu = np.where(self.lv > 3, .09, .02 + .3 * pulse(self.rate * t / DUR * 2 + self.ph, .07))
        return np.stack([x, y], 1), self.lv.copy(), lu, np.tile(FIREFLY_COL * .8 + AMBER * .2, (self.n, 1))


# ═══════════════════ la película ═══════════════════
class Film:
    def __init__(self):
        self.tb, self.ta, self.items, self.lines = layout_text()
        self.tmask = np.maximum(self.tb, self.ta)
        z = gaussian_filter(dil(self.tmask, 14), 18); self.tzone = np.clip(z * 2.2, 0, 1)
        self.glow = gaussian_filter(self.tmask, 6)
        self.bg = background()
        self.stars, self.village, self.lan, self.ground, self.amb = Stars(), Village(), Lanterns(), Ground(), Ambient()
        self.child = Child(); self.ff = Fireflies(self.lan.items[Lanterns.HERO])
        self.cream, self.gold = hx(CFG['colores']['texto']), hx(CFG['colores']['acento'])

    def state(self, t):
        amb = ambient(t); G = []
        G.append(self.stars.state(t, 1.))
        G.append(self.village.state(t))
        hero_on = 1. if hero_lit(t) else 0.
        G.append(self.ground.state(t, self.lan.lights(t), float(np.clip(1 - self.hero_u, 0, 1))))
        for i, it in enumerate(self.lan.items):
            if i == Lanterns.HERO: continue
            G.append(self.lan.one(it, t, amb))
        lp, lv, lu, lc = self.lan.one(self.lan.items[Lanterns.HERO], t, amb)
        fp, fv, fl, fc, u = self.ff.state(t, lp, lv, lu, lc)
        G.append((fp, fv, fl, fc))
        light = float(np.clip(1 - u.mean(), 0, 1))
        cp, cv, cl, cc, (wr, el) = self.child.state(t, amb, light)
        G.append((cp, cv, cl, cc))
        # el fósforo: la luz guía (el punto más brillante de la película)
        on = float(np.clip(1 - e_io((t - EVENTOS['fosforo_se_apaga']) / .4), 0, 1)) if t < 5 else float(e_io((t - EVENTOS['fosforo']) / .08))
        d = (wr - el) / (np.linalg.norm(wr - el) + 1e-9); tip = wr + d * .13
        mx, my = proj(CH_X + FACE * np.array([wr[0] + d[0] * .03, tip[0]]), np.array([wr[1] + d[1] * .03, tip[1]]), CH_Z, t)
        stick = np.stack([np.linspace(mx[0], mx[1], 12), np.linspace(my[0], my[1], 12)], 1)
        fm = 1 + .15 * math.sin(TAU * 47 * t / DUR) + .1 * math.sin(TAU * 71 * t / DUR)
        G.append((np.vstack([stick, [[mx[1], my[1] - 3]] * 3]), np.r_[np.full(12, .2), [0., .8, 1.6]],
                  np.r_[np.full(12, .05), np.array([2.2, .9, .35]) * on * fm], np.vstack([np.tile([.9, .7, .45], (12, 1)), np.tile([1., .78, .45], (3, 1))])))
        G.append(self.amb.state(t))
        # chispas de las velas
        sp_pos, sp_lu = [], []
        for sp in SPARKS:
            it = self.lan.items[sp['li']]; X, Z = it['X'], it['Z']; s = F_ / Z
            ph = (t / DUR * sp['m'] - sp['ph']) % 1.0; life = ph * DUR / sp['m']
            a = np.clip(life / .6, 0, 1); cx, cy = proj(X, LH * .45, Z, t)
            sp_pos.append([cx + sp['dx'] * .05 * s * a + 6 * math.sin(life * 9), cy - (.05 + sp['up'] * .35 * a) * s])
            ok = 1. if (sp['li'] != Lanterns.HERO or hero_lit(t)) else 0.
            sp_lu.append(1.3 * math.exp(-life / .12) * (life < .6) * ok)
        G.append((np.array(sp_pos), np.full(len(SPARKS), .3), np.array(sp_lu), np.tile([1., .7, .35], (len(SPARKS), 1))))
        pos = np.concatenate([g[0] for g in G]); lv = np.concatenate([g[1] for g in G]); lu = np.concatenate([g[2] for g in G]); col = np.concatenate([g[3] for g in G])
        # las estrellas y luciérnagas que pasan detrás del texto se apagan (el texto manda)
        xi = np.clip(pos[:, 0].astype(int), 0, W - 1); yi = np.clip(pos[:, 1].astype(int), 0, H - 1)
        lu = lu * (1 - .93 * self.tzone[yi, xi])
        self.hero_u = float(u.mean())
        return pos, lv, lu, col

    def frame(self, phi, n=0):
        t = phi * DUR; sh = .25 / FPS
        self.hero_u = 0. if hero_lit(t) else 1.
        a = self.state((t - sh) % DUR); b = self.state((t + sh) % DUR)
        p0, p1 = a[0], b[0]
        jump = np.linalg.norm(p1 - p0, axis=1) > 200; p0 = np.where(jump[:, None], p1, p0)
        acc = pyramid(p0, p1, np.clip((a[1] + b[1]) * .5, 0, 3.999), np.maximum(0, (a[2] + b[2]) * .5), (a[3] + b[3]) * .5)
        lin = self.bg + acc * EXPO
        img = 1 - np.exp(-lin); img = np.power(np.clip(img, 0, 1), 1 / 2.2).astype(np.float32)
        # grano muy leve, periódico (depende del cuadro en el ciclo)
        g = np.random.default_rng(n % (N - 1)).normal(0, 1, (H // 2, W // 2)).astype(np.float32)
        g = np.repeat(np.repeat(g, 2, 0), 2, 1); lm = img.mean(2, keepdims=True)
        img = img + g[..., None] * .004 * (.35 + .65 * (1 - lm))
        # texto (tipo quemado, sin placa): crema teñido por la luz de las velas, «paz» en ámbar; brillo leve del mismo color
        am = ambient(t); tc = np.clip(self.cream * .86 + am * .14, 0, 1); gc = np.clip(self.gold * .85 + am * .15, 0, 1)
        img = img + (self.glow[..., None] * .18) * tc
        img = img * (1 - self.tb[..., None]) + tc * self.tb[..., None]
        img = img * (1 - self.ta[..., None]) + gc * self.ta[..., None]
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
            img = film.frame(phi, int(round(phi * (N - 1)))); p = os.path.join(BUILD, 'stills', f'phi_{phi:.3f}.png'); Image.fromarray(to8(img)).save(p)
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
        img = film.frame(phi, n % (N - 1)); b = to8(img)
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
