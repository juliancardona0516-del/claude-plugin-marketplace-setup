"""Láminas de tinta, pintadas una vez → build/placas.npz: densidad (1 canal), cobertura y orden de pincel de cada capa."""
import math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '.venv', 'cv'))
import numpy as np, cv2
from acuarela import *
W, H = 1080, 1920; M, V = 70, 90; TAU = 2 * math.pi; TI = '#5e5e5e'; A0 = float(pig(TI)[0]); CX, CY = 262., 1500.     # umbral de la casa
ladera = lambda x: 1512 + 96 * np.clip((np.asarray(x, float) - 330) / 500, 0, 2) ** 1.25 - 74 * np.clip((210 - np.asarray(x, float)) / 260, 0, 2) ** 1.2 + 5 * np.sin(np.asarray(x) / 41.)


def hoja(seed): return Sheet(W + 2 * M, H + 2 * V, 1., -M, -V, seed)
def tr(sh, P, w, d, **k): k.setdefault('dry', .35); k.setdefault('bristles', 5 if w > 8 else 1); k.setdefault('cover', False); stroke(sh, P, w, TI, d, **k)


def sierra(seed, picos, base, d, largo, detalle):
    """Montañas shan shui: aguada cargada en la cumbre que se deshace en niebla, contorno, arrugas y puntos de musgo."""
    sh = hoja(seed); r = np.random.default_rng(seed); x = np.arange(sh.w) - M; y = np.full(sh.w, float(base)); n0 = noise1(sh.w, 34, seed) * .6 + noise1(sh.w, 11, seed + 1) * .28 + noise1(sh.w, 4, seed + 2) * .12
    for xc, h, w, p in picos: u = np.abs(x - xc) / w; y = np.minimum(y, base - h * np.clip(1 - u ** p, 0, 1) ** .8 * (1 + .05 * n0))
    y = y + 7 * n0; yy = (np.arange(sh.h) - V)[:, None]; dy = yy - y[None]; dentro = np.clip(dy + .5, 0, 1); ys = gaussian_filter(y, 45); cae = np.exp(-np.maximum(dy, 0) / largo); manch = 1 + .55 * sh.flow + .35 * noise(sh.h, sh.w, 24, seed + 5, 3)
    gy = np.gradient(gaussian_filter(y, 5)); la = np.clip(.75 + .6 * np.tanh(gy * 1.4), .25, 1.4); ks = np.exp(-np.maximum(dy, 0) / 45); lado = la[None] * ks + gaussian_filter(la, 60)[None] * (1 - ks); hay = gaussian_filter(np.clip((base - y - 6) / 70, 0, 1), 5)[None]                                  # una ladera a la luz
    den = dentro * (cae * manch.clip(.15, 2) * lado * d + .5 * d * np.exp(-np.maximum(dy, 0) / 9)); den = den * hay; sh.A += (den * (1 + .25 * sh.gran).clip(.3, 1.8))[..., None] * pig(TI); cov = dentro * hay * np.clip(1.25 * np.exp(-np.maximum(dy - largo * .9, 0) / (largo * .8)), 0, 1); sh.cov = np.maximum(sh.cov, cov.astype(f32))
    if detalle:
        for xc, h, w, p in picos:
            for sg in (-1, 1):                                                         # contorno a dos pinceladas
                q = np.linspace(xc - sg * w * .05, xc + sg * w * .92, 22); q = q[(q > -M) & (q < W + M)]
                if len(q) > 4: tr(sh, np.stack([q, np.interp(q, x, y) + r.normal(0, 1.5, len(q))], 1), 9 * detalle, d * 1.5, profile='brush', dry=.45, seed=int(xc) + sg + 500, rough=.6, smooth=False)
            for i in range(int(46 * detalle * w / 150)):                               # arrugas «fibra de cáñamo»
                q = xc + w * r.uniform(-.85, .85); y0 = np.interp(q, x, y); l = r.uniform(.10, .42) * h; y0 += r.random() ** 1.3 * h * .55; sg = np.sign(q - xc) or 1; k = np.linspace(0, 1, 7); P = np.stack([q + sg * (l * .30 * k + 9 * np.sin(k * 3 + i)), y0 + l * k], 1); f = math.exp(-(y0 - np.interp(q, x, y)) / largo); tr(sh, P, r.uniform(3, 8) * detalle, d * 1.15 * f + .04, profile='leaf', dry=.65, seed=i * 7 + int(xc) + 9000, rough=.5)
            for i in range(int(60 * detalle)): q = xc + w * r.uniform(-.8, .8); y0 = np.interp(q, x, y) + abs(r.normal(0, 26)) - 3; wash(sh, ellipse_pts(q, y0, r.uniform(2, 5), r.uniform(1.6, 3.4), n=10), TI, d * 1.6, rough=.6, seed=i + int(xc), passes=1, cover=False)
            for i in range(int(13 * detalle)): q = xc + w * r.uniform(-.75, .75); y0 = np.interp(q, x, y) + 4; h_ = r.uniform(12, 26) * detalle; tr(sh, [(q, y0), (q + r.uniform(-2, 2), y0 - h_)], 2.6, d * 1.6, profile='trunk', dry=.1, seed=i, smooth=False); [wash(sh, ellipse_pts(q + r.normal(0, 3), y0 - h_ * z, h_ * .30 * (1.15 - z), h_ * .10, n=12), TI, d * 1.3, rough=.8, seed=i + 3, passes=1, cover=False) for z in (.45, .7, .95)]
    ord_ = np.clip(.52 * (x[None] + M) / sh.w + .40 * np.clip(yy - ys[None], 0, 420) / 420 + .15 * noise(sh.h, sh.w, 60, seed + 8, 3), 0, .98); return sh, ord_.astype(f32)


