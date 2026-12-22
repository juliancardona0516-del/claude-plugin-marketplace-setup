"""El mundo del Short 30 en código: una ladera nevada en 3D dibujada solo con marcas planas de tinta y papel,
ancladas al mundo (no nadan con la cámara), y una cámara que solo se traslada.

Se dibuja en una imagen de índices al doble de resolución (0 tinta, 1 papel, 2 amarillo, 3 rojo); render.py la reduce
y le pasa la impresión. Orden de pintor: cielo → montes → banda de bosque → nieve → marcas del suelo → objetos de
lejos a cerca (pinos, cerca, casa, buzón, humo, niebla) → nieve que cae.
"""
import math
import numpy as np
from PIL import ImageDraw
import linea as LN
from linea import TAU, g

INK, PAPER, YEL, RED = 0, 1, 2, 3
SS = 2
W, H = 1080, 1920
F = 1150.0; CX, CY = 540.0, 960.0
PITCH = math.radians(5.0)
SN, CS = math.sin(PITCH), math.cos(PITCH)
HORIZON = CY + F * math.tan(PITCH)
NEAR = .45
LIGHT = np.array([.7, .6, .4]) / np.linalg.norm([.7, .6, .4])          # la luna: arriba a la derecha, un poco detrás


def proj(P, C):
    """P (n, 3) mundo → u, v (px de salida ×SS), zc (profundidad)."""
    d = np.atleast_2d(P) - C
    zc = d[:, 1] * SN + d[:, 2] * CS
    yc = d[:, 1] * CS - d[:, 2] * SN
    z = np.maximum(zc, 1e-6)
    return (CX + F * d[:, 0] / z) * SS, (CY - F * yc / z) * SS, zc


def quad(dr, a, b, wa, wb, fill):
    """Corte de punta: de a (ancho wa) a b (ancho wb), en px ×SS."""
    dx, dy = b[0] - a[0], b[1] - a[1]; L = math.hypot(dx, dy) + 1e-9
    nx, ny = -dy / L, dx / L
    dr.polygon([(a[0] + nx * wa / 2, a[1] + ny * wa / 2), (b[0] + nx * wb / 2, b[1] + ny * wb / 2),
                (b[0] - nx * wb / 2, b[1] - ny * wb / 2), (a[0] - nx * wa / 2, a[1] - ny * wa / 2)], fill=fill)


