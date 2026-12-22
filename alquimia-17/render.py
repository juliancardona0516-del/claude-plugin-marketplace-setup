#!/usr/bin/env python3
"""Alquimia Visual — renderizador en estilo Impasto (óleo espeso a espátula).

Lee config.json y:
  * valida las reglas de ALQUIMIA.md (palabras, líneas, tamaño, zona segura, contraste ≥ 7:1 en cada cuadro);
  * todo lo que se ve son pinceladas de espátula: planos de pintura con bordes oblicuos, un labio donde se levanta la hoja,
    surcos finos y vetas rotas donde se acaba la pintura; cada pincelada arrastra un segundo color;
  * la pintura tiene cuerpo: un campo de alturas iluminado en rasante desde el sol (más rasante en el cenit);
  * capas con fijación de semillas (la pintura nunca hierve): cielo (sus pinceladas ondulan), sol, nubes, cerros, campo de
    girasoles (ondas de viento), la silueta, girasoles y hojas del primer plano (se mecen), polen y motas a contraluz, pájaros;
  * METAFORA "girasoles-al-amanecer": la silueta abre los brazos al día mientras el sol sube detrás de ella; el cielo pasa
    de rosa a dorado y vuelve a rosa; el sol baja de nuevo y ella baja los brazos para cerrar el ciclo;
  * todo es cíclico: φ = (n mod (N-1)) / (N-1); el último cuadro es, bit a bit, el primero;
  * supermuestreo 2×, sin grano; H.264 (-qp 14) y miniatura PNG del cuadro 0.
EVENTOS da los tiempos de cada gesto: efectos.py los lee de aquí.
"""
import argparse, hashlib, json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import zoom, minimum_filter, maximum_filter, gaussian_filter, sobel

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
W, H, FPS, DUR = CFG['ANCHO'], CFG['ALTO'], CFG['FPS'], CFG['DURACION_S']
N = int(round(FPS * DUR))
SS = 2; WS, HS = W * SS, H * SS
BUILD = os.path.join(HERE, 'build'); os.makedirs(BUILD, exist_ok=True)
SAFE_TOP, SAFE_BOTTOM, SAFE_RIGHT = round(.12 * H), round(.80 * H), round(.85 * W)
TAU = 2 * math.pi
FONTS = os.path.join(HERE, 'fonts')
F_ROM, F_IT, F_SC = (os.path.join(FONTS, f) for f in ('PlayfairDisplay-VF.ttf', 'PlayfairDisplay-Italic-VF.ttf', 'PlayfairDisplaySC-Bold.ttf'))
MARGIN_L = 78


def hx(h): h = h.lstrip('#'); return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255


def lum(rgb):
    c = np.asarray(rgb, np.float64); c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    return c[..., 0] * .2126 + c[..., 1] * .7152 + c[..., 2] * .0722


def cratio(a, b): return (max(a, b) + .05) / (min(a, b) + .05)
def c01(x): return np.clip(x, 0., 1.)
def sst(a, b, x): t = c01((np.asarray(x, np.float64) - a) / (b - a)); return t * t * (3 - 2 * t)
def e_io(u): u = c01(u); return u * u * u * (u * (u * 6 - 15) + 10)
def mix(a, b, w): w = np.asarray(w, np.float64); return np.asarray(a) * (1 - w[..., None]) + np.asarray(b) * w[..., None] if w.ndim else np.asarray(a) * (1 - w) + np.asarray(b) * w


# ═══════════════════ calendario (s): lo usan la imagen y los efectos ═══════════════════
EVENTOS = {
    'brillo_letras': [0.35, 1.55],       # un brillo rasante recorre las letras (la pintura de las letras recibe la luz)
    'brazos_suben': [1.2, 5.0],          # ella abre los brazos al día
    'cenit': 6.0,                        # el sol en lo más alto: la luz se vuelve rasante y cada cresta brilla
    'brazos_bajan': [7.4, 10.8],
    'rafagas': [2.66, 6.66, 10.66],       # la cresta de la onda de viento pasa por el centro del campo (3 por ciclo)
    'pajaros_cruzan': [1.4, 3.3],        # la bandada pasa por el centro
}
PINK_L, GOLD_L = np.array([1.0, .58, .56]), np.array([1.0, .80, .42])


def sun_s(t): return .5 - .5 * math.cos(TAU * t / DUR)               # 0 al abrir, 1 en el cenit (6 s)
def light(t): return PINK_L + (GOLD_L - PINK_L) * sun_s(t)
def sun_pos(t): return 562.0, 1222.0 - 178.0 * sun_s(t)
def cam(t): return math.sin(TAU * t / DUR)                            # deriva lateral (paralaje por capas)


def gust(x, t):
    """Onda de viento que cruza el campo de izquierda a derecha, 3 veces por ciclo (fase en [0,1))."""
    return np.sin(TAU * (3 * t / DUR - np.asarray(x) / 1300.0))


# ═══════════════════ pinceladas de espátula ═══════════════════
KNIFE, DAB = 0, 1
NANG = 72
_ST = {}


def ql(x): return int(round(math.log(max(float(x), 1.0)) / math.log(1.1)))


def stamp(kind, Lq, Wq, ab, var, rq):
    k = (kind, Lq, Wq, ab, var, rq)
    st = _ST.get(k)
    if st is not None: return st
    if len(_ST) > 6000: _ST.clear()
    L, Wd = 1.1 ** Lq, 1.1 ** Wq; ang = ab * TAU / NANG; rag = rq / 4
    r = np.random.default_rng([kind, Lq + 100, Wq + 100, ab, var, rq])
    ext = int(math.ceil(.5 * math.hypot(L, Wd))) + 2
    g = np.arange(-ext, ext + 1, dtype=np.float32); X, Y = np.meshgrid(g, g)
    ca, sa = math.cos(ang), math.sin(ang)
    a = X * ca + Y * sa; b = -X * sa + Y * ca
    if kind == KNIFE:
        hw = Wd / 2 * (1 + .07 * np.sin(a * (TAU / max(L / 2.3, 3)) + r.uniform(0, 6.3)))
        s0, s1 = r.uniform(-.45, .45, 2)
        a0 = -L / 2 + s0 * b; a1 = L / 2 + s1 * b
        u = (a - a0) / np.maximum(a1 - a0, 1)
        taper = 1 - .2 * c01((u - .78) / .22)
        inside = (np.abs(b) <= hw * taper) & (u >= 0) & (u <= 1)
        if rag > 0:
            bg = np.linspace(-Wd, Wd, 24); sn = np.interp(b, bg, r.uniform(0, 1, 24))
            cut = (u - (1 - .32 * rag)) / (.32 * rag)
            inside &= (cut < 0) | (sn > cut)
        bb = np.abs(b) / np.maximum(hw, 1)
        h = .38 + .22 * u + .55 * np.exp(-((u - .88) / .05) ** 2) + .25 * bb ** 4 + .07 * np.sin(b * TAU / 2.7 + r.uniform(0, 6.3))
    else:
        th = np.arctan2(b, a); rho = np.sqrt((a / (L / 2)) ** 2 + (b / (Wd / 2)) ** 2)
        edge = 1 + .1 * np.sin(3 * th + r.uniform(0, 6.3)) + .06 * np.sin(7 * th + r.uniform(0, 6.3))
        inside = rho <= edge; u = np.clip(rho, 0, 1)
        h = .3 + .65 * (1 - u ** 2) + .05 * np.sin(a * TAU / 2.5)
    m = inside
    st = (X[m].astype(np.int32), Y[m].astype(np.int32), h[m].astype(np.float32), u[m].astype(np.float32), ext)
    _ST[k] = st
    return st