def pino(sh, x, y, h, seed):
    r = np.random.default_rng(seed); P = [(x, y), (x - 10, y - h * .25), (x + 14, y - h * .5), (x - 2, y - h * .75), (x + 26, y - h)]; tr(sh, P, h * .10, 1.7, profile='trunk', dry=.3, bristles=9, seed=seed, rough=.3, cover=True); tr(sh, np.array(P) + [h * .02, 0], h * .035, 1.5, profile='trunk', dry=.6, seed=seed + 1)
    for z, sg, l in ((.42, 1, .42), (.50, -1, .50), (.64, 1, .52), (.72, -1, .40), (.84, 1, .34), (.92, -1, .26), (1.0, 1, .16)):
        i = z * 4; a = np.array([np.interp(i, range(5), [p[0] for p in P]), y - h * z]); L = h * l; Q = [a, a + [sg * L * .4, -L * .02], a + [sg * L * .75, L * .10], a + [sg * L, L * .05]]; tr(sh, Q, h * .028, 1.5, profile='trunk', dry=.2, seed=int(z * 90))
        for q in np.linspace(.3, 1.05, max(3, int(L / 17))):                            # agujas en abanico
            c = a + [sg * L * q, L * .08 * math.sin(q * 2.6) - 4]; s = h * r.uniform(.055, .085); wash(sh, ellipse_pts(c[0], c[1] - s * .35, s * 1.1, s * .5, n=16), TI, .5, rough=2, seed=int(q * 99 + z * 7), passes=1, soft=2)
            for b in np.linspace(math.pi * 1.02, math.pi * 1.98, 13): tr(sh, [c, c + [math.cos(b) * s * r.uniform(.9, 1.25), math.sin(b) * s * r.uniform(.7, 1.)]], 1.9, 1.5, profile='tip', dry=0, bristles=0, seed=int(b * 50), smooth=False, edge=0)


