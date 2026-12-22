#!/usr/bin/env python3
"""Alquimia 29 — «Hacer es la mejor manera de decir.» en Woodcut Print. 1080×1920, 30 fps, 12 s, loop perfecto.

Una lámina grabada en madera con su margen de papel. Arriba, en el margen, el texto: el gancho tallado en una
plaquita negra y la frase y la firma impresas en tipografía. Abajo, la lámina: una ladera de montaña al amanecer.
  * cada cuadro se talla de nuevo con cortes de geometría fija (no hierven); solo cambia su ancho con la luz;
  * cielo con nubes en dos alturas, montes lejanos, monte medio con niebla, ladera y hierba: parallax por capas;
  * la semilla, el árbol que crece rama por rama, las flores y los pájaros (a doses, 15 imágenes por segundo);
  * una sola plancha de color (ocre): la luz del sol, impresa solo donde la madera está cortada; empieza y acaba
    en la semilla;
  * φ = (n mod (N−1))/(N−1): el último cuadro se talla en t = 0 y es idéntico al primero.
Uso: python render.py [--jobs 4] [--stills 0 60 150 …]
"""
import argparse, hashlib, json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, maximum_filter, minimum_filter
import grabado as G
from grabado import hx, f32, c01, CutSet, cut, poly, disc, split_runs, SS
import linea as LN
from linea import TAU, ssf

HERE = os.path.dirname(os.path.abspath(__file__)); BUILD = os.path.join(HERE, 'build')
CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
W, H, FPS, DUR = CFG['ANCHO'], CFG['ALTO'], CFG['FPS'], CFG['DURACION_S']
N = int(round(FPS * DUR)); T = float(DUR)
SAFE_TOP, SAFE_BOTTOM, SAFE_RIGHT = 230, 1536, 918
PL = (40, 812, 1040, 1884)                                  # la lámina impresa (x0, y0, x1, y1)
PW, PH = PL[2] - PL[0], PL[3] - PL[1]


def lum(rgb):
    c = np.asarray(rgb, np.float64); c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    return c[..., 0] * .2126 + c[..., 1] * .7152 + c[..., 2] * .0722


def cratio(a, b): return (max(a, b) + .05) / (min(a, b) + .05)


def spline(cp, step=4.0):
    cp = [np.asarray(c, np.float64) for c in cp]; P = [cp[0]] + cp + [cp[-1]]; out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        k = max(2, int(math.ceil(np.hypot(*(p2 - p1)) / step)))
        for j in range(k):
            u = j / k
            out.append(.5 * (2 * p1 + (-p0 + p2) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u + (-p0 + 3 * p1 - 3 * p2 + p3) * u ** 3))
    out.append(cp[-1]); return np.array(out)


# ═══════════════════ el paisaje (geometría fija) ═══════════════════
FAR_CP = [(-80, 520), (30, 492), (120, 446), (190, 470), (250, 488), (340, 462), (430, 505), (520, 486), (610, 470),
          (690, 498), (790, 418), (850, 446), (930, 472), (1000, 452), (1080, 496)]
MID_CP = [(-80, 610), (80, 566), (200, 594), (320, 548), (450, 604), (560, 580), (680, 624), (800, 584), (920, 612), (1080, 572)]


def hill_top(x):
    x = np.asarray(x, np.float64)
    return 862 - 90 * np.exp(-((x - LN.SEED[0]) / 300) ** 2) + 7 * np.exp(-((x - LN.SEED[0]) / 11) ** 2)


def bank_top(x):
    x = np.asarray(x, np.float64); return 978 + 22 * np.sin(x / 140 + 1) + 11 * np.sin(x / 53)


def ridge_cuts(ridge, seed, dens, Lr, wmax, rows):
    """Cortes en la línea de máxima pendiente, en las caras que miran al sol (a la derecha)."""
    rng = np.random.default_rng(seed); lines, ws = [], []
    xs = ridge[:, 0]; ys = ridge[:, 1]
    for row in range(rows):
        for x in np.arange(-60, 1060, dens):
            x = x + rng.uniform(-dens * .3, dens * .3)
            y = np.interp(x, xs, ys); sl = (np.interp(x + 4, xs, ys) - np.interp(x - 4, xs, ys)) / 8
            lit = c01(sl * 2.2) * .85 + .15 * c01(sl * 6 + .3)
            if lit < .08 or rng.uniform() > .85 + .15 * lit: continue
            d = np.array([1.0, sl * 1.4 + .25]) if sl > 0 else np.array([-1.0, -sl * 1.4 + .25])
            d /= np.hypot(*d)
            y0 = y + 3 + row * Lr[1] * .8 + rng.uniform(0, 4)
            L = rng.uniform(*Lr) * (1 - .3 * row)
            p0 = np.array([x, y0]); p1 = p0 + d * L
            mid = (p0 + p1) / 2 + np.array([-d[1], d[0]]) * rng.uniform(-2, 2)
            lines.append([p0, mid, p1]); ws.append(wmax * lit * (1 - .35 * row) * rng.uniform(.7, 1.1))
    return CutSet(lines, 'v', ws, seed=seed)


