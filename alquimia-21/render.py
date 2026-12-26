#!/usr/bin/env python3
"""Alquimia 21 · mirador vacío, faroles hacia la luna — Ukiyo-e, 12 s, loop. Planchas planas, línea de tinta, papel siempre a la vista."""
from comun import *
from scipy.interpolate import CubicSpline
import linea as LN
rnd = np.random.default_rng; SUMI = hx('#141a26'); PAPEL = hx('#f1e4c6')
u8 = lambda c: tuple(int(v * 255 + .5) for v in c)
def sv(a, b, x): u = np.clip((x - a) / (b - a), 0, 1); return u * u * (3 - 2 * u)
def curva(P, n=60, cerrada=False):
    P = np.asarray(P, float); P = np.vstack([P, P[:1]]) if cerrada else P; d = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T) + 1e-6)]; return CubicSpline(d, P, bc_type='periodic' if cerrada else 'natural')(np.linspace(0, d[-1], n))
def I(p): return np.round(np.asarray(p) * 16).astype(np.int32)
def pol(im, p, c): cv2.fillPoly(im, [I(p)], c, cv2.LINE_AA, 4)
def trazo(im, p, w, c, punta=(0., 0.), seed=0):
    """Línea tallada: ancho irregular y puntas afiladas."""
    p = np.asarray(p, float); n = len(p); t = np.gradient(p, axis=0); t /= np.hypot(*t.T)[:, None] + 1e-9; u = np.linspace(0, 1, n); q = w * .5 * (1 + .22 * np.sin(u * 17 + seed * 3.7) + .12 * np.sin(u * 41 + seed)); q *= np.clip((u + .02) / (punta[0] + 1e-6), 0, 1) if punta[0] else 1; q *= np.clip((1.02 - u) / (punta[1] + 1e-6), 0, 1) if punta[1] else 1; m = np.stack([-t[:, 1], t[:, 0]], 1) * q[:, None]; pol(im, np.vstack([p + m, (p - m)[::-1]]), c)
def rampa(*p): ys = [a for a, _ in p]; c = np.array([hx(b) for _, b in p]); y = np.arange(H + 400) - 200; return np.stack([np.interp(y, ys, c[:, k]) for k in range(3)], 1).astype(f32)
CIELO = (rampa((0, '#0e1c38'), (700, '#16305a'), (880, '#24507c'), (1040, '#4f86a4'), (1160, '#a9bfb6'), (1235, '#e6c79c')), rampa((0, '#170f33'), (700, '#2f1c4e'), (880, '#57305f'), (1040, '#96506c'), (1160, '#d98a72'), (1235, '#f4c184')))
MAR = (rampa((1225, '#9fbcb8'), (1290, '#5f93a8'), (1420, '#2b638c'), (1620, '#1a4470'), (1920, '#0f2a4c')), rampa((1225, '#e0a68c'), (1290, '#8f7490'), (1420, '#3f5684'), (1620, '#223c69'), (1920, '#121f45')))
TINTAS = [(hx('#ff8a5a'), hx('#ffd48a')), (hx('#ffe3a4'), hx('#f59a4a')), (hx('#f7eed6'), hx('#f0705c'))]
# olas: contorno (de la derecha al labio) + interior del rizo, en seis poses
OLA = np.array([[(1240, 1600), (1080, 1596), (930, 1596), (800, 1602), (700, 1610), (630, 1620), (668, 1626), (730, 1634), (790, 1644), (800, 1690)],
                [(1240, 1478), (1090, 1436), (960, 1420), (860, 1434), (782, 1476), (735, 1530), (775, 1524), (830, 1536), (850, 1590), (820, 1690)],
                [(1240, 1440), (1080, 1372), (930, 1338), (800, 1350), (706, 1412), (652, 1500), (712, 1474), (782, 1480), (812, 1556), (770, 1690)],
                [(1240, 1530), (1070, 1492), (920, 1470), (780, 1474), (660, 1510), (560, 1586), (620, 1584), (690, 1594), (700, 1630), (640, 1690)],
                [(1240, 1594), (1060, 1584), (900, 1578), (750, 1580), (610, 1590), (480, 1612), (540, 1622), (610, 1632), (640, 1646), (600, 1690)],
                [(1240, 1602), (1080, 1600), (930, 1600), (800, 1606), (680, 1614), (590, 1624), (640, 1630), (710, 1638), (770, 1648), (780, 1690)]], float)
OT = [-2.6, -1.3, -.45, .25, .95, 2.5]; ESP = [.10, .50, 1.0, 1.25, 1.0, .10]