class Strokes:
    """Lista de pinceladas (coordenadas 1×): x, y, largo, ancho, ángulo, tipo, variante, vetas."""
    F = ('x', 'y', 'L', 'Wd', 'ang', 'kind', 'var', 'rag')

    def __init__(self): self.d = {f: [] for f in self.F}

    def push(self, x, y, L, Wd, ang, kind=KNIFE, var=0, rag=0):
        for f, v in zip(self.F, (x, y, L, Wd, ang, kind, var, rag)): self.d[f].append(v)

    def arr(self): return {f: np.asarray(v, np.float64) for f, v in self.d.items()}

    def __len__(self): return len(self.d['x'])


def raster(S, y0, y1, dx=0., dy=0.):
    """Pinceladas → (ID, h, u) en filas SS [y0, y1). La última pincelada cubre a las anteriores."""
    hb = y1 - y0; n = len(S['x'])
    ID = np.full(hb * WS, -1, np.int32); Hm = np.zeros(hb * WS, np.float32); Um = np.zeros(hb * WS, np.float32)
    if n == 0: return ID.reshape(hb, WS), Hm.reshape(hb, WS), Um.reshape(hb, WS)
    xs = np.rint((S['x'] + dx) * SS).astype(np.int64); ys = np.rint((S['y'] + dy) * SS).astype(np.int64) - y0
    Lq = [ql(v * SS) for v in S['L']]; Wq = [ql(v * SS) for v in S['Wd']]
    ab = (np.rint(np.mod(S['ang'], TAU) / TAU * NANG).astype(int)) % NANG
    I, O, Hh, Uu = [], [], [], []
    for i in range(n):
        st = stamp(int(S['kind'][i]), Lq[i], Wq[i], int(ab[i]), int(S['var'][i]) % 6, int(round(S['rag'][i] * 4)))
        X = st[0] + xs[i]; Y = st[1] + ys[i]
        e = st[4]
        if xs[i] - e < 0 or xs[i] + e >= WS or ys[i] - e < 0 or ys[i] + e >= hb:
            m = (X >= 0) & (X < WS) & (Y >= 0) & (Y < hb)
            if not m.any(): continue
            X, Y, hh, uu = X[m], Y[m], st[2][m], st[3][m]
        else: hh, uu = st[2], st[3]
        I.append(Y * WS + X); O.append(np.full(len(X), i, np.int32)); Hh.append(hh); Uu.append(uu)
    if I:
        idx = np.concatenate(I); ID[idx] = np.concatenate(O); Hm[idx] = np.concatenate(Hh); Um[idx] = np.concatenate(Uu)
    return ID.reshape(hb, WS), Hm.reshape(hb, WS), Um.reshape(hb, WS)


# ═══════════════════ colores de referencia (espacio de pantalla, 0-1) ═══════════════════
SKY_STOPS_Y = np.array([0, 450, 760, 930, 1040, 1120, 1200], np.float64)


def sky_col(x, y, t):
    x = np.asarray(x, np.float64); y = np.asarray(y, np.float64); s = sun_s(t); LC = light(t)
    stops = np.array([[.088, .074, .176], [.112, .092, .212], [.150, .112, .255], [.30, .17, .33],
                      list(mix(np.array([.62, .30, .42]), np.array([.70, .42, .38]), s)),
                      list(mix(np.array([.93, .52, .50]), np.array([.98, .70, .42]), s)),
                      list(mix(np.array([1.0, .68, .56]), np.array([1.0, .85, .52]), s))])
    col = np.stack([np.interp(y, SKY_STOPS_Y, stops[:, c]) for c in range(3)], -1)
    sx, sy = sun_pos(t); d = np.hypot(x - sx, (y - sy) * 1.15)
    g = (.85 * np.exp(-(d / 125) ** 1.4) + .38 * np.exp(-d / 330)) * sst(830, 1010, y)
    return 1 - (1 - col) * (1 - np.clip(LC * g[..., None], 0, 1))


def hill_top(x): x = np.asarray(x, np.float64); return 1126 + 14 * np.sin(x / 150 + 1.3) + 9 * np.sin(x / 47 + .4)
def field_top(x): x = np.asarray(x, np.float64); return 1158 + 3 * np.sin(x / 90 + .7) + 2 * np.sin(x / 31)


def hill_col(x, y, t):
    LC = light(t); sx, sy = sun_pos(t)
    base = mix(sky_col(x, np.full_like(np.asarray(x, np.float64), 1150.), t), np.array([.30, .19, .32]), .55)
    dd = c01((np.asarray(y) - hill_top(x)) / 60)
    col = base * (1 - .25 * dd)[..., None]
    rim = .35 * np.exp(-np.abs(np.asarray(x) - sx) / 220) * np.exp(-np.maximum(np.asarray(y) - hill_top(x), 0) / 8)
    return col + LC * rim[..., None] * .6


def field_col(x, y, t):
    x = np.asarray(x, np.float64); y = np.asarray(y, np.float64); LC = light(t); sx, _ = sun_pos(t)
    d = c01((y - 1155) / 765)
    st = np.array([[.40, .27, .30], [.30, .24, .17], [.16, .15, .08], [.065, .072, .04]]); ys = np.array([0, .1, .38, 1.])
    col = np.stack([np.interp(d, ys, st[:, c]) for c in range(3)], -1)
    sheen = .38 * np.exp(-((x - sx) / 250) ** 2) * np.exp(-(y - 1155) / 85) + .07 * (1 - d)
    return col + LC * sheen[..., None]


