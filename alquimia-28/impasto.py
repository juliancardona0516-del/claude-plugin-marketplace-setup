"""Motor de óleo a espátula en Python (copia del Short 31; aquí knife devuelve su máscara y hay paint_dual) (numpy/scipy), traducido de styles/impasto (demo/engine/impasto.js).

Trazo de espátula: un plano plano de bordes netos; largo ≈ 1,7–3,1 × radio, ancho 0,95–1,45 × radio; extremos
sesgados; ±13° de ángulo y ±6 % de valor; cresta en los bordes donde la hoja apretó, labio donde se levantó,
salida rota en vetas; el color c2 arrastrado dentro de c. La altura de la pintura da la luz rasante.
Todo se pinta al doble de resolución y se reduce (2× de supermuestreo). Sin grano de película.
"""
import numpy as np
from scipy.ndimage import gaussian_filter, binary_dilation

f32 = np.float32


def hx(h):
    h = h.lstrip('#'); return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], f32) / 255


def c01(x): return np.clip(x, 0., 1.)


def ss(a, b, x):
    u = c01((np.asarray(x, np.float64) - a) / (b - a)); return u * u * (3 - 2 * u)


def mix(a, b, t): return a * (1 - t) + b * t


class Canvas:
    """Lienzo (al doble de resolución) con color, altura de pintura y cobertura; origen (ox, oy) en coordenadas globales."""

    def __init__(s, W, H, ox=0, oy=0):
        s.W, s.H, s.ox, s.oy = int(W), int(H), int(ox), int(oy)
        s.rgb = np.zeros((s.H, s.W, 3), f32); s.h = np.zeros((s.H, s.W), f32); s.a = np.zeros((s.H, s.W), f32)
        s.emit = None                                     # brillo propio (llama): no recibe sombra


def knife(cv, x, y, ang, L, Wd, c, c2=None, seed=0, clip=None, gid=None, hmul=1.0, run=.35, slant=.5,
          alpha=1.0, drag=.85, tilt=.25, emit=0.0, flat=False):
    """Un trazo de espátula centrado en (x, y) (coordenadas globales del lienzo), ángulo ang, largo L, ancho Wd."""
    r = np.random.default_rng(seed & 0xffffffff)
    hl = max(L / 2, .7); hw = max(Wd / 2, .6)
    ca, sa = np.cos(ang), np.sin(ang)
    ex = abs(ca) * hl + abs(sa) * hw + 2; ey = abs(sa) * hl + abs(ca) * hw + 2
    lx, ly = x - cv.ox, y - cv.oy
    x0 = max(int(np.floor(lx - ex)), 0); x1 = min(int(np.ceil(lx + ex)), cv.W)
    y0 = max(int(np.floor(ly - ey)), 0); y1 = min(int(np.ceil(ly + ey)), cv.H)
    if x1 <= x0 or y1 <= y0: return
    dx = (np.arange(x0, x1, dtype=f32) + .5 - lx)[None, :]; dy = (np.arange(y0, y1, dtype=f32) + .5 - ly)[:, None]
    pu = dx * ca + dy * sa; pv = -dx * sa + dy * ca
    v = pv / hw
    ph = r.uniform(0, 6.283, 3)
    wob = 1 + .06 * np.sin(pu / hl * 2.3 + ph[0]) + .03 * np.sin(pu / hl * 5.1 + ph[1])
    dside = hw * wob - np.abs(pv)
    s0, s1 = r.uniform(-slant, slant, 2)
    dstart = pu + hl - s0 * pv
    nb = 24; st = r.uniform(0, 1, nb + 2); st = np.convolve(st, [.25, .5, .25], 'valid')
    vi = np.clip(((v + 1) * .5 * (nb - 1)).round().astype(int), 0, nb - 1); sv = st[vi]
    dend = (hl + s1 * pv - run * hl * sv ** 2) - pu
    aa = .75
    m = c01(dside / aa + .5) * c01(dstart / aa + .5) * c01(dend / aa + .5)
    if clip is not None:
        m = m * (clip[y0 + cv.oy:y1 + cv.oy, x0 + cv.ox:x1 + cv.ox] == gid)
    m = (m * alpha).astype(f32)
    if not m.any(): return
    t = c01((pu + hl) / (2 * hl))
    jit = 1 + r.uniform(-.06, .06)
    col = np.broadcast_to(np.asarray(c, f32) * jit, m.shape + (3,))
    if c2 is not None:
        w2 = (np.exp(-t * 4.0) * (.35 + .65 * sv) * drag)[..., None]
        col = col * (1 - w2) + np.asarray(c2, f32) * w2
    # altura: plano inclinado + crestas en los bordes + labio al levantar + vetas
    tu, tv = r.uniform(-tilt, tilt, 2)
    av = np.abs(v)
    hs = (.55 + .45 * np.exp(-((av - .86) / .13) ** 2) + .75 * np.exp(-((t - .93) / .05) ** 2) * (.4 + .6 * sv)
          + .16 * (sv - .5) + tu * (pu / hl) + tv * v)
    if flat: hs = hs * .25
    hs = (hs * hmul * (.22 * hw + 1.0)).astype(f32)
    sl = (slice(y0, y1), slice(x0, x1))
    mm = m[..., None]
    cv.rgb[sl] = cv.rgb[sl] * (1 - mm) + col * mm
    cv.h[sl] = cv.h[sl] * (1 - m) + (hs + .25 * cv.h[sl]) * m
    cv.a[sl] = cv.a[sl] + m * (1 - cv.a[sl])
    if cv.emit is not None:
        cv.emit[sl] = cv.emit[sl] * (1 - m) + emit * m
    return sl, m