def tierra():
    sh = hoja(40); r = np.random.default_rng(40); x = np.arange(sh.w) - M; y = ladera(x) + 4 * noise1(sh.w, 13, 3); yy = (np.arange(sh.h) - V)[:, None]; dy = yy - y[None]; dentro = np.clip(dy + .5, 0, 1); sh.cov = dentro.astype(f32); m = noise(sh.h, sh.w, 110, 41, 3)
    den = dentro * (.30 * np.exp(-np.maximum(dy, 0) / 60) + .16 + .30 * np.clip(m, 0, 2) + .75 * np.clip((dy - 210) / 240, 0, 1) ** 1.3 * (1 + .4 * m)); s_ = np.interp(yy[:, 0], [1505, 1600, 1720, 1900], [262, 330, 292, 470]); s_ = gaussian_filter(s_, 34, mode='nearest'); an = np.interp(yy[:, 0], [1505, 1600, 1720, 1900], [17, 26, 40, 66]); sen = np.exp(-(np.abs(x[None] - s_[:, None] - 6 * m) / an[:, None]) ** 4) * (yy > 1500); den = den * (1 - .93 * sen); sh.A += (den.clip(0) * (1 + .25 * sh.gran).clip(.3, 1.8))[..., None] * pig(TI)
    q = np.linspace(-M, W + M, 60); [tr(sh, np.stack([q[a:b], np.interp(q[a:b], x, y)], 1), 13, 1.25, profile='brush', dry=.5, bristles=8, seed=a, rough=.6) for a, b in ((0, 17), (14, 34), (31, 48), (45, 60))]
    for i in range(210):
        u = r.uniform(-60, W + 60); v = np.interp(u, x, y) + 14 + 420 * r.random() ** 1.2; l = r.uniform(30, 95)
        if abs(u - np.interp(v, yy[:, 0], s_)) < np.interp(v, yy[:, 0], an) + 14: continue
        k = np.linspace(0, 1, 6); sl = np.interp(u + 20, x, y) - np.interp(u, x, y); tr(sh, np.stack([u + l * k, v + sl / 20 * l * k + 7 * np.sin(k * 3)], 1), r.uniform(4, 11), .55 + .5 * r.random(), profile='leaf', dry=.7, seed=i, rough=.6)
    for i in range(260):
        u = r.uniform(-60, W + 60); v = np.interp(u, x, y) + (r.uniform(-2, 8) if i % 2 else 430 * r.random()); 
        if abs(u - np.interp(v, yy[:, 0], s_)) < np.interp(v, yy[:, 0], an) + 8: continue
        [tr(sh, [(u + z * 3, v), (u + z * 6 + 2, v - l * .6), (u + z * 11 + 5, v - l)], 2.6, 1.3, profile='tip', dry=0, bristles=0, seed=i, edge=0) for z, l in zip((-1, 0, 1), r.uniform(10, 27, 3))]
    for i in range(9):                                                                 # matas altas
        u = [560, 610, 655, 760, 40, 150, 880, 700, 500][i]; v = [1650, 1668, 1655, 1760, 1690, 1740, 1700, 1640, 1790][i]
        for z in np.linspace(-1, 1, 11): l = r.uniform(38, 78) * (1 - .35 * abs(z)); tr(sh, [(u + z * 9, v), (u + z * 17 + 3, v - l * .6), (u + z * 34 + 9, v - l)], 4.4, 1.5, profile='tip', dry=.2, bristles=0, seed=i * 20 + int(z * 9), edge=0)
    pino(sh, 92, float(np.interp(92, x, y)) + 16, 330, 3); casa(sh, CX, CY); d = np.hypot(x[None] - CX, (yy - CY + 40) * 1.1); ord_ = np.clip(d / 900 * .9 + .08 * m, 0, .98); return sh, ord_.astype(f32), np.exp(-(d / 235) ** 4).astype(f32)


def casa(sh, x, y):
    """Casa de ladera con la puerta abierta: el interior es papel sin pintar, la luz de la casa."""
    def lim(P): m, x0, y0 = raster(sh, P); Q = np.s_[y0:y0 + m.shape[0], x0:x0 + m.shape[1]]; sh.A[Q] *= (1 - m)[..., None]; sh.cov[Q] = np.maximum(sh.cov[Q], m)
    par = [(x - 92, y + 8), (x - 88, y - 82), (x + 96, y - 82), (x + 100, y + 8)]; tej = [(x - 132, y - 72), (x - 104, y - 84), (x - 66, y - 146), (x - 58, y - 152), (x + 66, y - 152), (x + 74, y - 146), (x + 112, y - 84), (x + 140, y - 72)]; lim(par); lim(tej); wash(sh, par, TI, .42, rough=1, seed=1, edge=.3); puerta = [(x - 27, y + 9), (x - 27, y - 62), (x + 27, y - 62), (x + 27, y + 9)]; lim(puerta)
    for sg in (-1, 1): h_ = [(x + sg * 27, y + 9), (x + sg * 27, y - 62), (x + sg * 49, y - 56), (x + sg * 49, y + 15)]; lim(h_); wash(sh, h_, TI, 1.15, rough=.5, seed=5, edge=.4); tr(sh, [(x + sg * 38, y - 52), (x + sg * 38, y + 6)], 2, 1.5, profile='even', dry=.1, seed=2, smooth=False)
    for a, b, w in (((x - 27, y - 63), (x + 27, y - 63), 6), ((x - 90, y - 80), (x - 91, y + 9), 6), ((x + 97, y - 80), (x + 99, y + 9), 6), ((x - 96, y + 10), (x - 27, y + 11), 5), ((x + 27, y + 11), (x + 106, y + 9), 5)): tr(sh, [a, b], w, 1.9, profile='even', dry=.15, seed=int(w), smooth=False)
    wash(sh, tej, TI, 1.0, rough=2, seed=8, edge=.5)
    for i in range(17): u = i / 16; a = (x - 62 + 132 * u, y - 150); b = (x - 122 + 252 * u, y - 78 + 5 * math.cos((u - .5) * 6)); tr(sh, [a, ((a[0] * .55 + b[0] * .45), y - 118), b], 7, 1.3, profile='brush', dry=.45, seed=i + 20, bristles=3)
    tr(sh, [(x - 76, y - 156), (x - 50, y - 152), (x + 58, y - 152), (x + 84, y - 157)], 11, 2.3, profile='even', dry=.2, seed=6); tr(sh, [(x - 142, y - 80), (x - 118, y - 71), (x + 4, y - 74), (x + 126, y - 71), (x + 150, y - 81)], 9, 2.2, profile='even', dry=.25, seed=7)
    lim([(x - 25, y + 8), (x - 25, y - 58), (x + 25, y - 58), (x + 25, y + 8)])