# ═══════════════════ capas estáticas (geometría fija; color por cuadro) ═══════════════════
class Static:
    """Capa de pinceladas fijas: se rasteriza una vez; por cuadro solo se deforma (viento) o se traslada (paralaje)."""
    def __init__(self, S, y0, y1, relief, elev, confine=None):
        self.S, self.y0, self.y1, self.relief, self.elev = S, y0 * SS, y1 * SS, relief, elev
        self.ID, self.Hm, self.Um = raster(S, self.y0, self.y1)
        if confine is not None:                                                   # bordes limpios: nada por encima de la línea
            xx = (np.arange(WS) + .5) / SS; top = confine(xx) * SS
            rows = np.arange(self.y0, self.y1)[:, None]
            self.ID[rows < top[None, :]] = -1
            self.top = top; self.confine = confine
        else: self.top = None
        r = np.random.default_rng(len(S['x']) + y0)
        n = len(S['x']); self.vj = r.uniform(-.06, .06, n); self.hj = r.uniform(-.025, .025, (n, 3)); self.drag = r.uniform(.25, .75, n)
        self.vj2 = r.uniform(-.06, .06, n)

    def warped(self, fx=None, ox=0., oy=0.):
        """ID, h, u deformados: fx(xs, ys) → (dx, dy) en px 1× (en una rejilla gruesa), más la traslación (ox, oy)."""
        hb = self.y1 - self.y0; step = 16
        gy = np.arange(self.y0, self.y1 + step, step) / SS; gx = np.arange(0, WS + step, step) / SS
        GX, GY = np.meshgrid(gx, gy)
        if fx is not None: DX, DY = fx(GX, GY)
        else: DX, DY = np.zeros_like(GX), np.zeros_like(GY)
        DX = (DX + ox) * SS; DY = (DY + oy) * SS
        zy, zx = (hb + step) / DX.shape[0], (WS + step) / DX.shape[1]
        DXf = zoom(DX, (zy, zx), order=1)[:hb, :WS]; DYf = zoom(DY, (zy, zx), order=1)[:hb, :WS]
        sy = np.clip(np.rint(np.arange(hb)[:, None] - DYf).astype(np.int64), 0, hb - 1)
        sx = np.clip(np.rint(np.arange(WS)[None, :] - DXf).astype(np.int64), 0, WS - 1)
        flat = sy * WS + sx
        ID = self.ID.ravel()[flat]; Hm = self.Hm.ravel()[flat]; Um = self.Um.ravel()[flat]
        if self.top is not None:
            rows = np.arange(self.y0, self.y1)[:, None]
            top = self.confine((np.arange(WS) + .5) / SS - ox) * SS
            ID = np.where(rows < (top[None, :] + oy * SS), -1, ID)
        return ID, Hm, Um


def apply_layer(C, Hh, y0, ID, Hm, Um, c1, c2, drag, relief, elev):
    sub = C[y0:y0 + ID.shape[0]]; hsub = Hh[y0:y0 + ID.shape[0]]
    m = ID >= 0
    if not m.any(): return
    ids = ID[m]; w = (drag[ids] * sst(.42, 1., Um[m]))[:, None]
    sub[m] = (c1[ids] * (1 - w) + c2[ids] * w).astype(np.float32)
    hsub[m] = (elev + relief * Hm[m]).astype(np.float32)


def stroke_cols(L, S, f1, t):
    """Color principal y arrastrado de cada pincelada a partir de la función de referencia f(x, y, t)."""
    x, y, a, l = S['x'], S['y'], S['ang'], S['L']
    c1 = f1(x, y, t) * (1 + L.vj)[:, None] + L.hj
    c2 = f1(x + np.cos(a) * l * .7, y + np.sin(a) * l * .7, t) * (1 + L.vj2)[:, None] - L.hj * .5
    return np.clip(c1, 0, 1), np.clip(c2, 0, 1)


def build_sky():
    r = np.random.default_rng(101); S = Strokes(); cx, cy = 562, 1110
    def flow_ang(x, y):
        d = math.hypot(x - cx, y - cy); tang = math.atan2(y - cy, x - cx) + math.pi / 2
        w = math.exp(-d / 420) * (1 if y > 800 else .2)
        tang = (tang + math.pi / 2) % math.pi - math.pi / 2
        return (1 - w) * r.normal(0, .07) + w * tang
    for (lo, hi, sp, Wd) in [((150, 220), (0, 1180), 64, (58, 84)), ((80, 130), (0, 1180), 46, (30, 46)), ((50, 85), (820, 1180), 30, (18, 28))]:
        ys = np.arange(hi[0] - 20, hi[1] + 10, sp * .55)
        for y in ys:
            for x in np.arange(-50 + r.uniform(0, sp), W + 50, sp):
                xx, yy = x + r.uniform(-sp * .35, sp * .35), y + r.uniform(-sp * .3, sp * .3)
                if Wd[0] < 25 and math.hypot(xx - 562, yy - 1120) > 520 and r.uniform() < .6: continue
                S.push(xx, yy, r.uniform(*lo), r.uniform(*Wd), flow_ang(xx, yy), KNIFE, r.integers(0, 6), r.uniform(0, .5))
    return S.arr()


def build_clouds():
    r = np.random.default_rng(202); S = Strokes(); v = []
    for (cx, cy, ln, th) in [(170, 985, 430, 36), (835, 962, 380, 28), (470, 1068, 560, 24), (990, 1092, 280, 18), (40, 1105, 200, 14)]:
        for k in range(int(ln / 14)):
            u = r.uniform(-1, 1); x = cx + u * ln / 2; thk = th * (1 - u * u) ** .6
            y = cy + r.uniform(-.6, .6) * thk
            S.push(x, y, r.uniform(50, 120) * (1 - .4 * abs(u)), r.uniform(.5, .9) * max(thk, 8), r.normal(0, .05), KNIFE, r.integers(0, 6), r.uniform(.2, 1))
            v.append(c01((y - (cy - thk / 2)) / max(thk, 1)))
    A = S.arr(); A['v'] = np.array(v); o = np.argsort(A['v'], kind='stable')          # lo iluminado (abajo) va encima
    return {k: a[o] for k, a in A.items()}


def cloud_col_fn(A):
    def f(x, y, t):
        LC = light(t); sx, _ = sun_pos(t)
        body = mix(sky_col(x, y - 70, t), np.array([.27, .16, .31]), .55)
        vv = np.interp(np.asarray(y), np.asarray(A['y']), A['v']) if np.ndim(y) and len(np.atleast_1d(y)) != len(A['v']) else A['v']
        lit = (.9 * sst(.3, .95, vv) * (.4 + .6 * np.exp(-np.abs(np.asarray(x) - sx) / 360)))[..., None]
        return body * (1 - lit) + (LC * .95 + .05) * lit
    return f


