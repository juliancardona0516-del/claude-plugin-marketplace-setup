"""Las tres placas pintadas (fondos casi fijos), por capas para el parallax.

A  el nido en la cumbre del risco, al atardecer (escenas 1, 3, 4 y el plano final)
B  la pared del risco, con el aire abierto y el valle debajo (escena 2)
C  el valle dorado desde el borde del risco (escena 5)

Cada capa = referencia de valores (planificada a 480 px de ancho) + mapa de grupos de forma + campo de dirección;
se pinta a espátula al doble de resolución, con luz rasante, y se guarda premultiplicada a 1080×1920.
Coordenadas de diseño en píxeles de salida (1×).
"""
import os, sys, time
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter, zoom
from scipy.spatial import cKDTree
import impasto as I
from impasto import hx, f32, c01, ss, mix

W, H = 1080, 1920; W2, H2 = 2 * W, 2 * H
HERE = os.path.dirname(os.path.abspath(__file__)); BUILD = os.path.join(HERE, 'build')


def grid():
    Y, X = np.mgrid[0:H2, 0:W2].astype(f32)
    return (Y + .5) / 2, (X + .5) / 2                     # en unidades 1×


def smooth_noise(shape, cell, seed):
    r = np.random.default_rng(seed); h, w = shape
    sm = r.standard_normal((int(h / cell) + 3, int(w / cell) + 3)).astype(f32)
    sm = gaussian_filter(sm, 1.0)
    z = zoom(sm, (h / (sm.shape[0] - 2), w / (sm.shape[1] - 2)), order=1)[:h, :w]
    return z / (np.abs(z).max() + 1e-6)


def poly_mask(pts, smooth=0):
    im = Image.new('L', (W2, H2), 0); ImageDraw.Draw(im).polygon([(2 * x, 2 * y) for x, y in pts], fill=255)
    m = np.asarray(im, f32) / 255
    return m > .5


def gradient_stops(Y, stops):
    ys = np.array([s[0] for s in stops], f32); cs = np.array([hx(s[1]) for s in stops], f32)
    out = np.empty(Y.shape + (3,), f32)
    for c in range(3): out[..., c] = np.interp(Y, ys, cs[:, c])
    return out


def voronoi(mask, cell, seed, X, Y, stretch=1.0):
    """Facetas (celdas de Voronoi) dentro de la máscara: índice de celda por píxel y semillas (1×)."""
    r = np.random.default_rng(seed)
    ys, xs = np.nonzero(mask[::8, ::8]); ys = ys * 4.; xs = xs * 4.
    n = max(int(mask.sum() / 4 / cell ** 2), 4)
    idx = r.choice(len(xs), n, replace=False)
    pts = np.stack([xs[idx] + r.uniform(0, 4, n), ys[idx] * stretch + r.uniform(0, 4, n)], 1)
    tree = cKDTree(pts)
    q = np.stack([X[::2, ::2].ravel(), Y[::2, ::2].ravel() * stretch], 1)
    _, lab = tree.query(q, workers=4)
    lab = lab.reshape(H, W).repeat(2, 0).repeat(2, 1)
    return lab, pts


# ───────────────────────────── piezas comunes ─────────────────────────────

def sky_layer(stops, glow, seed):
    Y, X = grid()
    ref = gradient_stops(Y, stops)
    gx, gy, gr, gc, gs = glow
    d = np.sqrt(((X - gx) / 1.25) ** 2 + (Y - gy) ** 2) / gr
    g = (np.exp(-d * d * 2.2) * gs)[..., None]
    ref = ref * (1 - g) + hx(gc) * g
    n = smooth_noise((H2, W2), 90, seed)
    ref = np.clip(ref * (1 + .035 * n[..., None]), 0, 1)
    band = np.floor((Y + 22 * np.sin(X / 190 + seed) + 10 * np.sin(X / 77 + 2 * seed)) / 85).astype(np.int32)
    gid = 1 + np.clip(band, 0, 40)
    flow = (-.06 + .07 * np.sin(X / 260 + seed) + .04 * np.sin(Y / 140)).astype(f32)
    mask = np.ones((H2, W2), bool)
    return ref, gid, flow, mask


