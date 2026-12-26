"""Láminas pintadas una vez → build/placas.npz: absorbancia, cobertura y mapa de nacimiento (cuándo toca el pincel cada punto, 0–1)."""
import math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '.venv', 'cv'))
import numpy as np, cv2
from acuarela import *
from acuarela import _clip_box
W, H = 1080, 1920; M = 60; TAU = 2 * math.pi; BX, BY = 560., 1306.
suelo = lambda x: BY + 4 + 104 * ((np.asarray(x, float) - BX) / 640) ** 2 + 5 * np.sin(np.asarray(x) / 47.)


class Nace:
    """Mapa de nacimiento: se quedan los tiempos más tempranos."""
    def __init__(s, sh): s.t = np.full((sh.h, sh.w), 9., f32); s.sh = sh
    def linea(s, P, w, t0, t1):
        P = np.asarray(P, float); n = len(P); d = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]; d /= d[-1] + 1e-9; w = np.broadcast_to(w, n); im = np.full_like(s.t, 9.)
        for i in range(n - 1, 0, -1): a, b = [tuple(int(round(v)) for v in s.sh.px(*P[j])) for j in (i - 1, i)]; cv2.line(im, a, b, float(t0 + (t1 - t0) * d[i]), max(1, int(w[i] + 7)))
        s.t = np.minimum(s.t, im)
    def mancha(s, x, y, r, t0, t1):
        im = np.full_like(s.t, 9.); X, Y = s.sh.px(x, y); n = 6
        for i in range(n, 0, -1): cv2.circle(im, (int(X), int(Y)), int(r * i / n) + 2, float(t0 + (t1 - t0) * i / n), -1)
        s.t = np.minimum(s.t, im)


def camino(p, a, l, r, curva=0., ruido=.16, paso=14, grav=0.):
    P = [p]; n = max(3, int(l / paso))
    for i in range(n): a += curva / n + r.normal(0, ruido) * .5 + grav * math.cos(a) / n; p = (p[0] + math.cos(a) * paso, p[1] + math.sin(a) * paso); P.append(p)
    return np.array(P), a


def cielo():
    sh = Sheet(W + 2 * M, 1440, 1., -M, 0, 1); yy, xx = np.mgrid[0:sh.h, 0:sh.w].astype(f32); X = xx - M
    glaze(sh, (.50 - .34 * yy / 1300 + .10 * sh.flow).clip(0, 1), '#8cc3dc', 1.); glaze(sh, np.exp(-((yy - 1230) / 300) ** 2) * (.5 + .12 * sh.flow), '#ffd9a0', .9); glaze(sh, np.exp(-(((X - 830) / 420) ** 2 + ((yy - 1020) / 330) ** 2)) * .55, '#ffc98a', .8)
    r = np.hypot(X - 860, yy - 960); sh.A *= (1 - .95 * np.exp(-(np.maximum(r - 62, 0) / 46) ** 1.1))[..., None]; sh.A += (.32 * np.exp(-((r - 122) / 50) ** 2))[..., None] * pig('#ffcf66'); sh.cov[:] = 1
    b = np.zeros((sh.h, sh.w), f32); n = 9                                             # brochazos horizontales, de arriba abajo
    y = yy / sh.h * n + .16 * noise(sh.h, sh.w, 90, 5, 2); k = np.floor(y).clip(0, n - 1); u = xx / sh.w; u = np.where(k % 2 == 0, u, 1 - u); b = (k + u * .9 + .22 * np.abs(y - k - .5)) / n; return sh, b


def nubes():
    out = np.zeros((900, W + 600), f32); r = np.random.default_rng(3)
    for cx, cy, s in ((250, 118, 1.1), (900, 170, .9), (1350, 90, 1.), (720, 800, .8), (180, 850, .7), (1300, 760, .8)):
        for j in range(8): cv2.ellipse(out, (int(cx + r.uniform(-120, 120) * s), int(cy + r.uniform(-12, 16) * s)), (int(r.uniform(40, 90) * s), int(r.uniform(14, 30) * s)), 0, 0, 360, float(r.uniform(.5, .95)), -1)
    return cv2.GaussianBlur(out, (0, 0), 7) * (1 + .35 * noise(900, W + 600, 40, 8, 2)).clip(.3, 1.3)


