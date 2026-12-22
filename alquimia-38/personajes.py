"""Personajes pintados cada cuadro (en acuarela, con semilla fija): la abuela en su mecedora, los nietos, la madre joven,
la niña, el columpio de llanta y el peluche de Kitsu.

Cada figura se dibuja en coordenadas locales en metros (y hacia arriba) y se lleva a la pantalla con Fig:
anclaje (px), escala (px por metro), giro (rad) y espejo. Las manchas pasan por el motor de acuarela.
"""
import math
import numpy as np
from scipy.ndimage import gaussian_filter

from acuarela import Sheet, wash, wash_mask, stroke, raster, roughen, ellipse_pts, catmull, pig, hx, f32

TAU = 2 * math.pi
SHADOW = '#5b4a7a'


class Fig:
    def __init__(s, sh, ax, ay, sc, rot=0.0, flip=1, light=(-1.0, .3), seed=0):
        s.sh, s.ax, s.ay, s.sc, s.rot, s.flip, s.seed = sh, ax, ay, sc, rot, flip, seed
        lx, ly = light; n = math.hypot(lx, ly); s.light = (lx / n, ly / n)     # hacia la luz, en pantalla
        s.c, s.s = math.cos(rot), math.sin(rot)

    def T(s, pts, ox=0.0, oy=0.0, r=0.0):
        """Local (m, y↑) → pantalla. (ox, oy, r): sub-transformación de la pieza (pivote en ox, oy)."""
        P = np.asarray(pts, np.float64).reshape(-1, 2).copy()
        if r:
            c, sn = math.cos(r), math.sin(r); x, y = P[:, 0], P[:, 1]
            P = np.stack([x * c - y * sn, x * sn + y * c], 1)
        P[:, 0] += ox; P[:, 1] += oy
        x = P[:, 0] * s.flip; y = -P[:, 1]
        X = s.ax + s.sc * (x * s.c - y * s.s); Y = s.ay + s.sc * (x * s.s + y * s.c)
        return np.stack([X, Y], 1)

    def k(s, seed): return s.seed * 1000 + seed

    def poly(s, pts, color, d, seed, rough=None, shade=0.0, shade_c=SHADOW, edge=.5, soft=0.0, passes=2, op=.92, **kw):
        Q = s.T(pts, **kw)
        r = min(s.sc * .006 if rough is None else rough * s.sc, 3.5)
        wash(s.sh, Q, color, d, rough=r, seed=s.k(seed), passes=passes, edge=edge, soft=soft, op=op,
             jitter=min(max(.4, s.sc * .002), 1.6))
        if shade > 0: s.shade(Q, shade, seed, shade_c)
        return Q

    def lift(s, pts, amt, seed, soft=1.5):
        """Levantar pigmento con papel secante: dentro del contorno quita parte de lo pintado (el papel vuelve a verse)."""
        m, x0, y0 = raster(s.sh, roughen(s.T(pts), min(s.sc * .004, 3), s.k(seed) + 9))
        if m is None: return
        m = gaussian_filter(m, soft * s.sh.k)
        sh = s.sh; h, w = m.shape; X0, Y0 = max(x0, 0), max(y0, 0); X1, Y1 = min(x0 + w, sh.w), min(y0 + h, sh.h)
        if X1 <= X0 or Y1 <= Y0: return
        sh.A[Y0:Y1, X0:X1] *= (1 - amt * m[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0])[..., None]

    def shade(s, Q, d, seed, color=SHADOW, soft=None):
        """Sombra propia: veladura sobre la pieza que crece hacia el lado contrario a la luz."""
        m, x0, y0 = raster(s.sh, roughen(Q, min(s.sc * .004, 3), s.k(seed) + 5))
        if m is None: return
        lx, ly = s.light; k = s.sh.k
        def ramp(X0, Y0, w, h):
            yy, xx = np.mgrid[0:h, 0:w].astype(f32)
            pr = -(xx * lx + yy * ly)
            lo, hi = pr.min(), pr.max()
            return np.clip((pr - lo) / (hi - lo + 1e-6) * 1.8 - .55, 0, 1) ** 1.2
        wash_mask(s.sh, m, x0, y0, color, d, edge=.25, soft=(min(s.sc * .01, 9) if soft is None else soft), gran=.3, grad=ramp, cover=False)

    def line(s, path, wm, color, d, seed, profile='brush', bristles=4, dry=.3, edge=.35, ox=0.0, oy=0.0, r=0.0, **kw):
        Q = s.T(path, ox, oy, r)
        stroke(s.sh, Q, max(1.2, wm * s.sc), color, d, profile=profile, bristles=bristles, dry=dry, seed=s.k(seed), edge=edge, **kw)
        return Q

    def ell(s, cx, cy, rx, ry, color, d, seed, a=0.0, n=40, **kw):
        t = np.linspace(0, TAU, n, endpoint=False)
        pts = np.stack([cx + rx * np.cos(t) * math.cos(a) - ry * np.sin(t) * math.sin(a),
                        cy + rx * np.cos(t) * math.sin(a) + ry * np.sin(t) * math.cos(a)], 1)
        return s.poly(pts, color, d, seed, **kw)