class Landscape:
    def __init__(s):
        rng = np.random.default_rng(2901)
        # cielo: líneas horizontales levemente onduladas, cortadas en golpes de gubia
        lines = []
        for k, y in enumerate(np.arange(5, 612, 7.0)):
            xs = np.arange(-60, 1062, 6.0)
            ln = np.stack([xs, y + 2.2 * np.sin(xs / 95 + k * .7) + 1.2 * np.sin(xs / 37 + k)], 1)
            lines += split_runs(ln, rng, 40, 170, (3, 8))
        s.sky = CutSet(lines, 'u', 6.0, seed=1, step=6.0)
        # rayos del sol (largo y ancho base)
        s.rays = [(a + rng.uniform(-.05, .05), rng.uniform(150, 330), rng.uniform(.75, 1.2)) for a in np.linspace(0, TAU, 46, endpoint=False)]
        # nubes: (capa, cx, cy, rx, ry, amplitud, fase)
        s.clouds = []
        for cx, cy, rx, ry in ((160, 120, 170, 26), (300, 104, 120, 22), (720, 160, 210, 28), (880, 140, 120, 20), (560, 70, 140, 18)):
            s.clouds.append(('nubes_altas', cx, cy, rx, ry, rng.uniform(30, 50), rng.uniform(0, TAU)))
        for cx, cy, rx, ry in ((90, 360, 150, 18), (420, 330, 190, 20), (830, 390, 170, 16), (640, 300, 110, 14)):
            s.clouds.append(('nubes_bajas', cx, cy, rx, ry, rng.uniform(45, 70), rng.uniform(0, TAU)))
        # montes
        s.far = spline(FAR_CP); s.mid = spline(MID_CP)
        s.far_cuts = ridge_cuts(s.far, 11, 7, (16, 46), 1.8, 2)
        s.mid_cuts = ridge_cuts(s.mid, 12, 10, (24, 70), 3.0, 2)
        s.mid_cont = s.contours(s.mid, rng, 9.0, 230, 3.4, 1.12, seed=16)
        s.far_cont = s.contours(s.far, rng, 7.0, 110, 2.0, 1.1, seed=17)
        s.mid_rim = CutSet(split_runs(s.mid + [0, 2.5], rng, 60, 200, (4, 14)), 'k', 1.6, seed=13)
        # niebla entre el monte lejano y el medio
        s.mist = []
        for k in range(26):
            y = rng.uniform(500, 575); x0 = rng.uniform(-80, 1000); L = rng.uniform(80, 280)
            xs = np.linspace(x0, x0 + L, 12)
            s.mist.append((np.stack([xs, y + 1.5 * np.sin(xs / 40 + k)], 1), rng.uniform(.8, 2.2), rng.uniform(0, TAU), int(rng.integers(1, 3))))
        # ladera: curvas de nivel que siguen la forma, más separadas cerca (abajo)
        xs = np.arange(-60, 1062, 4.0); top = hill_top(xs)
        lines, wsl = [], []
        o = 0.0
        for k in range(1, 18):
            o += 9.5 * (1 + .07 * k)
            ln = np.stack([xs, top + o + 1.5 * np.sin(xs / 60 + k)], 1)
            for run in split_runs(ln, rng, 30, 150, (3, 10)):
                x = run[:, 0]
                lit = .3 + .7 * c01((x - 260) / 520) + .35 * np.exp(-((x - LN.SEED[0]) / 160) ** 2)
                w = 7.2 * lit * c01(1 - o / 190) ** 1.25
                lines.append(run); wsl.append(w)
        s.hill_lines = lines; s.hill_w = wsl
        s.hill = CutSet(lines, 'v', [float(np.mean(w)) for w in wsl], seed=14)
        s.hill.base_pt = np.concatenate([np.interp(np.linspace(0, 1, s.hill.idx[k + 1] - s.hill.idx[k]), np.linspace(0, 1, len(w)), w)
                                         for k, w in enumerate(wsl)])
        s.hill_rim = CutSet(split_runs(np.stack([xs, top + 2.2], 1), rng, 80, 240, (3, 9)), 'k', 2.2, seed=15)
        s.hill_poly = np.concatenate([np.stack([xs, top], 1), [[1062, 1080], [-60, 1080]]])
        # primer plano: el banco de tierra y la hierba
        xb = np.arange(-60, 1062, 4.0)
        s.bank_poly = np.concatenate([np.stack([xb, bank_top(xb)], 1), [[1062, 1080], [-60, 1080]]])
        s.blades = []
        for x in np.arange(-50, 1055, 6.5):
            x += rng.uniform(-2.5, 2.5); y = float(bank_top(x)) + 6
            edge = max(c01((240 - x) / 240), c01((x - 760) / 240))
            h = rng.uniform(40, 95) + 110 * edge * rng.uniform(.5, 1)
            if rng.uniform() < .35: h *= .55
            s.blades.append((x, y, h, rng.uniform(-.25, .25), rng.uniform(1.8, 3.4), rng.uniform(0, TAU), rng.uniform(.7, 1.2)))
        s.bank_stabs = [(rng.uniform(-40, 1040), rng.uniform(1010, 1068), rng.uniform(1.2, 2.6)) for _ in range(70)]
        # polen y polvo en la luz
        s.pollen = [(rng.uniform(-40, 1040), rng.uniform(560, 960), rng.uniform(0, 1), int(rng.integers(1, 3)), rng.uniform(1.0, 2.2), rng.uniform(0, TAU))
                    for _ in range(70)]
        s.tree = Tree()

    @staticmethod
    def contours(ridge, rng, gap, depth, wmax, grow, seed):
        """Curvas de nivel bajo una cresta: siguen la forma; el ancho sigue la luz (cara derecha) y se apaga hacia abajo."""
        xs = np.arange(-60, 1062, 4.0); top = np.interp(xs, ridge[:, 0], ridge[:, 1])
        sl = np.gradient(top) / 4.0
        lines, ws = [], []; o = 0.0; k = 0
        while o < depth:
            o += gap * grow ** k; k += 1
            ln = np.stack([xs, top + o * (1 - .35 * np.clip(-sl, -1, 1) * 0) + 1.2 * np.sin(xs / 50 + k)], 1)
            for run in split_runs(ln, rng, 30, 140, (3, 12)):
                x = run[:, 0]; slr = np.interp(x, xs, sl)
                lit = .25 + .75 * np.clip(slr * 2.2 + .35, 0, 1)
                fade = max(1 - o / depth, 0.0) ** 1.4
                lines.append(run); ws.append(wmax * lit * fade)
        cs = CutSet(lines, 'v', [float(np.mean(w)) for w in ws], seed=seed)
        cs.base_pt = np.concatenate([np.interp(np.linspace(0, 1, cs.idx[i + 1] - cs.idx[i]), np.linspace(0, 1, len(w)), w)
                                     for i, w in enumerate(ws)])
        return cs

    def cloud_cov(s, X, Y, t):
        C = np.zeros_like(X)
        for (layer, cx, cy, rx, ry, A, ph) in s.clouds:
            x = cx + A * math.sin(TAU * t / T + ph) + LN.dx(layer, t) - LN.dx('cielo', t)
            C += np.exp(-((X - x) / rx) ** 2 - ((Y - cy) / ry) ** 2)
        return c01(C * 1.7 - .45)

    def draw(s, dr, t, t2):
        Lt = LN.light(t); sy = LN.sun_y(t)
        oc = LN.dx('cielo', t); sx = LN.SUN_X + oc
        # 1 · cielo: el ancho de cada corte sigue al tono (gris al alba, ocre y abierto con el sol)
        X, Y = s.sky.P[:, 0] + oc, s.sky.P[:, 1]
        d2 = (X - sx) ** 2 + (Y - sy) ** 2
        b = .2 + .2 * (Y / 600) ** 1.5 + Lt * (.55 * np.exp(-d2 / (2 * 300 ** 2)) + .25 * (Y / 600) ** 2)
        C = s.cloud_cov(X, Y, t); Cu = s.cloud_cov(X, Y - 13, t)
        b = b * (1 - C) + c01(Cu - C) * (.35 + .5 * Lt)
        b *= 1 - np.exp(-np.maximum(d2, 0) / (2 * (60 + 150 * Lt) ** 2))           # alrededor del sol: solo rayos
        s.sky.draw(dr, np.clip(b, 0, .95) * 7.0, 255, oc)
        # 2 · el sol y sus rayos tallados
        for a, Lr, wr in s.rays:
            r0 = 54; r1 = r0 + Lr * (.32 + .68 * Lt)
            ca, sa = math.cos(a), math.sin(a)
            pts = [(sx + ca * r, sy + sa * r) for r in np.linspace(r0, r1, 8)]
            cut(dr, pts, np.linspace(8.5 * wr * (.35 + .65 * Lt), .6, 8), 'u', seed=int(a * 100))
        disc(dr, sx, sy, 40, 255)
        # 3 · monte lejano
        ol = LN.dx('lejos', t)
        poly(dr, np.concatenate([s.far, [[1080, 800], [-80, 800]]]), 0, ol)
        s.far_cuts.draw(dr, s.far_cuts.base_pt * (.5 + .7 * Lt), 255, ol)
        s.far_cont.draw(dr, s.far_cont.base_pt * (.45 + .7 * Lt), 255, ol)
        # 4 · niebla
        on = LN.dx('niebla', t)
        for pts, w, ph, k in s.mist:
            cut(dr, pts + [14 * math.sin(TAU * k * t / T + ph), 0], w * (.55 + .6 * Lt), 'u', seed=int(ph * 50), ox=on)
        # 5 · monte medio
        om = LN.dx('medio', t)
        poly(dr, np.concatenate([s.mid, [[1080, 900], [-80, 900]]]), 0, om)
        s.mid_cuts.draw(dr, s.mid_cuts.base_pt * (.5 + .7 * Lt), 255, om)
        s.mid_cont.draw(dr, s.mid_cont.base_pt * (.45 + .75 * Lt), 255, om)
        s.mid_rim.draw(dr, None, 255, om)
        # 6 · ladera
        oh = LN.dx('ladera', t)
        poly(dr, s.hill_poly, 0, oh)
        s.hill.draw(dr, s.hill.base_pt * (.55 + .6 * Lt), 255, oh)
        s.hill_rim.draw(dr, s.hill_rim.base_pt * (.7 + .5 * Lt), 255, oh)
        # 7 · la semilla, la tierra que se abre, el árbol, las flores, los pájaros
        s.tree.draw(dr, t, t2, oh)
        # 8 · primer plano: banco de tierra y hierba al viento
        op = LN.dx('primer', t)
        poly(dr, s.bank_poly, 0, op)
        for x, y, h, lean, w, ph, kk in s.blades:
            n = 7; u = np.linspace(0, 1, n)
            wind = (16 * math.sin(TAU * 2 * t / T - x / 140 + ph * .2) + 7 * math.sin(TAU * 5 * t / T - x / 60 + ph)) * kk
            bx = x + (lean * h + wind * h / 120) * u ** 1.8
            by = y - h * u + .1 * h * (u ** 2) * abs(lean)
            cut(dr, np.stack([bx, by], 1), np.linspace(w * (.65 + .45 * Lt), .3, n), 'k', seed=int(x * 7), ox=op)
        for x, y, r in s.bank_stabs:
            disc(dr, x, y, r * (.6 + .4 * Lt), 255, op)
        # 9 · polen en la luz (cortes de punzón)
        for x, y, ph, k, r, ph2 in s.pollen:
            u = (t * k / T + ph) % 1.0
            px = x + 40 * math.sin(TAU * k * t / T + ph2) + 30 * (u - .5); py = y - 70 * (u - .5) + 10 * math.sin(TAU * 3 * t / T + ph2)
            a = math.sin(math.pi * u) * (.25 + .75 * Lt)
            if a > .2: disc(dr, px, py, r * a, 255, oh)
        return Lt, (sx, sy)