LIGHT = np.array([.72, -.42, .55], np.float64); LIGHT /= np.linalg.norm(LIGHT)
WARM = np.array([1.0, .80, .55], f32)


def shade(cv, k=.85, strength=.32, spec=.10, light=LIGHT, sm=.8):
    """Luz rasante sobre el campo de alturas: conserva el valor de la referencia en lo plano y modula el relieve."""
    h = gaussian_filter(cv.h, sm)
    gy, gx = np.gradient(h)
    nx, ny = -gx * strength, -gy * strength
    inv = 1 / np.sqrt(nx * nx + ny * ny + 1)
    ndl = (nx * light[0] + ny * light[1] + light[2]) * inv
    d = (ndl - light[2]).astype(f32)
    lit = cv.rgb * (1 + k * d)[..., None] + spec * np.clip(d, 0, None)[..., None] ** 1.5 * WARM
    if cv.emit is not None:
        e = cv.emit[..., None]; lit = lit * (1 - e) + cv.rgb * e
    return np.clip(lit, 0, 1.2).astype(f32)


def down2(img):
    """Reducción 2×2 exacta (caja)."""
    H, W = img.shape[:2]; H -= H % 2; W -= W % 2; img = img[:H, :W]
    return ((img[0::2, 0::2] + img[1::2, 0::2] + img[0::2, 1::2] + img[1::2, 1::2]) * .25).astype(f32)


def premul_down(cv, lit):
    """Capa premultiplicada (RGB·a, a) a resolución de salida."""
    a = cv.a[..., None]
    P = down2(np.concatenate([lit * a, a], 2))
    return P


# ───────────────────────────── pintor de placas ─────────────────────────────

def grid_pts(mask, spacing, rng):
    H, W = mask.shape
    ys = np.arange(spacing / 2, H, spacing); xs = np.arange(spacing / 2, W, spacing)
    X, Y = np.meshgrid(xs, ys)
    X = X + rng.uniform(-.45, .45, X.shape) * spacing; Y = Y + rng.uniform(-.45, .45, Y.shape) * spacing
    X = np.clip(X, 0, W - 1); Y = np.clip(Y, 0, H - 1)
    keep = mask[Y.astype(int), X.astype(int)]
    X, Y = X[keep], Y[keep]
    o = rng.permutation(len(X))
    return X[o], Y[o]


def edge_band(gid, layer_mask, rad):
    e = np.zeros_like(layer_mask)
    e[:, 1:] |= gid[:, 1:] != gid[:, :-1]; e[1:, :] |= gid[1:, :] != gid[:-1, :]
    e = binary_dilation(e, iterations=max(int(rad), 1))
    return e & layer_mask


