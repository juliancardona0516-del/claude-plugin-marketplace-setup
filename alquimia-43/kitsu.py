"""Kitsu en acuarela: zorro naranja de patas y puntas negras, máscara kitsune blanca con trazos rojos y cola con punta de
llama (ALQUIMIA.md §10). Mismo dibujo en todas las poses: sentado, al galope y apisonando.

Unidades locales: 1 = radio de la cabeza, y hacia arriba. Cada pieza levanta antes lo que tapa (part), para que la
acuarela transparente no se ensucie donde se cruzan.
"""
import math
import numpy as np
from scipy.ndimage import gaussian_filter
from acuarela import wash, wash_mask, stroke, raster, roughen, catmull, resample, pig, hx, f32

TAU = 2 * math.pi
KO, KBLK, KCREAM, KRED, KFLAME = '#ee7a22', '#2a2029', '#f7dfb8', '#c42a24', '#ffc23a'
SHADOW = '#7a4a7c'


class Fig:
    def __init__(s, sh, ax, ay, sc, rot=0.0, flip=1, light=(-1.0, .6), seed=0):
        s.sh, s.ax, s.ay, s.sc, s.flip, s.seed = sh, ax, ay, sc, flip, seed
        n = math.hypot(*light); s.light = (light[0] / n, -light[1] / n)          # hacia la luz, en pantalla (y↓)
        s.stack = [(0., 0., rot, 1., 1.)]

    def push(s, ox=0., oy=0., r=0., k=1., ky=None): s.stack.append((ox, oy, r, k, k if ky is None else ky))
    def pop(s): s.stack.pop()

    def T(s, pts):
        P = np.asarray(pts, np.float64).reshape(-1, 2).copy()
        for ox, oy, r, k, ky in reversed(s.stack):
            P = P * [k, ky]; c, n = math.cos(r), math.sin(r)
            P = np.stack([P[:, 0] * c - P[:, 1] * n + ox, P[:, 0] * n + P[:, 1] * c + oy], 1)
        return np.stack([s.ax + s.sc * s.flip * P[:, 0], s.ay - s.sc * P[:, 1]], 1)

    def K(s, seed): return s.seed * 1000 + seed

    def lift(s, Q, amt, soft=.7):
        m, x0, y0 = raster(s.sh, Q, pad=6)
        if m is None: return
        m = gaussian_filter(m, soft * s.sh.k); sh = s.sh; h, w = m.shape
        X0, Y0, X1, Y1 = max(x0, 0), max(y0, 0), min(x0 + w, sh.w), min(y0 + h, sh.h)
        if X1 > X0 and Y1 > Y0: sh.A[Y0:Y1, X0:X1] *= (1 - amt * m[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0])[..., None]

    def part(s, pts, color, d, seed, shade=0.0, knock=.97, edge=.5, rough=1.6, smooth=True, soft=0., passes=2):
        P = np.asarray(pts, np.float64)
        if smooth:
            n = len(P); P = catmull(np.vstack([P[-2:], P, P[:2]]), 8)[16:16 + 8 * n]
        Q = s.T(P)
        if knock: s.lift(Q, knock)
        wash(s.sh, Q, color, d, rough=rough, seed=s.K(seed), passes=passes, edge=edge, jitter=.7, soft=soft, flow=.18, gran=.28)
        if shade: s.shade(Q, shade)
        return Q

    def shade(s, Q, d, color=SHADOW):
        m, x0, y0 = raster(s.sh, Q)
        if m is None: return
        lx, ly = s.light
        def ramp(X0, Y0, w, h):
            yy, xx = np.mgrid[0:h, 0:w].astype(f32); pr = -(xx * lx + yy * ly); lo, hi = pr.min(), pr.max()
            return np.clip((pr - lo) / (hi - lo + 1e-6) * 1.9 - .75, 0, 1) ** 1.2
        wash_mask(s.sh, m, x0, y0, color, d, edge=.2, soft=2.0, gran=.3, grad=ramp, cover=False)

    def line(s, path, w, color, d, seed, profile='brush', **kw):
        k = dict(bristles=0, dry=0, edge=.4, body=1.0, rough=.12); k.update(kw)
        stroke(s.sh, s.T(path), max(1.4, w * s.sc * s.stack[-1][3]), color, d, profile=profile, seed=s.K(seed), **k)

    def ell(s, cx, cy, rx, ry, color, d, seed, a=0., **kw):
        t = np.linspace(0, TAU, 22, endpoint=False); c, n = math.cos(a), math.sin(a)
        return s.part(np.stack([cx + rx * np.cos(t) * c - ry * np.sin(t) * n, cy + rx * np.cos(t) * n + ry * np.sin(t) * c], 1),
                      color, d, seed, smooth=False, **kw)