def bambu():
    """Hojas junto a la cámara, sin foco: abajo a la derecha."""
    sh = hoja(60); r = np.random.default_rng(6)
    for x0, y0, x1, y1 in ((1130, 2000, 985, 1560), (1190, 1900, 1040, 1430)): tr(sh, [(x0, y0), ((x0 + x1) / 2 + 14, (y0 + y1) / 2), (x1, y1)], 15, 1.5, profile='trunk', dry=.2, seed=x0, cover=True)
    for i in range(30): u = r.random(); a = r.uniform(1.7, 3.5); q = (np.interp(u, [0, 1], [1000, 1120]) + r.uniform(-20, 20), np.interp(u, [0, 1], [1540, 1930])); l = r.uniform(90, 190); tr(sh, [q, (q[0] + math.cos(a) * l * .5, q[1] + math.sin(a) * l * .5 - 9), (q[0] + math.cos(a) * l, q[1] + math.sin(a) * l + 8)], 23, 1.6, profile='leaf', dry=.1, bristles=4, seed=i, cover=True)
    sh.A = cv2.GaussianBlur(sh.A, (0, 0), 4); sh.cov = cv2.GaussianBlur(sh.cov, (0, 0), 4); return sh


def papel():
    b, tooth = make_paper(W, H, 5); r = np.random.default_rng(5); f = (gaussian_filter(r.standard_normal((H, W)), 1.3) > .33).astype(f32) * .04; return (b * (1 - f[..., None])).astype(f32), tooth


def pintar(fn):
    d = {}; S_ = [sierra(11, [(210, 330, 190, 1.7), (430, 250, 150, 1.5), (660, 390, 170, 1.8), (900, 300, 190, 1.6), (1120, 380, 170, 1.7), (-30, 260, 160, 1.6)], 1290, .34, 190, 0),
                       sierra(12, [(60, 300, 150, 1.6), (505, 330, 120, 1.9), (610, 220, 120, 1.5), (985, 420, 150, 1.8), (1120, 300, 130, 1.6)], 1420, .62, 170, .75), sierra(13, [(770, 330, 150, 1.8), (905, 200, 150, 1.5), (1090, 270, 150, 1.7), (610, 130, 130, 1.4)], 1590, 1.02, 150, 1.1)]
    for i, (s, o) in enumerate(S_): d[f's{i}'] = s.A[..., 0] / A0; d[f's{i}_c'] = s.cov; d[f's{i}_o'] = o
    s, o, q = tierra(); d['s3'] = s.A[..., 0] / A0; d['s3_c'] = s.cov; d['s3_o'] = o; d['queda'] = q; b = bambu(); d['b'] = b.A[..., 0] / A0; d['b_c'] = b.cov
    for i in range(4): d[f's{i}_b'] = cv2.GaussianBlur(d[f's{i}'].astype(f32), (0, 0), 26); d[f's{i}_cb'] = cv2.GaussianBlur(d[f's{i}_c'].astype(f32), (0, 0), 26)
    p, t = papel(); n = noise(700, 2400, 130, 91, 4); n = np.concatenate([n[:, :-300], n[:, -300:] * (1 - np.linspace(0, 1, 300)) + n[:, :300] * np.linspace(0, 1, 300)], 1)[:, 300:]
    np.savez(fn, papel=p, diente=t, niebla=n.astype(f32), **{k: v.astype(f32) for k, v in d.items()})


if __name__ == '__main__': os.makedirs(os.path.join(HERE, 'build'), exist_ok=True); pintar(os.path.join(HERE, 'build', 'placas.npz')); print('✓ placas')
