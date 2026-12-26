"""Motor de acuarela (Watercolor Brush) en numpy + PIL.

Todo se pinta en ABSORBANCIA: cada pigmento tiene un vector a = −ln(color) y un lavado de densidad d suma d·a.
El papel es el blanco: color = papel · exp(−A). Más pasadas = más oscuro, como el pigmento transparente.
Cada capa lleva además una cobertura (cov) para tapar lo que queda detrás al componer capas con parallax.

Primitivas:
  Sheet(W, H, k, ox, oy)       lienzo en unidades de diseño (px del cuadro 1080×1920), resolución ×k
  wash(sh, pts, color, d, …)   mancha plana con borde irregular, borde oscuro (pigmento acumulado), granulado
  wash_mask(sh, m, x0, y0, …)  lo mismo con una máscara ya hecha
  stroke(sh, path, w, color, d, …)  pincelada: cinta de ancho variable + cerdas que se cortan (blanco volante)
  glaze(sh, field, color, d)   veladura sobre todo el lienzo con un campo de densidad
"""
import math
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter, zoom as ndzoom

f32 = np.float32
PAPER = None


def hx(h):
    h = h.lstrip('#'); return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], f32)


def pig(c):
    """Vector de absorbancia de un pigmento cuyo tono pleno sobre papel blanco es c."""
    c = hx(c) if isinstance(c, str) else np.asarray(c, f32)
    return (-np.log(np.clip(c, .03, 1))).astype(f32)


def ss(a, b, x):
    t = np.clip((np.asarray(x, np.float64) - a) / (b - a + 1e-12), 0, 1); return t * t * (3 - 2 * t)


def noise(h, w, cell, seed, octaves=3, persist=.55):
    """Ruido suave (bicúbico) normalizado a media 0, desviación ~0.5."""
    rng = np.random.default_rng(abs(int(seed))); out = np.zeros((h, w), f32); amp = 1.0; tot = 0
    for o in range(octaves):
        c = max(2.0, cell / (2 ** o))
        gh, gw = int(h / c) + 3, int(w / c) + 3
        g = rng.standard_normal((gh, gw)).astype(f32)
        im = Image.fromarray(g, 'F').resize((int(gw * c), int(gh * c)), Image.BICUBIC)
        a = np.asarray(im, f32)[:h, :w]
        if a.shape != (h, w): a = np.pad(a, ((0, h - a.shape[0]), (0, w - a.shape[1])), mode='edge')
        out += amp * a; tot += amp; amp *= persist
    out /= tot; out /= (out.std() + 1e-6) * 2
    return out


def noise1(n, cell, seed):
    rng = np.random.default_rng(abs(int(seed))); m = int(n / cell) + 4
    g = rng.standard_normal(m); x = np.arange(n) / cell
    i = np.floor(x).astype(int); t = x - i; t = t * t * (3 - 2 * t)
    return g[i] * (1 - t) + g[i + 1] * t


_NOISE_CACHE = {}


class Sheet:
    def __init__(s, W, H, k=2.0, ox=0.0, oy=0.0, seed=0):
        s.W, s.H, s.k, s.ox, s.oy = W, H, k, ox, oy
        s.w, s.h = int(round(W * k)), int(round(H * k))
        s.A = np.zeros((s.h, s.w, 3), f32); s.cov = np.zeros((s.h, s.w), f32)
        key = (s.w, s.h, k, seed)
        if key not in _NOISE_CACHE:
            rng = np.random.default_rng(seed + 7)
            _NOISE_CACHE[key] = ((noise(s.h, s.w, 3.0 * k, seed + 1, 2) * .7 + rng.standard_normal((s.h, s.w)).astype(f32) * .18),
                                 noise(s.h, s.w, 60 * k, seed + 2, 3))
        s.gran, s.flow = _NOISE_CACHE[key]

    def px(s, x, y): return (x - s.ox) * s.k, (y - s.oy) * s.k

    def add(s, d, x0, y0, a, cover=None, op=.92):
        """Suma densidad d (h×w, en px del lienzo, origen x0,y0) por el pigmento a."""
        h, w = d.shape; X0, Y0 = max(x0, 0), max(y0, 0); X1, Y1 = min(x0 + w, s.w), min(y0 + h, s.h)
        if X1 <= X0 or Y1 <= Y0: return
        dd = d[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0]
        s.A[Y0:Y1, X0:X1] += dd[..., None] * a
        if cover is not None:
            cc = cover[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0] * op
            s.cov[Y0:Y1, X0:X1] = 1 - (1 - s.cov[Y0:Y1, X0:X1]) * (1 - cc)

    def rgb(s, paper=None):
        p = hx('#f3eadb') if paper is None else paper
        return np.clip(p * np.exp(-s.A), 0, 1)