def build_hills():
    r = np.random.default_rng(303); S = Strokes()
    for y in np.arange(1100, 1215, 11):
        for x in np.arange(-40 + r.uniform(0, 30), W + 40, 34):
            S.push(x + r.uniform(-10, 10), y + r.uniform(-4, 4), r.uniform(45, 90), r.uniform(14, 24), r.normal(0, .08), KNIFE, r.integers(0, 6), r.uniform(0, .6))
    return S.arr()


def build_field():
    """Campo: pinceladas de fondo y girasoles lejanos (de espaldas, mirando al sol, con el borde de pétalos encendido)."""
    r = np.random.default_rng(404); S = Strokes(); kind = []                       # kind: 0 base, 1 tallo/hoja, 2 disco, 3 pétalo
    for y in np.arange(1150, 1930, 1):
        pass
    y = 1150.
    while y < 1935:
        d = (y - 1150) / 770; L = 30 + 150 * d; Wd = 10 + 45 * d; sp = L * .55
        for x in np.arange(-60 + r.uniform(0, sp), W + 60, sp):
            S.push(x + r.uniform(-sp * .3, sp * .3), y + r.uniform(-Wd * .3, Wd * .3), L * r.uniform(.8, 1.2), Wd * r.uniform(.8, 1.2),
                   r.normal(0, .12) + (r.uniform(-.5, .5) if d > .3 else 0), KNIFE, r.integers(0, 6), r.uniform(0, 1)); kind.append(0)
        y += Wd * .55
    heads = []
    for _ in range(400):
        z = 1.75 + (9.5 - 1.75) * r.uniform(0, 1) ** 1.6
        yb = 1156 + 600 / z; x = r.uniform(-30, W + 30); rr = 50 / z
        heads.append((yb, x, rr))
    heads.sort()
    for yb, x, rr in heads:
        hy = yb - rr * 2.2
        for k in range(2):                                                         # tallo y hojas
            S.push(x + r.normal(0, rr * .1), yb - rr * (.6 + k * .9), rr * 1.3, max(rr * .22, 1.5), math.pi / 2 + r.normal(0, .15), KNIFE, r.integers(0, 6), .3); kind.append(1)
        for s_ in (-1, 1):
            S.push(x + s_ * rr * .7, yb - rr * 1.0, rr * 1.2, rr * .45, s_ * .5 + r.normal(0, .2), KNIFE, r.integers(0, 6), .5); kind.append(1)
        S.push(x, hy, rr * 2.0, rr * 1.7, r.normal(0, .3), DAB, r.integers(0, 6), 0); kind.append(2)
        npet = 9 if rr > 6 else 6
        for k in range(npet):
            a = TAU * k / npet + r.uniform(-.2, .2)
            S.push(x + math.cos(a) * rr * 1.0, hy + math.sin(a) * rr * .85, rr * .95, max(rr * .38, 1.5), a, KNIFE, r.integers(0, 6), 0); kind.append(3)
    A = S.arr(); A['k'] = np.array(kind); return A


def field_col_fn(A):
    k = A['k']
    def f(x, y, t):
        x = np.asarray(x); y = np.asarray(y); LC = light(t); sx, sy = sun_pos(t)
        base = field_col(x, y, t)
        bl = np.exp(-((x - sx) / 260) ** 2) * (1 - .6 * c01((y - 1200) / 400))
        stem = np.array([.10, .12, .05]) * (1 + .6 * (1 - c01((y - 1150) / 300)))[..., None] + LC * (.1 * bl)[..., None]
        disc = np.array([.21, .17, .07]) * (.75 + .5 * bl)[..., None] + mix(np.zeros(3), np.array([.25, .14, .16]), c01(1 - (y - 1150) / 160))
        pet = np.clip(np.array([.62, .40, .12]) * (.55 + .5 * bl)[..., None] + np.array([.45, .36, .10]) * (1.1 * bl)[..., None] + LC * (.08 + .15 * bl)[..., None], 0, 1)
        pet = mix(pet, np.array([.55, .38, .36]), .6 * c01(1 - (y - 1150) / 120))   # bruma en la lejanía
        return np.where((k == 0)[:, None], base, np.where((k == 1)[:, None], stem, np.where((k == 2)[:, None], disc, pet)))
    return f


# ═══════════════════ la silueta (pinceladas fijas ligadas a su esqueleto) ═══════════════════
FX0, FY0, PXM = 555.0, 1792.0, 340.0      # pies (px) y escala (px por metro)


def to_px(p): return np.array([FX0 + PXM * p[0], FY0 - PXM * p[1]])


def arm_open(t):
    a, b = EVENTOS['brazos_suben']; c, d = EVENTOS['brazos_bajan']
    if t < a: return 0.
    if t < b: return float(e_io((t - a) / (b - a)))
    if t < c: return 1.
    if t < d: return float(1 - e_io((t - c) / (d - c)))
    return 0.


