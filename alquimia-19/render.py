#!/usr/bin/env python3
"""Alquimia Visual — renderizador en estilo One-line Drawing (una sola línea que no se levanta), en versión nocturna:
la línea es de luz dorada sobre un cielo de estrellas con aurora.

Lee config.json y:
  * valida las reglas de ALQUIMIA.md (palabras, líneas, tamaño, zona segura, contraste ≥ 7:1 en cada cuadro);
  * METAFORA "sendero-de-una-linea" (protagonista: el camino, sin persona; ALQUIMIA.md §9): un punto de luz se
    enciende abajo; aparecen huellas una a una y la línea traza el sendero detrás de ellas hasta el horizonte; sin
    levantarse, la misma línea dibuja la cresta de las montañas; las huellas se deshacen en polvo de luz, la línea se
    recoge sobre sí misma hasta ser un punto, el punto sube y se vuelve estrella, y abajo se enciende otro;
  * capas con profundidad y paralaje (la cámara se mece): cielo con estrellas y aurora, montañas, suelo y sendero,
    hierbas y motas de luz del primer plano, niebla en el horizonte; la luz de la aurora cambia de color en el ciclo;
  * todo es cíclico: φ = (n mod (N-1)) / (N-1); el último cuadro es, bit a bit, el primero;
  * codifica en H.264 (-qp 14) y guarda la miniatura PNG del cuadro 0.
EVENTOS y nib() dan los tiempos y la punta de la línea: efectos.py los lee de aquí.
"""
import argparse, hashlib, json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, minimum_filter, maximum_filter, zoom

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
W, H, FPS, DUR = CFG['ANCHO'], CFG['ALTO'], CFG['FPS'], CFG['DURACION_S']
N = int(round(FPS * DUR))
SS = 2
BUILD = os.path.join(HERE, 'build'); os.makedirs(BUILD, exist_ok=True)
SAFE_TOP, SAFE_BOTTOM, SAFE_RIGHT = round(.12 * H), round(.80 * H), round(.85 * W)
TAU = 2 * math.pi
FONTS = os.path.join(HERE, 'fonts')
F_HAND, F_CAPS = os.path.join(FONTS, 'Caveat-VF.ttf'), os.path.join(FONTS, 'Cinzel-VF.ttf')
MARGIN_L = 92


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


# ═══════════════════ geometría: suelo en perspectiva ═══════════════════
HZ = 1190.0                       # horizonte (y)
VPX = 560.0                       # punto de fuga (x)
FOC = 730.0                       # y = HZ + FOC / z (z = 1 → borde inferior)
SWAY = .10                        # la cámara se mece: camX(t) = SWAY · sen(2πt/T)


def camx(t): return SWAY * math.sin(TAU * t / DUR) + .02 * math.sin(TAU * 2 * t / DUR + .7)


def proj(X, Z, t):
    return VPX + (np.asarray(X) - camx(t)) * FOC / np.asarray(Z), HZ + FOC / np.asarray(Z)


# el sendero: u ∈ [0, 1] de cerca (abajo) al horizonte (a la izquierda)
Z0, Z1 = 1.12, 26.0
def path_world(u):
    u = np.asarray(u, np.float64); z = Z0 * (Z1 / Z0) ** u
    X = .30 * np.sin(TAU * .95 * u + .4) * (1 - u) ** .5 - 13.5 * u ** 3.2 + .05
    return X, z


# huellas: alternadas a ambos lados del sendero
N_STEPS = 14
STEP_U = [.012 + .52 * (k / (N_STEPS - 1)) ** 1.25 for k in range(N_STEPS)]


# ═══════════════════ calendario ═══════════════════
# El relato corre en τ ∈ [0, 12): el punto se enciende en τ = 0. El cuadro 0 es τ0 (el dibujo completo: mejor miniatura).
TAU0 = 8.3
def tau_of(t): return (t + TAU0) % DUR
def t_of(tau): return round((tau - TAU0) % DUR, 3)