def roughen(pts, rough, seed, step=6.0, closed=True):
    """Subdivide el contorno y lo desplaza por la normal con ruido: borde de mancha a mano."""
    P = np.asarray(pts, np.float64)
    if closed: P = np.vstack([P, P[:1]])
    seg = np.hypot(*np.diff(P, axis=0).T); L = seg.sum()
    if L < 1e-6: return P
    n = max(int(L / step), 8); u = np.linspace(0, L, n, endpoint=not closed)
    cum = np.concatenate([[0], np.cumsum(seg)])
    x = np.interp(u, cum, P[:, 0]); y = np.interp(u, cum, P[:, 1])
    if rough <= 0: return np.stack([x, y], 1)
    dx = np.gradient(x); dy = np.gradient(y); l = np.hypot(dx, dy) + 1e-9
    nz = noise1(n, 9, seed) * .78 + noise1(n, 3.2, seed + 1) * .22
    return np.stack([x + dy / l * nz * rough, y - dx / l * nz * rough], 1)


def raster(sh, pts, pad=4, fill=255, img=None):
    """Polígono (unidades de diseño) → máscara float en px del lienzo; devuelve (m, x0, y0)."""
    P = np.asarray(pts, np.float64); X = (P[:, 0] - sh.ox) * sh.k; Y = (P[:, 1] - sh.oy) * sh.k
    x0, y0 = int(math.floor(X.min())) - pad, int(math.floor(Y.min())) - pad
    x1, y1 = int(math.ceil(X.max())) + pad, int(math.ceil(Y.max())) + pad
    x0c, y0c, x1c, y1c = max(x0, -2000), max(y0, -2000), min(x1, sh.w + 2000), min(y1, sh.h + 2000)
    if x1c <= x0c or y1c <= y0c: return None, 0, 0
    im = Image.new('L', (x1c - x0c, y1c - y0c), 0)
    ImageDraw.Draw(im).polygon(list(zip(X - x0c, Y - y0c)), fill=fill)
    return np.asarray(im, f32) / 255, x0c, y0c


def _clip_box(sh, m, x0, y0):
    h, w = m.shape; X0, Y0 = max(x0, 0), max(y0, 0); X1, Y1 = min(x0 + w, sh.w), min(y0 + h, sh.h)
    if X1 <= X0 or Y1 <= Y0: return None
    return m[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0], X0, Y0


def wash_mask(sh, m, x0, y0, color, d, edge=.55, soft=0.0, gran=.35, flow=.25, er=3.0, cover=True, cs=1.0, op=.92, grad=None):
    """Lavado con máscara m (en px del lienzo). edge: pigmento acumulado en el borde. soft: borde húmedo (px de diseño).
    cover: si tapa lo de detrás al componer capas (cobertura = clip(m·cs)·op)."""
    if m is None: return
    k = sh.k
    if soft > 0:
        pd = int(soft * k * 2.5) + 2; m = np.pad(m, pd); x0 -= pd; y0 -= pd
        m = gaussian_filter(m, soft * k)
    r = _clip_box(sh, m, x0, y0)
    if r is None: return
    m, X0, Y0 = r
    if not m.any(): return
    h, w = m.shape
    dm = m * (1 + flow * sh.flow[Y0:Y0 + h, X0:X0 + w])
    if edge > 0:
        e = np.clip(m - gaussian_filter(m, er * k), 0, 1)
        dm = dm + edge * 2.2 * e
    if grad is not None: dm = dm * grad(X0, Y0, w, h)
    if gran > 0: dm = dm * np.clip(1 + gran * sh.gran[Y0:Y0 + h, X0:X0 + w], .2, 2.2)
    a = pig(color) if isinstance(color, str) else np.asarray(color, f32)
    sh.add(dm * d, X0, Y0, a, cover=np.clip(m * cs, 0, 1) if cover else None, op=op)