def ribbon(path, widths, n=26):
    P = catmull(path, 10); P = resample(P, max(np.hypot(*np.diff(P, axis=0).T).sum() / n, 1e-3)); m = len(P)
    w = np.interp(np.linspace(0, 1, m), np.linspace(0, 1, len(widths)), widths) / 2
    d = np.gradient(P, axis=0); d /= np.hypot(d[:, 0], d[:, 1])[:, None] + 1e-9; nr = np.stack([d[:, 1], -d[:, 0]], 1)
    return P, np.vstack([P + nr * w[:, None], (P - nr * w[:, None])[::-1]]), w


def limb(f, a, b, c, w0, w1, seed, black=.45, d=1.0, shade=.25):
    """Pata: naranja arriba y negra desde `black` hasta la punta, con la mano redondeada."""
    P, poly, w = ribbon([a, b, c], [w0, (w0 + w1) / 2, w1])
    v = P[0] - P[2]; g = math.atan2(v[1], v[0]); th = np.linspace(g - math.pi / 2, g + math.pi / 2, 9)      # hombro redondo
    cap = P[0] + np.stack([np.cos(th), np.sin(th)], 1) * w[0]
    m = len(P); poly = np.vstack([poly[:m], poly[m:], cap if np.hypot(*(cap[0] - poly[-1])) < np.hypot(*(cap[-1] - poly[-1])) else cap[::-1]])
    f.part(poly, KO, d, seed, shade=shade, smooth=False)
    i = int(len(P) * black)
    _, q, _ = ribbon(P[i:], [w[i] * 2.02, w1 * 1.02, w1])
    f.part(q, KBLK, 1.05, seed + 1, smooth=False)
    f.ell(c[0], c[1], w1 * .62, w1 * .55, KBLK, 1.05, seed + 2)


def flame(f, x, y, r, t, seed, T=10.):
    """Llama de la punta: tres lenguas que laten con periodos divisores del ciclo."""
    fl = lambda k, p: math.sin(TAU * (k * t / T) + p)
    h = 1 + .10 * fl(31, 0) + .06 * fl(47, 1.); lean = .10 * fl(23, .5)
    base = [(-.55, 0), (-.62, .45), (-.35 + lean, .95 * h), (-.18, .75), (.05 + lean * 1.6, 1.55 * h), (.22, .85),
            (.46 + lean, 1.1 * h), (.62, .5), (.5, 0), (0, -.35)]
    Q = [(x + a * r, y + b * r) for a, b in base]
    f.part(Q, '#f79a2a', .9, seed, edge=.7)
    f.part([(x + a * r * .62, y + b * r * .66) for a, b in base], KFLAME, .8, seed + 1, edge=.25)
    f.part([(x + a * r * .3, y + .1 * r + b * r * .34) for a, b in base], '#fff0b0', .5, seed + 2, edge=.1)
    return f.T([(x, y + .6 * r)])[0]


def tail(f, path, seed, t, w=(.35, .8, .95, .75, .5), fr=.60):
    P, poly, _ = ribbon(path, list(w)); f.part(poly, KO, 1.0, seed, shade=.35, smooth=False)
    for i, o in enumerate((-.22, .02, .24)):                                      # mechones
        d = np.gradient(P, axis=0); d /= np.hypot(d[:, 0], d[:, 1])[:, None] + 1e-9; nr = np.stack([d[:, 1], -d[:, 0]], 1)
        f.line((P + nr * o)[4 + i * 2:-3 - i], .06, '#b84a18', .45, seed + 3 + i, profile='leaf', cover=False)
    e = P[-1]; return flame(f, e[0], e[1] - .02, fr, t, seed + 8)