STEP_TAU = [.75 + k * .36 for k in range(N_STEPS)]          # aparece cada huella
LAG = .30                                                    # la línea llega a cada huella 0,3 s después
HORIZON_TAU = 6.30                                           # la línea llega al horizonte
RIDGE_TAU = (6.30, 8.45)                                     # la misma línea dibuja la cresta
DUST_TAU = [8.75 + k * .13 for k in range(N_STEPS)]          # cada huella se deshace en polvo de luz
SHRINK_TAU = (9.55, 11.15)                                   # la línea se recoge hasta ser un punto
STAR_TAU = (11.15, 12.0)                                     # el punto sube y se vuelve estrella
IGNITE_TAU = (11.35, 12.0)                                   # abajo se enciende el punto nuevo (llega a pleno en τ = 0,3)

EVENTOS = {
    'brillo_letras': [0.3, 1.6],                             # un brillo de aurora recorre las letras (legibles desde el cuadro 0)
    'huellas': [t_of(x) for x in STEP_TAU],
    'polvo': [t_of(x) for x in DUST_TAU],
    'cresta': [t_of(x) for x in RIDGE_TAU],
    'recoge': [t_of(x) for x in SHRINK_TAU],
    'estrella': t_of(STAR_TAU[0]),
    'enciende': t_of(IGNITE_TAU[0]),
}

AUR = [np.array([.22, 1.0, .72]), np.array([.55, .42, 1.0]), np.array([1.0, .46, .66])]   # verde azulado → violeta → rosa
def aurora_col(t):
    p = (t % DUR) / DUR * 3; i = int(p) % 3; u = p - int(p); u = u * u * (3 - 2 * u)
    return AUR[i] * (1 - u) + AUR[(i + 1) % 3] * u


GOLD = hx(CFG['colores']['linea'])


# ═══════════════════ la línea ═══════════════════
def ridge_screen():
    """La cresta de las montañas (en pantalla, plano medio), de izquierda a derecha, que nace donde acaba el sendero."""
    X, z = path_world(1.0); x0, y0 = proj(X, z, 0.)
    knots = [(float(x0), float(y0)), (x0 + 30, y0 - 26), (x0 + 70, y0 - 95), (x0 + 105, y0 - 60), (x0 + 150, y0 - 118),
             (x0 + 230, y0 - 40), (x0 + 300, y0 - 70), (x0 + 360, y0 - 22), (x0 + 430, y0 - 135), (x0 + 480, y0 - 190),
             (x0 + 520, y0 - 150), (x0 + 560, y0 - 175), (x0 + 640, y0 - 70), (x0 + 700, y0 - 105), (x0 + 760, y0 - 40),
             (x0 + 820, y0 - 60), (x0 + 860, y0 - 26)]
    k = np.array(knots, np.float64)
    seg = np.hypot(*np.diff(k, axis=0).T); s = np.concatenate([[0], np.cumsum(seg)])
    ss_ = np.linspace(0, s[-1], 900); pts = np.stack([np.interp(ss_, s, k[:, 0]), np.interp(ss_, s, k[:, 1])], 1)
    r = np.random.default_rng(4); jag = gaussian_filter(r.standard_normal(len(pts)), 3) * 2.2
    pts[:, 1] += jag * np.sin(np.linspace(0, np.pi, len(pts)))
    return pts


RIDGE = ridge_screen()
U_PATH = np.linspace(0, 1, 1400) ** 1.0


def line_points(t):
    """Todos los puntos de la línea (sendero + cresta) en pantalla, con su ancho base."""
    X, z = path_world(U_PATH); x, y = proj(X, z, t)
    w_path = 2.4 + 5.4 / np.sqrt(z)
    xe, ye = x[-1], y[-1]
    R = RIDGE.copy(); R[:, 0] += xe - RIDGE[0, 0]; R[:, 1] += ye - RIDGE[0, 1]
    pts = np.concatenate([np.stack([x, y], 1), R[1:]]); w = np.concatenate([w_path, np.full(len(R) - 1, 2.6)])
    return pts, w


def _arc(pts): return np.concatenate([[0], np.cumsum(np.hypot(*np.diff(pts, axis=0).T))])


_P0, _ = line_points(0.)
NP_PATH = len(U_PATH)
NP = len(_P0)


def step_index(k):
    return int(np.searchsorted(U_PATH, STEP_U[k]))


