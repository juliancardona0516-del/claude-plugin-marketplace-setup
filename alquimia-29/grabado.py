"""Motor de grabado en madera en Python (numpy + PIL), traducido de la gramática de styles/woodcut.

Una máscara M de la lámina: 0 = madera sin cortar (toma tinta), 1 = madera cortada (queda el papel).
Cada corte es un trazo de herramienta: una línea central, un ancho por punto y un perfil (cuchilla 'k', gubia en V 'v',
gubia en U 'u', punzón 'stab'), con entrada roma, salida afilada y borde astillado. Se dibuja al doble de resolución
con polígonos de PIL y se reduce. La impresión (Printer) pone tinta casi negra sobre papel verjurado: borde de cuchilla
irregular, tinta despareja, vetas de la madera, motas donde la tinta no agarró, y una plancha de color con su propia
mancha y un desfase fijo de registro, impresa solo donde la madera está cortada.
"""
import math
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter, map_coordinates, zoom

f32 = np.float32
SS = 2                                         # supermuestreo


def hx(h):
    h = h.lstrip('#'); return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], f32) / 255


def c01(x): return np.clip(x, 0., 1.)


def smooth_noise(shape, cell, seed):
    r = np.random.default_rng(seed); h, w = shape
    sm = r.standard_normal((int(h / cell) + 3, int(w / cell) + 3)).astype(f32)
    sm = gaussian_filter(sm, 1.0)
    z = zoom(sm, (h / (sm.shape[0] - 2), w / (sm.shape[1] - 2)), order=1)[:h, :w]
    return (z / (np.abs(z).max() + 1e-6)).astype(f32)


# ───────────────────────────── cortes ─────────────────────────────

def prof(kind, s, L, w):
    """Multiplicador de ancho a lo largo del corte (s: distancia desde la entrada, L: largo, w: ancho local)."""
    if kind == 'u':
        a = c01(s / (.55 * w + .5)); b = c01((L - s) / (.7 * w + .5))
        return np.sqrt(1 - (1 - a) ** 2) * np.sqrt(1 - (1 - b) ** 2)
    if kind == 'k':
        return c01(s / (1.5 * w + 1)) ** .5 * c01((L - s) / (3 * w + 2)) ** .6
    if kind == 'stab':
        u = c01(s / max(L, .01)); return np.sin(np.pi * np.minimum(1, u * 1.35)) ** .6 * (1 - .35 * u)
    a = c01(s / (.9 * w + 1)); b = c01((L - s) / (2.6 * w + 2))           # 'v': entrada bastante roma, salida larga
    return (.35 + .65 * a * (2 - a)) * b ** .75


def resample(pts, step=3.0):
    pts = np.asarray(pts, np.float64); out = [pts[0]]
    for a, b in zip(pts[:-1], pts[1:]):
        k = max(1, int(math.ceil(np.hypot(*(b - a)) / step)))
        for j in range(1, k + 1): out.append(a + (b - a) * j / k)
    return np.array(out)


class CutSet:
    """Un conjunto de cortes de geometría fija (no hierven): por punto guarda posición, normal y el factor fijo de
    perfil × astillado; el ancho base se decide en cada cuadro (el tono puede cambiar)."""

    def __init__(s, lines, kind='v', base_w=None, chip=.16, seed=0, step=3.0):
        r = np.random.default_rng(abs(int(seed)))
        P, Nn, F, idx = [], [], [], [0]
        s.base = []
        for i, ln in enumerate(lines):
            p = resample(ln, step)
            if len(p) < 2: continue
            d = np.gradient(p, axis=0); d /= np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-9)[:, None]
            n = np.stack([-d[:, 1], d[:, 0]], 1)
            sl = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]; L = sl[-1]
            wref = (base_w[i] if base_w is not None and np.ndim(base_w) else (base_w or 3.0))
            wref = float(np.mean(wref)) if np.ndim(wref) else float(wref)
            ph = r.uniform(0, 100)
            chipf = 1 + chip * (np.sin(sl * .9 + ph) * .6 + np.sin(sl * 2.3 + 2 * ph) * .4)
            F.append(prof(kind, sl, L, wref) * chipf)
            P.append(p); Nn.append(n); idx.append(idx[-1] + len(p))
            s.base.append(base_w[i] if base_w is not None and np.ndim(base_w) else (base_w or 3.0))
        s.P = np.concatenate(P) if P else np.zeros((0, 2)); s.N = np.concatenate(Nn) if Nn else np.zeros((0, 2))
        s.F = np.concatenate(F) if F else np.zeros(0); s.idx = idx
        s.base_pt = np.concatenate([np.broadcast_to(np.asarray(b, np.float64), (idx[k + 1] - idx[k],))
                                    for k, b in enumerate(s.base)]) if P else np.zeros(0)

    def draw(s, dr, w=None, fill=255, ox=0.0, oy=0.0, minw=.25):
        """w: ancho por punto (array del tamaño de P) o None (el ancho base). Coordenadas ×SS."""
        if not len(s.P): return
        W_ = (s.base_pt if w is None else w) * s.F
        L = (s.P + s.N * (W_ / 2)[:, None] + [ox, oy]) * SS
        R = (s.P - s.N * (W_ / 2)[:, None] + [ox, oy]) * SS
        for a, b in zip(s.idx[:-1], s.idx[1:]):
            if W_[a:b].max() < minw: continue
            poly = np.concatenate([L[a:b], R[a:b][::-1]])
            dr.polygon(poly.ravel().tolist(), fill=fill)


