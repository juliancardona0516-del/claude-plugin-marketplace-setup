#!/usr/bin/env python3
"""Fondos pintados una sola vez → build/placas.npz.

Cada capa lleva 5 canales: absorbancia (3), cobertura (1) y `luz` (1): cuánto recibe esa pincelada la luz cálida del farol.
La cámara apenas se mece, así que las capas lejanas son M px más anchas por lado.
"""
import os
import numpy as np
from acuarela import *
from acuarela import _clip_box

HERE = os.path.dirname(os.path.abspath(__file__)); W, H, M = 1080, 1920, 40
FAROL = (742, 1428)                                     # centro de la base del farol
F16 = np.float16


def xy(sh):
    yy, xx = np.mgrid[0:sh.h, 0:sh.w].astype(f32); return xx / sh.k + sh.ox, yy / sh.k + sh.oy


def fin(sh, luz):
    k = int(sh.k); return np.dstack([down(sh.A, k), down(sh.cov, k), down(luz, k)]).astype(F16)


def cielo():
    """Aguada de noche: índigo arriba, azul más claro hacia el horizonte, floraciones húmedas y la vía láctea en reserva."""
    sh = Sheet(W + 2 * M, 1500, 2, -M, 0, 1); X, Y = xy(sh)
    st = [(0, '#1a2050'), (420, '#1e2a62'), (760, '#2b4384'), (1040, '#4d6cab'), (1240, '#8d9fcb'), (1500, '#b7b3cf')]
    A = np.stack([np.interp(Y[:, 0], [s[0] for s in st], [pig(s[1])[c] for s in st]) for c in range(3)], 1)[:, None, :].astype(f32)
    n1 = noise(sh.h, sh.w, 420 * 2, 11, 3); n2 = noise(sh.h, sh.w, 120 * 2, 12, 3)
    bloom = np.abs(noise(sh.h, sh.w, 260 * 2, 13, 4)); rim = np.exp(-(bloom / .05) ** 2)                       # orillas de pigmento
    d = 1 + .20 * n1 + .09 * n2 + .035 * rim * ss(0, 500, Y)
    v = (X * .62 + Y * .78 - 960) / 1.0; band = np.exp(-(v / 150) ** 2) * np.clip(.75 + .55 * noise(sh.h, sh.w, 170 * 2, 15, 4), 0, 1.4)
    d = d * (1 - .20 * band)
    sh.A += A * (d * np.clip(1 + .10 * sh.gran, .6, 1.5))[..., None]
    sh.A += (band * .10 * np.clip(noise(sh.h, sh.w, 90 * 2, 16, 3), 0, 1))[..., None] * pig('#8a4a9a'); sh.cov[:] = 1
    return fin(sh, np.zeros((sh.h, sh.w), f32))


def cumbres(base, picos, seed, rough):
    """Perfil de una cordillera: picos (x, alto, semiancho) unidos, con quiebres."""
    x = np.arange(-M - 20, W + M + 21, 4.); y = np.full_like(x, base)
    for px, h, w in picos: y = np.minimum(y, base - h * np.clip(1 - np.abs(x - px) / w, 0, 1) ** 1.15)
    return x, y + rough * noise1(len(x), 14, seed) + rough * .5 * noise1(len(x), 4, seed + 1)