def figure_shapes(t):
    """Formas (en px 1×) del cuerpo: lista de (nombre, polígono). Ella mira al sol (de espaldas a la cámara)."""
    e = arm_open(t); br = .004 * math.sin(TAU * 3 * t / DUR)
    tilt = .22 * e
    sh = [(-.175, 1.355 + br), (.175, 1.355 + br)]
    shapes = []
    def cap(A, B, ra, rb, k=14):
        A, B = np.array(A, float), np.array(B, float); d = B - A; L = np.linalg.norm(d) + 1e-9; ex = d / L; n = np.array([-ex[1], ex[0]])
        pts = []
        for i in range(k + 1):
            th = -math.pi / 2 + math.pi * i / k; pts.append(B + (ex * math.cos(th) + n * math.sin(th)) * rb)
        for i in range(k + 1):
            th = math.pi / 2 + math.pi * i / k; pts.append(A + (ex * math.cos(th) + n * math.sin(th)) * ra)
        return np.array([to_px(p) for p in pts])
    # falda y piernas (las tapan los girasoles; se dibujan igual)
    skirt = [(-.13, 1.0), (.13, 1.0), (.25, .35), (-.25, .35)]
    shapes.append(('falda', np.array([to_px(p) for p in skirt]), (0, .67), (0, 1.0)))
    torso = [(-.125, .99), (.125, .99), (.16, 1.25), (.19, 1.36 + br), (.1, 1.405 + br), (-.1, 1.405 + br), (-.19, 1.36 + br), (-.16, 1.25)]
    shapes.append(('torso', np.array([to_px(p) for p in torso]), (0, .99), (0, 1.40)))
    neck_b = np.array([0, 1.39 + br]); hd = np.array([math.sin(tilt) * .05, 1.55 + br])
    shapes.append(('cuello', cap(neck_b, hd - [0, .06], .048, .043), tuple(neck_b), tuple(hd)))
    for side in (-1, 1):
        S0 = np.array(sh[0 if side < 0 else 1])
        a0 = .18 + e * 1.95                                                        # ángulo desde la vertical hacia afuera
        el_a = .12 - .1 * e
        sway = .02 * math.sin(TAU * 2 * t / DUR + side)
        d1 = np.array([side * math.sin(a0 + sway), -math.cos(a0 + sway)]); E = S0 + d1 * .285
        d2 = np.array([side * math.sin(a0 + el_a + sway), -math.cos(a0 + el_a + sway)]); Wr = E + d2 * .265
        Hd = Wr + d2 * .085
        nm = 'izq' if side < 0 else 'der'
        shapes.append(('brazo_' + nm, cap(S0, E, .052, .044), tuple(S0), tuple(E)))
        shapes.append(('antebrazo_' + nm, cap(E, Wr, .042, .032), tuple(E), tuple(Wr)))
        shapes.append(('mano_' + nm, cap(Wr, Hd, .035, .03), tuple(Wr), tuple(Hd)))
    w = .035 + .03 * float(gust(FX0, t)) + .012 * math.sin(TAU * 6 * t / DUR)
    pelo = [hd + p for p in [(-.112, .03), (-.12, -.08), (-.128, -.19), (-.07 + w * .3, -.245), (.02 + w, -.26), (.1 + w * 1.4, -.22),
                             (.135 + w * .8, -.12), (.11, -.02), (.08, .06)]]
    shapes.append(('pelo', np.array([to_px(p) for p in pelo]), tuple(hd + [0, .04]), tuple(hd + [w * .6, -.24])))
    head = [to_px(hd + .108 * np.array([math.cos(a) * .92, math.sin(a)])) for a in np.linspace(0, TAU, 40, endpoint=False)]
    shapes.append(('cabeza', np.array(head), tuple(hd - [0, .1]), tuple(hd + [0, .1])))
    return shapes, hd


def hair_strands(t, hd):
    """Pelo suelto que el viento lleva hacia la derecha: mechones como cadenas de puntos (fijos por semilla)."""
    r = np.random.default_rng(55); out = []
    for k in range(16):
        a = math.pi * (.15 + .7 * k / 15)                                          # salen de la nuca y los lados
        base = hd + np.array([math.cos(a) * .085 * (1 if k % 2 else -1) * .9, -.02 - .05 * r.uniform()])
        ln = r.uniform(.22, .38); ph = r.uniform(0, TAU); pts = []
        for j in range(9):
            s = j / 8; g = float(gust(FX0, t))
            wav = .03 * s * math.sin(TAU * 6 * t / DUR + ph + s * 4) + .05 * s * s * (1 + .5 * g)
            pts.append(base + np.array([wav + .06 * s * s, -ln * s * (1 - .25 * s)]))
        out.append((np.array([to_px(p) for p in pts]), r.uniform(.012, .022) * PXM))
    return out


class Figure:
    def __init__(self):
        r = np.random.default_rng(66); self.local = {}
        shapes, _ = figure_shapes(0.)
        for nm, poly, A, B in shapes:
            n = 90 if nm in ('torso', 'falda') else 26
            self.local[nm] = (r.uniform(0, 1, n), r.uniform(-.85, .85, n), r.uniform(.7, 1.2, n), r.normal(0, .18, n), r.integers(0, 6, n))
        self.hair = [(r.uniform(.8, 1.2, 8), r.integers(0, 6, 8)) for _ in range(16)]

    def layer(self, t, ox):
        shapes, hd = figure_shapes(t); hair = hair_strands(t, hd)
        img = Image.new('L', (WS, HS), 0); dr = ImageDraw.Draw(img)
        for nm, poly, A, B in shapes:
            dr.polygon([((x + ox) * SS, y * SS) for x, y in poly], fill=255)
        for pts, wid in hair:
            P = [((x + ox) * SS, y * SS) for x, y in pts]
            for j in range(len(P) - 1):
                dr.line([P[j], P[j + 1]], fill=255, width=max(1, int(wid * SS * (1 - .7 * j / 8))))
        mask = np.asarray(img) > 127
        S = Strokes()
        for nm, poly, A, B in shapes:
            A, B = to_px(np.array(A)), to_px(np.array(B)); d = B - A; L = np.linalg.norm(d) + 1e-9; ex = d / L; nn = np.array([-ex[1], ex[0]])
            half = (poly @ nn - A @ nn); hw = max(abs(half.max()), abs(half.min()))
            s_, v_, lr, aj, var = self.local[nm]; ang0 = math.atan2(ex[1], ex[0])
            for i in range(len(s_)):
                p = A + ex * (s_[i] * L) + nn * (v_[i] * hw)
                S.push(p[0] + ox, p[1], max(L * .35, 14) * lr[i], max(hw * .5, 6) * lr[i], ang0 + aj[i], KNIFE, var[i], .2)
        for (pts, wid), (lr, var) in zip(hair, self.hair):
            for j in range(len(pts) - 1):
                d = pts[j + 1] - pts[j]
                S.push((pts[j][0] + pts[j + 1][0]) / 2 + ox, (pts[j][1] + pts[j + 1][1]) / 2, np.linalg.norm(d) * 1.6 * lr[j], wid * 1.2, math.atan2(d[1], d[0]), KNIFE, var[j], .4)
        A = S.arr(); ys = np.nonzero(mask.any(1))[0]; y0, y1 = (ys[0] - 4, ys[-1] + 5) if len(ys) else (0, 1)
        ID, Hm, Um = raster(A, y0, y1)
        msub = mask[y0:y1]; ID[~msub] = -1
        return A, ID, Hm, Um, y0, msub


# ═══════════════════ primer plano: girasoles grandes y hojas que se mecen ═══════════════════
PLANTS = [  # base x, cabeza (x, y), radio, fase
    (110, 165, 1432, 118, .0), (965, 930, 1352, 98, 1.7), (372, 392, 1590, 86, 3.1), (772, 742, 1612, 92, 4.4), (1075, 1068, 1712, 72, 2.2),
]