def wash(sh, pts, color, d, rough=3.0, seed=0, passes=2, jitter=1.6, **kw):
    """Mancha poligonal pintada en varias pasadas con vértices desplazados: el borde se oscurece donde no coinciden."""
    for p in range(passes):
        P = roughen(pts, rough, seed * 31 + p * 7)
        if jitter and p: P = P + np.random.default_rng(abs(int(seed)) * 13 + p).normal(0, jitter, P.shape)
        m, x0, y0 = raster(sh, P)
        wash_mask(sh, m, x0, y0, color, d / passes, **kw)


def ellipse_pts(cx, cy, rx, ry, rot=0.0, n=48):
    t = np.linspace(0, 2 * np.pi, n, endpoint=False); c, s = math.cos(rot), math.sin(rot)
    x = rx * np.cos(t); y = ry * np.sin(t)
    return np.stack([cx + x * c - y * s, cy + x * s + y * c], 1)


PROFILES = {
    'brush': lambda u: np.clip(np.sin(np.pi * np.clip(u, 0, 1) ** .7) ** .55, 0, 1) * (1 - .35 * u),
    'leaf': lambda u: np.sin(np.pi * np.clip(u, 0, 1)) ** .9,
    'even': lambda u: np.clip(np.minimum(u, 1 - u) * 12, 0, 1),
    'tip': lambda u: (1 - u) ** .8 * np.clip(u * 10, 0, 1),
    'trunk': lambda u: 1 - .45 * u,
}


def resample(path, step):
    P = np.asarray(path, np.float64)
    if len(P) < 2: return P
    seg = np.hypot(*np.diff(P, axis=0).T); cum = np.concatenate([[0], np.cumsum(seg)]); L = cum[-1]
    n = max(int(L / step), 3); u = np.linspace(0, L, n)
    return np.stack([np.interp(u, cum, P[:, 0]), np.interp(u, cum, P[:, 1])], 1)