def cordillera(y0, base, picos, color, sombra, d, seed, rough, nieve=0, fondo=.55):
    sh = Sheet(W + 2 * M, 1700 - y0, 2, -M, y0, 1); X, Y = xy(sh); x, y = cumbres(base, picos, seed, rough)
    P = np.vstack([np.stack([x, y], 1), [(W + M + 20, 1720), (-M - 20, 1720)]]); m, a, b = raster(sh, P)
    wash_mask(sh, m, a, b, color, d, edge=.9, gran=.4, flow=.35, op=1.0, cs=1.)
    top = np.interp(X[0], x, y)[None, :]; h = Y - top; mm = np.zeros((sh.h, sh.w), f32)
    r, a, b = _clip_box(sh, m, a, b); mm[b:b + r.shape[0], a:a + r.shape[1]] = r
    # caras de la roca: ruido estirado ladera abajo, con borde seco
    sk = np.zeros((sh.h, sh.w), f32); n = noise(sh.h, sh.w * 3, 130, seed + 5, 4)
    col = (np.arange(sh.w)[None, :] * 1.0 + sh.w + (h * .55 * np.sign(np.sin(X / 170 + seed)))).astype(int) % (sh.w * 3)
    row = np.clip((h * .5 * sh.k).astype(int), 0, sh.h - 1); sk = n[row, col]
    cara = ss(.02, .16, sk).astype(f32) * mm; sh.A += (cara * np.exp(-np.maximum(h, 0) / 330) * np.clip(1 + .4 * sh.gran, .3, 2))[..., None] * pig(sombra) * .55
    if nieve:                                                                                    # papel reservado en las puntas
        z = (1 - ss(nieve * .5, nieve, h + 26 * noise(sh.h, sh.w, 60, seed + 9, 3))) * mm * ss(base - 60, base - 150, top); sh.A *= (1 - .72 * z * (1 - .55 * cara))[..., None]
    neb = ss(0, 1, np.clip((Y - base + 90) / 260, 0, 1)); sh.A *= (1 - fondo * neb)[..., None]      # se deshace en la bruma
    luz = mm * (1 - .75 * cara) * np.exp(-np.maximum(h, 0) / 260)
    return fin(sh, luz), y0


def nubes(y0, alto, color, d, seed, op):
    """Banco de niebla que da la vuelta en un ciclo: periodo horizontal = ancho de la placa."""
    w = 1440; sh = Sheet(w, alto, 1, 0, y0, 3); yy, xx = np.mgrid[0:alto, 0:w].astype(f32)
    n = np.zeros((alto, w), f32); rng = np.random.default_rng(seed); a = TAU * xx / w
    for i in range(26):
        k = int(rng.integers(1, 15)); n += np.sin(k * a + rng.uniform(0, TAU) + (yy / alto) * rng.uniform(-3, 3) + 1.2 * np.sin(2 * a + i)) / (1 + .22 * k) * rng.uniform(.4, 1)
    n /= n.std() * 2; q = noise(alto, w, 46, seed + 3, 3); q = q * np.clip(np.minimum(xx, w - xx) / 90, 0, 1)
    v = yy / alto; cov = ss(-.12, .75, n + .28 * q + 1.7 * (v - .42) * 2).astype(f32); cov *= ss(0, .30, v) * ss(1.0, .72, v)
    dens = cov * (.55 + .45 * ss(0, .5, np.gradient(gaussian_filter(cov, 5), axis=0) * -14 + .3))
    sh.A[:] = (dens * d * np.clip(1 + .25 * sh.gran, .4, 1.8))[..., None] * pig(color); cov *= op
    return np.dstack([sh.A * op, cov, cov * .55]).astype(F16), y0


TAU = 2 * np.pi
SUELO = [(-60, 1700), (30, 1612), (96, 1560), (150, 1502), (214, 1452), (330, 1432), (520, 1426), (700, 1428), (850, 1436), (930, 1470), (985, 1532), (1050, 1580), (1140, 1668)]