def head_index(tau):
    """Índice (fraccionario) de la punta de la línea en el tiempo del relato."""
    keys = [(0.0, 0.), (.75, 0.)] + [(STEP_TAU[k] + LAG, step_index(k)) for k in range(N_STEPS)] + \
           [(HORIZON_TAU, NP_PATH - 1), (RIDGE_TAU[1], NP - 1), (12.0, NP - 1)]
    ts = np.array([k[0] for k in keys]); ix = np.array([k[1] for k in keys], float)
    return float(np.interp(tau, ts, ix))


def tail_index(tau):
    if tau < SHRINK_TAU[0]: return 0.
    u = sss(*SHRINK_TAU, tau); return u * (NP - 1)


def nib(t):
    """Punta de la línea para el sonido del trazo: (x, y, velocidad px/s, dibujando)."""
    tau = tau_of(t); d = 1 / FPS
    p, _ = line_points(t); s = _arc(p)
    def at(tt):
        hi = head_index(tt); i = int(hi); f = hi - i; j = min(i + 1, NP - 1)
        return s[i] * (1 - f) + s[j] * f, p[i] * (1 - f) + p[j] * f
    s1, q = at(tau); s0, _ = at(max(tau - d, 0))
    v = (s1 - s0) / d if tau > d else 0.
    drawing = .75 < tau < RIDGE_TAU[1]
    return float(q[0]), float(q[1]), float(v), drawing


# ═══════════════════ huellas ═══════════════════
def foot_outline(side):
    """Contorno de una huella (planta + dedos), en coordenadas locales (a lo largo, a lo ancho), unidades del mundo."""
    a = np.linspace(0, TAU, 80, endpoint=False)
    L, Wd = .18, .068
    x = L / 2 * np.cos(a); y = Wd / 2 * np.sin(a) * (1 + .30 * np.cos(a)) * (1 - .22 * np.sin(a) * side * (1 - np.cos(a)) / 2)
    sole = np.stack([x, y], 1)
    toes = []
    for k, (off, r) in enumerate([(.0, .016), (.022, .012), (.040, .011), (.056, .010)]):
        toes.append(np.array([L / 2 + .022 - k * .004, (-.024 + off) * side, r]))
    return sole, toes


SOLE_L, TOES_L = foot_outline(1)
SOLE_R, TOES_R = foot_outline(-1)


def foot_screen(k, t):
    u = STEP_U[k]; X, z = path_world(u); X2, z2 = path_world(u + .004)
    side = 1 if k % 2 else -1
    tx, tz = X2 - X, z2 - z; n = math.hypot(tx, tz); tx, tz = tx / n, tz / n
    nx, nz = tz, -tx
    sole, toes = (SOLE_L, TOES_L) if side > 0 else (SOLE_R, TOES_R)
    off = .085 * side
    cx, cz = X + nx * off, z + nz * off
    wx = cx + sole[:, 0] * tx + sole[:, 1] * nx; wz = cz + sole[:, 0] * tz + sole[:, 1] * nz
    sx, sy = proj(wx, wz, t)
    tl = []
    for tx_, ty_, r in toes:
        px = cx + tx_ * tx + ty_ * nx; pz = cz + tx_ * tz + ty_ * nz
        qx, qy = proj(px, pz, t); rr = r * FOC / pz
        tl.append((float(qx), float(qy), rr, rr * .55))
    return np.stack([sx, sy], 1), tl, z


# ═══════════════════ texto ═══════════════════
def font(path, px, wght=None):
    f = ImageFont.truetype(path, px)
    if wght:
        try: f.set_variation_by_axes([wght])
        except Exception: pass
    return f