class Foreground:
    def __init__(self):
        r = np.random.default_rng(77); self.parts = []                                # (planta, x, y, L, Wd, ang, kind, var, rag, tipo)
        # tipo: 0 hoja oscura, 1 hoja con borde encendido, 2 dorso de cabeza, 3 pétalo a contraluz, 4 tallo
        for pi, (bx, hxp, hyp, rr, ph) in enumerate(PLANTS):
            for j in range(14):
                s = j / 13; x = bx + (hxp - bx) * s; y = 1990 + (hyp + rr * .6 - 1990) * s
                self.parts.append((pi, x, y, 60, rr * .2, math.atan2(hyp - 1990, hxp - bx), KNIFE, j, .2, 4))
            for lf in range(3):                                                      # hojas en corazón
                s = .3 + .22 * lf; side = 1 if lf % 2 else -1
                lx = bx + (hxp - bx) * s + side * rr * .9; ly = 1990 + (hyp - 1990) * s
                for k in range(7):
                    a = side * (.4 + .9 * k / 6) - math.pi / 2 * 0 + r.normal(0, .1)
                    self.parts.append((pi, lx + side * rr * .25 * math.cos(a), ly + rr * .2 * math.sin(a), rr * .8, rr * .32, (math.pi if side < 0 else 0) + a * .5, KNIFE, k, .4, 1 if k < 2 else 0))
            for k in range(14):                                                      # dorso de la cabeza (sépalos)
                a = TAU * k / 14 + r.uniform(-.1, .1)
                self.parts.append((pi, hxp + math.cos(a) * rr * .45, hyp + math.sin(a) * rr * .38, rr * .7, rr * .3, a, KNIFE, k, .3, 2))
            self.parts.append((pi, hxp, hyp, rr * 1.15, rr * .95, 0., DAB, 1, 0, 2))
            for k in range(26):                                                      # pétalos encendidos al borde
                a = TAU * k / 26 + r.uniform(-.06, .06)
                self.parts.append((pi, hxp + math.cos(a) * rr * .98, hyp + math.sin(a) * rr * .84, rr * .62, rr * .2, a, KNIFE, k, .1, 3))
        for cl in range(16):                                                         # matas de hojas: la banda de abajo
            bx = -40 + cl * 76 + r.uniform(-20, 20); top = r.uniform(1585, 1700) if 430 < bx < 700 else r.uniform(1640, 1800)
            pi = len(PLANTS) + cl
            for k in range(10):
                x = bx + r.uniform(-60, 60); y = r.uniform(top, 1960); a = -math.pi / 2 + r.normal(0, .6)
                self.parts.append((pi, x, y, r.uniform(90, 190), r.uniform(36, 64), a, KNIFE, k, .5, 1 if y < top + 60 else 0))
        P = np.array([p[:6] + p[6:9] + (p[9],) for p in self.parts], dtype=object)
        self.pi = np.array([p[0] for p in self.parts]); self.x = np.array([p[1] for p in self.parts], float); self.y = np.array([p[2] for p in self.parts], float)
        self.L = np.array([p[3] for p in self.parts], float); self.Wd = np.array([p[4] for p in self.parts], float); self.ang = np.array([p[5] for p in self.parts], float)
        self.kind = np.array([p[6] for p in self.parts]); self.var = np.array([p[7] for p in self.parts]); self.rag = np.array([p[8] for p in self.parts], float)
        self.typ = np.array([p[9] for p in self.parts])
        npl = len(PLANTS) + 16
        self.base = np.array([(p[0], 1995.) for p in PLANTS] + [(-40 + c * 76, 1995.) for c in range(16)])
        self.ph = r.uniform(0, TAU, npl); self.amp = np.r_[[.035] * len(PLANTS), r.uniform(.03, .06, 16)]
        rng2 = np.random.default_rng(78); n = len(self.x)
        self.vj = rng2.uniform(-.07, .07, n); self.drag = rng2.uniform(.2, .7, n)

    def state(self, t, ox):
        bx, by = self.base[self.pi, 0], self.base[self.pi, 1]
        g = gust(bx, t)
        a = self.amp[self.pi] * (.55 * np.sin(TAU * 1 * t / DUR + self.ph[self.pi]) + .45 * g)
        dx, dy = self.x - bx, self.y - by; ca, sa = np.cos(a), np.sin(a)
        x = bx + dx * ca - dy * sa + ox; y = by + dx * sa + dy * ca
        return {'x': x, 'y': y, 'L': self.L, 'Wd': self.Wd, 'ang': self.ang + a, 'kind': self.kind, 'var': self.var, 'rag': self.rag}

    def colors(self, S, t):
        LC = light(t); sx, sy = sun_pos(t); x, y = S['x'], S['y']; typ = self.typ
        bl = np.exp(-np.hypot(x - sx, y - sy) / 520)
        dark = np.array([.055, .075, .035]) * (1 + self.vj)[:, None]
        rim = np.clip(np.array([.17, .19, .07]) * (.6 + 1.2 * bl)[:, None] + LC * (.08 * bl)[:, None], 0, 1)
        back = np.array([.13, .14, .06]) * (1 + self.vj)[:, None] + LC * (.06 * bl)[:, None]
        pet = np.clip(np.array([1., .70, .16]) * (.55 + .7 * bl)[:, None] + LC * .18, 0, 1)
        stem = np.array([.08, .10, .04]) * (1 + self.vj)[:, None]
        c1 = np.select([(typ == 0)[:, None], (typ == 1)[:, None], (typ == 2)[:, None], (typ == 3)[:, None]], [dark, rim, back, pet], stem)
        c2 = np.select([(typ == 0)[:, None], (typ == 1)[:, None], (typ == 2)[:, None], (typ == 3)[:, None]], [dark * 1.4, dark * 1.6, back * .7, pet * .85 + .1], stem * 1.3)
        return np.clip(c1, 0, 1), np.clip(c2, 0, 1), self.drag