# ═══════════════════ el árbol ═══════════════════
class Tree:
    def __init__(s):
        rng = np.random.default_rng(2929)
        s.segs = []                                                    # dict(p0, p1, c, w0, w1, depth, t0, dur)
        base = np.array([LN.SEED[0], LN.SEED[1] + 6])

        def grow(p, ang, L, w, depth, t0, parent):
            p1 = p + L * np.array([math.cos(ang), math.sin(ang)])
            bend = rng.uniform(-.12, .12) * L
            c = (p + p1) / 2 + bend * np.array([-math.sin(ang), math.cos(ang)])
            dur = (.9, .62, .5, .42, .36, .32)[depth]
            k = len(s.segs)
            s.segs.append(dict(p0=p, p1=p1, c=c, w0=w, w1=w * .68, depth=depth, t0=t0, dur=dur, parent=parent))
            if depth >= 5: return
            nk = 2 if depth == 0 else int(rng.integers(2, 4))
            for j in range(nk):
                fr = .62 + .38 * j / max(nk - 1, 1) if depth else 1.0
                q = bez(p, c, p1, fr)
                side = (-1) ** (j + depth)
                a2 = ang + side * rng.uniform(.32, .66) + rng.uniform(-.1, .1)
                if depth == 0: a2 = ang + (-.5, .42)[j]
                a2 = max(min(a2, -.15), -math.pi + .15)                     # nunca hacia abajo
                grow(q, a2, L * rng.uniform(.66, .8), w * .66 * (1 if fr > .9 else .85), depth + 1, t0 + fr * dur * .8, k)

        grow(base, -math.pi / 2 - .03, 225, 30, 0, LN.GROW_T0, -1)
        dmax = 5
        for sg in s.segs:                                                # se entinta de nuevo de las puntas al tronco
            sg['r0'] = LN.RETRACT_T0 + (dmax - sg['depth']) * .2 + rng.uniform(0, .06)
            sg['rdur'] = .26 if sg['depth'] else .4
        s.tips = [k for k, sg in enumerate(s.segs) if sg['depth'] >= 4]
        s.flowers = []
        for k in s.tips:
            sg = s.segs[k]
            for fr in ((1.0,) if sg['depth'] == 5 else (1.0, .5)):
                s.flowers.append((k, fr, rng.uniform(.75, 1.2), rng.uniform(0, TAU), rng.uniform(-.25, .25)))
        # perchas para los pájaros: ramas de profundidad 2–3 poco inclinadas, separadas
        cand = sorted([k for k, sg in enumerate(s.segs) if sg['depth'] in (2, 3) and sg['w0'] > 5],
                      key=lambda k: abs(math.atan2(*(s.segs[k]['p1'] - s.segs[k]['p0'])[::-1]) + math.pi / 2), reverse=True)
        s.perch = []
        for k in cand:
            p = bez(s.segs[k]['p0'], s.segs[k]['c'], s.segs[k]['p1'], .7)
            if all(np.hypot(*(p - q)) > 110 for q in s.perch) and len(s.perch) < 3: s.perch.append(p)
        s.perch.sort(key=lambda p: p[0])
        s.flowers = [f for f in s.flowers if all(np.hypot(*(bez(s.segs[f[0]]['p0'], s.segs[f[0]]['c'], s.segs[f[0]]['p1'], f[1]) - q - [0, -12])) > 46
                                                  for q in s.perch)]
        s.perch = [s.perch[2], s.perch[1], s.perch[0]] if len(s.perch) == 3 else s.perch
        s.fall_from = bez(s.segs[3]['p0'], s.segs[3]['c'], s.segs[3]['p1'], .9)

    def u(s, sg, t):
        g = ssf(0, 1, (t - sg['t0']) / sg['dur'])
        r = 1 - ssf(0, 1, (t - sg['r0']) / sg['rdur'])
        return g * r

    def draw(s, dr, t, t2, ox):
        op = LN.cracks_open(t)
        sx, sy = LN.SEED
        # la tierra que se abre: grietas talladas desde el hueco
        if op > .01:
            rng = np.random.default_rng(7)
            for j in range(7):
                a = math.pi + j * math.pi / 6 + rng.uniform(-.15, .15)
                L = (18 + 22 * rng.uniform()) * op
                pts = [(sx + math.cos(a) * r * 1.6, sy + 6 + abs(math.sin(a)) * r * .5 + .25 * r) for r in np.linspace(8, 8 + L, 5)]
                cut(dr, pts, 2.6 * op, 'k', seed=60 + j, ox=ox)
        # el árbol (a doses): halo de cuchilla, cuerpo negro, borde iluminado del lado del sol
        vis = []
        for sg in s.segs:
            u = s.u(sg, t2)
            if u > .002: vis.append((sg, u))
        for pass_ in ('halo', 'body', 'rim'):
            for sg, u in vis:
                n = 9; uu = np.linspace(0, u, n)
                pts = np.array([bez(sg['p0'], sg['c'], sg['p1'], v) for v in uu])
                w = sg['w0'] + (sg['w1'] - sg['w0']) * uu
                if u < 1: w = w * (1 - .55 * (uu / max(u, 1e-3)) ** 6)            # la punta que crece, afilada
                if pass_ == 'halo':
                    cut(dr, pts, w + 5.0, 'u', seed=1, chip=.06, ox=ox, step=3)
                elif pass_ == 'body':
                    cut(dr, pts, w, 'u', fill=0, seed=2, chip=.05, ox=ox, step=3)
                elif sg['w0'] > 4.5:
                    d = pts[-1] - pts[0]; nn = np.array([-d[1], d[0]]) / (np.hypot(*d) + 1e-9)
                    if nn[0] < 0: nn = -nn                                              # hacia el sol (derecha)
                    q = pts[1:-1] + nn * (w[1:-1] / 2 - 1.6)[:, None]
                    cut(dr, q, 1.5, 'k', seed=3, ox=ox)
                    if sg['depth'] == 0:                                                  # corteza: cortes cortos en la cara iluminada
                        for j in range(1, 8):
                            v = j / 8 * u
                            pc = bez(sg['p0'], sg['c'], sg['p1'], v); wl = sg['w0'] + (sg['w1'] - sg['w0']) * v
                            cut(dr, [pc + nn * wl * .05, pc + nn * (wl / 2 - 2.5) + [0, -6]], 1.6, 'v', seed=10 + j, ox=ox)
        # la semilla: en su hueco (antes del brote y después de caer), o cayendo del árbol
        f0, f1 = LN.SEED_FALL
        seed_pos = None
        if t2 < LN.GROW_T0 + .1:
            seed_pos = np.array([sx, sy + 3 * ssf(1.0, 1.5, t2)]); sc = 1 - .6 * ssf(1.15, 1.55, t2)
        elif t2 >= f0:
            if t2 < f1:
                u = (t2 - f0) / (f1 - f0)
                seed_pos = s.fall_from + (np.array([sx, sy]) - s.fall_from) * np.array([u, u * u]) + [8 * math.sin(math.pi * u), 0]
            else:
                bo = max(0, math.sin(math.pi * (t2 - f1) / .1)) * 4 if t2 < f1 + .1 else 0
                seed_pos = np.array([sx, sy - bo])
            sc = 1.0
        s.seed_pos = None
        if seed_pos is not None:
            p = seed_pos
            disc(dr, p[0], p[1], 9.5 * sc, 0, ox)                                             # línea negra que lo separa
            pts = [(p[0] - 9 * sc, p[1] + 1), (p[0], p[1] - 3 * sc), (p[0] + 9 * sc, p[1] + 1)]
            cut(dr, pts, 10 * sc, 'u', seed=5, chip=.05, ox=ox)
            s.seed_pos = (p[0] + ox, p[1], 9 * sc)
        # flores
        s.fl_pos = []
        b0, b1 = LN.BLOOM; p0, p1 = LN.PETAL_FALL
        for i, (k, fr, sz, ph, tilt) in enumerate(s.flowers):
            sg = s.segs[k]
            gu = s.u(sg, t2)
            if gu < fr: continue
            bl = ssf(b0 + .3 * (i % 5) / 5, b0 + .3 * (i % 5) / 5 + .6, t2) * (1 - ssf(p0 + .5 * (i % 7) / 7, p0 + .5 * (i % 7) / 7 + .5, t2))
            if bl < .03: continue
            c = bez(sg['p0'], sg['c'], sg['p1'], fr)
            r = 10 * sz * bl
            disc(dr, c[0], c[1], r * 1.12 + 1.5, 0, ox)
            for j in range(5):
                a = ph + j * TAU / 5
                cut(dr, [c + r * .12 * np.array([math.cos(a), math.sin(a)]), c + r * np.array([math.cos(a), math.sin(a)])],
                    r * .85, 'u', seed=100 + i * 5 + j, chip=.1, ox=ox)
            disc(dr, c[0], c[1], max(r * .2, .6), 0, ox)
            s.fl_pos.append((c[0] + ox, c[1], r))
        # pétalos que caen
        for i, (k, fr, sz, ph, tilt) in enumerate(s.flowers[::2]):
            tf = p0 + .5 * ((2 * i) % 7) / 7 + .3
            u = (t - tf) / 1.1
            if not 0 < u < 1: continue
            sg = s.segs[k]; c = bez(sg['p0'], sg['c'], sg['p1'], fr)
            px = c[0] + 60 * u + 12 * math.sin(TAU * 2 * u + ph); py = c[1] + 260 * u * u + 30 * u
            a = ph + 5 * u
            cut(dr, [(px - 4 * math.cos(a), py - 4 * math.sin(a)), (px + 4 * math.cos(a), py + 4 * math.sin(a))], 4.2 * (1 - u * .5), 'stab', seed=300 + i, ox=ox)
        # pájaros
        for j, B in enumerate(LN.BIRDS):
            if j < len(s.perch): s.bird(dr, B, s.perch[j], t2, ox, j)

    def bird(s, dr, B, perch, t, ox, j):
        a0, a1 = B['arrive']; l0, l1 = B['leave']
        if t < a0 or t > l1: return
        perch = np.asarray(perch) + [0, -11]
        flap = None; face = 1
        if t < a1:
            u = (t - a0) / (a1 - a0); frm = np.asarray(B['frm'], np.float64)
            mid = (frm + perch) / 2 + [0, -80]
            p = (1 - u) ** 2 * frm + 2 * (1 - u) * u * mid + u * u * perch
            flap = t * 11; face = 1 if perch[0] > frm[0] else -1
            if u > .85: flap = None if u > .95 else flap
        elif t > l0:
            u = (t - l0) / (l1 - l0); to = np.asarray(B['to'], np.float64)
            mid = (perch + to) / 2 + [0, -90]
            p = (1 - u) ** 2 * perch + 2 * (1 - u) * u * mid + u * u * to
            flap = t * 11; face = 1 if to[0] > perch[0] else -1
        else:
            p = perch.copy(); face = -1 if j % 2 else 1
            if B['hop'] and B['hop'] <= t <= B['hop'] + .27:
                p = p + [0, -12 * math.sin(math.pi * (t - B['hop']) / .27)]
                face = -face
            if B['hop'] and t > B['hop'] + .27: face = -face if j % 2 == 0 else face
        S = 18.0
        L = lambda q: p + S * np.array([q[0] * face, q[1]])
        shape = [(2.5, -.56), (1.3, -.98), (.8, -.78), (0, -.6), (-1.2, -.3), (-2.15, -.12), (-2.0, .1), (-1.0, .22),
                 (0, .5), (.95, .35), (1.4, -.12), (1.85, -.38)]
        body = spline([L(q) for q in shape] + [L(shape[0])], 3.0)
        knife_sil(dr, body, ox)
        disc(dr, *L((1.25, -.62)), 1.7, 255, ox)                                                    # ojo tallado
        cut(dr, [L((1.0, -.32)), L((1.1, .12))], 1.4, 'k', seed=8, ox=ox)                              # mejilla (luz rasante)
        for k_, (a_, b_) in enumerate((((.9, .05), (.2, .34)), ((.6, .22), (-.2, .38)))):                 # pecho: cortes finos
            cut(dr, [L(a_), L(b_)], 1.5, 'v', seed=50 + k_, ox=ox)
        if flap is None:
            cut(dr, [L((.75, -.3)), L((-.2, -.25)), L((-1.25, -.05))], 3.2, 'v', seed=20 + j, ox=ox)      # ala plegada: un corte
            cut(dr, [L((.5, .05)), L((-.4, .12)), L((-1.0, .14))], 1.8, 'v', seed=21 + j, ox=ox)
            for leg in (.05, .45):
                cut(dr, [L((leg, .45)), L((leg - .05, 1.05))], 2.0, 'k', fill=0, seed=30, ox=ox)
        else:
            ph = math.sin(TAU * flap)
            for side in (1, 0):
                tip = (-.4 + .3 * side, -2.4 * ph - .1 + .5 * side)
                wing = spline([L((.55, -.35)), L((-.1 + .2 * side, (tip[1] - .35) * .55)), L(tip), L((-.9, -.15)), L((.55, -.35))], 3.0)
                knife_sil(dr, wing, ox)
                cut(dr, [L((.3, -.35)), L((tip[0] * .7, tip[1] * .7))], 1.6, 'v', seed=40 + side, ox=ox)


