#!/usr/bin/env python3
"""Alquimia 15 · un zorro rojo en el primer amanecer del año — Scratchboard Long Take, una toma lateral de 12 s, loop."""
from comun import *
from scipy.interpolate import CubicSpline
import linea as LN
rnd = np.random.default_rng; Z = 2; W2, H2 = W * Z, H * Z
cu = lambda h: tuple(int(round(v * 255)) for v in hx(h)); TI, PA, RO, AM = cu('#16171b'), cu('#ede5cd'), cu('#c4332b'), cu('#dfa443')
def I(p): return np.round(np.asarray(p, float) * Z * 16).astype(np.int32)
def pol(im, p, c): cv2.fillPoly(im, [I(p)], c, cv2.LINE_8, 4)
def curva(P, n=40, per=False):
    P = np.asarray(P, float); P = np.vstack([P, P[:1]]) if per else P; d = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T) + 1e-6)]; return CubicSpline(d, P, bc_type='periodic' if per else 'natural')(np.linspace(0, d[-1], n))
def corte(im, a, b, w, c, romo=.12):
    """Corte de cuchillo: entra romo y sale en punta."""
    a, b = np.asarray(a, float), np.asarray(b, float); d = b - a; n = np.array([-d[1], d[0]]) / (np.hypot(*d) + 1e-9) * w / 2; m = a + d * romo; pol(im, [a - n * .4, m - n, b, m + n, a + n * .4], c)