def layout_text():
    T = CFG['tipografia']; kw = (CFG.get('PALABRA_CLAVE') or '').lower()
    f_ph = font(F_HAND, T['frase_px'], 700); f_hook = font(F_CAPS, T['gancho_px'], 600); f_sig = font(F_HAND, T['firma_px'], 600)
    lines = [l.strip() for l in CFG['FRASE'].split('|')]
    base = Image.new('L', (W, H), 0); acc = Image.new('L', (W, H), 0)
    db, da = ImageDraw.Draw(base), ImageDraw.Draw(acc); items = []
    y = SAFE_TOP + 70; x = MARGIN_L + 4; tr = .26 * T['gancho_px']
    for ch in CFG['GANCHO'].upper():
        db.text((x, y), ch, font=f_hook, fill=255, anchor='ls'); x += f_hook.getlength(ch) + tr
    items.append(((MARGIN_L, y - int(T['gancho_px'] * .78), int(x - tr), y + 4), 'gancho'))
    lh = int(T['frase_px'] * .96); y += 26 + int(lh * .86)
    for ln in lines:
        x = MARGIN_L
        for w in ln.split(' '):
            core = ''.join(c for c in w.lower() if c.isalpha())
            d = da if (kw and core == kw) else db
            d.text((x, y), w, font=f_ph, fill=255, anchor='ls')
            items.append((d.textbbox((x, y), w, font=f_ph, anchor='ls'), f'frase:{w}'))
            x += f_ph.getlength(w + ' ')
        y += lh
    y += int(T['firma_px'] * .25) - int(lh * .2)
    db.text((MARGIN_L + 4, y), CFG['AUTOR'], font=f_sig, fill=255, anchor='ls')
    items.append((db.textbbox((MARGIN_L + 4, y), CFG['AUTOR'], font=f_sig, anchor='ls'), 'firma'))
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


# ═══════════════════ la película ═══════════════════
def periodic_noise_1d(n, scale, seed):
    r = np.random.default_rng(seed); X = np.fft.rfft(r.standard_normal(n)); f = np.arange(len(X))
    X *= np.exp(-(f / scale) ** 2); X[0] = 0; x = np.fft.irfft(X, n); return x / (np.abs(x).max() + 1e-9)


def periodic_noise_2d(h, w, sy, sx, seed):
    r = np.random.default_rng(seed); X = np.fft.rfft2(r.standard_normal((h, w)))
    fy = np.fft.fftfreq(h)[:, None] * h; fx = np.arange(X.shape[1])[None, :]
    X *= np.exp(-(fy / sy) ** 2 - (fx / sx) ** 2); X[0, 0] = 0; x = np.fft.irfft2(X, (h, w)); return x / (np.abs(x).max() + 1e-9)