def cloud_layer(clouds, seed, top='#4f3d66', under='#d9806a', mid='#8a4f6e'):
    Y, X = grid()
    n = smooth_noise((H2, W2), 30, seed) * .35 + smooth_noise((H2, W2), 9, seed + 1) * .12
    best = np.full((H2, W2), 9., f32); which = np.zeros((H2, W2), np.int32); rel = np.zeros((H2, W2), f32)
    for i, (cx, cy, rx, ry) in enumerate(clouds):
        dx = (X - cx) / rx; dy = (Y - cy) / ry
        sh = 1 + .35 * np.clip(dx, -1, 1) ** 2               # base plana, cima redondeada
        d = dx * dx + np.where(dy < 0, dy * dy, (dy * sh) ** 2)
        b = d < best; best = np.where(b, d, best); which = np.where(b, i, which); rel = np.where(b, dy, rel)
    mask = best < (1 + n)
    t = c01(rel * .5 + .55)[..., None]
    ref = np.where(t < .5, mix(hx(top), hx(mid), t * 2), mix(hx(mid), hx(under), (t - .5) * 2)).astype(f32)
    gid = (30 + which * 2 + (rel > .1)).astype(np.int32)
    flow = np.full((H2, W2), -.04, f32)
    return ref, gid, flow, mask


def ridge(X, base, amp, seed, freq=1.0):
    """Cresta de montaña: desplazamiento del punto medio (picos y collados irregulares)."""
    r = np.random.default_rng(seed); xs = X[0]
    n = 2 ** 10; y = np.zeros(n + 1); y[0], y[-1] = r.normal(0, amp), r.normal(0, amp)
    step = n; a = amp * 1.6
    while step > 1:
        h = step // 2
        y[h::step] = (y[:-1:step][:len(y[h::step])] + y[step::step][:len(y[h::step])]) / 2 + r.normal(0, a, len(y[h::step]))
        step = h; a *= .55
    xx = np.linspace(-60, W + 60, n + 1)
    return base + np.interp(xs, xx, y - y.mean())