class Capa:
    """Lámina de tinta y papel que se repite cada L píxeles; se dibuja una vez, con vuelta por los bordes."""
    def __init__(s, L, y0, y1): s.L, s.y0, s.y1 = L, y0, y1; s.m = 700; s.c = np.zeros(((y1 - y0) * Z, (L + 2 * s.m) * Z, 3), np.uint8); s.a = np.zeros(s.c.shape[:2], np.uint8)
    def P(s, p): return np.asarray(p, float) + [s.m, -s.y0]
    def pol(s, p, c):
        for k in (-s.L, 0, s.L):
            q = s.P(p) + [k, 0]
            if q[:, 0].max() > 0 and q[:, 0].min() < s.L + 2 * s.m: pol(s.c, q, c); pol(s.a, q, 255)
    def corte(s, a, b, w, c, romo=.12): a, b = np.asarray(a, float), np.asarray(b, float); d = b - a; n = np.array([-d[1], d[0]]) / (np.hypot(*d) + 1e-9) * w / 2; m = a + d * romo; s.pol([a - n * .4, m - n, b, m + n, a + n * .4], c)
    def cerrar(s): s.c = s.c[:, s.m * Z:(s.m + s.L) * Z]; s.a = s.a[:, s.m * Z:(s.m + s.L) * Z]; s.c = np.concatenate([s.c, s.c, s.c[:, :0]], 1) if s.L >= W else np.concatenate([s.c] * 3, 1); s.a = np.concatenate([s.a] * (s.c.shape[1] // (s.L * Z)), 1); s.c = np.ascontiguousarray(s.c); s.a = np.ascontiguousarray(s.a); return s
    def poner(s, im, ph): x = int(round((ph % 1) * s.L * Z)) % (s.L * Z); cv2.copyTo(s.c[:, x:x + W2], s.a[:, x:x + W2], im[s.y0 * Z:s.y1 * Z])


def pino(C, x, b, h, r, luz=1., tronco=True):
    """Pino de tinta con cortes de papel en el lado del sol y nieve en las ramas."""
    n = int(6 + h / 34); w = h * r.uniform(.20, .26); L, R = [], []
    for i in range(n): f = (i + 1) / n; y = b - h * .94 * (1 - f) - h * .03; q = w * f ** .85 * r.uniform(.82, 1.12); L += [(x - q, y + h * .02), (x - q * .52, y - h * .018)]; q = w * f ** .85 * r.uniform(.82, 1.12); R += [(x + q, y + h * .02), (x + q * .52, y - h * .018)]
    if tronco: C.pol([(x - h * .016, b - h * .05), (x + h * .016, b - h * .05), (x + h * .02, b), (x - h * .02, b)], TI)
    C.pol([(x, b - h)] + R + L[::-1], TI)
    for i in range(int(n * 3.2 * luz)): f = r.uniform(.12, .97); y = b - h * .94 * (1 - f); q = w * f ** .85; a = r.uniform(.05, .55) * q; C.corte((x + a, y - q * .30), (x + a + q * r.uniform(.25, .42), y + h * .012), max(1.2, h * .011), PA)
    for i in range(int(n * .9)): f = r.uniform(.2, .97); y = b - h * .94 * (1 - f); q = w * f ** .85; C.corte((x - q * r.uniform(.3, .8), y - 1), (x - q * .1, y - q * .2), max(1.1, h * .008), PA)


def cumbre(C, x, y, wl, wr, base, r):
    """Pico facetado: izquierda en sombra (tinta, cortes de papel cuesta abajo), derecha en papel con pocos cortes."""
    H0 = base - y; m = 9; izq = [(x - wl * (i / m) ** 1.05 + r.normal(0, 5) * (0 < i < m), y + H0 * (i / m) ** .92) for i in range(m + 1)]; der = [(x + wr * (i / m) ** 1.05 + r.normal(0, 5) * (0 < i < m), y + H0 * (i / m) ** .90) for i in range(m + 1)]; fil = [(x, y)]
    for i in range(1, m + 1): fil.append((fil[-1][0] + (.55 if i % 2 else -.30) * wr * .16 + r.normal(0, 4), y + H0 * i / m))
    C.pol([(x, y)] + izq[1:] + fil[::-1][:-1], TI); C.pol([(x, y)] + der[1:] + fil[::-1][:-1], PA); F = np.array(fil); Q = np.array(izq); D = np.array(der)
    for i in range(34):                                                        # cortes en la sombra
        f = r.uniform(.03, .86); u = r.uniform(.04, .80); a = np.array([np.interp(f, np.linspace(0, 1, m + 1), F[:, 0]), y + H0 * f]); b = np.array([np.interp(f, np.linspace(0, 1, m + 1), Q[:, 0]), y + H0 * f]); p = a + (b - a) * u; l = H0 * r.uniform(.08, .24); C.corte(p, p + np.array([-(wl / H0) * (.35 + .5 * u), 1]) * l, r.uniform(2, 5.2), PA)
    for i in range(15):                                                        # nieve que baja por la arista de sombra
        f = r.uniform(.0, .5); p = np.array([np.interp(f, np.linspace(0, 1, m + 1), F[:, 0]) - 2, y + H0 * f]); C.corte(p, p + [-wl * .12 * r.uniform(.6, 1.6), H0 * r.uniform(.05, .13)], r.uniform(4, 9), PA)
    for i in range(20):
        f = r.uniform(.12, .92); a = np.array([np.interp(f, np.linspace(0, 1, m + 1), F[:, 0]), y + H0 * f]); b = np.array([np.interp(f, np.linspace(0, 1, m + 1), D[:, 0]), y + H0 * f]); p = a + (b - a) * r.uniform(.02, .7) ** 1.6; l = H0 * r.uniform(.06, .16); C.corte(p, p + np.array([(wr / H0) * .6, 1]) * l, r.uniform(1.5, 3.6), TI)
    for i in range(m): C.corte(der[i], der[i + 1], 3.2, TI, .3)


class Film:
    def __init__(s):
        g = 'NotoSerif.ttf'; ax = lambda w: [w, 100]; s.txt = Texto((fuente(g, TIP['gancho_px'], ax(700)), fuente(g, TIP['frase_px'], ax(700)), fuente(g, TIP['firma_px'], ax(500))), x=84, y=236, salto=1.16, sep=44, espacio=6)
        s.cielo(); s.montes(); s.bosque(); s.loma(); s.sendero(); s.cerca(); r = rnd(2); g = lambda k: (lambda a: a / a.std())(gaussian_filter(r.standard_normal((H, W)), k)); s.fib = (g(.7) * .010 + g((1, 9)) * .010).astype(f32)[..., None]; s.man = [(g(16) * .010).astype(f32)[..., None] for _ in range(2)]; yy, xx = np.mgrid[0:H, 0:W]; s.vin = (1 - .16 * np.clip(np.hypot((xx - W / 2) / W, (yy - H / 2) / H * .8) * 1.5 - .45, 0, 1) ** 1.5).astype(f32)[..., None]

    def cielo(s):
        """Filas de cortes horizontales; el ancho del corte es la luz."""
        r = rnd(11); s.p = 18; s.nf = 1340 * Z // s.p; s.nc = W2 // 4; n = np.zeros((s.nf, s.nc), f32)
        for j in range(s.nf):
            x = 0
            while x < s.nc: l = int(r.uniform(12, 120)); n[j, x:x + l] = r.normal(0, .17) - (.9 if r.random() < .10 else 0); x += l
        s.n = gaussian_filter(n, (0, 1.2)); y = (np.arange(s.nf) + .5) * s.p / Z; s.fy = y[:, None]; s.fx = ((np.arange(s.nc) + .5) * 4 / Z)[None]; p = np.zeros((H, W), f32); [p.__setitem__((slice(int(b[1]) - 26, int(b[3]) + 26), slice(max(0, int(b[0]) - 34), int(b[2]) + 34)), 1.) for b, _ in s.txt.items]; s.placa = np.maximum(gaussian_filter(p, 5), np.clip(gaussian_filter(p, 26) * 1.1, 0, 1) * .6); s.plano = np.clip(gaussian_filter(maximum_filter(s.txt.m, 31), 4) * 1.6, 0, 1)[..., None]; s.pl = np.maximum(s.plano, np.clip(gaussian_filter(p, 5) * 1.0, 0, 1)[..., None]); h = cv2.resize(np.maximum(s.placa, s.plano[..., 0]), (s.nc, H // 9), interpolation=cv2.INTER_AREA); s.hal = np.clip(h[:s.nf], 0, 1); k = np.arange(s.p); s.um = (np.abs(k - s.p / 2 + .5) / (s.p / 2))[None, :, None]; s.est = np.stack([r.uniform(0, W, 70), 20 + 800 * r.random(70) ** 1.3, r.uniform(2, 6, 70), r.random(70)], 1)

    def montes(s):
        r = rnd(5); C = s.c1 = Capa(1200, 840, 1330)
        for x, y, a, b in ((300, 1168, 250, 230), (470, 1190, 170, 180), (90, 1130, 250, 220), (1120, 1136, 220, 230), (640, 1205, 160, 130)): cumbre(C, x, y, a, b, 1330, r)
        cumbre(C, 860, 924, 270, 300, 1330, r); cumbre(C, 985, 1062, 170, 210, 1330, r); C.cerrar()

    def bruma(s, C, y, n, r, dy=26, l=(120, 420)):
        for _ in range(n): x = r.uniform(0, C.L); q = y + r.normal(0, dy * .5); a = r.uniform(*l); h = r.uniform(7, 19); p = curva([(x - a / 2, q), (x - a * .2, q - h * .5), (x + a * .2, q - h * .35), (x + a / 2, q)], 16); C.pol(np.vstack([p, (p + [0, 0] + np.stack([np.zeros(16), h * np.sin(np.linspace(0, np.pi, 16))], 1))[::-1]]), PA); C.corte((x - a * .3, q + h * .30), (x + a * .28, q + h * .36), 1.7, TI, .3)

    def bosque(s):
        r = rnd(6); C = s.c2 = Capa(2000, 1040, 1420); C.pol([(-10, 1322), (2010, 1322), (2010, 1420), (-10, 1420)], PA)
        for i in range(78): x = i * 2000 / 78 + r.uniform(-12, 12); h = 82 + 74 * (.5 + .5 * math.sin(x * TAU / 2000 * 3 + 1)) * r.uniform(.6, 1.2) + r.uniform(-14, 26); pino(C, x, 1334 + r.uniform(-4, 8), h, r, .45, False)
        s.bruma(C, 1292, 34, r, 34, (180, 520)); s.bruma(C, 1330, 40, r, 22); C.cerrar()

    def loma(s):
        r = rnd(7); C = s.c3 = Capa(2800, 900, 1560); x = np.linspace(0, 2800, 200); f = lambda x: 1392 - 24 * np.sin(x * TAU / 1400) - 13 * np.sin(x * TAU / 700 + 1); C.pol(np.vstack([np.stack([x, f(x)], 1), [(2800, 1560), (0, 1560)]]), PA)
        for i in range(90): q = r.uniform(0, 2800); y = f(q) + 8 + 130 * r.random() ** 1.3; C.corte((q, y), (q + r.uniform(40, 190), y + r.uniform(-5, 7)), r.uniform(1.5, 3.4), TI, .2)
        for gx, n in ((180, 5), (820, 4), (1330, 6), (1920, 3), (2430, 5)):
            for x, h in sorted(((gx + r.normal(0, 95), r.uniform(200, 400)) for _ in range(n)), key=lambda v: v[1]): b = f(x) + 12 + r.uniform(0, 26); C.pol([(x - 5, b - 4), (x + 5, b - 2), (x - h * .9, b + h * .20)], TI); C.pol([(x - 3, b - 1), (x - h * .16, b + 3), (x - h * .62, b + h * .115), (x - h * .5, b + h * .12)], TI); pino(C, x, b, h, r)
        s.bruma(C, 1330, 11, r, 40, (260, 620)); s.bruma(C, 1400, 26, r, 24, (160, 460)); C.cerrar()

    def sendero(s):
        r = rnd(8); L = 3600; C = s.c4 = Capa(L, 1400, 1920); x = np.linspace(0, L, 260); f = lambda x: 1482 - 14 * np.sin(x * TAU / 1800 + .5) - 7 * np.sin(x * TAU / 720); C.pol(np.vstack([np.stack([x, f(x)], 1), [(L, 1920), (0, 1920)]]), PA)
        for i in range(0, 258, 1):
            if (i // 7) % 3: C.corte((x[i], f(x[i])), (x[i + 1] + 4, f(x[i + 1])), 2.8, TI, .4)
        for i in range(120): q = r.uniform(0, L); y = f(q) + 10 + 420 * r.random() ** 1.1; k = .5 + (y - 1480) / 330; C.corte((q, y), (q + r.uniform(50, 230) * k, y + r.uniform(-4, 5)), r.uniform(1.6, 3.4) * k, TI, .18)
        g = lambda x, o: o + 6 * np.sin(x * TAU / 1200 + o)
        for o in (1566, 1662):                                                        # bordes del sendero
            for i in range(0, 258):
                if r.random() < .55: C.corte((x[i], g(x[i], o)), (x[i] + r.uniform(16, 46), g(x[i] + 30, o) + 2), 3.4 if o > 1600 else 2.4, TI, .25)
        for i in range(34):
            q = r.uniform(0, L); y = r.choice([r.uniform(1500, 1552), r.uniform(1690, 1800)]); k = .5 + (y - 1480) / 260
            for j in range(5): C.corte((q + j * 4 * k, y), (q + (j * 9 - 16) * k, y - r.uniform(22, 46) * k), 3.2 * k, TI, .1)
        C.cerrar()

    def cerca(s):
        r = rnd(9); L = 6480; C = s.c5 = Capa(L, 0, 1920); x = np.linspace(0, L, 260); f = lambda x: 1812 - 26 * np.sin(x * TAU / 1620) - 14 * np.sin(x * TAU / 810 + 2); C.pol(np.vstack([np.stack([x, f(x)], 1), [(L, 1925), (0, 1925)]]), TI)
        for i in range(330): q = r.uniform(0, L); y = f(q) + 5 + 95 * r.random(); C.corte((q, y), (q + r.uniform(50, 230), y + r.uniform(-5, 5)), r.uniform(1.8, 5), PA, .2)
        for i in range(70):
            q = r.uniform(0, L); y = f(q) + 4
            for j in range(6): C.corte((q + j * 7, y), (q + j * 17 - 46, y - r.uniform(50, 130)), 6.5, TI, .1)
        for t, w in LN.TRONCOS:                                                       # troncos junto a la cámara
            X = 540 + (t / T) * L; n = 14; a = [(X - w / 2 + r.normal(0, 4), 1925 * i / n) for i in range(n + 1)]; b = [(X + w / 2 + r.normal(0, 4), 1925 * i / n) for i in range(n + 1)]; C.pol(a + b[::-1], TI)
            for i in range(120): q = r.uniform(-.1, .47); y = r.uniform(0, 1850); C.corte((X + q * w, y), (X + q * w + r.normal(0, 4), y + r.uniform(40, 170)), r.uniform(1.8, 4.6), PA, .15)
            for y0, sg, l in ((560, 1, 210), (980, -1, 190), (1240, 1, 150)):
                C.pol([(X, y0 - 13), (X + sg * l, y0 - 60), (X, y0 + 15)], TI)
                for j in range(16): q = .25 + .75 * j / 15; C.corte((X + sg * l * q, y0 - 8 - 50 * q), (X + sg * (l * q + 26), y0 + r.uniform(12, 46) - 50 * q), 5, TI, .1)
        C.cerrar()

    # --- el zorro: silueta roja, una sola tinta
    def zorro(s, im, ph, luz):
        X, SU = 452, 1626; g = (ph * LN.PASOS) % 1; zan = LN.V * T / LN.PASOS; bob = -5 * abs(math.sin(TAU * (g + .10))); cab = 5 * math.sin(TAU * (2 * g + .25)); al = .5 - .5 * math.cos(TAU * min(max((ph * T - 6.2) / 2.6, 0), 1)); w = lambda k, p=0.: math.sin(TAU * (k * ph + p)); d = LN.DUTY
        def pie(f):
            u = (g - f) % 1
            if u < d: return zan * d * (.5 - u / d), 0., 0.
            q = (u - d) / (1 - d); e = q * q * (3 - 2 * q); return zan * d * (e - .5), -34 * math.sin(math.pi * q) ** 1.0, math.sin(math.pi * q)
        def pata(cx, cy, f, tras, lejos):
            dx, dy, a = pie(f); fx, fy = X + cx + dx + (6 if tras else 10), SU + dy - (9 if lejos else 0); hx_, hy = X + cx, cy + bob; l1, l2 = (62, 66) if tras else (54, 60); D = math.hypot(fx - hx_, fy - 7 - hy); D = min(D, l1 + l2 - 1); th = math.atan2(fy - 7 - hy, fx - hx_); q = math.acos(np.clip((l1 ** 2 + D ** 2 - l2 ** 2) / (2 * l1 * D), -1, 1)); th1 = th + (-q if tras else q) * 1; k = (hx_ + l1 * math.cos(th1), hy + l1 * math.sin(th1)); fx, fy = hx_ + D * math.cos(th), hy + D * math.sin(th)
            def seg(a, b, w0, w1, c): a, b = np.array(a), np.array(b); u = b - a; n = np.array([-u[1], u[0]]) / (np.hypot(*u) + 1e-9); pol(im, [a + n * w0, b + n * w1, b - n * w1, a - n * w0], c); cv2.circle(im, tuple(I(b)), int(w1 * Z * 16), c, -1, cv2.LINE_8, 4)
            c = ROs if lejos else RO; seg((hx_, hy), k, 21 if tras else 16, 9, c); m = (k[0] + (fx - k[0]) * .38, k[1] + (fy - k[1]) * .38); seg(k, m, 9, 7, c); seg(m, (fx, fy), 7.2, 5.4, TI); t = 14 * (1 - .4 * a); pol(im, [(fx - 6, fy - 5), (fx + 4, fy - 6), (fx + t, fy + 3), (fx + t - 2, fy + 7), (fx - 6, fy + 7)], TI)
        ROs = cu('#9c2822'); CU = SU - 116
        # sombra larga hacia atrás
        pol(im, [(X + 70, SU + 5), (X - 60, SU + 7), (X - 430, SU + 40), (X - 400, SU + 30), (X - 220, SU + 18), (X - 250, SU + 12)], TI)
        pata(-72, CU + 6, LN.FASE['ti'], True, True); pata(62, CU + 12, LN.FASE['di'], False, True)
        # cola
        o = lambda k: 9 * math.sin(TAU * (g - k)); P = curva([(X - 92, CU - 14 + bob), (X - 142, CU + 2 + bob + o(.1)), (X - 196, CU + 6 + o(.25)), (X - 256, CU - 12 + o(.4))], 30); u = np.linspace(0, 1, 30); an = 7 + 25 * np.sin(np.pi * np.clip(u * .93 + .04, 0, 1)) ** .8 * (1 - .18 * u); t = np.gradient(P, axis=0); t /= np.hypot(*t.T)[:, None]; n = np.stack([-t[:, 1], t[:, 0]], 1); an[-1] = 0; pol(im, np.vstack([P + n * an[:, None], (P - n * an[:, None])[::-1]]), RO); k = 21; z = [P[k] + n[k] * an[k]]; [z.append(P[k + (3 if j % 2 else -2)] + n[k] * an[k] * (1 - j / 3)) for j in range(1, 6)]; z.append(P[k] - n[k] * an[k]); pu = np.vstack([z, (P - n * an[:, None])[k:], (P + n * an[:, None])[k:][::-1]]); cv2.polylines(im, [I(pu)], True, TI, 5, cv2.LINE_8, 4); pol(im, pu, PA)
        # cuerpo
        c = curva([(X - 98, CU - 20), (X - 54, CU - 38), (X + 10, CU - 31), (X + 62, CU - 40), (X + 98, CU - 34), (X + 100, CU + 2), (X + 74, CU + 28), (X + 16, CU + 17), (X - 44, CU + 15), (X - 92, CU + 22), (X - 110, CU + 2)], 80, True) + [0, bob]; pol(im, c, RO)
        # cabeza y cuello
        hx0, hy0 = X + 128, CU - 56 + bob + cab * .6 - 14 * al; q = -.06 - .16 * al + .02 * cab; R = lambda p: np.asarray(p, float) @ np.array([[math.cos(q), math.sin(q)], [-math.sin(q), math.cos(q)]]) + [hx0, hy0]
        pol(im, np.vstack([R([(-34, -16), (24, 18)]), [(X + 126, CU + 0 + bob), (X + 104, CU + 22 + bob), (X + 40, CU - 34 + bob)]]), RO)
        for j in range(4): p = np.array([X + 106 - 5 * j, CU - 14 + 8 * j + bob]); corte(im, p, p + [-15, 11], 4.5, PA, .3)
        pol(im, R([(-20, -20), (-13, -66), (9, -26)]), ROs); pol(im, R([(-13, -66), (-17, -44), (-4, -47)]), TI)
        pol(im, R(curva([(-36, -4), (-24, -27), (6, -31), (28, -16), (62, 1), (66, 8), (56, 13), (20, 21), (-10, 25), (-32, 15)], 60, True)), RO); pol(im, R([(54, 8), (22, 15.5), (-8, 19), (3, 9), (28, 4)]), PA); pol(im, R([(-36, -10), (-41, -68), (-6, -28)]), RO); pol(im, R([(-41, -68), (-39, -45), (-26, -51)]), TI); pol(im, R([(-31, -20), (-35, -48), (-16, -28)]), ROs)
        cv2.circle(im, tuple(I(R([(65, 4)])[0])), 6 * Z * 16, TI, -1, cv2.LINE_8, 4); ce = max(.12, 1 - 3 * math.exp(-((ph * T - 4.6) / .07) ** 2) - 3 * math.exp(-((ph * T - 10.9) / .07) ** 2)); a = np.linspace(0, TAU, 16); pol(im, R(np.stack([15 + 6.4 * np.cos(a), -10 + 5.6 * ce * np.sin(a)], 1)), TI); pol(im, R(np.stack([16.8 + 1.9 * np.cos(a), -12 + 1.9 * ce * np.sin(a)], 1)), PA)
        pata(-66, CU + 2, LN.FASE['td'], True, False); pata(70, CU + 8, LN.FASE['dd'], False, False)
        for j in range(5): p = np.array([X - 60 + j * 26, CU - 26 + bob]); corte(im, p, p + [-24, 12], 2.4, ROs, .2)       # pelaje

    def huellas(s, im, ph):
        """Sólo existen detrás del zorro: cada una aparece donde el pie tocó el suelo."""
        X, SU = 452, 1626; zan = LN.V * T / LN.PASOS; g = ph * LN.PASOS; r = rnd(4); al = 0
        for nm, cx, dy in (('td', -66, 0), ('dd', 70, 0), ('ti', -72, -9), ('di', 62, -9)):
            f = LN.FASE[nm]; k = math.floor(g - f)
            for j in range(12):
                t = g - f - (k - j); x = X + cx + 8 + zan * LN.DUTY * .5 - t * zan
                if x < -60 or (t < LN.DUTY): continue
                y = SU + dy + 3; pol(im, [(x - 17, y), (x - 9, y - 7), (x + 7, y - 7), (x + 13, y - 2), (x + 6, y + 6), (x - 11, y + 6)], TI); [pol(im, [(x + 13 + a, y + b - 3), (x + 20 + a, y + b), (x + 13 + a, y + b + 3)], TI) for a, b in ((-3, -7), (1, -1), (-3, 5))]
            t = g - f - k                                                                         # nieve que levanta al salir
            if LN.DUTY < t < LN.DUTY + .3:
                q = (t - LN.DUTY) / .3; x = X + cx - zan * LN.DUTY * .5 - q * zan * .3
                for j in range(6): a = math.radians(110 + 14 * j); R = 40 * q * (.5 + .1 * j); z = 3.4 * (1 - q); px, py = x + R * math.cos(a), SU + dy - R * math.sin(a) + 26 * q * q; pol(im, [(px - z, py - z), (px + z, py - z), (px + z, py + z), (px - z, py + z)], TI)

    def frame(s, ph):
        t = ph * T; luz = LN.sol(t); im = np.zeros((H2, W2, 3), np.uint8); im[:] = TI; w = lambda k, p=0.: math.sin(TAU * (k * ph + p)); sx, sy, R = 640, 1098 - 14 * luz, 82
        # cielo: la luz entra por el horizonte y sube fila por fila
        d = np.hypot(s.fx - sx, (s.fy - sy) * 1.15); hz = np.clip((s.fy - 700) / 540, 0, 1); L = .10 + .20 * hz ** 1.5 + luz * (.50 * hz ** 1.1 + .42 * np.exp(-d / 210)) + .05 * np.sin(s.fx / 210 + s.fy / 37 + TAU * ph) + s.n * .55; L = np.clip(L, 0, .86) * (1 - s.hal); L[L < .085] = 0; m = (s.um < L[:, None, :]).reshape(s.nf * s.p, s.nc); cal = (d < 130 + 150 * luz + 330 * s.n) & (luz > .1); cal = np.repeat(cal, s.p, 0); fila = np.zeros((s.nf * s.p, s.nc, 3), np.uint8); fila[:] = TI; fila[m] = PA; fila[m & cal] = AM; hh = s.nf * s.p; im[:hh] = cv2.resize(fila, (W2, hh), interpolation=cv2.INTER_NEAREST)
        for x, y, q, p in s.est:                                                    # estrellas: puntadas cuadradas que se apagan con la luz
            z = q * (1 - .75 * luz) * (.75 + .25 * w(6, p)); j = min(int(y / 9), s.nf - 1)
            if z > 1.1 and s.hal[j, min(int(x / 2), s.nc - 1)] < .5: pol(im, [(x - z / 2, y - z / 2), (x + z / 2, y - z / 2), (x + z / 2, y + z / 2), (x - z / 2, y + z / 2)], PA)
        # sol y rayos
        for i in range(28):
            a = TAU * i / 28 + .05 * w(1); r0 = R + 18 + 5 * (i % 2); l = (26 + 44 * (i % 2) + 10 * w(4, i * .13)) * (.35 + .65 * luz); corte(im, (sx + math.cos(a) * r0, sy + math.sin(a) * r0), (sx + math.cos(a) * (r0 + l), sy + math.sin(a) * (r0 + l)), 7, AM, .2)
        cv2.circle(im, tuple(I((sx, sy))), int((R + 7) * Z * 16), TI, -1, cv2.LINE_8, 4); cv2.circle(im, tuple(I((sx, sy))), int(R * Z * 16), AM, -1, cv2.LINE_8, 4)
        # pájaros
        a, b = LN.PAJAROS; u = (t - a) / (b - a)
        if 0 < u < 1:
            for i in range(3):
                x = 1130 - 1300 * u + 74 * i; y = 960 - 70 * math.sin(math.pi * u) + 26 * (i % 2) + 14 * i; al = [20, 5, -13, 5][int(t * 10 + i * 1.3) % 4]
                for sg in (-1, 1): pol(im, [(x, y - 5), (x + sg * 17, y - al - 3), (x + sg * 36, y - al * 1.25 + 4), (x + sg * 15, y - al * .6 + 6), (x, y + 6)], PA); pol(im, [(x, y - 3), (x + sg * 17, y - al), (x + sg * 32, y - al * 1.2 + 3), (x + sg * 14, y - al * .6 + 4), (x, y + 4)], TI)
                pol(im, [(x - 15, y), (x, y - 5), (x + 16, y + 1), (x, y + 6)], TI)
        s.c1.poner(im, ph); s.c2.poner(im, ph); s.c3.poner(im, ph); s.c4.poner(im, ph); s.huellas(im, ph)
        # hora azul: la tinta raya la nieve mientras no hay sol
        if luz < .98:
            y0, y1 = 1330 * Z, H2; zona = im[y0:y1]; yy = np.arange(y1 - y0); k = 30; j = yy // k; r = rnd(3); fa = r.uniform(0, 6, j.max() + 1); am = r.uniform(.6, 1.3, j.max() + 1); xs = np.arange(0, W2, 4) / Z; g = (1 - luz) * .26 * am[:, None] * (1 + .8 * np.sin((xs[None] + 3600 * ph) * TAU / 720 * (1 + np.arange(len(am)) % 3)[:, None] + fa[:, None])); g = np.clip(g, 0, .6); f = np.abs((yy % k) - k / 2) / (k / 2); m = f[:, None] < g[j]; m = cv2.resize(m.astype(np.uint8), (W2, y1 - y0), interpolation=cv2.INTER_NEAREST) > 0; zona[m] = TI
        s.zorro(im, ph, luz)
        # aliento y nieve en el aire
        q = (ph * 6) % 1; bx, by = 452 + 214, 1626 - 178
        for i in range(4): a = 1 - q; x = bx + 26 + 60 * q + 13 * i - 40 * q * q; y = by - 12 * q - 6 * i % 9; l = (10 + 24 * q) * (1 - .15 * i); corte(im, (x - l, y + 5 * i), (x + l, y + 5 * i - 3), 5.5 * a * min(1, q * 5), PA if luz < .5 else TI, .4)
        r = rnd(21)
        for i in range(150):
            z = r.random(); k = 1 + int(3 * z); x = (r.uniform(0, 1400) - k * 1400 * ph + 24 * w(2, r.random())) % 1400 - 160; y = (r.uniform(0, 1300) + 1300 * ph * (1 + i % 2)) % 1300 + 700; q = 1.3 + 3.3 * z ** 2
            if y < s.txt.y1: continue
            X, Y = int(min(max(x, 0), W - 1) * Z), int(min(y, H - 1) * Z); v = im[Y, X]; c = PA if v[0] < 60 else TI
            if (v[0] >= 60 and (v[2] < 150 or y < 1340 or z < .72)): continue
            pol(im, [(x - q, y - q * .7), (x + q, y - q), (x + q * .8, y + q * .8), (x - q * .9, y + q)], c)
        s.c5.poner(im, ph)
        img = cv2.resize(im, (W, H), interpolation=cv2.INTER_AREA).astype(f32) / 255; g = lum(img)[..., None]; img = img * (1 + (hx('#f7dfb0') / hx('#ede5cd') - 1) * luz * .55 * np.clip(g * 1.4, 0, 1)); f = int(ph * 144 + 1e-6) % 2; img = img * s.vin * (1 + s.fib * (1 + 2 * (g < .2))) + s.man[f]
        c = hx(COL['texto']) * (hx('#ffffff') * (1 - luz) + hx('#fff3d8') * luz); img = img * (1 - s.pl) + hx(COL['halo']) * s.pl; s.txt.put(img, c, hx(COL['halo']), 0., hx(COL['acento'])); return img, s.txt.contrast(img, False)


if __name__ == '__main__': main(Film)