def cima():
    """La roca de la cumbre, con caras a pincel, matas de hierba y un resto de nieve."""
    y0 = 1330; sh = Sheet(W, H - y0, 2, 0, y0, 1); X, Y = xy(sh); S = np.array(SUELO, float); P = np.vstack([catmull(S, 10), [(1140, 1960), (-60, 1960)]])
    wash(sh, P, '#5b5580', 1.25, rough=5, seed=21, edge=.9, gran=.5, flow=.4, op=1.0); top = np.interp(X[0], S[:, 0], S[:, 1])[None, :]; h = Y - top
    mm = np.clip(sh.cov * 1.02, 0, 1); n = noise(sh.h, sh.w, 150, 31, 4); n2 = noise(sh.h, sh.w, 60, 33, 3); u = (X - 540) * .55
    d = np.clip(h, 0, 600)
    # caras de la roca: ruido estirado en abanico desde la cumbre, con borde seco de pincel
    big = noise(sh.h * 2, sh.w * 2, 105, 44, 4); big2 = noise(sh.h * 2, sh.w * 2, 46, 39, 3); ac = (X - 540) / (1 + d / 620) + 540; ac = ac + 26 * np.sin(d / 70 + X / 140)
    ix = lambda q, c, e: q[np.clip((d * e * 2 + 40 * n2).astype(int) + 90, 0, sh.h * 2 - 1), np.clip((ac * c * 2).astype(int) + 90, 0, sh.w * 2 - 1)]
    f1 = ss(.0, .09, ix(big, 1.0, .34) + (d - 150) / 520); f2 = ss(.10, .20, ix(big2, 1.0, .40) + (d - 230) / 520)
    luz = mm * (1 - .55 * f1) * (1 - .45 * f2) * np.exp(-d / 210)
    sh.A += ((f1 * .75 + f2 * .6) * mm * np.clip(1 + .4 * sh.gran, .3, 2))[..., None] * pig('#38335e'); sh.A += (ss(120, 560, d) * mm)[..., None] * pig("#232147") * .5
    e = np.abs(ix(big, 1.0, .34) - .30) ; sh.A += (np.exp(-(e / .012) ** 2) * mm * .5)[..., None] * pig('#1c1a3a')                       # grietas
    rng = np.random.default_rng(5)
    for i in range(26):                                                                                                    # piedras sueltas
        x = rng.uniform(150, 960); y = np.interp(x, S[:, 0], S[:, 1]) + rng.uniform(10, 70); r = rng.uniform(7, 20); q = ellipse_pts(x, y, r * 1.4, r * .8, rng.uniform(-.3, .3), 12)
        wash(sh, q, '#6f6892', .55, rough=2, seed=i + 60, edge=1.1); wash(sh, ellipse_pts(x - r * .3, y + r * .35, r * 1.1, r * .4, 0, 12), '#2c2850', .5, rough=1.5, seed=i + 90, edge=.3)
    for i in range(230):                                                                                                    # hierba corta en matas
        c = [205, 262, 555, 600, 868, 905, 640, 130, 960][i % 9]; x = c + rng.normal(0, 17); y = np.interp(x, S[:, 0], S[:, 1]) + rng.uniform(0, 16); L = rng.uniform(16, 44); t = rng.normal(0, .35)
        stroke(sh, [(x, y + 5), (x + t * L * .4, y - L * .6), (x + t * L, y - L)], rng.uniform(3, 5), ['#3f6a5c', '#2c5150', '#5a7f58'][i % 3], 1.0, profile='tip', bristles=0, dry=0, seed=i, op=1.0)
    for i, (x, dy) in enumerate([(236, -26), (268, -34), (590, -30), (884, -34), (912, -22), (142, -26)]):              # florecitas blancas
        y = np.interp(x, S[:, 0], S[:, 1]) + dy
        for j in range(5):
            a = j * TAU / 5 + i; q = ellipse_pts(x + 6 * np.cos(a), y + 5 * np.sin(a), 5.2, 3.6, a, 12); mk, a0, b0 = raster(sh, q); r = mk[..., None]; sh.A[b0:b0 + r.shape[0], a0:a0 + r.shape[1]] *= 1 - r; wash(sh, q, '#cfc4ec', .5, rough=.4, seed=i * 7 + j, passes=1, op=1.)
        wash(sh, ellipse_pts(x, y, 3, 3, 0, 10), '#e0a030', 1.2, rough=.2, seed=i, passes=1, op=1.)
    full = np.clip(sh.cov, 0, 1); g = full * (1 - mm); return fin(sh, np.clip(luz + g * .8, 0, 1)), y0