class Film:
    def __init__(self):
        self.tb, self.ta, self.items, self.lines = layout_text(); self.tmask = np.maximum(self.tb, self.ta)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); self.xx, self.yy = xx, yy
        # zona del texto: un velo oscuro suave detrás (garantiza el contraste y deja ver el cielo)
        xs = [b[0][0] for b in self.items] + [b[0][2] for b in self.items]; ys = [b[0][1] for b in self.items] + [b[0][3] for b in self.items]
        self.tbox = (min(xs), min(ys), max(xs), max(ys))
        x0, y0, x1, y1 = self.tbox
        dx = np.maximum(np.maximum(x0 - 40 - xx, xx - x1 - 40), 0); dy = np.maximum(np.maximum(y0 - 40 - yy, yy - y1 - 30), 0)
        self.scrim = (1 - ss(0, 170, np.hypot(dx, dy))).astype(np.float32)
        tm = gaussian_filter(self.tmask, 4); self.tnear = c01(tm * 4)
        # cielo
        g = c01((yy - 0) / HZ)
        self.sky = (np.array([.012, .016, .040], np.float32) * (1 - g[..., None]) + np.array([.030, .040, .085], np.float32) * g[..., None])
        # estrellas: posiciones fijas, cielo algo más ancho que el cuadro para el paralaje
        r = np.random.default_rng(21); n = 1500
        sx = r.uniform(-60, W + 60, n); sy = r.uniform(0, HZ - 6, n) ** 1.0
        mag = r.uniform(0, 1, n) ** 5
        inbox = (sx > x0 - 30) & (sx < x1 + 30) & (sy > y0 - 30) & (sy < y1 + 30)
        mag[inbox] *= .25
        self.stars = (sx, sy, .10 + 1.3 * mag, r.integers(3, 9, n), r.uniform(0, TAU, n), r.uniform(.15, .5, n))
        self.big = np.argsort(-self.stars[2])[:14]
        # aurora: rayos verticales (ruido periódico en x) y ondulación
        self.rays = [periodic_noise_1d(W, 60, 31 + i) for i in range(2)]
        self.rays_fine = [periodic_noise_1d(W, 160, 41 + i) for i in range(2)]
        # niebla en el horizonte (textura periódica que se desplaza una vuelta por ciclo)
        self.fog = periodic_noise_2d(256, W, 6, 9, 51).astype(np.float32)
        # suelo
        gg = c01((yy - HZ) / (H - HZ))
        self.ground = (np.array([.020, .026, .048], np.float32) * (1 - gg[..., None]) + np.array([.006, .007, .012], np.float32) * gg[..., None])
        tex = gaussian_filter(np.random.default_rng(5).standard_normal((H, W)), (1.0, 6)).astype(np.float32)
        self.gtex = 1 + .25 * tex / np.abs(tex).max()
        # hierbas del primer plano (siluetas)
        r = np.random.default_rng(61); self.blades = []
        for cx, cnt, hmax in [(60, 26, 300), (230, 10, 160), (900, 14, 200), (1050, 24, 330)]:
            for _ in range(cnt):
                x = cx + r.normal(0, 55); h = r.uniform(.35, 1) * hmax; lean = r.normal(0, .25)
                self.blades.append((x, h, lean, r.uniform(0, TAU), r.uniform(5, 11)))
        # motas de luz desenfocadas (muy cerca de la cámara)
        r = np.random.default_rng(71); n = 9
        self.motes = (r.uniform(0, W, n), r.uniform(1250, 1900, n), r.uniform(16, 34, n), r.integers(1, 3, n), r.uniform(0, TAU, n), r.uniform(.3, .7, n))
        # polvo de luz de cada huella
        r = np.random.default_rng(81)
        self.dust = [(r.uniform(0, 1, 44), r.uniform(-1, 1, 44), r.uniform(40, 140, 44), r.uniform(.8, 1.9, 44), r.uniform(0, TAU, 44)) for _ in range(N_STEPS)]
        # chispas de la punta y polvo que flota sobre el suelo
        r = np.random.default_rng(91); n = 70
        self.floaters = (r.uniform(0, W, n), r.uniform(HZ + 20, H, n), r.uniform(10, 50, n), r.integers(1, 3, n), r.uniform(0, TAU, n), r.uniform(.2, .6, n))

    # ── utilidades de dibujo ──
    def splat(self, img, x, y, a):
        """Suma puntos (x, y, amplitud) con reparto bilineal."""
        x = np.asarray(x, np.float64); y = np.asarray(y, np.float64); a = np.asarray(a, np.float64)
        m = (x >= 0) & (x < W - 1) & (y >= 0) & (y < H - 1) & (a > 0); x, y, a = x[m], y[m], a[m]
        i, j = np.floor(y).astype(int), np.floor(x).astype(int); fy, fx = y - i, x - j
        for di, dj, wgt in [(0, 0, (1 - fy) * (1 - fx)), (0, 1, (1 - fy) * fx), (1, 0, fy * (1 - fx)), (1, 1, fy * fx)]:
            np.add.at(img, (i + di, j + dj), a * wgt)

    def draw_line(self, d, pts, w, S):
        n = len(pts)
        if n < 2: return
        step = 5
        for a in range(0, n - 1, step):
            b = min(a + step, n - 1); seg = pts[a:b + 1] * S; ww = max(1, int(round(float(w[a]) * S)))
            d.line([tuple(p) for p in seg], fill=255, width=ww, joint='curve')
            r = ww / 2; d.ellipse([seg[0][0] - r, seg[0][1] - r, seg[0][0] + r, seg[0][1] + r], fill=255)

    def frame(self, phi, n=0):
        t = phi * DUR; tau = tau_of(t); ac = aurora_col(t).astype(np.float32); cx = camx(t)
        xx, yy = self.xx, self.yy
        img = np.zeros((H, W, 3), np.float32)
        sky = yy < HZ
        # ── cielo: degradado, aurora, estrellas ──
        img[:] = self.sky
        aur = np.zeros((H, W), np.float32)
        x1d = np.arange(W, dtype=np.float32)
        for j, (base, slope, amp, wl, sp, ext, gain) in enumerate([(1000, -.36, 46, 820, 1, 260, 1.0), (640, -.55, 40, 600, -1, 200, .7)]):
            sh = int(round(sp * W * t / DUR)) % W
            rays = .55 + .45 * np.roll(self.rays[j], sh) + .25 * np.roll(self.rays_fine[j], -2 * sh)
            yc = base + slope * (x1d - 540) + amp * np.sin(TAU * x1d / wl + TAU * t / DUR * sp + j) + 14 * np.sin(TAU * 3 * t / DUR + x1d / 90)
            dy = yy - yc[None, :]
            band = np.where(dy > 0, np.exp(-(dy / 16) ** 2), np.exp(dy / ext)) * rays[None, :]
            if j == 1: band *= ss(640, 900, x1d)[None, :]
            aur += gain * band
        aur *= ss(HZ + 10, HZ - 120, yy) * (1 - .82 * self.scrim)
        top = c01((HZ - yy) / 700)[..., None]
        acol = ac[None, None, :] * (1 - .45 * top) + np.array([.6, .35, 1.], np.float32) * .45 * top
        img += .55 * aur[..., None] * acol
        st = np.zeros((H, W), np.float32)
        sx, sy, mag, fr, ph, tw = self.stars
        par = -cx * 40
        bri = mag * (1 - tw + tw * (.5 + .5 * np.sin(TAU * fr * t / DUR + ph)))
        self.splat(st, sx + par, sy, bri)
        st = gaussian_filter(st, .7) * 3.4 + gaussian_filter(st, 2.4) * 1.4
        # la estrella en que se convierte el punto
        star_now = None
        if STAR_TAU[0] <= tau or tau < .3:
            u = (tau - STAR_TAU[0]) % DUR / (DUR - STAR_TAU[0] + .3)
            p, _ = line_points(t); ex, ey = p[-1]
            sxn, syn = ex + 40 * u, ey - 330 * math.sin(math.pi / 2 * min(1, u * 1.2))
            a = math.sin(math.pi * min(1, u)) ** .6 * (1 - u) ** .3
            star_now = (sxn, syn, a)
        img += st[..., None] * np.array([.85, .9, 1.], np.float32)
        # ── niebla en el horizonte ──
        fsh = int(round(W * t / DUR)) % W
        fog = np.zeros((H, W), np.float32); y0f = int(HZ - 150)
        fog[y0f:y0f + 256] = .5 + .5 * np.roll(self.fog, fsh, axis=1)
        fog *= np.exp(-((yy - HZ + 10) / 55) ** 2)
        img += .085 * fog[..., None] * (ac * .6 + .4)[None, None, :]
        # ── montañas: el cuerpo aparece con la línea y se va con ella ──
        p, wb = line_points(t)
        hi = head_index(tau); ti = tail_index(tau)
        R = p[NP_PATH:]
        drawn_x = -1e9
        if hi > NP_PATH:
            k = int(min(hi - NP_PATH, len(R) - 1)); drawn_x = R[k, 0]
        body_a = sss(RIDGE_TAU[0], RIDGE_TAU[0] + .4, tau) * (1 - sss(SHRINK_TAU[0] + .6, SHRINK_TAU[1], tau))
        if body_a > 0:
            ridge_y = np.interp(x1d, R[:, 0], R[:, 1], left=HZ + 50, right=HZ + 50)
            inside = (yy > ridge_y[None, :]) & (yy < HZ + 2)
            rev = ss(drawn_x + 30, drawn_x - 60, x1d)[None, :]
            m = inside * rev * body_a
            m = gaussian_filter(m.astype(np.float32), 1.2)
            mcol = np.array([.010, .013, .028], np.float32)
            img = img * (1 - .92 * m[..., None]) + mcol * .92 * m[..., None] + (.03 * ac)[None, None, :] * m[..., None] * c01(1 - (yy - ridge_y[None, :]) / 60)[..., None]
        # ── suelo ──
        g = ~sky
        img[g] = (self.ground * self.gtex[..., None])[g]
        refl = np.exp(-((yy - HZ) / 70) ** 2) * g
        img += (.05 * refl)[..., None] * ac[None, None, :]
        # ── la línea (y sus huellas) en una capa de luz ──
        L = Image.new('L', (W * SS, H * SS), 0); d = ImageDraw.Draw(L)
        i0, i1 = int(math.floor(ti)), int(math.ceil(hi))
        if i1 > i0:
            seg = p[i0:i1 + 1].copy(); ww = wb[i0:i1 + 1].copy()
            fh = hi - math.floor(hi)
            if i1 > hi and len(seg) > 1: seg[-1] = seg[-2] * (1 - fh) + seg[-1] * fh
            # presión: más fina donde la punta va rápida (sólo cerca de la punta)
            self.draw_line(d, seg, ww, SS)
        line = np.asarray(L, np.float32).reshape(H, SS, W, SS).mean((1, 3)) / 255
        feet = Image.new('L', (W * SS, H * SS), 0); df = ImageDraw.Draw(feet)
        dust = np.zeros((H, W), np.float32)
        for k in range(N_STEPS):
            a_in = sss(STEP_TAU[k], STEP_TAU[k] + .18, tau)
            a_out = 1 - sss(DUST_TAU[k], DUST_TAU[k] + .45, tau)
            a = a_in * a_out
            if tau < STEP_TAU[k]: a = 0.
            sole, toes, z = foot_screen(k, t)
            if a > 0.01:
                lw = max(1, int(round((1.2 + 3.2 / math.sqrt(z)) * SS)))
                df.line([tuple(q * SS) for q in np.vstack([sole, sole[:1]])], fill=int(255 * a), width=lw, joint='curve')
                for qx, qy, rr, _ in toes:
                    r2 = max(rr * .55, .7) * SS
                    df.ellipse([qx * SS - r2, qy * SS - r2, qx * SS + r2, qy * SS + r2], outline=int(255 * a), width=max(1, lw // 2 + 1))
            # destello al aparecer
            fl = math.exp(-max(0., tau - STEP_TAU[k]) / .2) if tau >= STEP_TAU[k] and tau < DUST_TAU[k] else 0.
            if fl > .02:
                c = sole.mean(0); self.splat(dust, [c[0]], [c[1]], [fl * 6 / math.sqrt(z)])
            # polvo de luz
            age = tau - DUST_TAU[k]
            if 0 <= age < 2.4:
                uu, side, vy, life, ph = self.dust[k]
                idx = (uu * (len(sole) - 1)).astype(int); bx, by = sole[idx, 0], sole[idx, 1]
                aa = age / life; alive = aa < 1
                px = bx + side * 18 * age + 6 * np.sin(TAU * age * .8 + ph); py = by - vy * age - 20 * age * age
                amp = np.where(alive, np.sin(np.pi * np.clip(aa, 0, 1)) ** .7, 0) * 3.2 / math.sqrt(z)
                self.splat(dust, px, py, amp)
        feetm = np.asarray(feet, np.float32).reshape(H, SS, W, SS).mean((1, 3)) / 255
        # la punta (nib): un punto de luz caliente; el punto inicial que se enciende; chispas
        nibl = np.zeros((H, W), np.float32)
        hi_i = int(min(hi, NP - 1)); f = hi - hi_i; q = p[hi_i] * (1 - f) + p[min(hi_i + 1, NP - 1)] * f
        drawing = .75 <= tau < RIDGE_TAU[1] + .2
        ign = sss(IGNITE_TAU[0], 12.0, tau) if tau >= IGNITE_TAU[0] else (1. if tau < SHRINK_TAU[0] else 0.)
        if tau < .75 or tau >= IGNITE_TAU[0]:                                # el punto nuevo, abajo
            p0 = p[0]; pulse = 1 + .25 * math.sin(TAU * 2.5 * tau)
            self.splat(nibl, [p0[0]], [p0[1]], [20 * ign * pulse])
        elif drawing:
            self.splat(nibl, [q[0]], [q[1]], [8.0])
            r = np.random.default_rng(n % (N - 1))
            for j in range(6):                                               # chispas que se quedan atrás
                lagi = max(int(hi) - 6 - 9 * j, int(ti)); qq = p[lagi]
                self.splat(nibl, [qq[0] + r.normal(0, 3)], [qq[1] + r.normal(0, 3)], [.5 * (1 - j / 6)])
        elif SHRINK_TAU[0] <= tau < STAR_TAU[0]:                             # el punto que queda al recogerse
            self.splat(nibl, [q[0]], [q[1]], [5 + 7 * sss(SHRINK_TAU[1] - .5, SHRINK_TAU[1], tau)])
        if star_now:
            self.splat(nibl, [star_now[0]], [star_now[1]], [10 * star_now[2]])
        # polvo que flota sobre el suelo
        fx, fy, famp, fm, fph, fa_ = self.floaters
        px = fx + famp * np.sin(TAU * fm * t / DUR + fph) - cx * 120; py = fy - 60 * ((t / DUR * fm + fph / TAU) % 1)
        ar = fa_ * np.sin(np.pi * ((t / DUR * fm + fph / TAU) % 1)) * .6
        self.splat(dust, px % W, py, ar)
        # composición de la luz dorada
        core = c01(line + feetm)
        glow = gaussian_filter(core, 2.5) * 1.1 + gaussian_filter(core, 9) * .9 + gaussian_filter(core, 28) * .55
        dg = gaussian_filter(dust, 1.1) * 1.6 + gaussian_filter(dust, 5) * 1.0
        ng = gaussian_filter(nibl, 1.5) * 3 + gaussian_filter(nibl, 6) * 9 + gaussian_filter(nibl, 24) * 36
        gold = GOLD
        img += core[..., None] * (gold * .9 + .25)[None, None, :] + (glow + dg)[..., None] * gold[None, None, :] * .55
        img += ng[..., None] * (gold * .6 + .45)[None, None, :]
        # ── primer plano: hierbas en silueta (paralaje fuerte) y motas desenfocadas ──
        G = Image.new('L', (W * SS, H * SS), 0); dg_ = ImageDraw.Draw(G)
        for x, h, lean, ph, w_ in self.blades:
            xb = x - cx * 1050; sw = .07 * math.sin(TAU * 2 * t / DUR + ph) + .03 * math.sin(TAU * 5 * t / DUR + ph * 2)
            pts = []
            for s in np.linspace(0, 1, 8):
                pts.append((xb + (lean + sw) * h * s * s, H + 10 - h * s))
            poly = [((px_ - w_ * (1 - s) / 2) * SS, py_ * SS) for (px_, py_), s in zip(pts, np.linspace(0, 1, 8))] + \
                   [((px_ + w_ * (1 - s) / 2) * SS, py_ * SS) for (px_, py_), s in reversed(list(zip(pts, np.linspace(0, 1, 8))))]
            dg_.polygon(poly, fill=255)
        gm = np.asarray(G, np.float32).reshape(H, SS, W, SS).mean((1, 3)) / 255
        gm = gaussian_filter(gm, 2.0)
        rim = c01(gm - gaussian_filter(gm, 4)) * 4.0
        img = img * (1 - gm[..., None] * .96) + gm[..., None] * np.array([.004, .005, .01], np.float32) + rim[..., None] * (ac * .25 + gold * .2)[None, None, :]
        mo = np.zeros((H, W), np.float32)
        mx, my, mr, mm, mph, ma = self.motes
        self.splat(mo, (mx + 30 * np.sin(TAU * mm * t / DUR + mph) - cx * 1600) % W, my + 20 * np.cos(TAU * mm * t / DUR + mph), ma * (.6 + .4 * np.sin(TAU * 2 * t / DUR + mph)))
        mo = gaussian_filter(mo, 14) * 300
        img += mo[..., None] * (gold * .7 + ac * .3)[None, None, :] * .08
        # ── texto: recibe la luz del ambiente; un brillo de aurora lo recorre al empezar ──
        img *= (1 - .55 * self.scrim)[..., None]
        a0, a1 = EVENTOS['brillo_letras']
        tcol = hx(CFG['colores']['texto']) * .86 + ac * .14
        gleam = np.zeros((H, W), np.float32)
        if a0 < t < a1:
            u = (t - a0) / (a1 - a0); xg = -200 + u * (W + 400)
            gleam = np.exp(-((xx + .35 * (yy - 500) - xg) / 90) ** 2) * math.sin(math.pi * u)
        tc = tcol[None, None, :] + gleam[..., None] * (ac * .25 + .2)[None, None, :]
        acc_c = hx(CFG['colores']['acento'])[None, None, :] + gleam[..., None] * .2
        img = img * (1 - self.tb[..., None]) + np.minimum(tc, 1) * self.tb[..., None]
        img = img * (1 - self.ta[..., None]) + np.minimum(acc_c, 1) * self.ta[..., None]
        # viñeta suave y grano
        vig = c01(np.hypot((xx - W / 2) / (W * .7), (yy - H * .55) / (H * .6)) - .55)
        img *= (1 - .5 * vig)[..., None]
        gr = np.random.default_rng(n % (N - 1)).normal(0, 1, (H // 2, W // 2)).astype(np.float32)
        img += np.repeat(np.repeat(gr, 2, 0), 2, 1)[..., None] * .004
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