# ═══════════════════ partículas: polen y motas de luz, pájaros, el sol ═══════════════════
class Motes:
    def __init__(self, n=190):
        r = np.random.default_rng(88); self.n = n
        self.x0 = np.clip(r.normal(562, 280, n), -20, W + 20); self.y0 = r.uniform(960, 1780, n)
        self.ax = r.uniform(12, 60, n); self.ay = r.uniform(10, 45, n); self.mx = r.integers(1, 4, n); self.my = r.integers(1, 4, n)
        self.px = r.uniform(0, TAU, n); self.py = r.uniform(0, TAU, n); self.r = r.uniform(1.6, 4.2, n) * np.where(r.uniform(0, 1, n) < .12, 2.2, 1)
        self.tw = r.integers(2, 7, n); self.pt = r.uniform(0, TAU, n); self.var = r.integers(0, 6, n)

    def state(self, t, ox):
        g = gust(self.x0, t)
        x = self.x0 + self.ax * np.sin(TAU * self.mx * t / DUR + self.px) + 14 * g + ox * (.6 + .6 * (self.y0 - 960) / 820)
        y = self.y0 + self.ay * np.sin(TAU * self.my * t / DUR + self.py)
        S = {'x': x, 'y': y, 'L': self.r * 2, 'Wd': self.r * 1.6, 'ang': self.px, 'kind': np.full(self.n, DAB), 'var': self.var, 'rag': np.zeros(self.n)}
        LC = light(t); sx, sy = sun_pos(t); d = np.hypot(x - sx, y - sy)
        b = (.6 + .4 * np.exp(-d / 300)) * (.75 + .25 * np.sin(TAU * self.tw * t / DUR + self.pt))
        c = np.clip(np.array([1., .86, .52])[None] * b[:, None] + LC * (.35 * b)[:, None], 0, 1)
        bg = mix(np.array([.25, .2, .1]), np.zeros(3), np.zeros(self.n))
        return S, c, c * .9, np.full(self.n, .3)


def birds(t, ox):
    S = Strokes(); r = np.random.default_rng(99)
    for i in range(5):
        o = i * .035 + r.uniform(0, .01); x = -90 + (W + 180) * ((t / DUR + .23 + o) % 1.0) + ox * .3
        y = 985 + 26 * math.sin(i * 1.9) + 6 * math.sin(TAU * 2 * t / DUR + i); fl = math.sin(TAU * 32 * t / DUR + i * 1.3)
        sz = 15 - i * .8
        for s in (-1, 1):
            a = (math.pi if s < 0 else 0) - s * (.35 + .45 * fl)
            S.push(x + s * sz * .45 * math.cos(.35 + .45 * fl), y - sz * .45 * math.sin(.35 + .45 * fl), sz, 3.4, a, KNIFE, i, 0)
    A = S.arr(); n = len(A['x']); c = np.tile([.13, .085, .15], (n, 1))
    return A, c, c, np.zeros(n)


def sun_strokes(t, ox):
    r = np.random.default_rng(111); S = Strokes(); sx, sy = sun_pos(t); kk = []
    for k in range(30):
        rr = 54 * math.sqrt(r.uniform(.05, 1)); a = r.uniform(0, TAU)
        S.push(sx + ox + rr * math.cos(a), sy + rr * math.sin(a), r.uniform(26, 46), r.uniform(12, 20), a + math.pi / 2, KNIFE, k, 0); kk.append(rr / 54)
    for k in range(10):
        S.push(sx + ox + r.normal(0, 12), sy + r.normal(0, 12), r.uniform(26, 40), r.uniform(22, 32), r.uniform(0, TAU), DAB, k, 0); kk.append(0.)
    A = S.arr(); kk = np.array(kk); LC = light(t)
    c = np.clip(np.array([1., .97, .86])[None] * (1 - .25 * kk[:, None]) + LC * (.25 * kk)[:, None], 0, 1)
    return A, c, np.clip(c * .95 + LC * .05, 0, 1), np.full(len(kk), .4)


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
    y = SAFE_TOP + 66; x = MARGIN_L; tr = .16 * T['gancho_px']
    for ch in CFG['GANCHO'].upper():
        db.text((x, y), ch, font=f_hook, fill=255, anchor='ls'); x += f_hook.getlength(ch) + tr
    items.append(((MARGIN_L, y - int(T['gancho_px'] * .75), int(x - tr), y + 4), 'gancho'))
    lh = int(T['frase_px'] * 1.13); y += 36 + lh
    for ln in lines:
        x = MARGIN_L
        for w in ln.split(' '):
            core = ''.join(c for c in w.lower() if c.isalpha())
            d = da if (kw and core == kw) else db
            d.text((x, y), w, font=f_ph, fill=255, anchor='ls')
            items.append((d.textbbox((x, y), w, font=f_ph, anchor='ls'), f'frase:{w}'))
            x += f_ph.getlength(w + ' ')
        y += lh
    y += int(T['firma_px'] * .25) - int(lh * .3)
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


def ero(m, r): return minimum_filter(m, size=2 * r + 1)
def dil(m, r): return maximum_filter(m, size=2 * r + 1)