def far_layer(ranges, haze_top, haze_stops, seed, valley=None):
    """Cordilleras lejanas (violeta frío, filo cálido) y la neblina del valle debajo."""
    Y, X = grid()
    ref = gradient_stops(Y, haze_stops)
    gid = np.full((H2, W2), 49, np.int32)
    flow = np.zeros((H2, W2), f32)
    mask = Y >= haze_top
    for i, (base, amp, col, edge) in enumerate(ranges):
        ry = ridge(X, base, amp, seed + i)
        m = Y >= ry[None, :]
        slope = np.gradient(ry) * 2
        depth = c01((Y - ry[None, :]) / 140)[..., None]
        c = mix(hx(edge), hx(col), ss(0, 1, depth) * .85 + .15)
        hz = c01((Y - ry[None, :]) / 420)[..., None]
        c = mix(c, ref, hz * .5)
        ref = np.where(m[..., None], c, ref)
        gid = np.where(m, 50 + i * 30 + (X // 150).astype(np.int32), gid)
        fl = np.arctan(slope)[None, :] * (1 - c01((Y - ry[None, :]) / 120))
        flow = np.where(m, fl, flow)
        mask |= m
    if valley is not None: ref, gid, flow = valley(Y, X, ref, gid, flow)
    return ref.astype(f32), gid, flow.astype(f32), mask


def rock_layer(poly, seed, lit='#a35f4c', dark='#2b2036', cell=34, extra_masks=()):
    Y, X = grid()
    mask = poly_mask(poly)
    lab, pts = voronoi(mask, cell, seed, X, Y)
    r = np.random.default_rng(seed + 7); n = len(pts)
    # normales de gran escala: la masa redondeada de la peña (distancia al borde) + ruido; cada cara toma la media
    from scipy.ndimage import distance_transform_edt
    m1 = mask[::2, ::2]; edt = distance_transform_edt(m1)
    hgt = 70 * np.sqrt(edt / 70) + 34 * smooth_noise(m1.shape, 70, seed + 3) + 12 * smooth_noise(m1.shape, 22, seed + 4)
    gy, gx = np.gradient(hgt)
    nz = 1 / np.sqrt(gx * gx + gy * gy + 1)
    ndl = (-gx * I.LIGHT[0] - gy * I.LIGHT[1] + I.LIGHT[2]) * nz
    l1 = lab[::2, ::2]; cnt = np.bincount(l1.ravel(), minlength=n) + 1e-6
    lam = np.bincount(l1.ravel(), weights=ndl.ravel(), minlength=n) / cnt
    lam = c01((lam - .45) * 2.2 + r.normal(0, .1, n))
    gxy = r.normal(0, .003, (n, 2))                       # cada cara con su degradado plano
    fac = c01(lam[lab] + (X - pts[lab, 0]) * gxy[lab, 0] + (Y - pts[lab, 1]) * gxy[lab, 1])
    top = poly_edge_dist(mask)
    deep = c01(top / 520)                               # más abajo, más sombra
    tone = c01(fac * (1 - .65 * deep))
    ref = mix(hx(dark), hx(lit), tone[..., None] ** 1.2)
    ref = ref * (1 + .05 * smooth_noise((H2, W2), 40, seed)[..., None])
    rim = (top < 4).astype(f32) * c01(fac * 1.6)
    ref = mix(ref, hx('#f0a060'), (rim * .55)[..., None])
    gid = (100 + lab).astype(np.int32)
    fa = r.uniform(-1.1, 1.1, n)
    flow = fa[lab].astype(f32)
    return np.clip(ref, 0, 1).astype(f32), gid, flow, mask


def poly_edge_dist(mask):
    """Distancia (1×) desde el borde superior de la forma, columna a columna."""
    first = np.argmax(mask, axis=0).astype(f32)
    has = mask.any(0)
    first = np.where(has, first, 0)
    Yi = np.arange(mask.shape[0], dtype=f32)[:, None]
    return np.maximum(Yi - first[None, :], 0) / 2


def branch_shape(path, widths):
    """Máscara de una rama (trazo grueso con estrechamiento), lado de arriba/abajo y dirección a lo largo."""
    im = Image.new('L', (W2, H2), 0); dr = ImageDraw.Draw(im)
    side = Image.new('L', (W2, H2), 0); ds = ImageDraw.Draw(side)
    ang = Image.new('F', (W2, H2), 0.); da = ImageDraw.Draw(ang)
    P = np.array(path, np.float64); Wd = np.array(widths, np.float64)
    for i in range(len(P) - 1):
        for t in np.linspace(0, 1, 40):
            p = P[i] * (1 - t) + P[i + 1] * t; w = Wd[i] * (1 - t) + Wd[i + 1] * t
            d = P[i + 1] - P[i]; a = np.arctan2(d[1], d[0])
            x, y = 2 * p[0], 2 * p[1]; rr = w
            dr.ellipse([x - rr, y - rr, x + rr, y + rr], fill=255)
            da.ellipse([x - rr - 2, y - rr - 2, x + rr + 2, y + rr + 2], fill=float(a))
            ds.ellipse([x - rr, y - rr, x + rr, y - rr * .15], fill=255)
    return np.asarray(im) > 127, np.asarray(side) > 127, np.asarray(ang, f32)


def fg_branch(branches, seed, bark='#2c1f2a', lit='#a25e3c'):
    mask = np.zeros((H2, W2), bool); top = np.zeros((H2, W2), bool); flow = np.zeros((H2, W2), f32)
    for path, widths in branches:
        m, s, a = branch_shape(path, widths)
        flow = np.where(m & ~mask, a, flow); top |= s & m; mask |= m
    Y, X = grid()
    n = smooth_noise((H2, W2), 12, seed)
    ref = np.where(top[..., None], mix(hx(bark), hx(lit), .55 + .2 * n[..., None]), mix(hx(bark), hx('#4a3446'), .3 + .2 * n[..., None]))
    gid = (300 + top.astype(np.int32) + 2 * (X // 90).astype(np.int32)).astype(np.int32)
    return ref.astype(f32), gid, flow, mask


def needles(cv, tufts, seed):
    """Mechones de agujas de pino (oliva oscuro, filo cálido) en las puntas de la rama."""
    r = np.random.default_rng(seed); k = 0
    for (x, y, rad) in tufts:
        for j in range(int(rad * 1.6)):
            a = r.uniform(-np.pi, 0) if r.uniform() < .8 else r.uniform(0, np.pi)
            L = r.uniform(.5, 1.0) * rad * 2
            cx, cy = 2 * x + np.cos(a) * L * .5, 2 * y + np.sin(a) * L * .5
            c = mix(hx('#26301f'), hx('#5d5a2c'), r.uniform(0, 1)); c2 = hx('#c07a3c') if np.sin(a) < -.5 and r.uniform() < .4 else None
            I.knife(cv, cx, cy, a, L, r.uniform(3, 5), c, c2, seed=seed * 7919 + k, run=.6, hmul=.8); k += 1


def nest_strokes(cv, cx, cy, rx, ry, seed, part, n=650):
    """Palitos del nido. part: 'back' (borde de atrás y cuerpo) o 'front' (borde delantero, va sobre las patas)."""
    r = np.random.default_rng(seed); k = 0
    cols = [hx('#2e2220'), hx('#4a3428'), hx('#62462e'), hx('#7a5c3e'), hx('#3a2c2c'), hx('#8a6440')]
    for i in range(n):
        th = r.uniform(0, 2 * np.pi); rad = np.sqrt(r.uniform(.55, 1.0))
        x = cx + np.cos(th) * rx * rad; y = cy + np.sin(th) * ry * rad + r.normal(0, ry * .12)
        front = np.sin(th) > .05
        if (part == 'front') != front: continue
        a = th + np.pi / 2 + r.normal(0, .55)
        L = r.uniform(30, 105); Wd = r.uniform(4.5, 9)
        c = cols[r.integers(len(cols))] * r.uniform(.8, 1.1)
        lit = c01(.5 - np.sin(th) * .5 + .3 * np.cos(th))
        c = mix(c, hx('#e0a070'), .3 * lit * (y < cy))
        if front: c = c * (.78 + .15 * r.uniform())
        I.knife(cv, 2 * x, 2 * y, a, 2 * L, 2 * Wd, np.clip(c, 0, 1), mix(c, hx('#2a1e1e'), .5), seed=seed * 104729 + i,
                run=.5, slant=.8, hmul=1.2)
        k += 1
    # algunos palos que sobresalen
    for i in range(14 if part == 'back' else 10):
        th = r.uniform(np.pi, 2 * np.pi) if part == 'back' else r.uniform(0, np.pi)
        x = cx + np.cos(th) * rx * 1.02; y = cy + np.sin(th) * ry * 1.02
        a = th + r.normal(0, .5); L = r.uniform(70, 140)
        I.knife(cv, 2 * x, 2 * y, a, 2 * L, 2 * r.uniform(3.5, 6), hx('#5a4030') * r.uniform(.8, 1.2), hx('#2a1e1e'),
                seed=seed * 31 + 900 + i, run=.6, hmul=1.1)


# ───────────────────────────── las placas ─────────────────────────────

SKY_A = [(0, '#221838'), (300, '#2a1d45'), (640, '#3a2553'), (860, '#69345f'), (1000, '#a8485a'), (1100, '#e07a44'),
         (1180, '#f5a955'), (1270, '#f8c070')]

PLATES = {
    'A': dict(
        sky=(SKY_A, (860, 1180, 520, '#ffb466', .40)),
        clouds=[(300, 845, 330, 26), (790, 900, 250, 20), (520, 975, 380, 30), (140, 1020, 200, 18), (960, 800, 170, 14),
                (690, 160, 260, 14)],
        far=dict(ranges=[(1150, 46, '#6a4f7e', '#e89a76'), (1212, 58, '#53406c', '#d98068'), (1290, 70, '#3f3256', '#b8685e')],
                 haze_top=1100, haze=[(1100, '#e08a5a'), (1330, '#b06a68'), (1600, '#6a4a6c'), (1920, '#3a2c4a')]),
        rock=[(-30, 1560), (40, 1520), (120, 1482), (200, 1446), (260, 1408), (330, 1394), (450, 1386), (600, 1382), (720, 1388),
              (800, 1400), (850, 1422), (890, 1470), (925, 1560), (960, 1680), (1000, 1800), (1040, 1930), (-30, 1930)],
        nest=(520, 1388, 300, 72),
        branches=[([(-40, 1612), (60, 1556), (170, 1514), (270, 1490), (352, 1480)], [30, 25, 19, 13, 7]),
                  ([(230, 1496), (268, 1462), (300, 1438)], [8, 6, 4]),
                  ([(80, 1550), (40, 1500), (20, 1470)], [8, 6, 4])],
        tufts=[(300, 1436, 26), (352, 1478, 22), (20, 1468, 24)],
    ),
    'B': dict(
        sky=([(0, '#221838'), (300, '#2a1d45'), (660, '#3a2553'), (900, '#69345f'), (1080, '#a8485a'), (1210, '#e07a44'),
              (1300, '#f5a955'), (1360, '#f8c070')], (820, 1310, 540, '#ffb466', .40)),
        clouds=[(640, 770, 300, 24), (880, 880, 220, 18), (440, 985, 320, 26), (780, 1060, 250, 20), (560, 150, 280, 14)],
        far=dict(ranges=[(1300, 40, '#6a4f7e', '#e89a76'), (1352, 52, '#53406c', '#d98068'), (1420, 64, '#3f3256', '#b8685e')],
                 haze_top=1250, haze=[(1250, '#e08a5a'), (1460, '#c27a5e'), (1700, '#8a5a62'), (1920, '#4a3650')]),
        rock=[(-30, -30), (175, -30), (190, 200), (180, 420), (192, 600), (200, 720), (215, 760), (330, 754), (430, 768),
              (447, 792), (412, 820), (300, 838), (236, 855), (256, 1000), (292, 1180), (322, 1400), (352, 1640), (392, 1930),
              (-30, 1930)],
        nest=(296, 750, 104, 32),
        branches=[([(300, 1532), (380, 1506), (470, 1494), (566, 1490)], [30, 25, 18, 9]),
                  ([(500, 1492), (540, 1460), (570, 1442)], [5, 4, 2.5])],
        tufts=[(566, 1488, 22), (572, 1440, 20)],
    ),
    'C': dict(
        sky=([(0, '#221838'), (300, '#2a1d45'), (600, '#3a2553'), (770, '#69345f'), (890, '#b0505a'), (975, '#e8843e'),
              (1045, '#f8b85a')], (700, 1040, 620, '#ffc070', .45)),
        clouds=[(720, 690, 300, 22), (300, 770, 260, 18), (880, 820, 200, 16), (430, 160, 260, 14)],
        far=dict(ranges=[(990, 34, '#7a5a86', '#f0a878'), (1028, 42, '#5e4a74', '#e29070')],
                 haze_top=960, haze=[(960, '#eaa058'), (1100, '#d89a58'), (1400, '#b8803e'), (1920, '#7a5030')]),
        rock=[(-30, 1322), (80, 1302), (200, 1294), (290, 1312), (350, 1352), (400, 1420), (432, 1520), (452, 1680),
              (482, 1930), (-30, 1930)],
        nest=None,
        branches=[([(392, 1470), (470, 1452), (560, 1442), (646, 1440)], [30, 25, 18, 9]),
                  ([(600, 1441), (640, 1410), (668, 1392)], [4.5, 3.5, 2.5])],
        tufts=[(646, 1438, 22), (668, 1390, 20)],
    ),
}


def valley_C(Y, X, ref, gid, flow):
    """Valle dorado: campos en perspectiva, un río que refleja el cielo, bosquecillos oscuros."""
    yh = 1050
    m = Y > yh
    depth = c01((Y - yh) / 870)                               # 0 en el horizonte, 1 abajo
    lab, pts = voronoi(m, 46, 77, X, Y, stretch=2.6)
    r = np.random.default_rng(5); n = len(pts)
    pal = np.array([hx('#e2b050'), hx('#cf9640'), hx('#b98a3c'), hx('#d8a858'), hx('#a8763a'), hx('#c49a4a'), hx('#8a6a34')])
    cc = pal[r.integers(len(pal), size=n)] * r.uniform(.88, 1.08, (n, 1))
    fields = cc[lab]
    forest = r.uniform(0, 1, n) < .22
    cc[forest] = hx('#4e4426') * r.uniform(.8, 1.1, (forest.sum(), 1))
    fields = cc[lab]
    nn = smooth_noise((H2, W2), 60, 9)
    hills = .82 + .26 * np.sin((Y - yh) / (14 + 70 * depth) + 2.2 * nn + X / 400)     # lomas: franjas de luz y sombra
    fields = fields * (hills * (1.08 - .5 * depth))[..., None]
    haze = hx('#e2a058')
    fields = mix(haze, fields, (ss(0, .32, depth) * .8 + .2)[..., None])
    xr = 560 + (230 * np.sin((Y - yh) / 200 + .6) + 60 * np.sin((Y - yh) / 77)) * (.25 + depth)
    wr = 6 + 70 * depth ** 1.6
    river = (np.abs(X - xr) < wr) & m
    rc = mix(hx('#eeb478'), hx('#9a6a5a'), depth[..., None] * .8)
    out = np.where(m[..., None], np.where(river[..., None], rc, fields), ref)
    g = np.where(m, np.where(river, 199, 150 + lab % 40), gid).astype(np.int32)
    fl = np.where(m, (r.uniform(-.25, .25, n)[lab] * (1 - depth * .5)), flow).astype(f32)
    return out.astype(f32), g, fl


def make_plate(name, cache=True):
    path = os.path.join(BUILD, f'placa_{name}.npz')
    if cache and os.path.exists(path):
        z = np.load(path); return {k: z[k].astype(f32) for k in z.files}
    os.makedirs(BUILD, exist_ok=True)
    P = PLATES[name]; out = {}; t0 = time.time(); seed = ord(name) * 10
    # cielo
    ref, gid, flow, mask = sky_layer(*P['sky'], seed)
    cv, k = I.paint_layer(ref, gid, mask, flow, [(50, 1.2, 'all'), (32, 1.9, 'all'), (22, 1.6, 'edge')], seed + 1, under_blur=4)
    out['sky'] = I.premul_down(cv, I.shade(cv, k=.42)); nk = k
    # nubes
    ref, gid, flow, mask = cloud_layer(P['clouds'], seed + 2)
    cv, k = I.paint_layer(ref, gid, mask, flow, [(22, 1.2, 'all'), (11, 1.2, 'edge')], seed + 3)
    out['clouds'] = I.premul_down(cv, I.shade(cv, k=.6)); nk += k
    # lejos: cordilleras y valle
    f = P['far']
    ref, gid, flow, mask = far_layer(f['ranges'], f['haze_top'], f['haze'], seed + 4, valley=valley_C if name == 'C' else None)
    cv, k = I.paint_layer(ref, gid, mask, flow, [(30, 1.25, 'all'), (15, 1.3, 'edge'), (8, 1.3, 'edge')], seed + 5)
    out['far'] = I.premul_down(cv, I.shade(cv, k=.7)); nk += k
    # roca (+ nido de atrás)
    ref, gid, flow, mask = rock_layer(P['rock'], seed + 6)
    nest = P['nest']
    if nest:
        cx, cy, rx, ry = nest; Y, X = grid()
        cup = ((X - cx) / (rx * .80)) ** 2 + ((Y - cy + ry * .2) / (ry * .62)) ** 2 < 1
        body = ((X - cx) / rx) ** 2 + ((Y - cy) / ry) ** 2 < 1
        ref = np.where(body[..., None], np.where(cup[..., None], hx('#1e1620'), hx('#4a3830')), ref).astype(f32)
        gid = np.where(body, np.where(cup, 250, 251), gid); mask = mask | body
    extra = (lambda c: nest_strokes(c, *nest, seed + 8, 'back')) if nest else None
    cv, k = I.paint_layer(ref, gid, mask, flow, [(28, 1.2, 'all'), (14, 1.2, 'all'), (7, 1.2, 'edge')], seed + 7, extra=extra)
    out['mid'] = I.premul_down(cv, I.shade(cv)); nk += k
    if nest:
        cv = I.Canvas(W2, H2); nest_strokes(cv, *nest, seed + 9, 'front')
        out['front'] = I.premul_down(cv, I.shade(cv))
    # rama cercana
    ref, gid, flow, mask = fg_branch(P['branches'], seed + 10)
    cv, k = I.paint_layer(ref, gid, mask, flow, [(9, 1.0, 'all'), (5, 1.0, 'edge')], seed + 11, under_blur=1.5,
                          extra=None)
    out['fg'] = I.premul_down(cv, I.shade(cv, k=1.0)); nk += k
    print(f'  placa {name}: {nk} trazos de espátula en {time.time() - t0:.0f} s', flush=True)
    np.savez(path, **{k: v.astype(np.float16) for k, v in out.items()})
    return out


if __name__ == '__main__':
    for nm in (sys.argv[1:] or 'ABC'):
        L = make_plate(nm, cache=False)
        img = np.zeros((H, W, 3), f32)
        for k in ('sky', 'clouds', 'far', 'mid', 'front', 'fg'):
            if k in L: img = img * (1 - L[k][..., 3:]) + L[k][..., :3]
        Image.fromarray((np.clip(img, 0, 1) * 255 + .5).astype(np.uint8)).save(os.path.join(BUILD, f'placa_{nm}.png'))