def cabeza(f, eyes='normal', ear=0.0, gaze=(0., 0.), mouth='smile', seed=100, blink=0.0):
    """Cabeza de tres cuartos mirando a la derecha. eyes: normal | wide | happy. ear: >0 levantadas, <0 hacia atrás."""
    for j, (bx, by, a) in enumerate(((-.52, .52, .30), (.50, .62, -.20))):        # orejas
        f.push(bx, by, a - ear * .22 * (1 if j == 0 else -1) + (.0 if ear >= 0 else -ear * .5), 1., 1. + .10 * ear)
        f.part([(-.36, -.08), (-.30, .45), (-.02, 1.02), (.30, .45), (.36, -.08)], KO, 1.0, seed + j * 5)
        f.part([(-.20, .02), (-.15, .36), (0, .66), (.15, .36), (.20, .02)], '#5b3038', .75, seed + 1 + j * 5, edge=.3)
        f.part([(-.24, .58), (-.02, 1.04), (.235, .58), (.0, .68)], KBLK, 1.1, seed + 2 + j * 5)
        f.pop()
    f.part([(0, .86), (.55, .74), (.92, .34), (1.02, -.08), (.86, -.46), (.45, -.78), (.05, -.88), (-.45, -.80), (-1.0, -.72),
            (-.88, -.42), (-1.22, -.28), (-.98, .06), (-.92, .40), (-.55, .74)], KO, 1.0, seed + 12, shade=.4)
    f.part([(-.80, -.62), (-.55, -.36), (-.15, -.55), (.3, -.62), (.45, -.76), (.05, -.87), (-.45, -.79)], KCREAM, .5, seed + 13, edge=.2)
    # máscara blanca
    mk = [(-.52, .44), (-.22, .60), (.16, .56), (.56, .62), (.84, .44), (.90, .10), (.78, -.22), (.56, -.44), (.44, -.68),
          (.22, -.78), (.02, -.66), (-.12, -.42), (-.42, -.22), (-.60, .10)]
    Q = f.part(mk, '#e9e2ea', .22, seed + 14, edge=.9, knock=1.0)
    f.shade(Q, .16, '#8a86b4')
    f.line(np.array(mk + mk[:1]), .035, '#4a3440', .55, seed + 15, profile='even')
    # trazos rojos
    f.part([(.18, .28), (.10, .42), (.18, .58), (.26, .42)], KRED, 1.0, seed + 16)
    for sg, x in ((-1, .02), (1, .34)): f.line([(x, .36), (x + sg * .05, .46), (x + sg * .03, .56)], .055, KRED, .95, seed + 17 + sg, profile='leaf')
    ex = ((-.20, .06), (.56, .06))
    for j, (x, y) in enumerate(ex):
        sg = -1 if j == 0 else 1; up = .10 if eyes == 'wide' else 0.
        f.line([(x - sg * .20, y + .20 + up), (x + sg * .04, y + .29 + up), (x + sg * .25, y + .36 + up)], .09, KRED, 1.0, seed + 20 + j, profile='leaf')
        for q in (0, 1): f.line([(x + sg * .10, y - .27 - q * .12), (x + sg * .26, y - .22 - q * .12)], .045, KRED, .9, seed + 22 + j * 2 + q, profile='leaf')
        gx, gy = gaze
        if blink > .5:
            f.line([(x - .15, y), (x, y - .06), (x + .15, y)], .06, KBLK, 1.3, seed + 28 + j, profile='even')
        elif eyes == 'happy':
            f.line([(x - .16, y - .05), (x, y + .12), (x + .16, y - .05)], .075, KBLK, 1.3, seed + 28 + j, profile='even')
        elif eyes == 'wide':
            f.ell(x, y, .235, .25, KBLK, 1.2, seed + 28 + j, rough=.5)
            f.ell(x, y, .19, .205, '#fff6da', .25, seed + 30 + j, edge=.1, knock=1., rough=.5)
            f.ell(x + gx * .09, y + gy * .09, .07, .075, KBLK, 1.4, seed + 32 + j, rough=.3)
        else:
            f.ell(x, y, .135, .18, KBLK, 1.3, seed + 28 + j, rough=.5)
            f.ell(x + gx * .03 + .03, y - .04 + gy * .03, .07, .075, '#f0a020', .9, seed + 30 + j, edge=.2, rough=.3)
            f.ell(x - .035, y + .07, .045, .05, '#ffffff', .02, seed + 32 + j, edge=0, knock=1., rough=.3)
    f.ell(.27, -.38, .10, .07, KBLK, 1.3, seed + 36, rough=.5)
    if mouth == 'o': f.ell(.26, -.58, .065, .08, '#5a2026', 1.1, seed + 37, rough=.4)
    else:
        f.line([(.12, -.52), (.20, -.57), (.27, -.48)], .035, KBLK, 1.0, seed + 37, profile='even')
        f.line([(.27, -.48), (.35, -.57), (.44, -.50)], .035, KBLK, 1.0, seed + 38, profile='even')


def torso(f, seed, h=1.9):
    Q = f.part([(-.42, h), (.40, h), (.62, h * .6), (.80, .25), (.60, -.12), (0, -.2), (-.64, -.12), (-.86, .28), (-.66, h * .6)],
               KO, 1.0, seed, shade=.4)
    f.part([(.02, h - .05), (.38, h - .1), (.56, h * .55), (.52, .22), (.18, .05), (-.08, .3), (-.06, h * .6)], KCREAM, .5, seed + 1, edge=.25)
    return Q