def knife_sil(dr, pts, ox, halo=7.0):
    """Silueta negra con halo de cuchilla blanco alrededor."""
    q = ((np.asarray(pts) + [ox, 0]) * SS).ravel().tolist()
    dr.line(q + q[:2], fill=255, width=int(2 * halo * SS), joint='curve')
    dr.polygon(q, fill=255, outline=255)
    dr.polygon(q, fill=0)


def bez(p0, c, p1, u):
    return (1 - u) ** 2 * np.asarray(p0) + 2 * (1 - u) * u * np.asarray(c) + u * u * np.asarray(p1)


# ═══════════════════ texto ═══════════════════
F_ROM = os.path.join(HERE, 'fonts', 'IMFellEnglish.ttf'); F_IT = os.path.join(HERE, 'fonts', 'IMFellEnglish-Italic.ttf')
F_SC = os.path.join(HERE, 'fonts', 'IMFellEnglishSC.ttf')
TEXT_CX = 482
GANCHO_Y, FRASE_Y, LINE_DY = 256, 318, 124


class Texto:
    def __init__(s):
        tp = CFG['tipografia']
        ink = Image.new('L', (W, H), 0); dr = ImageDraw.Draw(ink)
        pan = Image.new('L', (W, H), 0); dp = ImageDraw.Draw(pan)
        let = Image.new('L', (W, H), 0); dl = ImageDraw.Draw(let)
        s.items = []
        # gancho tallado: plaquita negra con las letras cortadas (versalitas espaciadas)
        Fg = ImageFont.truetype(F_SC, tp['gancho_px']); txt = CFG['GANCHO']; sp = tp['gancho_px'] * .2
        ws = [dl.textlength(ch, font=Fg) for ch in txt]; tw = sum(ws) + sp * (len(txt) - 1)
        x = TEXT_CX - tw / 2; bb_all = None
        for ch, w_ in zip(txt, ws):
            dl.text((x, GANCHO_Y), ch, font=Fg, fill=255)
            if ch.strip():
                bb = dl.textbbox((x, GANCHO_Y), ch, font=Fg)
                bb_all = bb if bb_all is None else (min(bb_all[0], bb[0]), min(bb_all[1], bb[1]), max(bb_all[2], bb[2]), max(bb_all[3], bb[3]))
            x += w_ + sp
        s.items.append((bb_all, 'gancho'))
        rng = np.random.default_rng(5)
        px0, py0, px1, py1 = bb_all[0] - 34, bb_all[1] - 20, bb_all[2] + 34, bb_all[3] + 20
        edge_t = [(x_, py0 + rng.uniform(-1.5, 1.5)) for x_ in np.linspace(px0, px1, 40)]
        edge_r = [(px1 + rng.uniform(-1.5, 1.5), y_) for y_ in np.linspace(py0, py1, 6)]
        edge_b = [(x_, py1 + rng.uniform(-1.5, 1.5)) for x_ in np.linspace(px1, px0, 40)]
        edge_l = [(px0 + rng.uniform(-1.5, 1.5), y_) for y_ in np.linspace(py1, py0, 6)]
        dp.polygon(edge_t + edge_r + edge_b + edge_l, fill=255)
        s.panel_box = (px0, py0, px1, py1)
        # dos cortes finos de adorno dentro de la plaquita (filetes de gubia)
        for yy in (py0 + 7, py1 - 7):
            dl.line([(px0 + 12, yy), (px1 - 12, yy)], fill=255, width=2)
        # frase y firma: impresión tipográfica en tinta
        F = ImageFont.truetype(F_ROM, tp['frase_px']); y = FRASE_Y
        s.lines = [l.strip() for l in CFG['FRASE'].split('|')]
        for line in s.lines:
            bb = dr.textbbox((0, 0), line, font=F); w = bb[2] - bb[0]; x = TEXT_CX - w / 2 - bb[0]
            dr.text((x, y), line, font=F, fill=255)
            s.items.append((dr.textbbox((x, y), line, font=F), f'«{line}»'))
            y += LINE_DY
        Fs = ImageFont.truetype(F_IT, tp['firma_px'])
        x1 = max(b[2] for b, n in s.items[1:]) + 20
        bb = dr.textbbox((0, 0), CFG['AUTOR'], font=Fs); x = x1 - (bb[2] - bb[0]) - bb[0]; yy = s.items[-1][0][3] + 22
        dr.text((x, yy), CFG['AUTOR'], font=Fs, fill=255)
        s.items.append((dr.textbbox((x, yy), CFG['AUTOR'], font=Fs), 'firma'))
        s.ink = np.asarray(ink, f32) / 255
        s.panel = np.asarray(pan, f32) / 255; s.letters = np.asarray(let, f32) / 255 * s.panel
        s.keep = np.clip(maximum_filter(np.maximum(s.ink, s.panel), 25), 0, 1)              # sin motas cerca del texto