def lomas():
    out = []
    for i, (base, amp, c, d, cell) in enumerate(((1212, 62, '#9fb6d8', .62, 13), (1262, 40, '#a9c592', .72, 18))):
        sh = Sheet(W + 2 * M + 80, 1500, 1., -M - 40, 0, 2 + i); n = 90; x = np.linspace(-M - 40, W + M + 40, n); y = base - amp * (noise1(n, cell, 11 + i * 9) * .7 + noise1(n, cell / 3, 12 + i * 9) * .3); wash(sh, [(x[0], 1500)] + list(zip(x, y)) + [(x[-1], 1500)], c, d, rough=2, seed=20 + i, edge=.55)
        if i:
            r = np.random.default_rng(4)
            for j in range(22):
                q = r.uniform(-60, W + 60); yb = np.interp(q, x, y) + r.uniform(2, 20); h = r.uniform(34, 70); stroke(sh, [(q, yb), (q, yb - h * .5)], 5, '#7a5236', .8, profile='trunk', seed=j)
                for z in range(4): wash(sh, ellipse_pts(q + r.uniform(-.14, .14) * h, yb - h * .68 + r.uniform(-.1, .1) * h, h * .22, h * .2), '#6f9a5c', .4, rough=3, seed=j * 9 + z, passes=1)
        ho = suelo(np.arange(sh.w) - M - 40)[None] + 30 + 14 * noise(1, sh.w, 60, 4, 2); mk = np.clip((ho - np.arange(sh.h)[:, None]) / 26, 0, 1).astype(f32); sh.A *= mk[..., None]; sh.cov *= mk
        u = (np.arange(sh.w) / sh.w)[None] + .05 * noise(sh.h, sh.w, 60, 9 + i, 2); out.append((sh, np.broadcast_to(u, (sh.h, sh.w)).astype(f32)))
    return out


def tierra():
    """Dos versiones del mismo suelo: el prado cerrado y el corte transparente."""
    x = np.linspace(-M, W + M, 160); y = suelo(x); borde = [(-M, H + 20)] + list(zip(x, y)) + [(W + M, H + 20)]; r = np.random.default_rng(7); xx = np.arange(W + 2 * M) - M
    a = Sheet(W + 2 * M, H, 1., -M, 0, 5); wash(a, borde, '#a9c766', .95, rough=2, seed=31, edge=.4); yy = np.arange(H)[:, None]; glaze(a, (np.clip((yy - suelo(xx)[None]) / 620, 0, 1) * np.ones((1, a.w))).astype(f32), '#5f9450', .75)
    for i in range(900): q = r.uniform(-40, W + 40); h = suelo(q) + 16 + 590 * r.random() ** .9; l = 10 + 30 * (h - BY) / 600; stroke(a, [(q, h), (q + r.uniform(-7, 7), h - l * .6), (q + r.uniform(-14, 14), h - l)], 2.4 + l * .06, ['#5f8f45', '#7aa850', '#4d7d45'][i % 3], .55, profile='tip', bristles=0, dry=0, seed=i, edge=0)
    for i in range(80): q = r.uniform(-40, W + 40); h = suelo(q) + 30 + 560 * r.random(); [wash(a, ellipse_pts(q + 6 * math.cos(z), h + 6 * math.sin(z), 5, 4), ['#e8a13c', '#d9695c', '#a78bd0'][i % 3], .8, rough=.6, seed=i, passes=1) for z in (0, 2.1, 4.2)]
    b = Sheet(W + 2 * M, H, 1., -M, 0, 6); wash(b, borde, '#f0d9b0', .55, rough=2, seed=33, edge=.8)
    for k, (dy, c, d) in enumerate(((22, '#dcb482', .42), (190, '#e9c79c', .34), (330, '#d3a788', .40), (470, '#b9a3a8', .42))): q_ = .95 - .15 * k; z = suelo(x) * q_ + BY * (1 - q_) + dy + 14 * noise1(160, 17, 40 + k) + 8 * np.sin(x / 90 + k); wash(b, [(-M, H + 20)] + list(zip(x, z)) + [(W + M, H + 20)], c, d, rough=3, seed=50 + k, edge=.7, passes=2)
    for i in range(130): q = r.uniform(-40, W + 40); h = suelo(q) + 50 + 560 * r.random(); s = r.uniform(3, 19) * (.6 + .5 * (h - BY) / 600); wash(b, ellipse_pts(q, h, s * 1.3, s * .8, r.uniform(-.4, .4)), ['#b59a86', '#a7a3a6', '#c9a27c', '#9a8a90'][i % 4], .55, rough=s * .10, seed=200 + i, passes=2, edge=.9)
    z = np.linspace(0, 5.2 * math.pi, 90); stroke(b, np.stack([905 + 3.1 * z ** .95 * np.cos(z), 1745 + 3.1 * z ** .95 * np.sin(z)], 1), 5, '#8a6c62', .55, profile='even', bristles=0, dry=.1, seed=3, smooth=False)   # caracol fósil
    for s_ in (a, b):
        for i in range(330): q = r.uniform(-40, W + 40); h = suelo(q) + 5; l = r.uniform(12, 36); stroke(s_, [(q, h), (q + r.uniform(-4, 6), h - l * .6), (q + r.uniform(-8, 13), h - l)], 4.2, ['#6f9c46', '#8bb552', '#557f42'][i % 3], .7, profile='tip', bristles=0, dry=0, seed=700 + i, edge=0, cover=False)
        k = np.clip((np.arange(H)[:, None] - suelo(xx)[None]) / 26, 0, 1); 
    wash(b, list(zip(x, y - 3)) + list(zip(x[::-1], (y + 20 + 6 * noise1(160, 5, 3))[::-1])), '#7ea54c', .8, rough=2, seed=90, edge=.3); u = (np.arange(a.w) / a.w)[None] * .55 + np.arange(H)[:, None] / H * .5 - .28 + .05 * noise(H, a.w, 70, 12, 2); return a, b, np.clip(u / .75, 0, 1).astype(f32)