def solve(a, c, l, bend=1):
    """Codo de un brazo de largo total 2l entre a y c."""
    a, c = np.array(a, float), np.array(c, float); v = c - a; d = np.hypot(*v) + 1e-6
    if d > 1.96 * l: c = a + v / d * 1.96 * l; v = c - a; d = 1.96 * l
    m = (a + c) / 2; h = math.sqrt(max(l * l - d * d / 4, 0)); return m + np.array([v[1], -v[0]]) / d * h * bend, c


def sentado(f, t, hand_n, hand_f, lean=0., head=0., bob=0., wag=0., seed=1, feet=True, face=None, neck=None, hold=None, hold_f=None, L=.80):
    """Sentado y erguido. hand_n / hand_f: manos (local). hold: función que dibuja lo que lleva la mano cercana."""
    face = face or {}
    f.push(0, 0, 0); w = wag
    tip = tail(f, [(-.45, .1), (-1.25, -.02), (-1.85 - .1 * w, .55), (-1.75 + .28 * w, 1.25), (-1.35 + .5 * w, 1.75)], seed + 10, t)
    f.push(0, 0, lean)
    sf, sn = (.30, 1.55 + bob), (-.18, 1.45 + bob)
    e, c = solve(sf, hand_f, L, 1); limb(f, sf, e, c, .42, .30, seed + 30)
    if hold_f: hold_f(c)
    if feet:
        f.part([(.1, .5), (.75, .42), (1.0, .1), (.8, -.2), (.2, -.2)], KO, 1.0, seed + 40, shade=.3)
        f.ell(.95, -.14, .34, .17, KBLK, 1.1, seed + 41)
    torso(f, seed + 50, 1.9 + bob)
    if feet:
        f.part([(-.75, .55), (-.1, .72), (.42, .4), (.45, -.05), (.1, -.24), (-.6, -.22)], KO, 1.0, seed + 42, shade=.35)
        f.ell(.40, -.16, .36, .18, KBLK, 1.1, seed + 43)
    nx, ny = neck or (.02, 2.42)
    f.push(nx, ny + bob, head - lean * .5); cabeza(f, seed=seed + 100, **face); f.pop()
    e, c = solve(sn, hand_n, L, 1)
    if hold: hold(c)
    limb(f, sn, e, c, .46, .32, seed + 60)
    f.pop(); f.pop()
    return tip


def galope(f, ph, t, seed=1):
    """Carrera de perfil. ph: fase del galope (rad)."""
    s, c = math.sin(ph), math.cos(ph)
    f.push(0, .16 * s, .10 * c)
    st = .16 * s                                                                  # el lomo se estira y se encoge
    tip = tail(f, [(-1.2 - st, .15), (-1.9 - st, .35 + .1 * c), (-2.6 - st, .30 - .18 * c), (-3.2 - st, .55 + .15 * s)], seed + 10, t,
               w=(.35, .7, .85, .7, .45), fr=.55)
    def leg(hx_, hy_, th, bend, sd):
        a = np.array([hx_, hy_]); L = 1.15 - .25 * bend
        c2 = a + L * np.array([math.sin(th), -math.cos(th)]); m = (a + c2) / 2 + np.array([-math.cos(th), -math.sin(th)]) * .22 * bend
        limb(f, a, m, c2, .46, .27, sd, black=.42)
    A = 1.0
    leg(1.0 + st, -.18, A * math.sin(ph + .45), max(0, -math.cos(ph + .45)), seed + 20)
    leg(-.95 - st, -.12, -A * math.sin(ph + .35), max(0, math.cos(ph + .35)), seed + 24)
    f.part([(-1.45 - st, .10), (-1.1 - st, .58), (-.2, .56), (.75 + st, .72), (1.35 + st, .45), (1.3 + st, -.2), (.6, -.45), (-.3, -.34), (-1.1 - st, -.45)],
           KO, 1.0, seed + 30, shade=.4)
    f.part([(.55, -.42), (1.28 + st, -.18), (1.4 + st, .30), (1.05 + st, .15), (.5, -.2), (-.3, -.32)], KCREAM, .5, seed + 31, edge=.25)
    leg(.78 + st, -.16, A * math.sin(ph), max(0, -math.cos(ph)), seed + 40)
    leg(-1.12 - st, -.10, -A * math.sin(ph - .1), max(0, math.cos(ph - .1)), seed + 44)
    f.push(1.55 + st, .95 + .05 * c, -.12 - .06 * c); cabeza(f, eyes='normal', ear=-.55, mouth='smile', seed=seed + 100); f.pop()
    f.pop()
    return tip