def knife(dr, pts, w, fill, blunt=.55):
    """Un corte de cuchilla por una polilínea de pantalla: entrada roma, salida afilada."""
    n = len(pts)
    if n < 2: return
    ws = [w * (blunt + (1 - blunt) * min(1, 3 * i / (n - 1))) * (1 - (i / (n - 1)) ** 2.2 * .9) for i in range(n)]
    L = []; R = []
    for i in range(n):
        a = pts[max(i - 1, 0)]; b = pts[min(i + 1, n - 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]; l = math.hypot(dx, dy) + 1e-9
        nx, ny = -dy / l, dx / l
        L.append((pts[i][0] + nx * ws[i] / 2, pts[i][1] + ny * ws[i] / 2)); R.append((pts[i][0] - nx * ws[i] / 2, pts[i][1] - ny * ws[i] / 2))
    dr.polygon(L + R[::-1], fill=fill)


def inside(rect, u, v, m=0):
    x0, y0, x1, y1 = rect
    return (u >= (x0 - m) * SS) & (u <= (x1 + m) * SS) & (v >= (y0 - m) * SS) & (v <= (y1 + m) * SS)


# ═══════════════════ el pino (plantilla local: x ∈ [-.5, .5]·ancho, y ∈ [0, 1]·alto) ═══════════════════
def pine_template(seed):
    r = np.random.default_rng(seed); tiers = []
    n = int(r.integers(6, 9)); y = .1
    for j in range(n):
        f = j / (n - 1)
        y0 = .07 + .82 * f ** .95 * .92; y1 = min(y0 + .26 - .1 * f, 1.0) if j < n - 1 else 1.0
        hw = .5 * (1 - .78 * f) * r.uniform(.9, 1.05)
        # borde izquierdo y derecho con puntas de ramas que cuelgan
        k = 4
        left = [(-hw, y0)]
        for i in range(1, k):
            u = i / k; left.append((-hw * (1 - u) + r.uniform(-.03, .03), y0 + (y1 - y0) * u - .02 * (i % 2)))
        right = [(hw * (1 - u) + r.uniform(-.03, .03), y0 + (y1 - y0) * u - .02 * (i % 2)) for i, u in ((i, i / k) for i in range(k - 1, 0, -1))]
        body = left + [(0, y1)] + right + [(hw, y0), (hw * .5, y0 + .025), (0, y0 - .01), (-hw * .5, y0 + .025)]
        # nieve: en la cara iluminada (derecha), una franja bajo el borde superior derecho, y un repisa en la base
        snow = [(.02, y1 - .02)] + [(hw * (1 - u) * .96, y0 + (y1 - y0) * u - .006) for u in (.3, .55, .8)] + [(hw * .92, y0 + .012)]
        shelf = [(-hw * .35, y0 + .03), (hw * .85, y0 + .02)]
        tiers.append((body, snow, shelf))
    return tiers


class Pine:
    def __init__(s, x, z, h, w, tpl):
        s.x, s.z, s.h, s.w, s.tpl = x, z, h, w, tpl; s.y = float(g(x, z)) - .2

    def depth(s, C):
        return (s.z - C[2]) * CS + (s.y + s.h * .5 - C[1]) * SN

    def draw(s, dr, C):
        u, v, _ = proj(np.array([[s.x, s.y, s.z], [s.x, s.y + s.h, s.z]]), C)
        ub = u[0]; vb, vt = v[0], v[1]
        z0 = (s.z - C[2]) * CS + (s.y - C[1]) * SN
        if z0 < NEAR: return
        wpx = F * s.w / z0 * SS; hpx = vb - vt
        if ub + wpx < 0 or ub - wpx > W * SS: return
        tw = max(.06 * wpx, 1.0)
        dr.rectangle([ub - tw, vb - .12 * hpx, ub + tw, vb], fill=INK)
        lw = max(1.6, .035 * hpx)                                              # ancho de la nieve de una rama
        for body, snow, shelf in s.tpl:
            dr.polygon([(ub + x * wpx, vb - y * hpx) for x, y in body], fill=INK)
            if lw * .45 > 1.1:
                knife(dr, [(ub + x * wpx, vb - y * hpx) for x, y in snow], lw * .45, PAPER, .8)
            if lw * .3 > 1.1:
                (x0, y0), (x1, y1) = shelf
                knife(dr, [(ub + x0 * wpx, vb - y0 * hpx), (ub + x1 * wpx, vb - y1 * hpx)], lw * .3, PAPER, .5)

    def bbox(s, C):
        z0 = (s.z - C[2]) * CS + (s.y - C[1]) * SN
        if z0 < NEAR: return None
        u, v, _ = proj(np.array([[s.x, s.y, s.z], [s.x, s.y + s.h, s.z]]), C)
        wpx = F * s.w / z0 * SS * .5
        return (u[0] - wpx) / SS, v[1] / SS, (u[0] + wpx) / SS, v[0] / SS


# ═══════════════════ los montes facetados ═══════════════════
class Mountain:
    def __init__(s, cx, cz, h, r, seed, base=15.0):
        rng = np.random.default_rng(seed); n = 11
        s.apex = np.array([cx + rng.uniform(-.1, .1) * r, base + h, cz])
        ring = []
        for i in range(n):
            a = TAU * i / n + rng.uniform(-.15, .15); rr = r * rng.uniform(.75, 1.15)
            ring.append(np.array([cx + rr * math.cos(a), base + rng.uniform(-.05, .15) * h, cz + rr * math.sin(a)]))
        # un hombro intermedio: facetas partidas en dos (más caras, más luz y sombra)
        s.facets = []
        for i in range(n):
            b, c = ring[i], ring[(i + 1) % n]
            m = (s.apex * .45 + (b + c) / 2 * .55) + np.array([0, rng.uniform(-.08, .08) * h, 0])
            for tri in ((s.apex, b, m), (s.apex, m, c)):
                P = np.array(tri); nrm = np.cross(P[1] - P[0], P[2] - P[0]); nrm /= np.linalg.norm(nrm)
                if nrm[1] < 0: nrm = -nrm
                lit = float(nrm @ LIGHT) > .38
                s.facets.append(dict(P=P, n=nrm, lit=lit, cuts=s.facet_cuts(P, nrm, lit, rng)))
        s.cz = cz

    @staticmethod
    def facet_cuts(P, nrm, lit, rng):
        """Cortes en la línea de caída de la cara: de papel en la sombra; pocos y de tinta en la cara iluminada."""
        down = np.array([0, -1, 0]) - nrm * (-nrm[1]); down /= np.linalg.norm(down) + 1e-9
        across = np.cross(nrm, down); across /= np.linalg.norm(across)
        top = P[np.argmax(P[:, 1])]
        span = max(abs((P - top) @ across)); depth = max((P - top) @ down)
        cuts = []
        step = 7.5 if not lit else 26.0
        for o in np.arange(-span, span, step):
            if lit and rng.uniform() > .45: continue
            s0 = rng.uniform(.0, .25) * depth
            L = depth * rng.uniform(.25, .7) * (.35 if lit else 1)
            a = top + across * (o + rng.uniform(-3, 3)) + down * s0
            b = a + down * L
            # recortar a la cara (baricéntricas aproximadas: aceptar si el centro cae dentro)
            mid = (a + b) / 2
            if not _in_tri(mid, P): continue
            cuts.append((a, b, rng.uniform(2.6, 4.6) if not lit else rng.uniform(2.0, 3.5)))
        return cuts

    def draw(s, dr, C, rect):
        vis = []
        for fc in s.facets:
            ctr = fc['P'].mean(0)
            if fc['n'] @ (C - ctr) <= 0: continue
            vis.append((np.linalg.norm(ctr - C), fc))
        vis.sort(key=lambda a: -a[0])
        for _, fc in vis:
            u, v, zc = proj(fc['P'], C)
            dr.polygon(list(zip(u, v)), fill=PAPER if fc['lit'] else INK)
            for a, b, w in fc['cuts']:
                uu, vv, zz = proj(np.array([a, b]), C)
                px = F * w / zz[0] * SS
                if px < .9: continue
                quad(dr, (uu[0], vv[0]), (uu[1], vv[1]), px, px * .15, INK if fc['lit'] else PAPER)


def _in_tri(p, P):
    v0, v1, v2 = P[2] - P[0], P[1] - P[0], p - P[0]
    d00, d01, d02, d11, d12 = v0 @ v0, v0 @ v1, v0 @ v2, v1 @ v1, v1 @ v2
    inv = 1 / (d00 * d11 - d01 * d01 + 1e-12); a = (d11 * d02 - d01 * d12) * inv; b = (d00 * d12 - d01 * d02) * inv
    return a >= -.02 and b >= -.02 and a + b <= 1.02


# ═══════════════════ la casa ═══════════════════
class House:
    def __init__(s):
        Hh = LN.HOUSE; x0, x1, z0, z1 = Hh['x0'], Hh['x1'], Hh['z0'], Hh['z1']
        s.y0 = y0 = float(g((x0 + x1) / 2, z0)) + .15
        wall, ridge = Hh['wall'], Hh['ridge']; xm = (x0 + x1) / 2
        s.x0, s.x1, s.z0, s.z1, s.xm, s.wall, s.ridge = x0, x1, z0, z1, xm, wall, ridge
        ov, oz = .7, .5
        P = lambda x, y, z: np.array([x, y, z], np.float64)
        s.faces = []
        # pared del frente (sombra: tinta con cortes de papel por las tablas)
        front = [P(x0, y0, z0), P(x1, y0, z0), P(x1, y0 + wall, z0), P(xm, y0 + ridge, z0), P(x0, y0 + wall, z0)]
        s.faces.append(('front', front, np.array([0, 0, -1.])))
        side = [P(x1, y0, z0), P(x1, y0, z1), P(x1, y0 + wall, z1), P(x1, y0 + wall, z0)]
        s.faces.append(('side', side, np.array([1., 0, 0])))
        # faldones con alero
        e = wall - .35; slope = (ridge - e) / (xm - (x0 - ov))
        rR = [P(xm, y0 + ridge, z0 - oz), P(xm, y0 + ridge, z1 + oz), P(x1 + ov, y0 + e, z1 + oz), P(x1 + ov, y0 + e, z0 - oz)]
        rL = [P(x0 - ov, y0 + e, z0 - oz), P(x0 - ov, y0 + e, z1 + oz), P(xm, y0 + ridge, z1 + oz), P(xm, y0 + ridge, z0 - oz)]
        nr = np.array([slope, 1, 0]); nr /= np.linalg.norm(nr); nl = np.array([-slope, 1, 0]); nl /= np.linalg.norm(nl)
        s.faces.append(('roofR', rR, nr)); s.faces.append(('roofL', rL, nl))
        # canto del tejado al frente (la tabla del alero, en tinta) — visto de frente
        th = .32
        s.faces.append(('rakeL', [P(x0 - ov, y0 + e, z0 - oz), P(xm, y0 + ridge, z0 - oz), P(xm, y0 + ridge - th, z0 - oz), P(x0 - ov, y0 + e - th, z0 - oz)], np.array([0, 0, -1.])))
        s.faces.append(('rakeR', [P(xm, y0 + ridge, z0 - oz), P(x1 + ov, y0 + e, z0 - oz), P(x1 + ov, y0 + e - th, z0 - oz), P(xm, y0 + ridge - th, z0 - oz)], np.array([0, 0, -1.])))
        # chimenea sobre el faldón derecho
        cx0, cx1, cz0, cz1 = LN.CHIMNEY
        roof_y = lambda x: y0 + ridge - (x - xm) * slope
        ctop = y0 + ridge + 1.3; s.ctop_y = ctop; s.ctop = np.array([(cx0 + cx1) / 2, ctop + .1, (cz0 + cz1) / 2])
        s.faces.append(('chimF', [P(cx0, roof_y(cx0) - .3, cz0), P(cx1, roof_y(cx1) - .3, cz0), P(cx1, ctop, cz0), P(cx0, ctop, cz0)], np.array([0, 0, -1.])))
        s.faces.append(('chimR', [P(cx1, roof_y(cx1) - .3, cz0), P(cx1, roof_y(cx1) - .3, cz1), P(cx1, ctop, cz1), P(cx1, ctop, cz0)], np.array([1., 0, 0])))
        s.faces.append(('chimT', [P(cx0 - .06, ctop, cz0 - .06), P(cx1 + .06, ctop, cz0 - .06), P(cx1 + .06, ctop, cz1 + .06), P(cx0 - .06, ctop, cz1 + .06)], np.array([0, 1., 0])))
        s.slope = slope; s.e = e; s.ov = ov; s.oz = oz
        wx0, wx1, wy0, wy1 = LN.WINDOW
        s.win = [P(wx0, y0 + wy0, z0 - .02), P(wx1, y0 + wy0, z0 - .02), P(wx1, y0 + wy1, z0 - .02), P(wx0, y0 + wy1, z0 - .02)]
        s.door = [P(-2.7, y0, z0 - .02), P(-1.55, y0, z0 - .02), P(-1.55, y0 + 2.15, z0 - .02), P(-2.7, y0 + 2.15, z0 - .02)]
        rng = np.random.default_rng(30)
        s.knots = [(rng.uniform(x0 + .2, x1 - .2), rng.uniform(.3, wall - .2)) for _ in range(10)]

    def depth(s, C): return (s.z0 - C[2]) * CS + (s.y0 + 2 - C[1]) * SN

    def bbox(s, C):
        pts = np.concatenate([np.array(f[1]) for f in s.faces])
        u, v, _ = proj(pts, C); return u.min() / SS, v.min() / SS, u.max() / SS, v.max() / SS

    def draw(s, dr, C, glow):
        vis = []
        for name, pts, n in s.faces:
            ctr = np.mean(pts, 0)
            if name not in ('rakeL', 'rakeR') and n @ (C - ctr) <= 0: continue
            vis.append((np.linalg.norm(ctr - C) + {'rakeL': -.6, 'rakeR': -.6, 'chimF': -.2, 'chimR': -.2, 'chimT': -.3}.get(name, 0), name, pts, n))
        vis.sort(key=lambda a: -a[0])
        zf = (s.z0 - C[2]) * CS + (s.y0 + 2 - C[1]) * SN
        px_m = F / zf * SS                                                   # px ×SS por metro a la distancia de la casa
        for _, name, pts, n in vis:
            u, v, _ = proj(np.array(pts), C); poly = list(zip(u, v))
            lit = float(n @ LIGHT) > .2
            if name in ('rakeL', 'rakeR'):
                dr.polygon(poly, fill=INK)
                # nieve sobre el canto
                a = (u[0], v[0]); b = (u[1], v[1]); knife(dr, [(a[0], a[1] - .1 * px_m), (b[0], b[1] - .1 * px_m)], .22 * px_m, PAPER, .9)
                continue
            dr.polygon(poly, fill=PAPER if lit else INK)
            if name == 'front':
                s.planks(dr, C, px_m)
                s.window(dr, C, px_m, glow)
            elif name == 'side':
                for k in np.arange(.3, s.wall, .3):
                    q = np.array([[s.x1, s.y0 + k, s.z0 + .05], [s.x1, s.y0 + k, s.z1 - .05]])
                    uu, vv, _ = proj(q, C); quad(dr, (uu[0], vv[0]), (uu[1], vv[1]), .045 * px_m, .02 * px_m, INK)
            elif name in ('roofR', 'roofL'):
                # nieve en el tejado: papel con unos pocos cortes de tinta a lo largo de la pendiente, y el borde del alero
                for k, zz in enumerate(np.arange(s.z0 - .3, s.z1 + .4, .9)):
                    top = np.array([s.xm, s.y0 + s.ridge - .25, zz])
                    sg = 1 if name == 'roofR' else -1
                    bot = np.array([s.xm + sg * (s.xm - s.x0 + s.ov) * (.45 + .25 * (k % 2)), 0, zz])
                    bot[1] = s.y0 + s.ridge - abs(bot[0] - s.xm) * s.slope
                    uu, vv, _ = proj(np.array([top, bot]), C); quad(dr, (uu[0], vv[0]), (uu[1], vv[1]), .05 * px_m, .01 * px_m, INK)
            elif name == 'chimF':
                for k, yy in enumerate(np.arange(.25, 2.0, .28)):
                    q = np.array([[LN.CHIMNEY[0] + .05, s.ctop_y - .1 - yy, LN.CHIMNEY[2] - .01], [LN.CHIMNEY[1] - .05, s.ctop_y - .1 - yy, LN.CHIMNEY[2] - .01]])
                    uu, vv, _ = proj(q, C); quad(dr, (uu[0], vv[0]), (uu[1], vv[1]), .05 * px_m, .03 * px_m, PAPER)
        # nieve al pie de la pared (papel, sobre la base)
        q = np.array([[s.x0 - .2, s.y0 + .12, s.z0 - .05], [s.x1 + .2, s.y0 + .12, s.z0 - .05]])
        uu, vv, _ = proj(q, C); quad(dr, (uu[0], vv[0]), (uu[1], vv[1]), .3 * px_m, .22 * px_m, PAPER)

    def planks(s, dr, C, px_m):
        for k in np.arange(.28, s.ridge - .25, .3):
            if k <= s.wall: xa, xb = s.x0 + .05, s.x1 - .05
            else:
                hw = (s.xm - s.x0) * (s.ridge - k) / (s.ridge - s.wall) - .15
                if hw < .3: continue
                xa, xb = s.xm - hw, s.xm + hw
            q = np.array([[xa, s.y0 + k, s.z0 - .01], [xb, s.y0 + k, s.z0 - .01]])
            uu, vv, _ = proj(q, C)
            quad(dr, (uu[0], vv[0]), (uu[1], vv[1]), .055 * px_m, .025 * px_m, PAPER)
        for x, y in s.knots:                                                   # nudos de la madera
            uu, vv, _ = proj(np.array([[x, s.y0 + y, s.z0 - .01], [x + .25, s.y0 + y + .02, s.z0 - .01]]), C)
            quad(dr, (uu[0], vv[0]), (uu[1], vv[1]), .05 * px_m, .01 * px_m, PAPER)

    def window(s, dr, C, px_m, glow):
        u, v, _ = proj(np.array(s.win), C)
        x0, x1, y0, y1 = u.min(), u.max(), v.min(), v.max(); fr = .12 * px_m
        dr.rectangle([x0 - fr, y0 - fr, x1 + fr, y1 + fr], fill=PAPER)            # marco de papel
        dr.rectangle([x0, y0, x1, y1], fill=YEL)
        # a lo lejos la luz es una brasa: el amarillo se achica a un núcleo
        if glow < .999:
            cx_, cy_ = (x0 + x1) / 2, (y0 + y1) / 2; k = .55 + .45 * glow
            inset_x = (x1 - x0) * (1 - k) / 2; inset_y = (y1 - y0) * (1 - k) / 2
            # cortinas de tinta a los lados (se abren al llegar)
            dr.rectangle([x0, y0, x0 + inset_x, y1], fill=INK); dr.rectangle([x1 - inset_x, y0, x1, y1], fill=INK)
        mw = max(.09 * px_m, 1.6)
        dr.rectangle([(x0 + x1) / 2 - mw / 2, y0, (x0 + x1) / 2 + mw / 2, y1], fill=INK)
        dr.rectangle([x0, (y0 + y1) / 2 - mw / 2, x1, (y0 + y1) / 2 + mw / 2], fill=INK)
        dr.rectangle([x0 - 2 * fr, y1 + fr * .2, x1 + 2 * fr, y1 + fr * 2.2], fill=PAPER)   # alféizar con nieve
        # la puerta: tablas verticales cortadas
        u, v, _ = proj(np.array(s.door), C)
        dr.rectangle([u.min() - fr * .8, v.min() - fr * .8, u.max() + fr * .8, v.max()], fill=PAPER)
        dr.rectangle([u.min(), v.min(), u.max(), v.max()], fill=INK)
        for k in np.linspace(.25, .75, 3):
            xx = u.min() + (u.max() - u.min()) * k
            quad(dr, (xx, v.min() + fr), (xx, v.max() - fr), .04 * px_m, .02 * px_m, PAPER)


# ═══════════════════ el mundo ═══════════════════
class World:
    def __init__(s, plate_rect):
        s.rect = plate_rect
        rng = np.random.default_rng(3030)
        s.house = House()
        s.mountains = [Mountain(-700, 1500, 330, 650, 1), Mountain(-150, 2300, 560, 1000, 2), Mountain(1050, 1800, 380, 700, 3),
                       Mountain(-1750, 2700, 600, 1100, 4), Mountain(2000, 2900, 560, 900, 5)]
        s.mountains.sort(key=lambda m: -m.cz)
        # cielo: filas de corte (espacio de dirección = pantalla, porque la cámara no gira)
        s.sky = []
        for k, y in enumerate(np.arange(4, HORIZON + 4, 6.0)):
            x = rng.uniform(-40, 10)
            while x < W:
                L = rng.uniform(60, 260); s.sky.append((x, min(x + L, W + 40), y + rng.uniform(-.6, .6), rng.uniform(), k)); x += L + rng.uniform(4, 16)
        s.stars = [(rng.uniform(0, W), rng.uniform(0, HORIZON - 40), rng.uniform(1.4, 2.8), rng.uniform(.15, .95)) for _ in range(260)]
        # banda de bosque lejano
        s.band = sorted([(x, rng.uniform(250, 330), rng.uniform(8, 15)) for x in np.arange(-700, 700, 2.6) + rng.uniform(-1, 1, 539)], key=lambda a: a[0])
        s.band_fog = [(rng.uniform(-160, 160), rng.uniform(195, 238), rng.uniform(3, 11), rng.uniform(8, 30), rng.uniform(0, TAU), int(rng.integers(1, 3)))
                      for _ in range(60)]
        # marcas en la nieve: deriva irregular (fuera del sendero)
        s.drifts = []
        for _ in range(5200):
            z = -25 + 265 * rng.uniform() ** 1.9; x = rng.uniform(-70, 70) * (.2 + max(z, 0) / 240)
            if abs(x - LN.trail_x(z)) < 1.5: continue
            a = rng.uniform(-.25, .25); L = rng.uniform(.4, 1.8) * (1 + z / 120)
            s.drifts.append((x, z, a, L, rng.uniform(.035, .075) * (1 + z / 150)))
        s.drifts = np.array(s.drifts)
        # matas de hierba seca asomando en la nieve (cortes cortos de tinta en abanico)
        s.tufts = []
        for _ in range(900):
            z = rng.uniform(-22, 70); sd = rng.choice([-1, 1]); x = float(LN.trail_x(z)) + sd * (1.5 + rng.exponential(4.5))
            if -14 < x < 5 and 58 < z < 92: continue
            s.tufts.append((x, z, rng.uniform(.12, .38), int(rng.integers(3, 6)), rng.uniform(0, 1e4)))
        # el sendero: bordes rotos y pisadas
        s.trail = []
        for z in np.arange(-22, 68, .55):
            tx = float(LN.trail_x(z))
            for sd in (-1, 1):
                if rng.uniform() < .55:
                    x = tx + sd * rng.uniform(.95, 1.35); s.trail.append((x, z, sd * rng.uniform(.25, .6), rng.uniform(.03, .06)))
            if rng.uniform() < .8:
                s.trail.append((tx + (.18 if int(z / .55) % 2 else -.18) + rng.uniform(-.05, .05), z, .0, rng.uniform(.045, .065)))
        s.trail = np.array(s.trail)
        # la cerca a los dos lados del sendero
        s.posts = []
        for sd in (-1, 1):
            z = -24.0 + rng.uniform(0, 1)
            while z < 63:
                s.posts.append((float(LN.trail_x(z)) + sd * 2.3 + rng.uniform(-.1, .1), z, rng.uniform(1.05, 1.25), sd)); z += rng.uniform(2.6, 3.1)
        # pinos: bosquecillos a los lados, se despejan los que la cámara atravesaría o los que taparían la plancha / la ventana
        tpls = [pine_template(100 + i) for i in range(12)]
        cand = []
        for _ in range(1400):
            z = rng.uniform(-35, 235); side = rng.choice([-1, 1])
            x = float(LN.trail_x(z)) + side * (6 + rng.exponential(14) * (1 + z / 120))
            if -16 < x < 6 and 58 < z < 92: continue
            h = rng.uniform(5, 12.5) * (1 + .002 * z); cand.append(Pine(x, z, h, h * rng.uniform(.4, .5), tpls[int(rng.integers(12))]))
        for _ in range(260):
            z = rng.uniform(-30, 62); side = rng.choice([-1, 1])
            x = float(LN.trail_x(z)) + side * rng.uniform(3.2, 9)
            if -14 < x < 5 and 58 < z < 92: continue
            h = rng.uniform(1.1, 3.4); cand.append(Pine(x, z, h, h * rng.uniform(.45, .6), tpls[int(rng.integers(12))]))
        s.pines = s.clear(cand)
        # niebla baja entre los pinos
        s.low_fog = [(rng.uniform(-40, 40), rng.uniform(8, 120), rng.uniform(.15, 1.2), rng.uniform(2, 6), rng.uniform(0, TAU)) for _ in range(110)]
        # nieve que cae
        n = 3200
        s.flakes = np.stack([rng.uniform(-26, 26, n), rng.uniform(0, 1, n), rng.uniform(-18, 80, n), rng.uniform(0, TAU, n),
                             rng.uniform(.6, 1.4, n)], 1)

    def clear(s, cand):
        ts = np.arange(0, LN.T, .05); Cs = [LN.camera(t) for t in ts]
        rect = s.rect; keep = []
        wnd = None
        for p in cand:
            ok = True
            for t, C in zip(ts, Cs):
                if math.hypot(p.x - C[0], p.z - C[2]) < 4.0 and C[1] < p.y + p.h + 1.5: ok = False; break
                b = p.bbox(C)
                if b is None: continue
                if b[2] < 0 or b[0] > W or b[3] < 0 or b[1] > H: continue
                if b[1] < rect[3] + 16 and b[2] > rect[0] - 16 and b[0] < rect[2] + 16: ok = False; break
                if 5.5 < t < 8.6:                                                   # no tapar la casa en la llegada
                    hb = s.house.bbox(C)
                    if b[0] < hb[2] and b[2] > hb[0] and b[1] < hb[3] and p.depth(C) < s.house.depth(C): ok = False; break
            if ok: keep.append(p)
        return keep

    # ── dibujo
    def draw(s, dr, t):
        C = LN.camera(t); nt = LN.night(t); gl = LN.glow(t)
        s.draw_sky(dr, t, nt)
        for m in s.mountains: m.draw(dr, C, s.rect)
        s.draw_band(dr, C, t)
        s.draw_ground(dr, C, gl)
        s.draw_shadows(dr, C)
        s.draw_tufts(dr, C)
        s.draw_window_light(dr, C, gl)
        objs = [(p.depth(C), 'pine', p) for p in s.pines]
        objs.append((s.house.depth(C), 'house', s.house))
        for i, pst in enumerate(s.posts):
            objs.append(((pst[1] - C[2]) * CS, 'post', i))
        mb = LN.MAILBOX; objs.append(((mb[1] - C[2]) * CS, 'mail', None))
        for f in s.low_fog: objs.append(((f[1] - C[2]) * CS, 'fog', f))
        objs.sort(key=lambda a: -a[0])
        for d, kind, o in objs:
            if d < NEAR: continue
            if kind == 'pine': o.draw(dr, C)
            elif kind == 'house': s.house.draw(dr, C, gl); s.draw_smoke(dr, C, t)
            elif kind == 'post': s.draw_post(dr, C, o)
            elif kind == 'mail': s.draw_mailbox(dr, C)
            elif kind == 'fog': s.draw_fog(dr, C, t, o)
        s.draw_snow(dr, C, t)
        return C

    def draw_sky(s, dr, t, nt):
        dr.rectangle([0, 0, W * SS, H * SS], fill=INK)
        x0r, y0r, x1r, y1r = s.rect
        for x0, x1, y, h, k in s.sky:
            if y0r - 6 < y < y1r + 6 and x0 > x0r - 6 and x1 < x1r + 6: continue
            e = (HORIZON - y) / HORIZON
            wd = (.9 + 4.2 * (1 - e) ** 2.2) * (1 - nt) + nt * (1.1 + 1.5 * (1 - e) ** 3)
            if nt > .5 and h > .32 + .5 * (1 - nt) * 2: continue                        # de noche: pocas filas
            if wd < .35: continue
            yy = y + nt * 2.2 * math.sin(x0 * .02 + k)                                     # viento de noche: ondulado
            col = PAPER
            pts = [(x * SS, (yy + nt * 1.6 * math.sin(x * .03 + k)) * SS) for x in np.linspace(x0, x1, 6)]
            knife(dr, pts, wd * SS, col, .7)
        for x, y, r, th in s.stars:
            if nt < th: continue
            if s.rect[0] - 4 < x < s.rect[2] + 4 and s.rect[1] - 4 < y < s.rect[3] + 4: continue
            rr = r * min(1, (nt - th) * 6) * SS
            dr.rectangle([x * SS - rr, y * SS - rr, x * SS + rr, y * SS + rr], fill=PAPER)

    def draw_band(s, dr, C, t):
        pts = []
        for x, z, h in s.band:
            y = float(g(x, z))
            u, v, _ = proj(np.array([[x - 1.3, y + 2.5, z], [x, y + h, z], [x + 1.3, y + 2.5, z]]), C)
            pts += list(zip(u, v))
        xs = np.linspace(-900, 900, 60)
        u, v, _ = proj(np.stack([xs, g(xs, 240.0) - 3, np.full(60, 240.0)], 1), C)
        poly = pts + list(zip(u, v))[::-1]
        dr.polygon(poly, fill=INK)
        for x, z, y, L, ph, k in s.band_fog:                                          # niebla de papel sobre el bosque
            xx = x + 6 * math.sin(TAU * k * t / LN.T + ph)
            yy = float(g(xx, z)) + y
            u, v, zc = proj(np.array([[xx - L / 2, yy, z], [xx + L / 2, yy, z]]), C)
            wd = F * .35 / zc[0] * SS
            if wd > .6: knife(dr, [(u[0], v[0]), ((u[0] + u[1]) / 2, v[0] - .3 * wd), (u[1], v[1])], wd, PAPER, .5)

    def draw_ground(s, dr, C, gl):
        xs = np.linspace(-900, 900, 80)
        u, v, _ = proj(np.stack([xs, g(xs, 240.0), np.full(80, 240.0)], 1), C)
        dr.polygon(list(zip(u, v)) + [(W * SS + 50, H * SS + 50), (-50, H * SS + 50)], fill=PAPER)
        # deriva
        D = s.drifts
        x, z, a, L, w = D[:, 0], D[:, 1], D[:, 2], D[:, 3], D[:, 4]
        y = g(x, z)
        A = np.stack([x - L / 2 * np.cos(a), y, z - L / 2 * np.sin(a)], 1); B = np.stack([x + L / 2 * np.cos(a), y, z + L / 2 * np.sin(a)], 1)
        ua, va, za = proj(A, C); ub, vb, zb = proj(B, C)
        px = F * w / np.maximum(za, 1e-3) * SS * .55                                  # vistas de canto: más finas
        ok = (za > NEAR) & (zb > NEAR) & (px > .9) & (np.maximum(ua, ub) > -20) & (np.minimum(ua, ub) < W * SS + 20) & (np.maximum(va, vb) > 0)
        for i in np.nonzero(ok)[0]:
            quad(dr, (ua[i], va[i]), (ub[i], vb[i]), px[i], px[i] * .2, INK)
        # sendero
        T_ = s.trail; x, z, ln, w = T_[:, 0], T_[:, 1], T_[:, 2], T_[:, 3]; y = g(x, z)
        A = np.stack([x, y, z], 1); B = np.stack([x + ln * .35, y, z + np.where(ln == 0, .13, .12)], 1)
        ua, va, za = proj(A, C); ub, vb, zb = proj(B, C)
        px = F * w / np.maximum(za, 1e-3) * SS * .7
        ok = (za > NEAR) & (zb > NEAR) & (px > .9) & (va < H * SS + 40)
        for i in np.nonzero(ok)[0]:
            quad(dr, (ua[i], va[i]), (ub[i], vb[i]), px[i], px[i] * (.85 if ln[i] == 0 else .3), INK)

    def draw_tufts(s, dr, C):
        for x, z, h, n, sd in s.tufts:
            y = float(g(x, z)); zc = (z - C[2]) * CS + (y - C[1]) * SN
            if zc < 1.5 or zc > 60: continue
            k = F / zc * SS; u0 = CX * SS + F * (x - C[0]) / zc * SS
            if u0 < -60 or u0 > W * SS + 60: continue
            _, vb, _ = proj(np.array([[x, y, z]]), C)
            w = max(.025 * k, 1.0)
            if w < 1.0 or h * k < 3: continue
            r = np.random.default_rng(int(sd))
            for j in range(n):
                a = (j / (n - 1) - .5) * 1.1 + r.uniform(-.15, .15); hh = h * r.uniform(.6, 1)
                quad(dr, (u0 + r.uniform(-.04, .04) * k, vb[0]), (u0 + math.sin(a) * hh * k, vb[0] - math.cos(a) * hh * k), w, w * .2, INK)

    def draw_window_light(s, dr, C, gl):
        # la luz de la ventana sobre la nieve: cortes amarillos que se abren desde la pared
        wx0, wx1, _, _ = LN.WINDOW; z0 = LN.HOUSE['z0']; cxw = (wx0 + wx1) / 2
        rngl = np.random.default_rng(77)
        for k, zz in enumerate(np.arange(z0 - .6, z0 - 1 - 9.5 * gl, -.42)):
            d = z0 - zz; hw = (wx1 - wx0) / 2 + d * .42
            fade = 1 - d / (1 + 9.5 * gl)
            for j in range(3):
                xa = cxw - hw + 2 * hw * (j / 3) + rngl.uniform(0, .3); xb = xa + 2 * hw / 3 * rngl.uniform(.55, .85)
                u, v, zc = proj(np.array([[xa, float(g(xa, zz)), zz], [xb, float(g(xb, zz)), zz]]), C)
                px = F * .13 * fade / max(zc[0], 1e-3) * SS
                if px > .8 and zc[0] > NEAR: quad(dr, (u[0], v[0]), (u[1], v[1]), px, px * .3, YEL)

    def draw_shadows(s, dr, C):
        """Sombras de la luna sobre la nieve: campos de tinta con unos cortes de papel a lo largo."""
        sd = -np.array([LIGHT[0], LIGHT[2]]) / LIGHT[1]                         # dirección en el suelo por metro de altura
        perp = np.array([-sd[1], sd[0]]) / np.linalg.norm(sd)
        # la casa
        Hh = LN.HOUSE; hy = s.house.y0
        base = [(Hh['x1'], Hh['z1']), (Hh['x1'], Hh['z0']), (Hh['x0'], Hh['z0'])]
        hh = Hh['wall'] + 1.2
        poly = [(x, z) for x, z in base] + [(x + sd[0] * hh, z + sd[1] * hh) for x, z in base[::-1]]
        s.ground_poly(dr, C, poly, INK)
        for o in (-.9, .3, 1.5):
            a0 = np.array([Hh['x0'] + 1.5 + o, Hh['z0'] - .4]); s.ground_cut(dr, C, a0, a0 + sd * hh * .8, .07, PAPER)
        # postes
        for x, z, h, _ in s.posts:
            a0 = np.array([x, z]); s.ground_cut(dr, C, a0, a0 + sd * h, .12, INK)
        # pinos: una cuña larga
        for p in s.pines:
            if p.z - C[2] > 140 or p.z - C[2] < -6: continue
            zc = (p.z - C[2]) * CS + (p.y - C[1]) * SN
            k = min(max((zc - 3) / 10, 0), 1) ** 1.5
            if k < .02: continue
            a0 = np.array([p.x, p.z]); tip = a0 + sd * p.h * 1.05 * (.5 + .5 * k); w = p.w * .22 * k
            s.ground_poly(dr, C, [tuple(a0 + perp * w), tuple(a0 - perp * w), tuple(tip)], INK)
            if p.h > 4:
                s.ground_cut(dr, C, a0 + sd * p.h * .25, a0 + sd * p.h * .8, .06, PAPER)

    def ground_poly(s, dr, C, xz, fill):
        P = np.array([[x, float(g(x, z)) + .02, z] for x, z in xz])
        d = P - C; zc = d[:, 1] * SN + d[:, 2] * CS
        if (zc < NEAR).all(): return
        if (zc < NEAR).any():                                                   # recorte contra el plano cercano
            out = []; n = len(P)
            for i in range(n):
                a, b = P[i], P[(i + 1) % n]; za, zb = zc[i], zc[(i + 1) % n]
                if za >= NEAR: out.append(a)
                if (za >= NEAR) != (zb >= NEAR): out.append(a + (b - a) * (NEAR - za) / (zb - za))
            P = np.array(out)
        u, v, _ = proj(P, C)
        if len(u) >= 3: dr.polygon(list(zip(u, v)), fill=fill)

    def ground_cut(s, dr, C, a, b, w, fill):
        P = np.array([[a[0], float(g(*a)) + .03, a[1]], [b[0], float(g(*b)) + .03, b[1]]])
        u, v, zc = proj(P, C)
        if zc.min() < NEAR: return
        px0, px1 = F * w / zc[0] * SS, F * w / zc[1] * SS * .4
        if px0 > .8: quad(dr, (u[0], v[0]), (u[1], v[1]), px0, px1, fill)

    def draw_post(s, dr, C, i):
        x, z, h, sd = s.posts[i]; y = float(g(x, z))
        u, v, zc = proj(np.array([[x, y, z], [x, y + h, z]]), C)
        if zc[0] < NEAR: return
        k = F / zc[0] * SS
        w = .14 * k
        dr.rectangle([u[0] - w / 2, v[1], u[0] + w / 2, v[0]], fill=INK)
        dr.ellipse([u[0] - w * .75, v[1] - .07 * k, u[0] + w * .75, v[1] + .05 * k], fill=PAPER)     # gorro de nieve
        # travesaños hasta el poste siguiente del mismo lado
        nxt = next((p for p in s.posts[i + 1:] if p[3] == sd), None)
        if nxt is None: return
        x2, z2 = nxt[0], nxt[1]; y2 = float(g(x2, z2))
        for hh, wr in ((.95, .06), (.55, .05)):
            a = np.array([x, y + hh, z]); b = np.array([x2, y2 + hh, z2])
            ua, va, za = proj(np.array([a, b]), C)
            if za[1] < NEAR: continue
            if za[0] < NEAR:
                f = (NEAR - za[0]) / (za[1] - za[0]); a = a + (b - a) * f; ua, va, za = proj(np.array([a, b]), C)
            quad(dr, (ua[0], va[0]), (ua[1], va[1]), F * wr / za[0] * SS, F * wr / za[1] * SS, INK)
            if hh > .9:
                ua2, va2, _ = proj(np.array([a + [0, .05, 0], b + [0, .05, 0]]), C)
                quad(dr, (ua2[0], va2[0]), (ua2[1], va2[1]), F * .03 / za[0] * SS, F * .03 / za[1] * SS, PAPER)

    def draw_mailbox(s, dr, C):
        x, z = LN.MAILBOX; y = float(g(x, z))
        u, v, zc = proj(np.array([[x, y, z], [x, y + 1.05, z]]), C)
        if zc[0] < NEAR: return
        k = F / zc[0] * SS
        dr.rectangle([u[0] - .045 * k, v[1], u[0] + .045 * k, v[0]], fill=INK)
        bw, bh = max(.26 * k, 2.2 * SS), max(.17 * k, 1.6 * SS)                     # el rojo nunca menor de ~3 px
        dr.rounded_rectangle([u[0] - bw, v[1] - bh * 1.6, u[0] + bw, v[1] + bh * .4], radius=bh * .6, fill=RED)
        dr.ellipse([u[0] - bw * 1.05, v[1] - bh * 1.95, u[0] + bw * 1.05, v[1] - bh * 1.35], fill=PAPER)

    def draw_smoke(s, dr, C, t):
        top = s.house.ctop; rng = np.random.default_rng(55)
        for i in range(34):
            ph = rng.uniform(); jit = rng.uniform(0, TAU); thr = rng.uniform()
            u_ = (2 * t / LN.T + i / 34) % 1.0
            if thr < u_ ** 1.5: continue                                                  # se deshace al subir
            P = top + np.array([3.2 * u_ ** 1.2 + .35 * math.sin(TAU * u_ * 1.5 + jit), 6.0 * u_, .6 * u_])
            for j in range(2):
                L = .5 + 1.6 * u_ + .3 * j
                a = P + [-L / 2 + .3 * j, .18 * j, 0]; b = P + [L / 2 + .3 * j, .18 * j + .05, 0]
                uu, vv, zz = proj(np.array([a, b]), C)
                if vv.min() / SS < s.rect[3] + 26: continue                               # nunca sobre la plancha
                wd = F * (.09 + .07 * u_) / zz[0] * SS
                if wd > .8: knife(dr, [(uu[0], vv[0]), ((uu[0] + uu[1]) / 2, vv[0] - wd * .4), (uu[1], vv[1])], wd, PAPER, .5)

    def draw_fog(s, dr, C, t, f):
        x, z, y, L, ph = f
        xx = x + 2.5 * math.sin(TAU * t / LN.T + ph); yy = float(g(xx, z)) + y
        for j, (a, b) in enumerate(((-.5, -.1), (-.02, .26), (.32, .5))):
            u, v, zc = proj(np.array([[xx + a * L, yy + .06 * j, z], [xx + b * L, yy + .06 * j, z]]), C)
            if min(zc) < 5: return
            wd = F * .08 / zc[0] * SS
            if wd > .8 and v.min() / SS > s.rect[3] + 20:
                knife(dr, [(u[0], v[0]), ((u[0] + u[1]) / 2, v[0] - wd * .3), (u[1], v[1])], wd, PAPER, .5)

    def draw_snow(s, dr, C, t):
        Fl = s.flakes
        x = Fl[:, 0] + .5 * np.sin(TAU * 2 * t / LN.T + Fl[:, 3])
        z = Fl[:, 2]
        hgt = 14.0 * ((Fl[:, 1] - t / LN.T) % 1.0)                                    # cae 14 m por ciclo: el loop cierra
        y = g(x, z) + hgt
        u, v, zc = proj(np.stack([x, y, z], 1), C)
        r = np.minimum(F * .03 * Fl[:, 4] / np.maximum(zc, 1e-3), 6.0) * SS
        ok = (zc > .8) & (r > .8) & (u > -10) & (u < W * SS + 10) & (v > -10) & (v < H * SS + 10) & ~inside(s.rect, u, v, 10)
        for i in np.nonzero(ok)[0]:
            dr.rectangle([u[i] - r[i], v[i] - r[i], u[i] + r[i], v[i] + r[i]], fill=PAPER)