def cut(dr, pts, w, kind='v', fill=255, seed=0, chip=.16, ox=0.0, oy=0.0, step=2.5):
    """Un corte suelto (para lo que se mueve): pts polilínea, w ancho (escalar o por punto)."""
    wm = float(np.mean(w)) if np.ndim(w) else float(w)
    cs = CutSet([pts], kind, [wm], chip, seed, step)
    if np.ndim(w) and len(cs.P):
        cs.base_pt = np.interp(np.linspace(0, 1, len(cs.P)), np.linspace(0, 1, len(w)), w)
    cs.draw(dr, None, fill, ox, oy)


def poly(dr, pts, fill, ox=0.0, oy=0.0):
    p = (np.asarray(pts, np.float64) + [ox, oy]) * SS
    dr.polygon(p.ravel().tolist(), fill=fill)


def disc(dr, x, y, r, fill, ox=0.0, oy=0.0):
    x, y = (x + ox) * SS, (y + oy) * SS; r *= SS
    dr.ellipse([x - r, y - r, x + r, y + r], fill=fill)


def split_runs(pts, rng, lo=30, hi=160, gap=(3, 9)):
    """Corta una polilínea larga en cortes sueltos de 30–160 px con huecos: cada corte es un golpe de gubia."""
    pts = resample(pts, 2.0); sl = np.r_[0, np.cumsum(np.hypot(*np.diff(pts, axis=0).T))]
    out = []; s0 = rng.uniform(0, 20)
    while s0 < sl[-1] - 6:
        L = rng.uniform(lo, hi); s1 = min(s0 + L, sl[-1])
        m = (sl >= s0) & (sl <= s1)
        if m.sum() >= 2: out.append(pts[m])
        s0 = s1 + rng.uniform(*gap)
    return out


# ───────────────────────────── impresión ─────────────────────────────

class Printer:
    """Tinta sobre papel verjurado. Todo el ruido está anclado al papel (no cambia entre cuadros: el loop cierra)."""

    def __init__(s, W, H, paper='#EFE8D8', ink='#141210', plate='#C98A36', reg=(3, -2), seed=29):
        s.W, s.H = W, H
        s.paperC, s.inkC, s.plateC = hx(paper), hx(ink), hx(plate)
        s.reg = reg
        Y, X = np.mgrid[0:H, 0:W].astype(f32)
        cloud = smooth_noise((H, W), 90, seed) * .5
        fib = smooth_noise((H, W), 6, seed + 1) * .5
        laid = np.sin(Y * TAU_ / 7.0) * .5 + .5                                    # líneas del papel verjurado
        chain = np.exp(-((np.mod(X, 96) - 48) / 1.4) ** 2)
        s.paper_tex = (1 + .045 * cloud + .02 * fib - .012 * laid - .02 * chain).astype(f32)
        r = np.random.default_rng(seed)
        s.paper_tex *= (1 + .012 * (r.random((H, W)) - .5)).astype(f32)
        # borde de cuchilla irregular: desplazamiento de la lectura y umbral con ruido
        s.dx = (smooth_noise((H, W), 3, seed + 2) * 1.3 + smooth_noise((H, W), 1.2, seed + 3) * .55).astype(f32)
        s.dy = (smooth_noise((H, W), 3, seed + 4) * 1.3 + smooth_noise((H, W), 1.2, seed + 5) * .55).astype(f32)
        s.th = (.5 + smooth_noise((H, W), 1.6, seed + 6) * .17).astype(f32)
        s.Y, s.X = Y, X
        # tinta: densidad despareja, vetas de la madera, motas donde no agarró
        dens = .965 + .035 * smooth_noise((H, W), 220, seed + 7)
        gr = smooth_noise((max(H // 40, 4), W), 1.5, seed + 8)
        gr = np.repeat(gr, 40, axis=0)[:H]
        dens -= .05 * c01((gr - .25) / .5)
        sp = smooth_noise((H, W), 2.0, seed + 9); big = smooth_noise((H, W), 140, seed + 10)
        s.speck = (.55 * c01((sp - .62) / .12) * c01((big - .1) / .5)).astype(f32)
        s.dens = dens.astype(f32)
        s.mottle = (.82 + .28 * smooth_noise((H, W), 50, seed + 11)).astype(f32)
        s.mottle *= (1 - .3 * c01((smooth_noise((H, W), 4, seed + 12) - .5) / .3)).astype(f32)

    def cutmask(s, m):
        """Máscara reducida (0…1) → corte nítido con borde de cuchilla."""
        md = map_coordinates(m, [s.Y + s.dy, s.X + s.dx], order=1, mode='nearest')
        return c01((md - (s.th - .1)) / .2) ** 1 * 1.0

    def print(s, cutm, plate, nospeck=None, warm=0.0):
        """cutm: 1 = cortado (papel). plate: 0…1 cantidad de plancha de color (antes del desfase)."""
        paperC = s.paperC + (hx('#F4E3C4') - s.paperC) * warm
        paper = paperC * s.paper_tex[..., None]
        pl = np.roll(plate, s.reg, axis=(1, 0)) if plate is not None else None
        if pl is not None:
            cm = c01(pl * s.mottle)[..., None]
            base = paper * (1 - cm) + paper * (s.plateC / s.paperC) * cm
        else:
            base = paper; cm = 0
        sp = s.speck if nospeck is None else s.speck * (1 - nospeck)
        dens = c01(s.dens - sp)[..., None]
        inkT = s.inkC * (1 + (s.plateC / s.paperC - 1) * .18 * (cm if pl is not None else 0))
        ink = (1 - cutm)[..., None]
        return base * (1 - ink * dens) + inkT * ink * dens


TAU_ = 2 * math.pi