def limb(f, a, b, c, w0, w1, color, d, seed, shade=.0):
    """Miembro de dos tramos (hombro-codo-mano) como mancha cónica."""
    pts = catmull([a, b, c], 8)
    n = len(pts); out_l, out_r = [], []
    for i in range(n):
        p = pts[i]; q = pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]; q = q / (np.hypot(*q) + 1e-9)
        nrm = np.array([-q[1], q[0]]); w = (w0 + (w1 - w0) * i / (n - 1)) / 2
        out_l.append(p + nrm * w); out_r.append(p - nrm * w)
    return f.poly(np.vstack([out_l, out_r[::-1]]), color, d, seed, shade=shade)


def rot2(p, a, o=(0, 0)):
    c, s = math.cos(a), math.sin(a); x, y = p[0] - o[0], p[1] - o[1]
    return (o[0] + x * c - y * s, o[1] + x * s + y * c)


# ───────────────────────────── mecedora y abuela ─────────────────────────────

WOOD = '#5a3420'; WOOD_D = '#3a2014'; WOOD_L = '#b0703c'; CANE = '#c9a060'


def rocker_y(x): return .03 + .55 * x * x


def band(f, path, w, color, d, seed, shade=0.0, lit=True):
    """Pieza de madera torneada: cinta de ancho fijo con un filo de luz del lado del sol."""
    Q = limb(f, path[0], path[len(path) // 2], path[-1], w, w * .9, color, d, seed, shade=shade) if len(path) == 3 else \
        limb(f, path[0], ((path[0][0] + path[-1][0]) / 2, (path[0][1] + path[-1][1]) / 2), path[-1], w, w * .9, color, d, seed, shade=shade)
    if lit:
        off = (-w * .3, 0)
        f.line([(p[0] + off[0], p[1] + off[1]) for p in (path[0], path[-1])], w * .25, WOOD_L, .45, seed + 500, profile='even',
               bristles=2, dry=.5, cover=False, rough=.05)
    return Q


def mecedora(f, seed=10, front=True, shadow=True):
    """Mecedora de madera con asiento y espaldar de esterilla. Origen: punto de apoyo del balancín (y = 0)."""
    if not front:
        if shadow:   # sombra en el piso, hacia la cámara y a la derecha (el sol entra por la izquierda, desde el fondo)
            f.poly([(-.55, .0), (.50, .02), (.95, -.06), (-.10, -.08)], SHADOW, .6, seed + 90, edge=.1, soft=f.sc * .03,
                   passes=1, rough=.01)
        f.poly([(.13, .50), (.27, .50), (.42, 1.17), (.27, 1.20)], CANE, .8, seed + 1, shade=.4)
        for i in range(6):                                  # tejido de esterilla
            t = i / 5
            f.line([(.13 + .14 * t, .51), (.27 + .14 * t, 1.19)], .004, '#7a5430', .6, seed + 20 + i, profile='even', bristles=0)
        for i in range(9):
            t = i / 8
            f.line([(.13 + .15 * t, .51 + .69 * t), (.27 + .15 * t, .51 + .67 * t)], .004, '#7a5430', .5, seed + 40 + i,
                   profile='even', bristles=0)
        band(f, [(.20, rocker_y(.20) + .01), (.29, .62), (.43, 1.27)], .042, WOOD, 1.35, seed + 2)
        band(f, [(.24, 1.22), (.46, 1.20)], .05, WOOD, 1.35, seed + 4)
        band(f, [(-.30, .465), (.24, .49)], .04, WOOD, 1.3, seed + 5)
        return
    xs = np.linspace(-.56, .50, 24)                          # balancín
    rk = np.stack([xs, [rocker_y(x) + .018 for x in xs]], 1)
    f.poly(np.vstack([rk + [0, .018], (rk - [0, .018])[::-1]]), WOOD_D, 1.4, seed + 6, rough=.002)
    band(f, [(-.27, rocker_y(-.27) + .02), (-.28, .47)], .036, WOOD, 1.35, seed + 7)
    band(f, [(-.31, .47), (-.31, .70)], .03, WOOD, 1.3, seed + 11)
    band(f, [(-.34, .705), (-.02, .72), (.29, .74)], .036, WOOD, 1.35, seed + 8)
    t = np.linspace(.3, 2 * math.pi, 14)
    f.line(np.stack([-.345 + .026 * np.cos(t), .68 + .026 * np.sin(t)], 1), .016, WOOD_D, 1.3, seed + 9, profile='even',
           bristles=0, rough=.05)


SKIN = '#d39a74'; SKIN_D = '#9a6450'; HAIR = '#dcd8d0'; DRESS = '#3d4778'; SHAWL = '#ece3d2'


def head_profile():
    """Contorno de la cabeza de perfil mirando a la izquierda, en alturas de cabeza (centro en 0,0)."""
    front = [(-.05, .46), (-.21, .40), (-.30, .28), (-.335, .14), (-.32, .075), (-.335, .04), (-.395, -.045), (-.425, -.085),
             (-.37, -.125), (-.35, -.155), (-.365, -.195), (-.345, -.225), (-.355, -.255), (-.32, -.29), (-.33, -.34),
             (-.285, -.40), (-.19, -.43), (-.06, -.40)]
    back = [(.08, -.36), (.26, -.24), (.38, -.05), (.40, .14), (.32, .32), (.15, .44)]
    return front + back


def abuela(f, t, eyes=0.0, smile=1.0, seed=100):
    """Abuela sentada, de perfil hacia la izquierda (el patio). t: tiempo (respiración); eyes: 0 abiertos → 1 cerrados."""
    br = .005 * math.sin(TAU * t / 3.7)
    # medias, pantorrillas y pantuflas (bajo la falda)
    limb(f, (-.37, .30), (-.38, .20), (-.40, .09), .07, .055, '#b38a74', .85, seed + 2, shade=.4)
    f.poly([(-.50, .025), (-.36, .02), (-.34, .085), (-.44, .095), (-.51, .06)], '#6a2a3a', 1.15, seed + 3, shade=.3)
    # vestido: espalda, regazo y falda que cae desde las rodillas
    dress = [(.07, 1.00 + br), (.12, .95), (.145, .80), (.135, .60), (.10, .47), (-.18, .455), (-.23, .40), (-.24, .22),
             (-.36, .205), (-.51, .225), (-.49, .40), (-.47, .53), (-.31, .615), (-.12, .63), (-.085, .72), (-.115, .84),
             (-.075, .95 + br), (-.03, 1.0 + br)]
    f.poly(dress, DRESS, 1.05, seed + 1, shade=.65)
    for i in range(18):                                       # florecitas del estampado
        rng = np.random.default_rng(seed + i)
        x, y = rng.uniform(-.42, .08), rng.uniform(.3, .92)
        f.ell(x, y, .008, .008, '#d9c9e0', .55, seed + 200 + i, passes=1, edge=.3)
    # chal sobre los hombros
    shawl = [(.10, .985 + br), (-.05, 1.015 + br), (-.13, .93), (-.17, .80), (-.13, .70), (-.06, .78), (.02, .70), (.15, .66),
             (.16, .84)]
    f.poly(shawl, SHAWL, .5, seed + 5, shade=.7)
    for i in range(6):
        x = -.165 + i * .025
        f.line([(x, .72 - i * .006), (x - .006, .665 - i * .006)], .005, '#b7ab96', .6, seed + 30 + i, profile='tip', bristles=0)
    # brazo: manga del vestido y manos sobre el regazo
    limb(f, (.04, .93 + br), (.05, .73), (-.19, .645), .08, .062, DRESS, 1.05, seed + 6, shade=.5)
    f.poly([(.10, .985 + br), (-.02, .97), (-.03, .80), (.10, .78)], SHAWL, .45, seed + 25, shade=.6)
    f.ell(-.225, .645, .05, .03, SKIN, .85, seed + 7, a=-.15, shade=.35)
    f.ell(-.262, .632, .042, .026, SKIN, .85, seed + 8, a=-.35, shade=.3)
    # cuello
    f.poly([(-.05, .985 + br), (.04, .985 + br), (.03, 1.06), (-.055, 1.07)], SKIN, .8, seed + 9, shade=.6)
    # cabeza
    Hh = .235; hc = (-.035, 1.165 + br); tilt = -.05
    def hp(x, y): return rot2((hc[0] + x * Hh, hc[1] + y * Hh), tilt, hc)
    f.poly([hp(x, y) for x, y in head_profile()], SKIN, .85, seed + 10, shade=.55, edge=.55)
    f.ell(*hp(-.20, -.10), .03, .025, '#c9605a', .25, seed + 11, soft=f.sc * .01, edge=0, passes=1)
    f.ell(*hp(-.22, .05), .035, .02, SKIN_D, .25, seed + 41, soft=f.sc * .006, edge=0, passes=1)   # cuenca del ojo
    # pelo blanco recogido en moño
    hair = [hp(-.24, .35), hp(-.10, .47), hp(.12, .47), hp(.32, .33), hp(.41, .12), hp(.39, -.08), hp(.30, -.22), hp(.18, -.22),
            hp(.13, -.08), hp(.13, .06), hp(-.04, .17), hp(-.16, .24), hp(-.25, .29)]
    f.lift(hair, .93, seed + 12)                                                      # el pelo blanco es papel: se levanta la piel
    f.poly(hair, HAIR, .5, seed + 12, shade=.38, shade_c='#7a7aa2')
    f.ell(*hp(.44, .22), .04, .036, HAIR, .55, seed + 13, shade=.5, shade_c='#7a7aa2')
    for i in range(11):                                                               # peinado hacia atrás, al moño
        a = hp(-.23 + i * .045, .345 - i * .004); b = hp(.04 + i * .032, .17 + i * .012); c = hp(.33, .21 - i * .03)
        f.line([a, b, c], .0028, '#a2a2ba', .4, seed + 40 + i, profile='tip', bristles=0, rough=.05)
    f.ell(*hp(.075, -.03), .011, .019, SKIN, .55, seed + 14, a=.2, shade=.45)        # oreja: pequeña y del tono de la piel
    f.line([hp(.085, .01), hp(.10, -.03), hp(.08, -.07)], .002, SKIN_D, .45, seed + 44, profile='tip', bristles=0)
    # ojo: abierto (almendra oscura) que se cierra en un arco de pestañas
    ex, ey = hp(-.25, .06); op = 1 - eyes
    if op > .1:
        f.ell(ex, ey, .011, .0055 * op + .0015, '#2a1c18', 1.5, seed + 15, a=.12, edge=.2, passes=1)
    if eyes < .5:
        lid = [(ex + .015, ey + .003 + .005 * op), (ex, ey + .007 * op + .003), (ex - .014, ey + .002)]
    else:
        q = (eyes - .5) * 2
        lid = [(ex + .015, ey + .001), (ex, ey - .005 * q - .001), (ex - .014, ey)]
    f.line(lid, .004, '#3a2420', 1.25, seed + 16, profile='even', bristles=0, rough=.05)
    for k, (a0, a1) in enumerate((((-.17, .09), (-.12, .115)), ((-.17, .035), (-.12, .01)), ((-.18, .00), (-.13, -.03)))):
        f.line([hp(*a0), hp(*a1)], .0018, '#7a4a3a', .65, seed + 17 + k, profile='tip', bristles=0)
    f.line([hp(-.26, .165), hp(-.19, .155), hp(-.13, .165)], .004, '#bdb5aa', .8, seed + 19, profile='tip', bristles=0)
    m0 = hp(-.345, -.215); m1 = hp(-.27, -.20 + .035 * smile)
    f.line([m0, ((m0[0] + m1[0]) / 2, (m0[1] + m1[1]) / 2 - .003), m1], .0038, '#6a2e2a', .95, seed + 20, profile='tip', bristles=0)
    f.line([hp(-.35, -.13), hp(-.30, -.17), hp(-.265, -.21)], .0022, '#8a5040', .55, seed + 21, profile='tip', bristles=0)
    f.ell(*hp(-.345, -.235), .008, .004, '#b0504a', .45, seed + 23, passes=1, edge=.2)            # labios
    for k in range(2):                                                                              # frente
        f.line([hp(-.30, .22 + k * .05), hp(-.24, .235 + k * .05), hp(-.18, .225 + k * .05)], .0016, '#9a6a54', .35,
               seed + 24 + k, profile='tip', bristles=0)
    if eyes > .5:                                                                                   # pestañas
        for k in range(4):
            q = ex - .012 + k * .008
            f.line([(q, ey - .002), (q - .002, ey - .007)], .0012, '#3a2420', .8, seed + 26 + k, profile='tip', bristles=0)
    f.line([hp(-.30, -.33), hp(-.22, -.37)], .002, '#8a5040', .35, seed + 22, profile='tip', bristles=0)


# ───────────────────────────── peluche de Kitsu ─────────────────────────────

KO = '#ee7a22'; KO_W = '#c9773f'; KBLK = '#241a18'; KMASK = '#f6f1e8'; KRED = '#d41e26'; KFLAME = '#ffc94a'


def peluche(f, cx, cy, size, worn=False, seed=900, ang=0.0, glow=0.0):
    """Peluche sentado, de frente y un poco de lado. (cx, cy): centro del cuerpo (local, m). size: alto total (m)."""
    s = size
    o = KO_W if worn else KO
    def P(x, y): return rot2((cx + x * s, cy + y * s), ang, (cx, cy))
    def E(x, y, rx, ry, col, d, sd, a=0.0, **kw):
        q = P(x, y); return f.ell(q[0], q[1], rx * s, ry * s, col, d, seed + sd, a=a + ang, **kw)
    # cola detrás, curvada hacia arriba, con la punta en llama
    tail = [P(.22, -.20), P(.42, -.10), P(.48, .12), P(.40, .30)]
    f.line(tail, .16 * s, o, 1.0, seed + 1, profile='brush', bristles=3, dry=.2)
    fl = P(.40, .36)
    fc = '#e6c070' if worn else KFLAME
    f.poly([(fl[0] - .05 * s, fl[1] - .02 * s), (fl[0] - .02 * s, fl[1] + .10 * s), (fl[0] + .01 * s, fl[1] + .04 * s),
            (fl[0] + .04 * s, fl[1] + .12 * s), (fl[0] + .06 * s, fl[1] - .01 * s)], fc, .9, seed + 2, edge=.6)
    # cuerpo y patas negras
    E(0, -.18, .24, .24, o, 1.0, 3, shade=.4)
    E(-.13, -.40, .08, .055, KBLK, 1.2, 4); E(.11, -.40, .08, .055, KBLK, 1.2, 5)
    E(-.20, -.18, .05, .11, KBLK, 1.1, 6, a=.3); E(.20, -.18, .05, .11, KBLK, 1.1, 7, a=-.3)
    E(0, -.20, .13, .14, '#f3e3cc', .45, 8)                    # pecho claro
    if worn:                                                    # remiendo de cuadros con puntadas
        q = [P(-.10, -.14), P(.05, -.12), P(.06, -.27), P(-.09, -.28)]
        f.poly(q, '#5a7aa0', .8, seed + 9, edge=.6)
        for i in range(3):
            a = P(-.09 + i * .05, -.13); b = P(-.09 + i * .05, -.27)
            f.line([a, b], .006 * s / .2, '#2f4a70', .6, seed + 10 + i, profile='even', bristles=0)
        for i in range(6):
            a = P(-.11 + i * .033, -.115); b = P(-.10 + i * .033, -.135)
            f.line([a, b], .004 * s / .2, '#f2e6d0', .9, seed + 14 + i, profile='even', bristles=0)
    # cabeza con orejas de punta negra
    E(0, .17, .21, .18, o, 1.0, 20, shade=.35)
    for sg in (-1, 1):
        ear = [P(sg * .07, .30), P(sg * .19, .52), P(sg * .21, .26)]
        f.poly(ear, o, 1.0, seed + 21 + (sg > 0))
        tip = [P(sg * .15, .43), P(sg * .19, .52), P(sg * .20, .42)]
        f.poly(tip, KBLK, 1.2, seed + 23 + (sg > 0))
    if worn:                                                    # oreja cosida
        for i in range(4):
            a = P(.10 + i * .02, .31 + i * .04); b = P(.13 + i * .02, .30 + i * .04)
            f.line([a, b], .004 * s / .2, '#3a2a20', .8, seed + 25 + i, profile='even', bristles=0)
    # máscara kitsune blanca con trazos rojos
    mk = KMASK if not worn else '#e4dccd'
    f.poly([P(-.15, .24), P(.15, .24), P(.13, .10), P(.04, .00), P(0, -.03), P(-.04, .00), P(-.13, .10)], mk, .35, seed + 30, edge=.7)
    red = KRED if not worn else '#a8443a'
    for sg in (-1, 1):
        f.line([P(sg * .12, .17), P(sg * .07, .15), P(sg * .03, .17)], .022 * s, red, 1.0, seed + 31 + (sg > 0), profile='leaf', bristles=0)
        f.ell(P(sg * .075, .125)[0], P(sg * .075, .125)[1], .018 * s, .014 * s, KBLK, 1.3, seed + 33 + (sg > 0))
    f.line([P(0, .27), P(0, .21)], .02 * s, red, 1.0, seed + 35, profile='leaf', bristles=0)
    f.ell(P(0, .02)[0], P(0, .02)[1], .022 * s, .016 * s, KBLK, 1.3, seed + 36)
    return P(.40, .40)


# ───────────────────────────── columpio de llanta ─────────────────────────────

def columpio(f, pivot, length, ang, worn=False, seed=1200, rider=None):
    """Llanta colgada de una cuerda. pivot (local, m); ang: giro del péndulo (rad, + hacia la derecha en pantalla)."""
    px, py = pivot
    def P(r):
        return (px + math.sin(ang) * r, py - math.cos(ang) * r)
    top = P(0); bot = P(length)
    rope = '#b89a6a' if not worn else '#8a7a62'
    f.line([top, P(length * .5), P(length - .06)], .022, rope, .9, seed + 1, profile='even', bristles=3, dry=.4)
    cx, cy = P(length + .16)
    tire = '#2c2a2e' if not worn else '#4a4648'
    to = np.linspace(0, TAU, 44); ti = np.linspace(TAU, 0, 34)
    ring = [(cx + .25 * math.cos(t), cy + .20 * math.sin(t)) for t in to] + \
           [(cx + .135 * math.cos(t), cy + .10 * math.sin(t) - .01) for t in ti]
    f.poly(ring, tire, 1.15, seed + 2, shade=.35, rough=.002)
    f.line([(cx - .2, cy + .1), (cx, cy + .17), (cx + .2, cy + .1)], .02, '#8a8690' if not worn else '#9a9088', .45, seed + 3,
           profile='brush', bristles=3, dry=.5, cover=False)
    # nudo y vuelta de la cuerda
    f.line([(cx - .06, cy + .19), (cx, cy + .23), (cx + .06, cy + .19)], .03, rope, 1.0, seed + 4, profile='even', bristles=2)
    for i in range(10):
        t = i / 10 * TAU
        a = (cx + .25 * math.cos(t), cy + .19 * math.sin(t)); b = (cx + .21 * math.cos(t + .05), cy + .16 * math.sin(t + .05))
        f.line([a, b], .008, '#141214' if not worn else '#2a2628', .6, seed + 10 + i, profile='even', bristles=0)
    if worn:
        f.poly([(cx - .2, cy + .05), (cx - .1, cy + .14), (cx + .05, cy + .17), (cx - .05, cy + .08)], '#a89070', .35, seed + 30)
    return (cx, cy)


# ───────────────────────────── personas (nietos, madre joven, niña) ─────────────────────────────

LOOKS = {
    'nino':  dict(h=1.22, head=.19, skin='#c08460', hair='#2a1a14', top='#e9e4d8', stripes='#3d5f9a', bottom='#2f4a7a',
                  shoes='#6a3a2a', hair_style='corto', dress=False),
    'nina':  dict(h=1.14, head=.195, skin='#c98e68', hair='#2c1c16', top='#e8b83a', bottom='#e8b83a', shoes='#a03a3a',
                  hair_style='colitas', ribbon='#c8302a', dress=True),
    'madre': dict(h=1.62, head=.145, skin='#c98e68', hair='#2a1a14', top='#9a5a44', bottom='#9a5a44', shoes='#5a3a2a',
                  hair_style='trenza', dress=True, pattern='#e8d0b0'),
    'hija':  dict(h=1.10, head=.20, skin='#cf9672', hair='#3a2418', top='#e8d8b8', bottom='#e8d8b8', shoes='#7a3a2a',
                  hair_style='trenzas', ribbon='#b84030', dress=True),
}

POSE0 = dict(lean=0.0, head=0.0, an=(0.15, 0.2), af=(-.1, .25), ln=(0.0, 0.0), lf=(0.0, 0.0), jump=0.0, laugh=0.0, sit=False)


def _dir(a):
    """Ángulo desde 'colgando' (0) hacia adelante (+): adelante es −x."""
    return np.array([-math.sin(a), -math.cos(a)])


def persona(f, who, pose, seed=0, hold=None):
    """Figura de perfil mirando a −x (usa Fig.flip para mirar al otro lado). Origen: el suelo bajo la cadera.
    pose: lean, head, an/af (brazo cercano/lejano: hombro, codo), ln/lf (pierna: cadera, rodilla), jump, laugh, sit.
    hold: función que dibuja lo que lleva en las manos (recibe la posición de las manos) entre el cuerpo y el brazo cercano."""
    p = dict(POSE0); p.update(pose); L = LOOKS[who]; h = L['h']; hs = L['head'] * h
    legL = .46 * h if who == 'madre' else .44 * h
    hip = np.array([0.0, legL + p['jump']])
    if p['sit']: hip = np.array([0.0, p['jump']])
    lean = p['lean']; torsoL = (.31 if who == 'madre' else .29) * h
    sh = hip + torsoL * np.array([-math.sin(lean), math.cos(lean)])
    ua, fa = .18 * h, .16 * h; th, shn = .24 * h, .22 * h

    def leg(a):
        hipa, knee = a
        k = hip + th * _dir(hipa); an = k + shn * _dir(hipa - knee)
        return k, an

    def arm(a):
        s_a, el = a
        e = sh + ua * _dir(s_a + lean * .0); w = e + fa * _dir(s_a + el)
        return e, w
    sk = L['skin']; dark = .55
    # ── lejos: brazo y pierna del otro lado (más oscuros)
    ef, wf = arm(p['af'])
    limb(f, sh + [.01, -.02 * h], ef, wf, .07 * h, .055 * h, L['top'] if who != 'madre' else sk, .9, seed + 1, shade=.9)
    f.ell(wf[0], wf[1], .032 * h, .026 * h, sk, .9, seed + 2, shade=.6)
    kf, anf = leg(p['lf'])
    limb(f, hip, kf, anf, .09 * h, .06 * h, sk if L['dress'] or who == 'nino' else L['bottom'], .9, seed + 3, shade=.9)
    f.ell(anf[0] - .03 * h, anf[1] - .01 * h, .055 * h, .03 * h, L['shoes'], 1.2, seed + 4, shade=.6)
    # ── cuerpo
    cw = .135 * h
    nrm = np.array([math.cos(lean), math.sin(lean)])          # hacia atrás (+x) perpendicular al torso
    torso = [sh - nrm * cw * .55 + [0, .01 * h], sh + nrm * cw * .5, hip + nrm * cw * .55, hip - nrm * cw * .5]
    f.poly(torso, L['top'], 1.0 if who != 'nino' else .55, seed + 5, shade=.7)
    if who == 'nino':                                          # camiseta a rayas
        for i in range(6):
            t = .1 + i * .15; a = sh + (hip - sh) * t
            f.line([a - nrm * cw * .5, a + nrm * cw * .5], .018 * h, L['stripes'], .9, seed + 40 + i, profile='even', bristles=2)
        kn, ann = leg(p['ln'])
        f.poly([hip - nrm * cw * .55 + [0, .02 * h], hip + nrm * cw * .6, hip + (kn - hip) * .55 + nrm * cw * .45,
                hip + (kn - hip) * .55 - nrm * cw * .45, kf + (hip - kf) * .45 - [0.03 * h, 0]], L['bottom'], 1.1, seed + 6, shade=.6)
    if L['dress']:                                             # falda acampanada
        kn, ann = leg(p['ln'])
        hem = .5 * (kn + kf) + np.array([0, -.03 * h]) if not p['sit'] else .5 * (kn + kf)
        flare = .17 * h if who != 'madre' else .2 * h
        sk_pts = [hip - nrm * cw * .55, hip + nrm * cw * .6, hem + [flare * .7, -.02 * h], hem + [-flare, -.04 * h]]
        if p['sit']: sk_pts = [hip + [-.02 * h, .06 * h], hip + [.08 * h, .04 * h], hem + [.05 * h, -.05 * h], hem + [-.08 * h, -.07 * h]]
        f.poly(sk_pts, L['bottom'], 1.0, seed + 7, shade=.6)
        if 'pattern' in L:
            rng = np.random.default_rng(seed + 8)
            for i in range(14):
                u, v = rng.uniform(0, 1), rng.uniform(0, 1)
                q = sh + (hip - sh) * u * 1.4 + nrm * (v - .5) * cw
                f.ell(q[0], q[1], .012 * h, .012 * h, L['pattern'], .7, seed + 60 + i, passes=1)
    # ── cerca: pierna
    kn, ann = leg(p['ln'])
    limb(f, hip, kn, ann, .095 * h, .065 * h, sk, .85, seed + 9, shade=.55)
    if who == 'nino':
        f.poly([hip - nrm * cw * .55 + [0, .02 * h], hip + nrm * cw * .6, hip + (kn - hip) * .6 + nrm * cw * .5,
                hip + (kn - hip) * .6 - nrm * cw * .5], L['bottom'], 1.1, seed + 10, shade=.6)
    f.ell(ann[0] - .035 * h, ann[1] - .01 * h, .06 * h, .032 * h, L['shoes'], 1.25, seed + 11, shade=.5)
    # ── cabeza
    hd = lean + p['head']
    hc = sh + (.012 * h + hs * .5) * np.array([-math.sin(hd), math.cos(hd)])
    limb(f, sh + [0, -.01 * h], sh + (hc - sh) * .5, hc - (hc - sh) * .2, .05 * h, .045 * h, sk, .85, seed + 12, shade=.6)
    def hp(x, y): return rot2((hc[0] + x * hs, hc[1] + y * hs), hd, hc)
    face = [hp(-.05, .5), hp(-.30, .40), hp(-.42, .18), hp(-.44, .02), hp(-.52, -.06), hp(-.45, -.13), hp(-.44, -.24),
            hp(-.36, -.40), hp(-.20, -.50), hp(0, -.48), hp(.22, -.36), hp(.40, -.10), hp(.42, .14), hp(.30, .38), hp(.12, .50)]
    f.poly(face, sk, .85, seed + 13, shade=.55)
    f.ell(*hp(-.25, -.17), .028 * h * .19 / L['head'], .02 * h * .19 / L['head'], '#d0605a', .3, seed + 14, soft=f.sc * .006, edge=0, passes=1)
    # pelo
    hcol = L['hair']
    hair = [hp(-.36, .36), hp(-.18, .54), hp(.12, .56), hp(.36, .40), hp(.46, .12), hp(.40, -.18), hp(.26, -.14), hp(.18, .06),
            hp(.02, .16), hp(-.20, .24), hp(-.38, .22)]
    f.poly(hair, hcol, 1.15, seed + 15, shade=.5, shade_c='#1a1a2a')
    st = L['hair_style']
    if st == 'colitas':
        f.poly([hp(.30, .34), hp(.62, .30), hp(.72, .04), hp(.52, .12), hp(.36, .20)], hcol, 1.15, seed + 16)
        f.ell(*hp(.36, .28), .022 * h, .022 * h, L['ribbon'], 1.0, seed + 17)
    elif st == 'trenza':
        f.line([hp(.38, .02), hp(.46, -.4), hp(.42, -.9), hp(.36, -1.3)], .05 * h, hcol, 1.15, seed + 18, profile='tip', bristles=3)
    elif st == 'trenzas':
        f.line([hp(.32, .0), hp(.40, -.35), hp(.34, -.75)], .04 * h, hcol, 1.15, seed + 19, profile='tip', bristles=3)
        f.ell(*hp(.36, -.62), .02 * h, .016 * h, L['ribbon'], 1.0, seed + 20)
    f.ell(*hp(.10, -.04), .03 * h * .19 / L['head'], .045 * h * .19 / L['head'], sk, .8, seed + 21, shade=.4)    # oreja
    # ojo y boca (risa: ojos en arco, boca abierta)
    ex, ey = hp(-.28, .04); lg = p['laugh']
    if lg > .4:
        f.line([(ex + .02 * h * .6, ey), (ex, ey + .012 * h * .6), (ex - .02 * h * .6, ey)], .006 * h, '#2a1a14', 1.2, seed + 22,
               profile='even', bristles=0)
    else:
        f.ell(ex, ey, .011 * h, .013 * h, '#2a1a14', 1.4, seed + 22, passes=1)
    mx, my = hp(-.36, -.26)
    if lg > .2:
        f.ell(mx, my, .018 * h * (.6 + .4 * lg), .014 * h * lg + .004 * h, '#6a2224', 1.2, seed + 23, passes=1)
    else:
        f.line([(mx - .012 * h, my), (mx + .02 * h, my + .008 * h)], .005 * h, '#6a2a2a', 1.0, seed + 23, profile='tip', bristles=0)
    # ── cerca: lo que lleva en las manos y el brazo
    en, wn = arm(p['an'])
    if hold is not None: hold(wn, wf, sh, hip)
    limb(f, sh + [-.005 * h, -.015 * h], en, wn, .075 * h, .058 * h, L['top'] if who != 'nino' else '#e9e4d8', .85, seed + 24, shade=.6)
    if who in ('nino', 'nina', 'hija'):
        mid = en + (wn - en) * .3
        limb(f, mid, en + (wn - en) * .65, wn, .05 * h, .045 * h, sk, .85, seed + 25, shade=.5)
    f.ell(wn[0], wn[1], .034 * h, .027 * h, sk, .9, seed + 26, shade=.5)
    return dict(hand_n=wn, hand_f=wf, shoulder=sh, hip=hip, head=hc)