# ═══════════════════ la película ═══════════════════
class Film:
    def __init__(s):
        s.land = Landscape(); s.txt = Texto(); s.pr = G.Printer(W, H)
        # borde de la lámina: irregular, fijo
        rng = np.random.default_rng(3)
        im = Image.new('L', (W * SS, H * SS), 0); d = ImageDraw.Draw(im)
        e = lambda a, b, n: np.linspace(a, b, n)
        top = [(x, PL[1] + rng.uniform(-1.2, 1.2)) for x in e(PL[0], PL[2], 90)]
        rt = [(PL[2] + rng.uniform(-1.2, 1.2), y) for y in e(PL[1], PL[3], 90)]
        bt = [(x, PL[3] + rng.uniform(-1.2, 1.2)) for x in e(PL[2], PL[0], 90)]
        lf = [(PL[0] + rng.uniform(-1.2, 1.2), y) for y in e(PL[3], PL[1], 90)]
        d.polygon([(x * SS, y * SS) for x, y in top + rt + bt + lf], fill=255)
        s.plate_mask = G.c01(np.asarray(im, f32).reshape(H, SS, W, SS).mean((1, 3)) / 255)
        Yp, Xp = np.mgrid[0:PH, 0:PW].astype(f32)
        s.Xp, s.Yp = Xp, Yp

    def frame(s, phi, text=True):
        t = phi * T; t2 = LN.twos(t)
        im = Image.new('L', (PW * SS, PH * SS), 0); dr = ImageDraw.Draw(im)
        Lt, (sx, sy) = s.land.draw(dr, t, t2)
        m = np.asarray(im, f32).reshape(PH, SS, PW, SS).mean((1, 3)) / 255
        # máscara de la hoja entera: papel (cortado) fuera de la lámina, la lámina dentro, la plaquita del gancho
        M = np.ones((H, W), f32)
        M[PL[1]:PL[3], PL[0]:PL[2]] = m
        pm = s.plate_mask
        M = M * pm + (1 - pm)
        tx = s.txt
        M = M * (1 - tx.panel) + tx.letters
        cutm = s.pr.cutmask(M)
        cutm = cutm * (1 - tx.ink)                                    # la tinta de la frase y la firma
        # la plancha ocre: la luz del sol (se extiende y se recoge), la semilla, las flores con sol
        P = np.zeros((H, W), f32)
        d2 = (s.Xp - sx) ** 2 + (s.Yp - sy) ** 2
        lightP = Lt * (.28 + .72 * np.exp(-d2 / (2 * 330 ** 2))) * (.6 + .4 * np.exp(-((s.Yp - 600) / 500) ** 2))
        hl = Image.new('L', (PW, PH), 0); dh = ImageDraw.Draw(hl)
        tr = s.land.tree
        if tr.seed_pos is not None:
            x, y, r = tr.seed_pos; dh.ellipse([x - r - 2, y - r - 2, x + r + 2, y + r + 2], fill=255)
        for x, y, r in tr.fl_pos:
            dh.ellipse([x - r, y - r, x + r, y + r], fill=int(255 * (.35 + .6 * Lt)))
        P[PL[1]:PL[3], PL[0]:PL[2]] = np.maximum(lightP, np.asarray(hl, f32) / 255)
        P *= pm
        img = s.pr.print(cutm, P, nospeck=tx.keep, warm=.55 * Lt)
        # el rodillo de tinta sobre el gancho: un brillo húmedo que lo cruza («efecto de las letras»)
        b0, b1 = LN.BRAYER
        if b0 <= t <= b1:
            u = (t - b0) / (b1 - b0); px0, py0, px1, py1 = tx.panel_box
            xb = px0 - 60 + (px1 - px0 + 120) * u
            xs = np.arange(W, dtype=f32)[None, :]
            band = np.exp(-((xs - xb) / 52) ** 2) * math.sin(math.pi * u) ** .6
            sheen = (band * tx.panel * (1 - cutm))[..., None] * .14
            img = img + sheen * np.array([1., .97, .9], f32)
        return np.clip(img, 0, 1).astype(f32)

    def contrast(s, img):
        Lm = lum(img); worst = (99., '')
        tx = s.txt
        for bb, name in tx.items:
            x0, y0, x1, y1 = (int(round(v)) for v in bb)
            x0, y0 = max(x0 - 8, 0), max(y0 - 8, 0); x1, y1 = min(x1 + 8, W), min(y1 + 8, H)
            tm = (tx.letters if name == 'gancho' else tx.ink)[y0:y1, x0:x1]
            core = minimum_filter(tm, 3) > .95
            if not core.any(): core = tm > .9
            bgm = (maximum_filter(tm, 7) < .02) & (maximum_filter(tm, 13) > .02)
            if name == 'gancho': bgm &= tx.panel[y0:y1, x0:x1] > .98
            lt, lb = Lm[y0:y1, x0:x1][core], Lm[y0:y1, x0:x1][bgm]
            if not (len(lt) and len(lb)): continue
            if name == 'gancho': c = cratio(np.percentile(lt, 2), np.percentile(lb, 98))      # letras claras sobre negro
            else: c = cratio(np.percentile(lb, 2), np.percentile(lt, 98))                        # tinta sobre papel
            worst = min(worst, (c, name))
        return worst