def raices():
    sh = Sheet(W + 2 * M, H, 1., -M, 0, 8); N_ = Nace(sh); r = np.random.default_rng(26); vel = 1 / 1250.; L = []
    def raiz(p, a, l, w, t0, d, cur):
        P, a1 = camino(p, a, l, r, cur, .17 if d else .11, 13, .10); P = P[P[:, 1] > BY - 8]; n = len(P)
        if n < 4: return
        t1 = t0 + l * vel; L.append((P, w, t0, t1, d))
        if w < 3.2: return
        for j in range(int(r.integers(3, 6) if d == 0 else r.integers(2, 4))): i = int(n * r.uniform(.22, .92)); q = i / n; sg = r.choice([-1, 1]); da = math.atan2(*(P[min(i + 1, n - 1)] - P[i - 1])[::-1]); raiz(tuple(P[i]), da + sg * r.uniform(.45, .95), l * r.uniform(.34, .58), w * (1 - .55 * q) * r.uniform(.42, .60), t0 + (t1 - t0) * q, d + 1, -sg * r.uniform(.1, .9))
    for dx, a, l, w, cur in ((-46, 2.90, 560, 44, -.55), (-34, 2.42, 640, 50, -.35), (-16, 1.98, 640, 46, .10), (2, 1.58, 600, 54, .05), (20, 1.18, 640, 48, -.15), (36, .74, 640, 50, .35), (48, .26, 560, 42, .60)): raiz((BX + dx, BY - 4), a, l, w, .0, 0, cur)
    for P, w, t0, t1, d in sorted(L, key=lambda v: v[1]):
        pr = lambda u: (1 - u) ** .75 * .93 + .07; c = ['#8a4f2c', '#94582f', '#a0683c', '#ad7a4c'][min(d, 3)]; s = len(L) + int(w * 97); stroke(sh, P, w, c, 1.05, profile=pr, bristles=7 if w > 12 else 2, dry=.10, rough=.12, seed=s, body=.8, edge=.8, smooth=False)
        if w > 9: stroke(sh, P + [w * .16, w * .10], w * .5, '#5b2f22', .65, profile=pr, bristles=4, dry=.35, seed=s + 1, body=.5, edge=.3, smooth=False, cover=False)
        N_.linea(P, w * pr(np.linspace(0, 1, len(P))), t0, t1)
    t = N_.t; mx = t[t < 9].max(); t[t < 9] /= mx; return sh, t