def paint_layer(ref, gid, layer_mask, flow, passes, seed, under_blur=3.0, extra=None):
    """Pinta una capa: fondo fino (la referencia desenfocada ~1,5 px de salida) y pasadas de espátula de gruesa a fina,
    cada trazo confinado a su grupo de forma. passes: [(radio, separación×radio, 'all'|'edge'|máscara)]."""
    H, W = gid.shape
    cv = Canvas(W, H)
    cv.rgb[:] = gaussian_filter(ref, (under_blur, under_blur, 0)); cv.a[:] = layer_mask
    rng = np.random.default_rng(seed); k = 0
    for (rad, sp, where) in passes:
        if isinstance(where, str):
            sel = layer_mask if where == 'all' else edge_band(gid, layer_mask, rad * 1.2)
        else:
            sel = where & layer_mask
        X, Y = grid_pts(sel, rad * sp, rng)
        for x, y in zip(X, Y):
            xi, yi = int(x), int(y); g = gid[yi, xi]
            c = ref[yi, xi]
            a = flow[yi, xi] + np.radians(rng.uniform(-13, 13))
            rr = rad * rng.uniform(.7, 1.3)
            L = rr * rng.uniform(1.7, 3.1); Wd = rr * rng.uniform(.95, 1.45)
            sx = int(np.clip(x - np.cos(a) * L * .45, 0, W - 1)); sy = int(np.clip(y - np.sin(a) * L * .45, 0, H - 1))
            c2 = ref[sy, sx] if gid[sy, sx] == g else c
            c2 = np.clip(mix(c, c2, .7) * (1 + rng.normal(0, .045, 3)), 0, 1)
            knife(cv, x, y, a, L, Wd, c, c2, seed=seed * 1000003 + k, clip=gid, gid=g)
            k += 1
    if extra: extra(cv)
    return cv, k


def paint_dual(refs, gid, layer_mask, flow, passes, seed, keyfn, under_blur=3.0):
    """Como paint_layer, pero pinta a la vez varias versiones de color (refs) con trazos idénticos (misma forma,
    misma altura) y guarda, por píxel, la clave del trazo que quedó encima (keyfn(x, y) del centro del trazo):
    así una versión puede sustituir a la otra trazo a trazo («el color re-puesto por la espátula»)."""
    H, W = gid.shape
    cvs = []
    for ref in refs:
        cv = Canvas(W, H); cv.rgb[:] = gaussian_filter(ref, (under_blur, under_blur, 0)); cv.a[:] = layer_mask; cvs.append(cv)
    Y, X = np.mgrid[0:H, 0:W].astype(f32)
    key = keyfn(X, Y).astype(f32)
    rng = np.random.default_rng(seed); k = 0
    for (rad, sp, where) in passes:
        if isinstance(where, str):
            sel = layer_mask if where == 'all' else edge_band(gid, layer_mask, rad * 1.2)
        else:
            sel = where & layer_mask
        Xs, Ys = grid_pts(sel, rad * sp, rng)
        for x, y in zip(Xs, Ys):
            xi, yi = int(x), int(y); g = gid[yi, xi]
            a = flow[yi, xi] + np.radians(rng.uniform(-13, 13))
            rr = rad * rng.uniform(.7, 1.3)
            L = rr * rng.uniform(1.7, 3.1); Wd = rr * rng.uniform(.95, 1.45)
            sx = int(np.clip(x - np.cos(a) * L * .45, 0, W - 1)); sy = int(np.clip(y - np.sin(a) * L * .45, 0, H - 1))
            nz = rng.normal(0, .045, 3)
            kv = float(keyfn(np.float32(x), np.float32(y)))
            for ref, cv in zip(refs, cvs):
                c = ref[yi, xi]
                c2 = ref[sy, sx] if gid[sy, sx] == g else c
                c2 = np.clip(mix(c, c2, .7) * (1 + nz), 0, 1)
                r = knife(cv, x, y, a, L, Wd, c, c2, seed=seed * 1000003 + k, clip=gid, gid=g)
            if r is not None:
                sl, m = r; key[sl] = np.where(m > .5, kv, key[sl])
            k += 1
    return cvs, key, k