def farol():
    """Farol de papel (chochin) sobre la roca: papel encendido, costillas de bambú y tapas de madera. Abierto por arriba."""
    x, yb = FAROL; sh = Sheet(320, 340, 2, x - 160, yb - 300, 4); r, h = 74, 164; y1 = yb - 26; ym = y1 - h / 2
    prof = lambda v: r * (.60 + .40 * np.sin(np.pi * np.clip(v, 0, 1)) ** .75)
    v = np.linspace(0, 1, 26); L = np.stack([x - prof(v), y1 - h * v], 1); R = np.stack([x + prof(v), y1 - h * v], 1)[::-1]
    papel = np.vstack([L, R]); wash(sh, papel, '#f0a95c', .55, rough=1.0, seed=3, edge=.7, op=1.0)
    m, a, b = raster(sh, papel); lum = np.zeros((sh.h, sh.w), f32); lum[b:b + m.shape[0], a:a + m.shape[1]] = m; lum = gaussian_filter(lum, 1.6)
    for i, q in enumerate(np.linspace(.09, .91, 9)):
        s = np.linspace(-1, 1, 15); w = prof(q); stroke(sh, np.stack([x + s * w, y1 - h * q + 7 * (1 - s * s)], 1), 2.6, '#7a3f24', .75, profile='even', bristles=0, dry=0, seed=i, op=1.0)
    for y, w in ((y1 + 4, 50), (y1 - h - 4, 50)):
        q = [(x - w, y - 9), (x + w, y - 9), (x + w + 3, y + 10), (x - w - 3, y + 10)]; wash(sh, q, '#4a2c2a', 1.3, rough=1, seed=int(y), edge=.8, op=1.0)
    for sx in (-1, 1): stroke(sh, [(x + sx * 40, y1 + 10), (x + sx * 46, yb + 6)], 9, '#3a2326', 1.4, profile='even', bristles=1, dry=0, seed=9 + sx, op=1.0)
    asa = [(x - 47, y1 - h - 8), (x - 40, y1 - h - 62), (x, y1 - h - 84), (x + 40, y1 - h - 62), (x + 47, y1 - h - 8)]; stroke(sh, asa, 6, '#3a2326', 1.3, profile='even', bristles=0, dry=0, seed=14, op=1.0)
    return fin(sh, lum), (x - 160, yb - 300)


def delante():
    """Hierbas desenfocadas en primer plano; se mecen por la base."""
    y0 = 1500; sh = Sheet(W + 2 * M, H - y0, 1, -M, y0, 5); rng = np.random.default_rng(8)
    for i in range(74):
        izq = i % 2 == 0; x = (rng.uniform(-60, 250) if izq else rng.uniform(850, 1140)); L = rng.uniform(150, 330) * (1.1 - abs(x - (0 if izq else 1090)) / 420); t = rng.uniform(-.25, .45) * (1 if izq else -1)
        stroke(sh, [(x, 1950), (x + t * L * .3, 1950 - L * .6), (x + t * L, 1950 - L)], rng.uniform(9, 17), ['#2a4660', '#355a72', '#26365c'][i % 3], 1.3, profile='tip', bristles=0, dry=0, seed=i, op=1.0)
    for c in range(3): sh.A[..., c] = gaussian_filter(sh.A[..., c], 5)
    c = np.clip(gaussian_filter(sh.cov, 5), 0, 1); return np.dstack([sh.A, c, c * .25]).astype(F16), y0


def main():
    os.makedirs(os.path.join(HERE, 'build'), exist_ok=True); import multiprocessing as mp
    jobs = dict(cielo=(cielo, ()),
                lejos=(cordillera, (930, 1230, [(120, 130, 210), (330, 215, 190), (560, 150, 240), (800, 240, 210), (1010, 170, 200)], '#7f93c9', '#5a6cb0', .8, 41, 4, 70, .6)),
                medio=(cordillera, (1000, 1330, [(-20, 250, 230), (215, 170, 180), (640, 130, 220), (960, 265, 250), (1130, 190, 200)], '#5468a8', '#35447f', 1.05, 52, 6, 60, .6)),
                cerca=(cordillera, (1120, 1430, [(40, 215, 170), (250, 100, 170), (880, 110, 160), (1060, 235, 170)], '#3b4a86', '#232d63', 1.25, 63, 8, 0, .5)),
                bruma=(nubes, (1130, 260, '#8fa3d4', .55, 71, .62)), mar=(nubes, (1330, 330, '#8a97cb', .62, 72, .93)), cima=(cima, ()), farol=(farol, ()), delante=(delante, ()))
    with mp.get_context('fork').Pool(4) as p: R = {k: p.apply_async(f, a) for k, (f, a) in jobs.items()}; R = {k: v.get() for k, v in R.items()}
    pap, tooth = make_paper(W, H); D = dict(papel=pap.astype(F16), diente=tooth.astype(F16))
    for k, v in R.items():
        if isinstance(v, tuple): D[k] = v[0]; D[k + '_pos'] = np.array(v[1])
        else: D[k] = v
    np.savez(os.path.join(HERE, 'build', 'placas.npz'), **D); print('✓ placas', {k: v.shape for k, v in D.items()})


if __name__ == '__main__': main()