class Film:
    def __init__(s):
        F = 'ShipporiMincho-Bold.ttf'; s.txt = Texto((fuente(F, TIP['gancho_px']), fuente(F, TIP['frase_px']), fuente(F, TIP['firma_px'])), x=84, y=240, salto=1.16, sep=40, espacio=7)
        s.texturas(); s.mirador(); s.brumas(); s.cerca(); s.yy, s.xx = np.mgrid[0:H, 0:W].astype(f32)

    def texturas(s):
        r = rnd(5); g = lambda sy, sx: (lambda a: a / a.std())(gaussian_filter(r.standard_normal((H // 2, W // 2)), (sy, sx), mode='wrap')); up = lambda a: cv2.resize(a.astype(f32), (W, H), interpolation=cv2.INTER_CUBIC)
        y = np.arange(H // 2)[:, None]; v = np.sin(y / 5.2 + g(26, 160) * 5 + g(9, 90) * .8); veta = up(np.clip(v, .2, 1) - .55); s.veta = 1 + .055 * veta; a = np.zeros((H, W), f32)
        for _ in range(130): cv2.ellipse(a, (int(r.uniform(0, W)), int(r.uniform(0, H))), (int(r.uniform(60, 190)),) * 2, r.uniform(0, 360), 0, r.uniform(60, 220), float(r.uniform(.3, 1)), int(r.uniform(4, 16)), cv2.LINE_AA)
        a = gaussian_filter(a, 4); s.baren = 1 + .040 * (a / a.max()) + .022 * up(g(20, 24)); fi = np.zeros((H, W), f32)
        for _ in range(900):
            p = np.cumsum(np.vstack([[r.uniform(0, W), r.uniform(0, H)], np.cumsum(r.normal(0, 1.4, (10, 2)), 0) + r.normal(0, 3, 2)]), 0); cv2.polylines(fi, [I(p)], False, float(r.uniform(.3, 1)), 1, cv2.LINE_AA, 4)
        s.fibra = gaussian_filter(fi, .6) * .055; go = r.standard_normal((H, W)); go = gaussian_filter(go, .8); go /= go.std(); s.goma = np.clip((go - 2.5) * 1.2, 0, 1).astype(f32) * .30; s.vaiven = (up(g(6, 60)) * 9).astype(f32); s.grano = (s.veta * s.baren).astype(f32)[..., None]

    def lienzo(s): return np.zeros((H, W, 3), np.uint8), np.zeros((H, W), np.uint8)

    def pieza(s, L, p, c, borde=2.6, cerrado=True, reg=(1.6, 1.2)):
        """Color corrido de su línea, como dos planchas."""
        pol(L[0], np.asarray(p) + reg, u8(c)); pol(L[1], np.asarray(p) + reg, 255)
        if borde: q = np.vstack([p, p[:1]]) if cerrado else np.asarray(p); s.linea(L, q, borde)

    def linea(s, L, p, w=2.4, c=SUMI, punta=(0, 0), seed=0): trazo(L[0], p, w, u8(c), punta, seed); trazo(L[1], p, w, 255, punta, seed)

    def mirador(s):
        L = s.lienzo(); r = rnd(4); M1, M2, M3 = hx('#8d5a35'), hx('#6b4028'), hx('#b98250'); rec = lambda x0, y0, x1, y1: np.array([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], float)
        # rocas
        for k, (cx, cy, rx, ry, c) in enumerate(((60, 1700, 190, 120, '#3c4a4c'), (300, 1716, 170, 90, '#465452'), (470, 1716, 120, 74, '#38474c'), (170, 1660, 120, 90, '#54625a'))):
            a = np.linspace(math.pi, TAU, 9); rr = 1 + r.normal(0, .10, 9); p = np.stack([cx + rx * np.cos(a) * rr, cy + ry * np.sin(a) * rr], 1); p = np.vstack([p, [cx + rx, cy + 110], [cx - rx, cy + 110]]); s.pieza(L, p, hx(c), 3.2)
            for j in range(6): q = r.uniform(-.8, .8); x = cx + q * rx; y = cy - ry * math.sqrt(1 - q * q) * .82; s.linea(L, curva([(x, y), (x + r.uniform(-8, 22), y + 26), (x + r.uniform(-14, 26), y + 62)], 14), 2.2, punta=(.1, .7), seed=j)
        for x in (36, 200, 372, 540): s.pieza(L, rec(x - 11, 1506, x + 11, 1690 - (x > 500) * 10), M2, 2.4)
        s.pieza(L, np.array([(30, 1610), (206, 1536), (206, 1550), (30, 1624)], float), M2, 2.); s.pieza(L, np.array([(366, 1540), (546, 1604), (546, 1618), (366, 1554)], float), M2, 2.)
        for x in (36, 300, 566): s.pieza(L, rec(x - 13, 1108, x + 13, 1486), M1, 2.6); s.linea(L, [(x - 4, 1130), (x - 3, 1300), (x - 5, 1470)], 1.4, hx('#5a3520'), (.3, .3))
        for y, h in ((1356, 13), (1414, 9)): s.pieza(L, rec(-30, y, 628, y + h), M3 if h > 10 else M1, 2.3)
        for x in range(-6, 625, 57): s.pieza(L, rec(x, 1369, x + 9, 1484), M1, 1.8)
        s.pieza(L, rec(-30, 1480, 652, 1512), M3, 3.); [s.linea(L, [(x, 1482), (x + 1, 1511)], 1.6, hx('#6b4028')) for x in range(30, 640, 74)]; s.linea(L, [(-20, 1496), (300, 1497), (640, 1495)], 1.2, hx('#8d5a35'))
        s.pieza(L, rec(396, 1462, 476, 1472), hx('#a83a2c'), 2.); s.pieza(L, rec(404, 1472, 412, 1481), M2, 1.4); s.pieza(L, rec(460, 1472, 468, 1481), M2, 1.4)
        for x in (420, 450): s.pieza(L, np.array([(x - 9, 1448), (x + 9, 1448), (x + 6, 1462), (x - 6, 1462)], float), PAPEL, 1.7)
        s.pieza(L, rec(-30, 1092, 640, 1112), M2, 2.4)
        # techo de paja: alero curvo, puntas levantadas
        a = curva([(-60, 1082), (200, 1100), (440, 1098), (600, 1080), (700, 1046)], 50); b = curva([(676, 1034), (560, 1010), (470, 962), (410, 930)], 30); p = np.vstack([a, b, [(-60, 926)]]); s.pieza(L, p, hx('#4a4f56'), 3.4)
        for k in range(1, 6): f = k / 6; q = a * (1 - f) + np.stack([np.linspace(-60, 410, 50), np.full(50, 926.)], 1) * f; s.linea(L, q, 2., hx('#23282f'), (0, .25), k)
        for k in range(46): f = k / 45; x0 = -60 + 750 * f; q = np.interp(x0, a[:, 0], a[:, 1]); s.linea(L, [(x0, q - 2), (x0 - 3 - 8 * f, q - 16)], 1.7, hx('#23282f'))
        s.pieza(L, np.vstack([a + [0, 0], (a + [0, 15])[::-1]]), hx('#a98a55'), 2.6); s.pieza(L, np.array([(-60, 908), (424, 912), (432, 934), (-60, 930)], float), hx('#30363e'), 3.)
        s.mir = L[0].astype(f32) / 255, L[1].astype(f32) / 255; s.fx = [98, 178, 366, 446, 526, 634]; s.fy = [1172, 1186, 1186, 1170, 1184, 1152]

    def brumas(s):
        """Suyari-gasumi: bandas de puntas redondas que se apagan a los lados."""
        s.br = []
        for bars, vel, a in (([(700, 1012, 270, 15), (790, 1044, 270, 13), (930, 1074, 200, 14)], 60, .90), ([(820, 910, 190, 11), (930, 934, 200, 11)], -44, .55), ([(180, 1140, 420, 16), (420, 1172, 420, 13), (760, 1150, 300, 11)], -70, .80), ([(960, 140, 260, 12), (1040, 168, 220, 11), (60, 176, 160, 10)], 36, .30)):
            m = np.zeros((H, W + 400), np.uint8)
            for x, y, l, h in bars: cv2.line(m, (x - l // 2 + 200, y), (x + l // 2 + 200, y), 255, 2 * h, cv2.LINE_AA)
            m = m.astype(f32) / 255; f = np.zeros(W + 400, f32); X = np.arange(W + 400) - 200
            for x, y, l, h in bars: f = np.maximum(f, np.clip(1.15 - (np.abs(X - x) / (l / 2 + h)) ** 3, 0, 1))
            s.br.append((m * f[None], vel, a))

    def cerca(s):
        """Rama de pino que entra por arriba a la derecha: cojines planos de agujas."""
        L = s.lienzo(); r = rnd(9); V, VO = hx('#2f5a4a'), hx('#1c3c34'); rama = curva([(1130, 60), (1010, 96), (930, 84), (850, 116), (790, 112)], 40); trazo(L[0], rama, 20, u8(hx('#4a3226')), (0, .6)); trazo(L[1], rama, 20, 255, (0, .6))
        for cx, cy, w in ((1050, 52, 120), (920, 58, 104), (812, 92, 84), (985, 128, 96), (1080, 150, 100)):
            a = np.linspace(math.pi, TAU, 11); p = np.stack([cx + w * np.cos(a), cy + 34 * np.sin(a) * (1 + .12 * np.sin(a * 9))], 1); p = np.vstack([p, [cx + w * .7, cy + 12], [cx, cy + 16], [cx - w * .7, cy + 12]]); s.pieza(L, p, V, 2.6)
            for k in range(26): x = cx + r.uniform(-.85, .85) * w; y = cy + r.uniform(-16, 8); [s.linea(L, [(x, y), (x + 15 * math.sin(q), y - 15 * math.cos(q))], 1.5, VO, (0, .6)) for q in (-.7, -.25, .2, .65)]
        s.pin = L[0].astype(f32) / 255, L[1].astype(f32) / 255

    @staticmethod
    def pegar(img, P, dx, dy=0., luz=1.):
        A = np.array([[1, 0, dx], [0, 1, dy]], f32); m = cv2.warpAffine(P[1], A, (W, H), flags=cv2.INTER_LINEAR)[..., None]; c = cv2.warpAffine(P[0], A, (W, H), flags=cv2.INTER_LINEAR); return img * (1 - m) + c * luz

    def farol(s, D, x, y, k, giro, tinta, fase=1.):
        """Farol de papel; fase 0–1 lo estampa: línea, color, luz."""
        c, n = math.cos(giro), math.sin(giro); R = lambda p: np.asarray(p, float) @ np.array([[c, n], [-n, c]]) * k + [x, y]; v = np.linspace(-1, 1, 15); w = 27 * np.sqrt(1 - (v * .80) ** 4 * .9) ; cu = np.vstack([np.stack([w, v * 34], 1), np.stack([-w, v * 34], 1)[::-1]]); lz = max(0., (fase - .55) / .45); pa = hx('#8f8a7c') * (1 - lz) + tinta * lz; g = max(1., 2.1 * k ** .7)
        if fase > .3: pol(D, R(cu) + [1.4, 1.], u8(np.clip(pa, 0, 1))); lin = np.stack([w * .5, v * 26], 1); pol(D, R(np.vstack([lin, (lin * [-1, 1])[::-1]])), u8(np.clip(pa * (1 - lz * .55) + hx('#fff3c8') * .55 * lz, 0, 1)))
        q = u8(SUMI * .9 + hx('#5a2a18') * .4 * lz)
        for j in range(1, 14, 2) if k > .4 else (4, 10): trazo(D, R([(-w[j], v[j] * 34), (0, v[j] * 34 + 4), (w[j], v[j] * 34)]), g * .62, q)
        trazo(D, R(np.vstack([cu, cu[:1]])), g, u8(SUMI))
        for a in (-1, 1): pol(D, R([(-15, a * 34 - 4), (15, a * 34 - 4), (15, a * 34 + 4), (-15, a * 34 + 4)]), u8(hx('#a5352a') if fase > .3 else SUMI))
        if k > .4: trazo(D, R([(0, 38), (1, 56)]), g * 1.6, u8(hx('#a5352a')), (0, .5))

    def fuego(s, D, G, a, x, y, R, tinta, halo):
        """Crisantemo: tres coronas de pétalos que se abren, se curvan y se deshacen en puntos."""
        r = rnd(int(x + y)); c0, c1 = TINTAS[tinta]; ab = 1 - math.exp(-a * 3.4); ap = float(sv(1.15, 2.35, a))
        for j, (f, n) in enumerate(((1., 30), (.68, 22), (.36, 14))):
            for i in range(n):
                q = TAU * (i + .5 * (j % 2)) / n + r.normal(0, .02); L = R * f * ab * r.uniform(.93, 1.05); u = np.linspace(max(.30 * (j == 0), .12) + .55 * ap, 1, 7); P = np.stack([x + np.cos(q) * L * u, y + np.sin(q) * L * u + 26 * (a * u) ** 2 * f * .55], 1); k = 1 - .93 * halo[min(max(int(P[-1, 1]), 0), H - 1), min(max(int(P[-1, 0]), 0), W - 1)]; col = (c0 if (i + j) % 2 else c1); al = (1 - ap) * k; w = (4.6 if j == 0 else 3.6) * (R / 160) ** .5
                if al < .04: continue
                if ap < .55: trazo(D, P, w, tuple(float(v * al) for v in col) + (float(al),), (.75, .12))
                m = P[-1] + [0, 2]; cv2.circle(D, tuple(int(v * 16) for v in m), int((w * .85) * 16), tuple(float(v * al) for v in col) + (float(al),), -1, cv2.LINE_AA, 4)
        if a < .5: cv2.circle(D, (int(x * 16), int(y * 16)), int(R * .10 * 16 * (1 - a)), (1., .96, .82, 1.), -1, cv2.LINE_AA, 4)

    def ola(s, t):
        """Pose del agua: mezcla de la marea quieta con cada rompiente."""
        P = OLA[0] * 0; E = 0.; best = (9., 0, 0.)
        for t0, k in LN.OLAS:
            d = (t - t0 + T / 2) % T - T / 2
            if abs(d) < abs(best[0]): best = (d, t0, k)
        d, t0, k = best; j = int(np.clip(np.searchsorted(OT, d) - 1, 0, 4)); u = float(np.clip((d - OT[j]) / (OT[j + 1] - OT[j]), 0, 1)); u = u * u * (3 - 2 * u); p = OLA[j] * (1 - u) + OLA[j + 1] * u; e = ESP[j] * (1 - u) + ESP[j + 1] * u; q = (OLA[0] + OLA[5]) / 2; fuera = d < OT[0] or d > OT[5]; w = 0. if fuera else k * min(1, (d - OT[0]) / .5, (OT[5] - d) / .7); return q + (p - q) * w, max(.10, e * w), d, k

    def pintar_ola(s, D, t, ph, am, dx):
        P, e, d, k = s.ola(t); P = P + [dx, 0]; r = rnd(3); ext = curva(P[:6], 70); inn = curva(P[5:], 34); az = [hx('#1c4a78') * (1 - am) + hx('#27426f') * am, hx('#3f7ba2') * (1 - am) + hx('#5a6a98') * am, hx('#8fb9c0') * (1 - am) + hx('#b48fa2') * am]; pie = 1740
        cu = np.vstack([ext, inn, [(P[-1, 0], pie), (1300, pie)]]); pol(D, cu + [2, 1.4], u8(az[0])); fondo = np.stack([np.linspace(1240 + dx, P[8, 0] + 60, 70), np.interp(np.linspace(0, 1, 70), [0, .5, 1], [1735, 1722, 1700])], 1)
        for i, f in enumerate((.16, .30, .45, .60, .76)): q = ext * (1 - f) + fondo * f; q = q[int(3 + i * 1.5): int(66 - i * 3)]; trazo(D, q + [2, 1], (15 - i * 1.6) * (.5 + .5 * min(1, e)), u8(az[1 + (i % 2)]), (.25, .45), i)
        pol(D, np.vstack([inn[:26], (ext[-12:] + [10, 20])[::1]]) + [2, 1], u8(hx('#12345c'))); trazo(D, np.vstack([ext, inn]), 3.6, u8(SUMI), (0, .3))
        # espuma: festón de papel en la cresta y garras que caen del labio
        pa = u8(PAPEL); tn = u8(SUMI); gr = u8(hx('#9dbcc0') * (1 - am) + hx('#c9a9b0') * am); K = min(1.15, e)
        def masa(cs):                                            # una sola mancha: toda la línea primero, luego todo el papel
            for x, y, c in cs: cv2.circle(D, (int(x * 16), int(y * 16)), int((c + 2.3) * 16), tn, -1, cv2.LINE_AA, 4)
            for x, y, c in cs: cv2.circle(D, (int(x * 16), int(y * 16)), int(c * 16), pa, -1, cv2.LINE_AA, 4)
        n = 40; v = np.linspace(0, 1, n); idx = np.clip(69 * (1 - (.30 + .42 * K) * (1 - v)), 0, 69).astype(int); rad = (1.5 + 25 * K * v ** 1.5) * (.72 + .5 * r.random(n)); os_ = np.sin(TAU * (t * 1.25 + np.arange(n) * .37)); C = ext[idx] + np.stack([os_ * 2, rad * .10 + os_ * 1.5], 1); rs = r.random((n, 4))
        g = []                                                   # garras: dedos curvos en el labio, cada uno con dos puntas
        if K > .25:
            cae = min(1, max(0, d + .55)) if d > -.55 else 0
            for i in range(n - 17, n, 2):
                q = (i - (n - 17)) / 16; l = (34 + 62 * q) * K * (1 - .8 * float(sv(.45, 1.1, d))) * (.75 + .5 * rs[i, 0]); a = math.radians(196 + 34 * (1 - q) + 40 * cae); u, z = np.array([math.cos(a), -math.sin(a)]), np.array([0., 1.]); b = curva([C[i], C[i] + u * l * .55 - z * l * .10, C[i] + u * l * .95 + z * l * .22, C[i] + u * l * .92 + z * l * .62], 14); g.append((b, rad[i] * .95)); h = b[7]; g.append((curva([h, h + u * l * .30 - z * l * .02, h + u * l * .42 + z * l * .26], 9), rad[i] * .52))
            for b, w in g: trazo(D, b, w + 5, tn, (0, .85))
        masa([(x, y, c) for (x, y), c in zip(C, rad)])
        for b, w in g: trazo(D, b, w, pa, (0, .85))
        for i in range(6, n, 3): cv2.ellipse(D, (int(C[i, 0] * 16), int((C[i, 1] + rad[i] * .15) * 16)), (int(rad[i] * .55 * 16),) * 2, 0, 15, 150, gr, 2, cv2.LINE_AA, 4)
        # estallido contra las rocas: abanico de papel y gotas
        if -.1 < d < 1.9:
            a = d + .1; m = int(44 * k); up = max(0., math.sin(min(1, a / 1.6) * math.pi)) ** .8 * k; cs = []
            for i in range(m): q = math.pi * (1.08 + .72 * (i + r.random()) / m); z = r.random(); R = (40 + 165 * z) * up; cs.append((560 + dx + math.cos(q) * R * .95, 1616 + math.sin(q) * R * 1.10, (20 - 13 * z) * up * r.uniform(.7, 1.2)))
            masa([c for c in cs if c[2] > 1.2])
            for x, y, c in cs[::4]:
                if c > 8: cv2.ellipse(D, (int(x * 16), int(y * 16)), (int(c * .5 * 16),) * 2, 0, 15, 150, gr, 2, cv2.LINE_AA, 4)
            for i in range(int(110 * k)):
                vx, vy = r.normal(-30, 150), -r.uniform(180, 560) * k ** .5; x = 570 + dx + vx * a; y = 1590 + vy * a + 330 * a * a; c = r.uniform(1.4, 4.6)
                if y < 1640: cv2.circle(D, (int(x * 16), int(y * 16)), int(c * 16), pa, -1, cv2.LINE_AA, 4)
        # encaje de espuma cuando se recoge
        if d > .7:
            a = min(1, (d - .7) / .5) * (1 - float(sv(1.7, 2.5, d))) * k
            for i in range(26): x = 500 + dx + 26 * i + 60 * d + r.uniform(-9, 9); y = 1636 + 26 * r.random() + 8 * d; trazo(D, curva([(x - 16, y), (x, y - 5), (x + 20, y + 2)], 8), 8 * a * r.uniform(.5, 1.3), pa, (.5, .5))

    def marejada(s, D, ph, y0, amp, L, vel, c, c2, seed, dx):
        """Banda de agua con cresta festoneada; se corre un número entero de ondas por ciclo."""
        x = np.linspace(-60, W + 60, 150); f = TAU * ((x - dx) / L + vel * ph); y = y0 - amp * (np.abs(np.sin(f / 2)) ** 1.6) - 6 * np.sin(TAU * (x / 470 + ph + seed * .3)); pol(D, np.vstack([np.stack([x, y], 1), [(W + 60, H + 10), (-60, H + 10)]]) + [2, 1.4], u8(c)); q = np.stack([x, y], 1); trazo(D, q + [0, 9], 7, u8(PAPEL), seed=seed); trazo(D, q, 3.2, u8(SUMI), seed=seed + 1)
        for k, w in ((24, 8), (44, 6), (68, 5)): trazo(D, q * [1, .55] + [0, y0 * .45 + k], w, u8(c2), seed=k)

    def frame(s, ph):
        t = ph * T; tq = math.floor(ph * 120 + 1e-6) / 120; tw = tq * T; w = lambda k, p=0.: math.sin(TAU * (k * ph + p)); cam = 12 * w(1); a, b, c, d = LN.CIRUELA; am = float(sv(a, b, t) - sv(c, d, t)); des = 0.
        for f in LN.FUEGOS: q = t - f[0]; des += .55 * math.exp(-q * 2.2) * (q > 0) * min(1, q / .08)
        iy = np.clip(s.yy + 200 + s.vaiven + 0, 0, H + 399).astype(int); lut = CIELO[0] * (1 - am) + CIELO[1] * am; lum_ = np.array((1., .62, .34), f32) * des * .10; img = lut[iy]; img = img + lum_ * np.clip((s.yy - 500) / 700, 0, 1)[..., None]
        # luna de papel con dos anillos de bokashi
        mx, my = 846 - cam * .10, 1022; r = np.hypot(s.xx - mx, s.yy - my); img = img + (hx('#ffe9b8') - img) * ((.30 * np.clip(1 - (r - 96) / 70, 0, 1) + .13 * np.clip(1 - (r - 96) / 170, 0, 1)) * .8)[..., None]; m = np.clip(96 - r + .5, 0, 1)[..., None]; img = img * (1 - m) + hx('#fbf0d2') * m
        br = lambda j: s.br[j]
        def bruma(img, j): m, v, a = s.br[j]; x = 200 + v * w(1, .1 * j) - cam * .2; m = cv2.warpAffine(m, np.array([[1, 0, -x], [0, 1, 0]], f32), (W, H)); c = (hx('#cfd8c8') * (1 - am) + hx('#f0c3a0') * am) * (.75 if j == 3 else 1); return img * (1 - (m * a)[..., None]) + c * (m * a)[..., None]
        img = bruma(img, 3); img = bruma(img, 1)
        # fuegos (10 cuadros por segundo)
        D = np.zeros((H, W, 4), f32); hay = False
        for t0, x, y, R, k in LN.FUEGOS:
            q = tw - t0
            if -.75 < q < 0: u = 1 + q / .75; yy = 1230 + (y - 1230) * (1 - (1 - u) ** 2); trazo(D, np.stack([np.full(8, x) + 3 * np.sin(np.linspace(0, 5, 8)), np.linspace(yy, yy + 60, 8)], 1), 4, (1., .85, .55, 1.), (0, .9)); hay = True
            if 0 <= q < 2.35: s.fuego(D, None, q, x, y, R, k, s.txt.halo); hay = True
        if hay: g = cv2.resize(cv2.GaussianBlur(cv2.resize(D[..., :3], (W // 4, H // 4), interpolation=cv2.INTER_AREA), (0, 0), 6), (W, H)); img = img * (1 - D[..., 3:]) + D[..., :3] + g * .55
        im = (np.clip(img, 0, 1) * 255).astype(np.uint8)
        # islas
        for pts, c0, c1, p in (([(-60, 1236), (60, 1206), (190, 1196), (330, 1214), (460, 1190), (560, 1204), (700, 1238)], '#8fb0b2', '#cf9c8a', .15), ([(640, 1238), (760, 1214), (850, 1178), (905, 1160), (965, 1184), (1060, 1206), (1160, 1212)], '#5d8a98', '#a4738a', .22)): q = curva(pts, 60) - [cam * p, 0]; pol(im, np.vstack([q, [(q[-1, 0], 1240), (q[0, 0], 1240)]]), u8(hx(c0) * (1 - am) + hx(c1) * am)); trazo(im, q, 1.8, u8(hx('#3f6474') * (1 - am) + hx('#6b4460') * am))
        # mar: bokashi en bandas y trazos que van y vienen
        img = im.astype(f32) / 255; lm = MAR[0] * (1 - am) + MAR[1] * am; m = np.clip(s.yy - 1234, 0, 1)[..., None]; img = img * (1 - m) + (lm[iy] + lum_ * .8 * np.clip(1 - (s.yy - 1235) / 400, 0, 1)[..., None]) * m; im = (np.clip(img, 0, 1) * 255).astype(np.uint8); r = rnd(17)
        for i in range(230):
            u = r.random(); y = 1244 + 420 * u ** 1.4; l = (18 + 90 * u) * r.uniform(.6, 1.3); x = r.uniform(-60, W + 60) - cam * (.25 + .6 * u) + (6 + 26 * u) * math.sin(TAU * (tq * 2 + r.random())); cl = r.random() < .45; col = (hx('#cfe0d6') if cl else hx('#143a62')) * (1 - am) + (hx('#f6cfa8') if cl else hx('#2a2f5c')) * am; trazo(im, curva([(x - l / 2, y), (x - l * .15, y - 3 - 4 * u), (x + l * .2, y + 1), (x + l / 2, y - 1)], 9), 1.6 + 3.2 * u, u8(col), (.5, .5), i)
        for i in range(24): y = 1246 + 230 * (i / 24) ** 1.2; l = (74 - 34 * abs(i / 24 - .2)) * r.uniform(.4, 1.2) * (.75 + .25 * math.sin(TAU * (tq * 6 + r.random()))); x = mx + r.normal(0, 9 + i * 1.2); trazo(im, [(x - l, y), (x, y - 1.5), (x + l, y)], 3 + i * .13, u8(hx('#fbeecb')), (.5, .5), i)
        # reflejo de los faroles colgados y en vuelo
        fa = []
        for i, (t0, t1) in enumerate(zip(LN.SUELTA, LN.ESTAMPA)):
            u = (t - t0) / 5.6
            if t < t0 or t > t1: q = 1. if t < t0 else min(1, (t - t1) / .95); vi = .035 * w(3, i * .17) + .02 * w(5, i * .3); fa.append((s.fx[i] - cam * .7 + math.sin(vi) * -40, s.fy[i] + (0 if q > .5 else 0), .94, vi, q, True, i))
            if 0 <= u < 1: e = u * u * (3 - 2 * u) * .55 + u * .45; x0, y0 = s.fx[i] - cam * .7 * (1 - u), s.fy[i]; x1, y1 = 800 + 17 * i, 1000 + (i * 37 % 60) - 34; dv = math.sin(math.pi * min(1, u * 1.6)) ** 1.0; arco = [330, 290, 230, 200, 150, 60][i]; x = x0 + (x1 - x0) * e ** 1.25 + arco * .3 * dv + 12 * math.sin(TAU * (u * 2 + i * .2)); y = y0 + (y1 - y0) * e + (62 if s.fx[i] < 600 else 10) * dv * (1 - u) - 60 * math.sin(math.pi * u) * (u > .0); fa.append((x, y, .94 * (1 - e) ** 1.1 + .27, .10 * math.sin(TAU * (u * 2.5 + i * .3)), 1., False, i))
        for x, y, k, *_ in fa:
            if k > .3:
                for j in range(5): yy = 1262 + 12 * j + 30 * k; l = (30 - 4 * j) * k * (.7 + .3 * math.sin(TAU * (tq * 5 + j * .3 + x * .01))); trazo(im, [(x - l, yy), (x, yy - 1), (x + l, yy)], 3.2 * k, u8(hx('#f3b765')), (.5, .5))
        img = im.astype(f32) / 255; img = bruma(img, 2)
        luz = np.array((1., 1., 1.), f32) * (1 - .06 * am) + np.array((.10, .03, .0), f32) * am + lum_ * 1.2; img = s.pegar(img, s.mir, -cam * .7, 0, luz)
        # faroles
        def faroles(img, sel):
            im = (np.clip(img, 0, 1) * 255).astype(np.uint8); hl = np.zeros((H // 4, W // 4), f32)
            for x, y, k, g, q, col, i in sel:
                if col and q > .3: trazo(im, [(x + math.sin(g) * 40, 1112), (x, y - 36 * k)], 2, u8(SUMI))
                s.farol(im, x, y, k, g, hx('#f7b45c') * (.96 + .04 * w(7, i * .3)), q); lz = max(0., (q - .55) / .45); cv2.circle(hl, (int(x / 4), int(y / 4)), max(2, int(34 * k / 4 * 1.25)), float(lz), -1, cv2.LINE_AA)
            h = cv2.resize(cv2.GaussianBlur(hl, (0, 0), 11) * 1.5 + cv2.GaussianBlur(hl, (0, 0), 24) * 1.6, (W, H), interpolation=cv2.INTER_LINEAR); img = im.astype(f32) / 255; return img + np.array((1., .55, .20), f32) * np.clip(h, 0, .55)[..., None] * (1 - .92 * s.txt.halo)[..., None] * .62
        lejos = [f for f in fa if f[2] <= .46]; cerca = [f for f in fa if f[2] > .46]; img = faroles(img, lejos); img = bruma(img, 0); img = faroles(img, cerca)
        # ola, marejada y pino en primer plano
        im = (np.clip(img, 0, 1) * 255).astype(np.uint8); s.pintar_ola(im, tw, tq, am, -cam * 1.0); z = lambda a, b: hx(a) * (1 - am) + hx(b) * am
        s.marejada(im, tq, 1706, 26, 216, 1, z('#1f5180', '#2c4774'), z('#4a86a8', '#6a78a2'), 1, -cam * 1.1); s.marejada(im, tq, 1790, 34, 300, -1, z('#17406c', '#223a66'), z('#35709a', '#526596'), 2, -cam * 1.4); s.marejada(im, tq, 1872, 40, 420, 1, z('#0f2c50', '#172a52'), z('#28608c', '#40558a'), 3, -cam * 1.8)
        img = im.astype(f32) / 255; img = s.pegar(img, s.pin, -cam * 1.7 + 3 * w(3, .2), 2 * w(2, .4), luz)
        # el papel manda: veta, baren, fibras y puntos sin tinta; marco de la estampa
        img = img * s.grano; img = img + (PAPEL - img) * (s.goma * .55 + s.fibra)[..., None]; e = np.minimum(np.minimum(s.xx, W - 1 - s.xx), np.minimum(s.yy, H - 1 - s.yy)) + s.vaiven * .06
        mg = np.clip(17 - e, 0, 1)[..., None]; l1 = np.clip(3 - np.abs(e - 19.5) + .5, 0, 1)[..., None]; l2 = np.clip(1.1 - np.abs(e - 28) + .5, 0, 1)[..., None]; img = img * (1 - mg) + PAPEL * (s.grano * .5 + .5) * .97 * mg; img = img * (1 - l1) + SUMI * l1; img = img * (1 - l2) + SUMI * l2
        c = hx(COL['texto']) * (1 - .04 * am) + lum_ * .15; s.txt.put(img, c, hx(COL['halo']) * (1 - am) + hx('#241440') * am, .55, hx(COL['acento']) * (1 - .3 * am) + hx('#ffc47a') * .3 * am); return img, s.txt.contrast(img, False)


if __name__ == '__main__': main(Film)