# ═══════════════════ validación y salida ═══════════════════
def validate(txt):
    errs = []; tp = CFG['tipografia']
    words = [w for w in CFG['FRASE'].replace('|', ' ').split() if w.strip()]
    if len(words) > 20: errs.append(f'la frase tiene {len(words)} palabras (> 20)')
    nl = len(CFG['FRASE'].split('|'))
    if not 3 <= nl <= 4: errs.append(f'la frase ocupa {nl} líneas (3–4)')
    if tp['frase_px'] < 64: errs.append('cuerpo de la frase < 64 px')
    for (x0, y0, x1, y1), name in txt.items:
        if y0 < SAFE_TOP or y1 > SAFE_BOTTOM or x1 > SAFE_RIGHT or x0 < 0: errs.append(f'{name} fuera de la zona segura: {(x0, y0, x1, y1)}')
        if y1 > PL[1] - 6: errs.append(f'{name} pisa la lámina: el texto va solo en el margen de papel')
    px0, py0, px1, py1 = txt.panel_box
    if py0 < SAFE_TOP or px1 > SAFE_RIGHT: errs.append(f'la plaquita del gancho sale de la zona segura: {txt.panel_box}')
    return errs, len(words), nl


def to8(img): return (np.clip(img, 0, 1) * 255 + .5).astype(np.uint8)