def catmull(pts, n=12):
    P = np.asarray(pts, np.float64)
    if len(P) < 3: return P
    P = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]]); out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for t in np.linspace(0, 1, n, endpoint=False):
            t2, t3 = t * t, t * t * t
            out.append(.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    out.append(P[-2]); return np.array(out)


def stroke(sh, path, w, color, d, profile='brush', bristles=6, dry=.3, rough=.22, seed=0, edge=.35, smooth=True,
           body=.6, upto=1.0, gran=.3, cover=True, op=.9, soft=0.0):
    """Pincelada a lo largo de path (diseño). w: ancho máximo (diseño). dry: cuánto se rompen las cerdas."""
    P = catmull(path, 10) if (smooth and len(path) >= 3) else np.asarray(path, np.float64)
    P = resample(P, max(1.2, w * .18))
    n = len(P)
    if upto < 1: P = P[:max(2, int(n * upto))]; n = len(P)
    if n < 2: return
    u = np.linspace(0, 1, n)
    prof = PROFILES[profile](u) if isinstance(profile, str) else profile(u)
    wid = w * prof * (1 + rough * noise1(n, 5, seed))
    wid = np.maximum(wid, 0)
    dx = np.gradient(P[:, 0]); dy = np.gradient(P[:, 1]); l = np.hypot(dx, dy) + 1e-9; nx, ny = dy / l, -dx / l
    L = P + np.stack([nx, ny], 1) * wid[:, None] / 2; R = P - np.stack([nx, ny], 1) * wid[:, None] / 2
    poly = np.vstack([L, R[::-1]])
    m, x0, y0 = raster(sh, poly, pad=3)
    if m is None: return
    dens = m * body
    if bristles:
        rng = np.random.default_rng(abs(int(seed)) + 99)
        im = Image.new('L', (m.shape[1], m.shape[0]), 0); dr = ImageDraw.Draw(im)
        k = sh.k
        for b in range(bristles):
            o = rng.uniform(-.42, .42); end = 1 - rng.uniform(0, .45) * dry; bw = max(1, int(round(max(w * .07, .8) * k)))
            dash = noise1(n, rng.uniform(3, 9), seed + b * 17)
            thr = -1.0 + 1.6 * dry
            pts = []
            for i in range(n):
                if u[i] > end or dash[i] < thr * .5:
                    if len(pts) > 1: dr.line(pts, fill=int(rng.uniform(80, 220)), width=bw)
                    pts = []; continue
                X = (P[i, 0] + nx[i] * wid[i] * o - sh.ox) * k - x0; Y = (P[i, 1] + ny[i] * wid[i] * o - sh.oy) * k - y0
                pts.append((X, Y))
            if len(pts) > 1: dr.line(pts, fill=int(rng.uniform(80, 220)), width=bw)
        br = np.asarray(im, f32) / 255
        dens = dens * (1 - dry * .55) + br * (1 - body * .4) * m
        # blanco volante: el cuerpo se rompe donde el pincel va seco
        if dry > 0:
            r = _clip_box(sh, dens, x0, y0)
            if r is not None:
                g = sh.gran[r[2]:r[2] + r[0].shape[0], r[1]:r[1] + r[0].shape[1]]
                hole = np.clip((g - (1.1 - dry * 1.4)) * 3, 0, 1)
                dd = r[0] * (1 - hole * .9)
                wash_mask(sh, dd, r[1], r[2], color, d, edge=edge, gran=gran, flow=.15, er=1.5, cover=cover, cs=2.0, op=op, soft=soft)
                return
    wash_mask(sh, dens, x0, y0, color, d, edge=edge, gran=gran, flow=.15, er=1.5, cover=cover, cs=2.0, op=op, soft=soft)


def glaze(sh, field, color, d, gran=.25):
    """Veladura sobre todo el lienzo: field (h×w del lienzo) es la densidad relativa."""
    dm = field * np.clip(1 + gran * sh.gran, .3, 2)
    sh.A += (dm * d)[..., None] * (pig(color) if isinstance(color, str) else color)


def down(a, f):
    """Reduce por un factor entero promediando."""
    if f == 1: return a
    h, w = a.shape[:2]; h2, w2 = h // f, w // f
    a = a[:h2 * f, :w2 * f]
    return a.reshape(h2, f, w2, f, *a.shape[2:]).mean((1, 3))


def make_paper(W, H, seed=3):
    """Papel de algodón cálido (paper.py de la librería, en vertical): ruido en tres octavas, fibras, grano y viñeta."""
    rng = np.random.default_rng(seed)
    base = hx('#f3eadb') * 255
    m = noise(H, W, 240, seed, 1) * .9 + noise(H, W, 90, seed + 1, 1) * .5 + noise(H, W, 25, seed + 2, 1) * .25
    img = base[None, None, :] * (1 + m[..., None] * .035)
    fib = Image.new('L', (W, H), 0); dr = ImageDraw.Draw(fib)
    for _ in range(4800):
        x, y = rng.uniform(0, W), rng.uniform(0, H); a = rng.uniform(0, np.pi); L = rng.uniform(8, 40); pts = [(x, y)]
        for _k in range(4):
            a += rng.normal(0, .35); x += np.cos(a) * L / 4; y += np.sin(a) * L / 4; pts.append((x, y))
        dr.line(pts, fill=int(rng.uniform(40, 140)), width=1)
    from PIL import ImageFilter
    fib = np.asarray(fib.filter(ImageFilter.GaussianBlur(.6)), f32) / 255
    sign = np.where(noise(H, W, 6, seed + 3, 1) > 0, 1, -1)
    img = img * (1 - fib[..., None] * .035 * sign[..., None])
    img = img + rng.normal(0, 1.6, (H, W, 1))
    yy, xx = np.mgrid[0:H, 0:W]; v = ((xx - W / 2) / (W * .62)) ** 2 + ((yy - H / 2) / (H * .62)) ** 2
    img *= (1 - .05 * np.clip(v, 0, 1.5))[..., None]
    tooth = noise(H, W, 2.2, seed + 9, 2)                      # diente del papel prensado en frío (para el grano)
    return np.clip(img / 255, 0, 1).astype(f32), tooth.astype(f32)