def arbol():
    Y0 = 700; sh = Sheet(W + 2 * M, 760, 1., -M, Y0, 9); N_ = Nace(sh); r = np.random.default_rng(15); R = []; pts = []
    def rama(p, a, l, w, t0, d):
        P, a1 = camino(p, a, l, r, r.uniform(-.5, .5), .16, 11); P[:, 1] = np.where(P[:, 1] > 1120, 1120 + (P[:, 1] - 1120) * .25, np.where(P[:, 1] < 850, 850 - 46 * np.tanh((850 - P[:, 1]) / 60) * (.4 + .6 * abs(math.sin(p[0] * .7))), P[:, 1])); t1 = t0 + .05 + .06 * l / 150; R.append((P, w, t0, t1, d))
        if d >= 2: pts.append(P[-1]); pts.append(P[len(P) // 2])
        if d >= 4 or w < 3: return
        for j in range(3 if d < 2 else 2): rama(tuple(P[-1] if j < 2 else P[int(len(P) * .6)]), a1 + (j - .5 if j < 2 else r.choice([-1.2, 1.2])) * r.uniform(.6, 1.0), l * r.uniform(.66, .86), w * r.uniform(.56, .70), t1 - .02, d + 1)
    for a, w, l in ((-2.62, 40, 150), (-2.05, 50, 140), (-1.50, 48, 132), (-.98, 48, 142), (-.50, 38, 150)): rama((BX + 34 * math.cos(a), BY - 170), a, l, w, .14, 1)
    tr = [(BX - 118, BY + 16), (BX - 74, BY - 14), (BX - 58, BY - 80), (BX - 66, BY - 150), (BX - 84, BY - 212), (BX + 86, BY - 212), (BX + 64, BY - 146), (BX + 60, BY - 76), (BX + 80, BY - 12), (BX + 126, BY + 18), (BX + 40, BY + 8), (BX - 30, BY + 10)]
    pts = np.array(pts); hoj = []                                                   # copa: manchas grandes detrás, hojas sueltas encima
    copa = [(BX + 10 + 425 * q * math.cos(a), 996 + 168 * q * math.sin(a) - 26 * math.cos(3 * a)) for q, a in zip(np.sqrt(r.random(92)), r.uniform(0, TAU, 92))]
    for i, (x, y) in enumerate(copa): t0 = .40 + .28 * i / 92; s = r.uniform(40, 72); y = max(y, 836); wash(sh, ellipse_pts(x, y, s * 1.1, s * .8, r.uniform(-.4, .4)), ['#7fa650', '#96b858', '#6a9550', '#b2c260'][i % 4], (.34 if y < 1000 else .42), rough=s * .16, seed=400 + i, passes=2, edge=.6); N_.mancha(x, y, s * 1.4, t0, t0 + .08)
    for P, w, t0, t1, d in sorted(R, key=lambda v: v[4]): stroke(sh, P, w, '#6e4a36', 1., profile='trunk', bristles=5 if w > 14 else 1, dry=.15, seed=int(w * 53 + P[0, 0]), body=.8, edge=.7, smooth=False); N_.linea(P, w, t0, t1)
    for i in range(34): q = math.sqrt(r.random()); a = r.uniform(0, TAU); x, y = BX + 10 + 400 * q * math.cos(a), max(990 + 150 * q * math.sin(a), 846); s = r.uniform(24, 44); m, x0, y0 = raster(sh, ellipse_pts(x, y, s * 1.2, s * .8)); m = gaussian_filter(m, 5) * .75; g = _clip_box(sh, m, x0, y0); Q = np.s_[g[2]:g[2] + g[0].shape[0], g[1]:g[1] + g[0].shape[1]]; sh.A[Q] *= (1 - g[0])[..., None]; t0 = .66 + .2 * i / 34; wash(sh, ellipse_pts(x, y, s * 1.2, s * .8, r.uniform(-.4, .4)), ['#9cbf58', '#b7cc62', '#84ad52'][i % 3], .55, rough=s * .2, seed=900 + i, passes=2, edge=.6)
    for q in range(2):                                                               # tronco opaco que se funde con las ramas
        m, x0, y0 = raster(sh, roughen(tr, 5, 61 + q)); yy = (np.arange(m.shape[0]) + y0)[:, None] + Y0; xx = (np.arange(m.shape[1]) + x0)[None] - M; m = m * np.clip((yy - (BY - 205) - 30 * np.sin(xx / 21.)) / 70, 0, 1)
        if not q: X = np.s_[y0:y0 + m.shape[0], x0:x0 + m.shape[1]]; X = np.s_[X[0].start:min(X[0].stop, sh.h), X[1]]; sh.A[X] *= (1 - .96 * gaussian_filter(m, 1.5))[:X[0].stop - X[0].start, :, None]
        wash_mask(sh, m, x0, y0, '#7d5439', .55, edge=.8)
    N_.linea([(BX, BY + 20), (BX, BY - 100), (BX, BY - 215)], 260, 0, .16)
    for i in range(40): q = r.uniform(-.9, .9); z = [(BX + q * (100 if u < .15 else 58 + 24 * u) + r.normal(0, 3), BY + 6 - 212 * u) for u in np.linspace(r.uniform(0, .3), r.uniform(.6, 1), 7)]; stroke(sh, z, r.uniform(3, 9), ['#4c2f28', '#5e3c2d', '#a97b52'][i % 3], .6, profile='leaf', bristles=2, dry=.4, seed=80 + i, cover=False)
    wash(sh, ellipse_pts(BX + 14, BY - 108, 13, 21, .15), '#3c2420', 1., rough=2, seed=99)
    for i in range(1500):
        x, y = (pts[r.integers(len(pts))] if i % 2 else np.array(copa[r.integers(92)])) + r.normal(0, 1, 2) * [40, 28]
        if y < 792 or y > 1190: continue
        a = r.uniform(0, TAU); l = r.uniform(12, 24); sol = (x - 480) / 700 - (y - 960) / 420; c = ['#4f7f42', '#6c9a48', '#8fb350', '#c1c658', '#3f6b45'][int(np.clip(2 + sol * 1.5 + r.normal(0, 1.1), 0, 4)) if sol > -.3 else r.choice([0, 1, 4])]; stroke(sh, [(x, y), (x + math.cos(a) * l * .5, y + math.sin(a) * l * .5 - 1.5), (x + math.cos(a) * l, y + math.sin(a) * l)], l * .52, c, .72, profile='leaf', bristles=0, dry=0, seed=1000 + i, edge=.5); N_.mancha(x, y, l + 3, .55 + .43 * i / 1500, .57 + .43 * i / 1500)
    # ramas jóvenes con flores
    f = Sheet(W + 2 * M, 760, 1., -M, Y0, 9); F_ = Nace(f); c0 = np.array([BX, 1090.]); al = np.linspace(-math.pi * .97, -math.pi * .03, 26); k = 0
    for i, a in enumerate(al):
        d = pts - c0; q = d @ [math.cos(a), math.sin(a)] - 2.2 * np.abs(d @ [-math.sin(a), math.cos(a)]); p = pts[int(np.argmax(q))]; p = np.array([p[0], max(p[1], 856)]); P, a1 = camino(tuple(p), a + r.normal(0, .15), r.uniform(56, 104), r, r.uniform(-.5, .5), .12, 9); t0 = .55 * r.random(); stroke(f, P, 7, '#8b9a44', 1., profile='trunk', bristles=0, dry=0, seed=i, smooth=False); F_.linea(P, 7, t0, t0 + .16)
        for j in (len(P) - 1, int(len(P) * .72), int(len(P) * .45)):
            x, y = P[j]
            if y < 776: continue
            flor(f, F_, x + r.normal(0, 4), y + r.normal(0, 4), r.uniform(10, 16), t0 + .17 + .12 * r.random(), r, k); k += 1
            z = P[j] + r.normal(0, 9, 2); stroke(f, [tuple(z), tuple(z + [9, -6]), tuple(z + [17, -8])], 8, '#a9c64e', .8, profile='leaf', bristles=0, dry=0, seed=k); F_.mancha(z[0] + 8, z[1] - 4, 16, t0 + .14, t0 + .20)
    for i in range(76): x, y = pts[r.integers(len(pts))] + r.normal(0, 26, 2); y = max(y, 830); flor(f, F_, x, y, r.uniform(8, 14), .30 + .62 * r.random(), r, k); k += 1
    f.t = F_.t; sh.t = N_.t; return sh, f


def flor(sh, N_, x, y, s, t0, r, k):
    m = r.uniform(0, 1); a0 = r.uniform(0, TAU); x0, y0 = [int(v) for v in sh.px(x, y)]; R = int(s * 1.7); Y, X = np.s_[max(y0 - R, 0):y0 + R], np.s_[max(x0 - R, 0):x0 + R]; h, w = sh.A[Y, X].shape[:2]; yy, xx = np.mgrid[0:h, 0:w]; d = np.hypot(xx - (x0 - X.start), yy - (y0 - Y.start)); g = np.clip(1.25 - d / (s * 1.05), 0, 1); sh.cov[Y, X] = np.maximum(sh.cov[Y, X], g); sh.A[Y, X] *= (1 - g)[..., None]
    for j in range(5): a = a0 + TAU * j / 5; wash(sh, ellipse_pts(x + math.cos(a) * s * .62, y + math.sin(a) * s * .62, s * .55, s * .42, a), ['#f2a3b4', '#ee8fa8', '#f7bfc4'][k % 3], .62, rough=s * .05, seed=k * 7 + j, passes=1, edge=1.1)
    wash(sh, ellipse_pts(x, y, s * .24, s * .24), '#d98a2b', 1., rough=.5, seed=k, passes=1); N_.mancha(x, y, s * 1.7, t0, t0 + .10)


def cercanas():
    """Hojas junto a la cámara: grandes, sin foco."""
    sh = Sheet(W + 2 * M, H, 1., -M, 0, 10); r = np.random.default_rng(2)
    for x0, y0, sg in ((-30, 1930, 1), (1110, 1930, -1)):
        for i in range(10): a = -math.pi / 2 + sg * r.uniform(-.1, .85); l = r.uniform(110, 270); p = (x0 + r.uniform(-20, 40) * sg, y0); q = (p[0] + math.cos(a) * l, p[1] + math.sin(a) * l); stroke(sh, [p, ((p[0] + q[0]) / 2 + 14 * sg, (p[1] + q[1]) / 2 - 12), q], r.uniform(26, 48), ['#5c8a46', '#3f6e48', '#83a64c'][i % 3], .8, profile='leaf', bristles=3, dry=.1, seed=i)
    sh.A = cv2.GaussianBlur(sh.A, (0, 0), 5); sh.cov = cv2.GaussianBlur(sh.cov, (0, 0), 5); return sh


def pintar(fn):
    a, ab = cielo(); l = lomas(); p, c, pb = tierra(); r, rb = raices(); t, f = arbol(); z = cercanas(); papel, diente = make_paper(W, H); d = {}
    for n, s in (('cielo', a), ('loma0', l[0][0]), ('loma1', l[1][0]), ('prado', p), ('corte', c), ('raiz', r), ('arbol', t), ('flor', f), ('cerca', z)): d[n] = s.A.astype(np.float16); d[n + '_c'] = s.cov.astype(np.float16)
    np.savez(fn, **d, cielo_t=ab, loma0_t=l[0][1], loma1_t=l[1][1], prado_t=pb, raiz_t=rb, arbol_t=t.t, flor_t=f.t, nubes=nubes(), papel=papel, diente=diente)


if __name__ == '__main__': os.makedirs(os.path.join(HERE, 'build'), exist_ok=True); pintar(os.path.join(HERE, 'build', 'placas.npz')); print('✓ placas')