_FILM = None


def _work(n):
    phi = (n % (N - 1)) / (N - 1)
    img = _FILM.frame(phi); b = to8(img)
    return n, b.tobytes(), _FILM.contrast(b.astype(f32) / 255), hashlib.md5(b.tobytes()).hexdigest() if n in (0, N - 1) else None


def main():
    global _FILM
    ap = argparse.ArgumentParser(); ap.add_argument('--stills', nargs='*', type=int); ap.add_argument('--jobs', type=int, default=4); a = ap.parse_args()
    film = Film(); _FILM = film
    errs, nw, nl = validate(film.txt)
    if errs: sys.exit('✗ reglas de ALQUIMIA.md:\n  ' + '\n  '.join(errs))
    print(f'✓ texto: {nw} palabras en {nl} líneas, {CFG["tipografia"]["frase_px"]} px, en el margen y dentro de la zona segura '
          f'({", ".join(f"{nm} x {b[0]:.0f}–{b[2]:.0f} y {b[1]:.0f}–{b[3]:.0f}" for b, nm in film.txt.items)})', flush=True)
    if a.stills is not None:
        os.makedirs(os.path.join(BUILD, 'stills'), exist_ok=True)
        for n in a.stills:
            phi = (n % (N - 1)) / (N - 1)
            img = film.frame(phi); b = to8(img); p = os.path.join(BUILD, 'stills', f'f{n:03d}.png'); Image.fromarray(b).save(p)
            print(p, 'contraste mín. %.2f (%s)' % film.contrast(b.astype(f32) / 255), flush=True)
        return
    out = os.path.join(BUILD, 'video.mp4')
    ff = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS),
                           '-i', '-', '-c:v', 'libx264', '-preset', 'slow', '-qp', '14', '-pix_fmt', 'yuv420p',
                           '-force_key_frames', f'expr:eq(n,0)+eq(n,{N - 1})', '-x264-params', 'keyint=400:min-keyint=1:scenecut=0',
                           '-r', str(FPS), '-movflags', '+faststart', out], stdin=subprocess.PIPE)
    import multiprocessing as mp
    md5 = {}; cmin = (99., ''); cmin_n = 0
    with mp.get_context('fork').Pool(a.jobs) as pool:
        for n, b, cc, h in pool.imap(_work, range(N), chunksize=1):
            if n == 0: Image.frombytes('RGB', (W, H), b).save(os.path.join(HERE, f'{CFG["SALIDA"]}_miniatura.png'))
            if h: md5[n] = h
            if cc < cmin: cmin, cmin_n = cc, n
            ff.stdin.write(b)
            if n % 30 == 0: print(f'  cuadro {n}/{N}', flush=True)
    ff.stdin.close(); ff.wait()
    if ff.returncode: sys.exit('✗ ffmpeg falló')
    rep = {'cuadros': N, 'md5_primero': md5[0], 'md5_ultimo': md5[N - 1], 'identicos': md5[0] == md5[N - 1],
           'contraste_min': round(cmin[0], 2), 'contraste_min_en': f'{cmin[1]} (cuadro {cmin_n})'}
    json.dump(rep, open(os.path.join(BUILD, 'render.json'), 'w'), indent=2, ensure_ascii=False)
    print(json.dumps(rep, ensure_ascii=False))
    if md5[0] != md5[N - 1]: sys.exit('✗ el primer y el último cuadro no son idénticos')
    if cmin[0] < 7: sys.exit(f'✗ contraste {cmin[0]:.2f}:1 < 7:1 en {cmin[1]}')


if __name__ == '__main__':
    main()