# ═══════════════════ la película ═══════════════════
class Film:
    def __init__(self):
        self.tb, self.ta, self.items, self.lines = layout_text(); self.tmask = np.maximum(self.tb, self.ta)
        self.cream, self.gold = hx(CFG['colores']['texto']), hx(CFG['colores']['acento'])
        yy, xx = np.mgrid[0:H, 0:W]; self.tx = xx.astype(np.float32); self.ty = yy.astype(np.float32)
        S = build_sky(); self.sky = Static(S, 0, 1190, .8, 0.)
        A = build_clouds(); self.clouds = Static(A, 900, 1130, 1.0, .15); self.cloud_f = cloud_col_fn(A)
        self.hills = Static(build_hills(), 1085, 1230, .9, .25, confine=hill_top)
        A = build_field(); self.field = Static(A, 1140, 1920, 1.0, .3, confine=field_top); self.field_f = field_col_fn(A)
        _ST.clear()
        self.fig = Figure(); self.fg = Foreground(); self.motes = Motes()

    def under(self, t):
        """Capa de fondo fina (la referencia muy suave): el lienzo nunca asoma entre pinceladas."""
        f = 8; gy, gx = np.mgrid[0:HS // f, 0:WS // f]; x = (gx + .5) * f / SS; y = (gy + .5) * f / SS
        col = np.where((y < hill_top(x))[..., None], sky_col(x, y, t), np.where((y < field_top(x))[..., None], hill_col(x, y, t), field_col(x, y, t)))
        return zoom(col.astype(np.float32), (f, f, 1), order=1)

    def frame(self, phi, n=0):
        t = phi * DUR; cm = cam(t); LC = light(t); sx, sy = sun_pos(t)
        C = self.under(t); Hh = np.zeros((HS, WS), np.float32)
        # cielo: las pinceladas ondulan despacio
        def skyw(X, Y):
            return (4.0 * np.sin(TAU * (Y / 260 + 2 * t / DUR)) + 2.5 * np.sin(TAU * (X / 420 - Y / 700 + t / DUR) + 1),
                    2.2 * np.sin(TAU * (X / 330 + 3 * t / DUR) + .5))
        L = self.sky; ID, Hm, Um = L.warped(skyw, ox=2 * cm)
        c1, c2 = stroke_cols(L, L.S, sky_col, t); apply_layer(C, Hh, L.y0, ID, Hm, Um, c1, c2, L.drag, L.relief, L.elev)
        A, c1, c2, dg = sun_strokes(t, 3 * cm); ID, Hm, Um = raster(A, 0, HS); apply_layer(C, Hh, 0, ID, Hm, Um, c1, c2, dg, 1.2, .25)
        L = self.clouds; ID, Hm, Um = L.warped(lambda X, Y: (1.5 * np.sin(TAU * (X / 300 + t / DUR)), 0 * X), ox=5 * cm)
        c1, c2 = stroke_cols(L, L.S, self.cloud_f, t); apply_layer(C, Hh, L.y0, ID, Hm, Um, c1, c2, L.drag, L.relief, L.elev)
        A, c1, c2, dg = birds(t, 4 * cm); ID, Hm, Um = raster(A, 1800, 2400); apply_layer(C, Hh, 1800, ID, Hm, Um, c1, c2, dg, .8, .15)
        L = self.hills; ID, Hm, Um = L.warped(None, ox=7 * cm)
        c1, c2 = stroke_cols(L, L.S, hill_col, t); apply_layer(C, Hh, L.y0, ID, Hm, Um, c1, c2, L.drag, L.relief, L.elev)
        # campo: la onda de viento cruza los girasoles
        def fieldw(X, Y):
            a = 1.2 + 9 * c01((Y - 1150) / 600)
            return a * gust(X, t) + 1.5 * np.sin(TAU * (X / 90 + 2 * t / DUR)) * c01((Y - 1150) / 400), .25 * a * np.abs(gust(X, t))
        L = self.field; ID, Hm, Um = L.warped(fieldw, ox=11 * cm)
        c1, c2 = stroke_cols(L, L.S, self.field_f, t); apply_layer(C, Hh, L.y0, ID, Hm, Um, c1, c2, L.drag, L.relief, L.elev)
        # la silueta: base oscura, pinceladas dentro de su contorno, borde encendido a contraluz
        A, ID, Hm, Um, y0, msk = self.fig.layer(t, 15 * cm)
        sub = C[y0:y0 + msk.shape[0]]; hs = Hh[y0:y0 + msk.shape[0]]
        sub[msk] = np.array([.10, .072, .115], np.float32); hs[msk] = .45
        r = np.random.default_rng(3); nfs = len(A['x'])
        fc1 = np.clip(np.array([.105, .075, .12]) * (1 + r.uniform(-.25, .35, nfs))[:, None], 0, 1)
        apply_layer(C, Hh, y0, ID, Hm, Um, fc1, fc1 * .8, np.full(nfs, .5), .8, .45)
        rim = msk & ~ero(msk, 2 * SS)
        yy, xx = np.nonzero(rim); dd = np.hypot(xx / SS - sx, (yy + y0) / SS - sy)
        k = (.45 + .55 * np.exp(-dd / 280)).astype(np.float32)[:, None]
        sub[yy, xx] = sub[yy, xx] * (1 - k) + np.clip(LC * 1.05 + .05, 0, 1).astype(np.float32) * k
        # primer plano
        S = self.fg.state(t, 26 * cm); c1, c2, dg = self.fg.colors(S, t); ID, Hm, Um = raster(S, 2300, HS); apply_layer(C, Hh, 2300, ID, Hm, Um, c1, c2, dg, 1.3, .6)
        S, c1, c2, dg = self.motes.state(t, 20 * cm); ID, Hm, Um = raster(S, 1800, HS); apply_layer(C, Hh, 1800, ID, Hm, Um, c1, c2, dg, .6, .7)
        # luz rasante desde el sol sobre el relieve de la pintura (más rasante en el cenit)
        img = self.light(C, Hh, t)
        img = img.reshape(H, SS, W, SS, 3).mean((1, 3))
        return self.text(img, t)

    def light(self, C, Hh, t):
        sx, sy = sun_pos(t); s = sun_s(t)
        Hs = gaussian_filter(Hh, .7) * 2.2
        gx = sobel(Hs, 1) / 8; gy = sobel(Hs, 0) / 8
        nz = 1 / np.sqrt(gx * gx + gy * gy + 1); nx, ny = -gx * nz, -gy * nz
        yy = np.arange(HS, dtype=np.float32)[:, None] / SS; xx = np.arange(WS, dtype=np.float32)[None, :] / SS
        lx = sx - xx; ly = sy - yy; ln = np.sqrt(lx * lx + ly * ly) + 1e-3
        lz = .62 - .24 * s; lxy = math.sqrt(1 - lz * lz)
        lx, ly = lx / ln * lxy, ly / ln * lxy
        diff = nx * lx + ny * ly + nz * lz
        shade = np.clip(1 + .75 * (diff - lz), .62, 1.38)
        hxv, hyv, hzv = lx, ly, lz + 1; hn = np.sqrt(hxv * hxv + hyv * hyv + hzv * hzv)
        spec = np.maximum(0, (nx * hxv + ny * hyv + nz * hzv) / hn) ** 40 * (.10 + .12 * s)
        top = c01((yy - 700) / 300) * .7 + .3                                      # cielo del texto: relieve más calmo
        shade = 1 + (shade - 1) * top
        LC = light(t).astype(np.float32)
        out = C * shade[..., None] + (spec * top)[..., None] * LC
        return np.clip(out, 0, 1).astype(np.float32)

    def text(self, img, t):
        LC = light(t); tc = np.clip(self.cream * .9 + LC * .1, 0, 1); gc = np.clip(self.gold * .92 + LC * .08, 0, 1)
        a, b = EVENTOS['brillo_letras']; g = np.zeros((H, W), np.float32)
        if a < t < b:                                                              # un brillo rasante cruza las letras
            u = (t - a) / (b - a); pos = -200 + 1500 * u
            g = (np.exp(-((self.tx + .45 * self.ty - 400 * .45 - pos) / 70) ** 2) * math.sin(math.pi * u)).astype(np.float32)
        tcol = tc[None, None] * (1 - .55 * g[..., None]) + .55 * g[..., None]
        gcol = gc[None, None] * (1 - .45 * g[..., None]) + np.array([1., .93, .75]) * .45 * g[..., None]
        sh = gaussian_filter(self.tmask, 2.2)[..., None] * .35                    # sombra suave: la letra se asienta sobre la pintura
        img = img * (1 - sh)
        img = img * (1 - self.tb[..., None]) + tcol * self.tb[..., None]
        img = img * (1 - self.ta[..., None]) + gcol * self.ta[..., None]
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
