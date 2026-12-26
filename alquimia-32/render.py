#!/usr/bin/env python3
"""Alquimia 32 · «Una madre es el primer hogar que conocemos» — Paper-cut Lightbox, 12 s, loop.
Uso: python render.py [--stills 0 60 …] [--jobs 4]"""
from papel import *
import linea as LN
rnd = np.random.default_rng
C = (505, 1335)                                                   # centro del claro
AVE = (480, 1330); NIDO = (480, 1492)
env = lambda e, t: S(e[0], e[1], t) - S(e[2], e[3], t)


def corona(rx, ry, color, seed, hojas, L, sup=True, **k):
    """Hoja entera con un claro ovalado bordeado de hojas; encima, más hojas del mismo papel en relieve."""
    s = Hoja(W + 160, H + 160, -80, -80); s.poly([(-80, -80), (W + 80, -80), (W + 80, H + 80), (-80, H + 80)]); r = rnd(seed); th = np.linspace(0, TAU, 220, endpoint=False)
    f = 1 + .035 * np.sin(5 * th + seed) + .02 * np.sin(9 * th + 2 * seed); s.poly(np.stack([C[0] + rx * f * np.cos(th), C[1] + ry * f * np.sin(th)], 1), 0); pts = []
    for i in range(hojas):
        a = (i + r.uniform(-.3, .3)) * TAU / hojas; x, y = C[0] + (rx + 14) * math.cos(a), C[1] + (ry + 14) * math.sin(a); d = a + math.pi + r.choice([-1, 1]) * r.uniform(.35, 1.15); l = L * r.uniform(.7, 1.25); pts.append((x, y, l, d))
        s.hoja(x, y, l, d, r.uniform(.32, .46), nervio=4 if r.random() < .6 else 0)
    p = s.hornear(color, sombra=k.pop('sombra', 13), seed=seed, **k)
    if sup:                                                         # follaje en relieve sobre la hoja
        for j in range(3):
            q = Hoja(W + 160, H + 160, -80, -80)
            for i in range(sup):
                a = r.uniform(0, TAU); e = r.uniform(1.12, 2.1); x, y = C[0] + rx * e * math.cos(a), C[1] + ry * e * math.sin(a)
                if -60 < x < W + 60 and -60 < y < H + 60: q.hoja(x, y, L * r.uniform(.9, 1.6), r.uniform(0, TAU), r.uniform(.34, .48), nervio=3)
            p.sobre(q.hornear(hx(color) * (1.04 + .07 * j), sombra=9, seed=seed + j + 1, canto=.35))
    return p


def pluma(p, x, y, L, w, ang, color, seed):
    s = Hoja(p.q.shape[1], p.q.shape[0], p.ox, p.oy); c, k = math.cos(ang), math.sin(ang); u = np.linspace(0, 1, 22); e = w / 2 * np.minimum(1, (u / .30) ** .6) * np.sqrt(np.clip(1 - ((u - .62) / .38).clip(0) ** 2, 0, 1))
    P = np.vstack([np.stack([-e, u * L], 1), np.stack([e, u * L], 1)[::-1]]); s.poly(P @ np.array([[c, k], [-k, c]]) + [x, y]); s.cinta([(x - k * L * .2, y + c * L * .2), (x - k * L * .86, y + c * L * .86)], [2.6, 1.2], 0)
    return p.sobre(s.hornear(color, sombra=5, seed=seed, canto=.6))


def vacia(w, h, ox, oy): return Pieza(np.zeros((h, w), f32), '#000000', ox, oy, sombra=8)


class Film:
    def __init__(s):
        s.txt = Texto((fuente('CormorantGaramond-VF.ttf', TIP['gancho_px'], 600), fuente('CormorantGaramond-VF.ttf', TIP['frase_px'], 700), fuente('CormorantGaramond-Italic-VF.ttf', TIP['firma_px'], 600)), x=86, y=238, salto=.87, sep=44)
        yy, xx = np.mgrid[0:H // 4, 0:W // 4].astype(f32); s.qx, s.qy = xx * 4 + 2, yy * 4 + 2
        g = cv2.resize(cv2.GaussianBlur(rnd(3).standard_normal((H // 8, W // 8)).astype(f32), (0, 0), 7), (W // 4, H // 4)); s.pulpa = 1 + .10 * g / g.std()
        # fondo
        a = np.ones((H + 160, W + 160), f32); s.cielo = Pieza(a, '#5b74bd', -80, -80, sombra=0, seed=1); r = rnd(8); e = Hoja(W + 160, H + 160, -80, -80)
        for _ in range(60): e.disk(r.uniform(90, 930), r.uniform(880, 1600), r.uniform(1.2, 2.8))
        s.estrellas = Pieza(e.alfa(), '#fff3c8', -80, -80, sombra=0, canto=0, base=0)
        m = Hoja(460, 460, -230, -230).disk(0, 0, 205); s.luna = m.hornear('#ffe2a0', sombra=0, seed=2, canto=.1, base=.08)
        for x, y, q in ((-80, -60, 46), (60, 30, 62), (-40, 90, 34), (110, -90, 28), (20, -120, 20)): s.luna.sobre(Hoja(460, 460, -230, -230).disk(x, y, q, q * .94).hornear('#f6cf82', sombra=5, seed=q, canto=.3, base=.15))
        s.nubes = []
        for i, (w, x, y, lado, c) in enumerate(((520, 330, 1040, -1, '#93a9d6'), (560, 700, 1150, 1, '#86a0d2'), (440, 470, 940, -1, '#a3b6de'), (420, 720, 960, 1, '#9db1db'), (460, 300, 1240, -1, '#7d97cb'))):
            n = Hoja(w + 80, 260, -w / 2 - 40, -170); r = rnd(20 + i); n.poly([(-w / 2, 0), (w / 2, 0), (w / 2 - 20, 26), (-w / 2 + 20, 26)])
            for j in range(9): u = (j + .5) / 9 * 2 - 1; q = (1 - u * u) ** .6 * r.uniform(62, 112) + 26; n.disk(u * (w / 2 - 34), -q * .30 + 4, q * .80, q * .74)
            s.nubes.append((n.hornear(c, sombra=12, seed=30 + i), x, y, lado))
        s.lomas = []
        for i, (y, am, c) in enumerate(((1500, 40, '#7e99c9'), (1570, 34, '#6583b8'))):
            n = Hoja(W + 160, 520, -80, y - 110); x = np.linspace(-80, W + 80, 90); q = y + am * np.sin(x / 150 + i * 2) + am * .4 * np.sin(x / 61 + i); n.poly([(-80, y + 420)] + list(zip(x, q)) + [(W + 80, y + 420)]); r = rnd(40 + i)
            for _ in range(26):
                X = r.uniform(100, 930); Y = np.interp(X, x, q) + 8; h = r.uniform(26, 58)
                if i: n.poly([(X - h * .32, Y), (X, Y - h * 1.3), (X + h * .32, Y)])
                else: n.disk(X, Y - h * .6, h * .34, h * .42); n.poly([(X - 2.5, Y), (X + 2.5, Y), (X + 2.5, Y - h * .5), (X - 2.5, Y - h * .5)])
            s.lomas.append(n.hornear(c, sombra=12, seed=50 + i))
        s.cor = [corona(352, 398, '#4f78a8', 1, 38, 82, 26), corona(408, 452, '#365a8a', 2, 40, 92, 26), corona(476, 512, '#1f3866', 3, 40, 104, 30, sombra=16), corona(548, 566, '#101c3c', 4, 36, 128, 34, sombra=20)]
        s.rama(); s.aves(); s.gotas()

    # ── piezas ──
    def rama(s):
        t = Hoja(W + 160, H + 160, -80, -80)
        t.cinta([(985, 2000), (965, 1820), (940, 1660), (955, 1480), (1000, 1290), (1060, 1100)], [230, 190, 150, 120, 105, 95]); t.cinta([(960, 1640), (850, 1592), (690, 1586), (520, 1600), (330, 1592), (190, 1552), (95, 1500)], [112, 78, 62, 56, 44, 28, 12])
        t.cinta([(300, 1590), (245, 1630), (200, 1680)], [26, 16, 7]); t.cinta([(760, 1588), (720, 1640), (660, 1680)], [30, 18, 7]); t.cinta([(985, 1330), (930, 1240), (900, 1160)], [40, 24, 8])
        r = rnd(9)
        for x, y, a in ((95, 1502, 3.5), (130, 1520, 2.4), (170, 1542, 4.3), (205, 1676, 2.2), (222, 1650, 3.1), (662, 1678, 2.4), (690, 1660, 3.4), (700, 1652, 1.2), (900, 1165, 4.4), (905, 1190, 3.4), (915, 1215, 5.4), (240, 1562, 4.0), (770, 1570, 5.2), (820, 1575, 4.4)): t.hoja(x, y, r.uniform(66, 96), a, .42, nervio=4)
        s.tronco = t.hornear('#33303f', sombra=15, seed=60, canto=.8); v = Hoja(W + 160, H + 160, -80, -80)           # vetas recortadas: por ellas sale la luz
        for i in range(17): y = 1130 + i * 46; x = np.interp(y, [1100, 1290, 1480, 1660, 1820, 2000], [1055, 1000, 955, 945, 965, 985]) + r.uniform(-32, 32); v.cinta([(x, y), (x - 5 + r.uniform(-7, 7), y + 26), (x - 6, y + r.uniform(40, 74))], [1, r.uniform(5, 10), 1])
        for x in (840, 742, 640, 560, 400, 300): v.cinta([(x + 26, 1592 + r.uniform(-8, 8)), (x, 1590 + r.uniform(-8, 8)), (x - 30, 1592 + r.uniform(-8, 8))], [1, 5, 1])
        a = v.alfa() * (s.tronco.q[..., 3] > .9); s.vetas = Pieza(a, '#ffc46a', -80, -80, sombra=0, canto=0, base=0); s.vetas_h = cv2.GaussianBlur(a, (0, 0), 9)[..., None] * hx('#ff9a3c')
        # nido: tiras tejidas
        nx, ny = NIDO
        def tejido(y0, y1, k, seed, cols):
            p = vacia(520, 260, nx - 260, ny - 90); r = rnd(seed)
            for i in range(k):
                u = i / (k - 1); y = y0 + (y1 - y0) * u; hw = 196 * math.sqrt(max(1 - (max(y - ny + 14, 0) / 118) ** 2, .06)); d = 24 * (1 - .2 * u); o = r.uniform(-14, 14); n = Hoja(520, 260, nx - 260, ny - 90)
                n.cinta([(nx - hw - 8 + r.uniform(-10, 6), y - d + o * .5 + r.uniform(-8, 8)), (nx - hw * .5, y + r.uniform(-7, 7)), (nx + o, y + d * .55 + r.uniform(-6, 6)), (nx + hw * .5, y + r.uniform(-7, 7)), (nx + hw + 8 + r.uniform(-6, 10), y - d - o * .5 + r.uniform(-8, 8))], [3, r.uniform(9, 15), r.uniform(10, 16), r.uniform(9, 15), 3])
                p.sobre(n.hornear(cols[i % len(cols)], sombra=4, seed=seed + i, canto=.7))
            for i in range(9): a = r.uniform(0, math.pi); n = Hoja(520, 260, nx - 260, ny - 90); x, y = nx + 190 * math.cos(a), y0 + 60 * math.sin(a); n.cinta([(x, y), (x + r.uniform(-50, 50), y + r.uniform(-14, 14))], [6, 2]); p.sobre(n.hornear(cols[i % 3], sombra=3, seed=seed + 50 + i))
            return p.sombrear()
        s.nido_a = tejido(ny - 34, ny + 6, 6, 3, ['#5a3b2c', '#6d4a34', '#4d3226']); s.nido_b = tejido(ny - 6, ny + 92, 15, 4, ['#8a5d3c', '#a87748', '#70492f', '#956743'])

    def aves(s):
        x, y = AVE; b = vacia(420, 480, x - 210, y - 210)
        for i, u in enumerate((-.34, -.17, 0, .17, .34)): pluma(b, x, y + 60, 200, 62, u, '#8c2f28', 70 + i)                          # cola
        h = Hoja(420, 480, x - 210, y - 210); th = np.linspace(0, TAU, 90); h.poly(np.stack([x + 122 * np.cos(th) * (1 + .16 * np.sin(th)), y + 168 * np.sin(th)], 1)); b.sobre(h.hornear('#c8503c', sombra=9, seed=71, canto=.8))
        for k in range(6):                                                                                                          # pechera de escamas
            Y = y + 128 - k * 36; w = [48, 74, 88, 88, 76, 54][k]; n = Hoja(420, 480, x - 210, y - 210)
            for j in range(5): n.disk(x + (j - 2) * w * .44, Y, w * .27, 34)
            b.sobre(n.hornear(['#f3b07c', '#eea06c', '#e8915f', '#e28456', '#da774c', '#d26a45'][k], sombra=4, seed=80 + k, canto=.7))
        s.cuerpo = b.sombrear(); c = vacia(240, 260, x - 120, y - 300); hx0, hy0 = x, y - 168
        for a, l in ((-.42, 74), (0, 92), (.42, 74)): pluma(c, hx0, hy0 - 44, l, 30, math.pi + a, '#a83a2c', 90)
        c.sobre(Hoja(240, 260, x - 120, y - 300).disk(hx0, hy0, 80, 77).hornear('#cf5641', sombra=7, seed=91, canto=.8)); m = Hoja(240, 260, x - 120, y - 300)
        m.disk(hx0 - 29, hy0 + 10, 37, 41).disk(hx0 + 29, hy0 + 10, 37, 41).disk(hx0, hy0 + 32, 32, 30); c.sobre(m.hornear('#fbe6c8', sombra=4, seed=92)); s.cabeza = {}
        for nm in ('cerrados', 'abiertos'):
            q = vacia(240, 260, x - 120, y - 300); q.sobre(c); o = Hoja(240, 260, x - 120, y - 300)
            for d in (-1, 1):
                ex, ey = hx0 + d * 31, hy0 + 6
                if nm == 'cerrados': o.cinta([(ex - 17, ey + 2), (ex - 9, ey + 11), (ex, ey + 14), (ex + 9, ey + 11), (ex + 17, ey + 2)], [3, 6, 6.5, 6, 3])
                else: o.disk(ex, ey + 4, 13, 15)
            q.sobre(o.hornear('#241a2a', sombra=0, canto=0, base=0))
            if nm == 'abiertos': q.sobre(Hoja(240, 260, x - 120, y - 300).disk(hx0 - 35, hy0 + 4, 4.5).disk(hx0 + 27, hy0 + 4, 4.5).hornear('#ffffff', sombra=0, canto=0, base=0))
            q.sobre(Hoja(240, 260, x - 120, y - 300).poly([(hx0 - 17, hy0 + 24), (hx0, hy0 + 17), (hx0 + 17, hy0 + 24), (hx0, hy0 + 56)]).hornear('#f0a63c', sombra=4, seed=93, canto=.9)); s.cabeza[nm] = q.sombrear()
        s.alas = []                                                                                                               # tres abanicos por ala; el hombro es el eje (0, 0)
        for k, (n, L, w, ab, c) in enumerate(((7, 262, 62, .34, '#8f2f28'), (6, 196, 60, .30, '#b8432f'), (5, 126, 58, .30, '#dd6a48'))):
            p = vacia(460, 400, -230, -60)
            for i in range(n): u = (i / (n - 1) * 2 - 1); pluma(p, u * 26, 4, L * (1 - .16 * u * u), w, -u * ab, hx(c) * (.94 + .12 * (i % 2)), 100 + i + 10 * k)
            s.alas.append(p.sombrear())
        s.hombro = Hoja(140, 140, -70, -70).disk(0, 6, 50, 44).hornear('#cf5641', sombra=6, seed=99, canto=.7)
        s.pollo = {}
        for nm in ('mira', 'pia', 'duerme'):
            p = vacia(170, 230, -85, -95)
            for a in (-.35, 0, .35): pluma(p, 0, -30, 36, 13, math.pi + a, '#f7c65a', 5)
            p.sobre(Hoja(170, 230, -85, -95).disk(0, 46, 48, 46).hornear('#eaa93a', sombra=5, seed=6)); p.sobre(Hoja(170, 230, -85, -95).disk(0, 0, 47, 44).hornear('#f9c550', sombra=6, seed=7, canto=.7))
            p.sobre(Hoja(170, 230, -85, -95).disk(-27, 15, 9, 6).disk(27, 15, 9, 6).hornear('#f59a55', sombra=0, canto=0, base=0)); o = Hoja(170, 230, -85, -95)
            if nm == 'duerme': o.cinta([(-26, 0), (-18, 6), (-10, 0)], [2, 4.5, 2]).cinta([(10, 0), (18, 6), (26, 0)], [2, 4.5, 2])
            else: o.disk(-18, -2, 8.5, 9.5).disk(18, -2, 8.5, 9.5)
            p.sobre(o.hornear('#241a2a', sombra=0, canto=0, base=0))
            if nm != 'duerme': p.sobre(Hoja(170, 230, -85, -95).disk(-15, -6, 3).disk(21, -6, 3).hornear('#ffffff', sombra=0, canto=0, base=0))
            if nm == 'pia': p.sobre(Hoja(170, 230, -85, -95).poly([(-13, 11), (0, -2), (13, 11), (0, 14)]).poly([(-11, 15), (11, 15), (0, 34)]).hornear('#e9702c', sombra=3, seed=8)); p.sobre(Hoja(170, 230, -85, -95).poly([(-8, 11), (8, 11), (0, 21)]).hornear('#8c2620', sombra=0, canto=0))
            else: p.sobre(Hoja(170, 230, -85, -95).poly([(-11, 9), (0, 3), (11, 9), (0, 24)]).hornear('#ef7d30', sombra=3, seed=8))
            s.pollo[nm] = p.sombrear()

    def gotas(s):
        s.gota = []
        for L in (30, 42, 58):
            g = Hoja(40, L + 20, -20, -L); g.poly([(0, -L + 2), (L * .13, -L * .22), (-L * .13, -L * .22)]).disk(0, -L * .16, L * .145); s.gota.append(g.hornear('#d9ecff', sombra=5, seed=L, canto=.9))
        r = rnd(17); s.lluvia = [[], [], []]
        for k, n in enumerate((70, 44, 24)):
            for _ in range(n): s.lluvia[k].append((r.uniform(60, 980), r.uniform(0, 1), int(r.integers(9, 13)) + 2 * k, r.uniform(0, 1)))
        s.salpica = [(r.uniform(0, 12), r.uniform(-1, 1)) for _ in range(46)]
        s.ramitas = []                                                                                                             # racimos que se mecen: (pieza, eje, ángulo, capa)
        for i, (x, y, a, L) in enumerate(((150, 1085, .5, 118), (865, 1075, 2.5, 118), (250, 980, 1.05, 104), (742, 962, 2.0, 104), (142, 1640, -.5, 110))):
            h = Hoja(420, 420, x - 210, y - 210); h.cinta([(x, y), (x + L * .8 * math.cos(a), y + L * .8 * math.sin(a)), (x + L * 1.5 * math.cos(a + .2), y + L * 1.5 * math.sin(a + .2))], [9, 6, 2])
            for j in range(5): u = .35 + .28 * j; h.hoja(x + L * u * math.cos(a + .05 * j), y + L * u * math.sin(a + .05 * j), L * .62, a + (.85 if j % 2 else -.85) * (1 if j < 4 else 0), .42, nervio=3)
            s.ramitas.append((h.hornear('#2b4c7c', sombra=11, seed=120 + i), x, y))

    # ── cuadro ──
    def frame(s, ph):
        t = ph * LN.T; w1 = lambda k, p=0.: math.sin(TAU * (k * ph + p)); cx, cy = 15 * w1(1), 7 * w1(1, .25); D = lambda k: np.float32([[1, 0, cx * k], [0, 1, cy * k], [0, 0, 1]])
        lu = env(LN.LUNA, t); cl = env(LN.NUBES, t); ll = 1 - env(LN.LLUVIA, t); op = env(LN.ALAS, t); br = 1 + .10 * w1(2, -.25) + .02 * w1(17) * w1(7)
        my = 1790 - 640 * lu; mx = 452 + 36 * lu
        d1 = np.exp(-((s.qx - 490) ** 2 + (s.qy - 1420) ** 2) / (2 * 330 ** 2)) * s.pulpa; d2 = np.exp(-((s.qx - mx) ** 2 + (s.qy - my) ** 2) / (2 * 450 ** 2)) * s.pulpa * min(lu * 1.3, 1)
        amb = hx('#8fb0ee') * (.74 * (1 - lu)) + hx('#c9b4d8') * (.60 * lu); lamp = hx('#ffb45c') * (.50 + .22 * lu) * br; moon = hx('#ffd488') * 1.02
        F = cv2.resize((d1[..., None] * lamp + d2[..., None] * moon).astype(f32), (W, H)); luz = lambda tr, a=1.: amb * a + F * tr
        img = np.zeros((H, W, 3), f32); poner(img, s.cielo, D(-.5), luz(.42, .80)); poner(img, s.estrellas, D(-.5), 1., alfa=cl * (.65 + .35 * w1(5)))
        g = np.exp(-((s.qx - mx) ** 2 + (s.qy - my) ** 2) / (2 * 230 ** 2)) * .42 * lu * br; img += cv2.resize(g.astype(f32), (W, H))[..., None] * hx('#ffcf80')
        poner(img, s.luna, D(-.42) @ giro(0, 0, .10 * w1(1), mx, my), np.array([1.12, 1.06, .96], f32) * (.55 + .5 * min(lu * 1.6, 1)))
        for i, (p, x, y, l) in enumerate(s.nubes): poner(img, p, D(-.3 + .05 * i) @ giro(0, 0, 0, x + l * (640 - 40 * i) * cl + 9 * w1(2, i * .21), y), luz(.42, .84), .35)
        s.llover(img, 0, t, ph, ll, luz(.55, 1.15), D(-.2))
        for i, p in enumerate(s.lomas): poner(img, p, D(-.12 + .1 * i), luz(.40 - .05 * i, .80), .4)
        poner(img, s.cor[0], D(.10), luz(.60, .78), .5); poner(img, s.cor[1], D(.30), luz(.46, .76), .55)
        s.llover(img, 1, t, ph, ll, luz(.5, 1.2), D(.4))
        for i, (p, x, y) in enumerate(s.ramitas): poner(img, p, D(.42) @ giro(x, y, .045 * w1(2 + i % 2, i * .23) + .03 * w1(5, i * .4) * ll), luz(.36, .74), .5)
        B = D(.55); m = giro(NIDO[0], 1600, .006 * w1(2)); B = B @ m; LB = luz(.62 - .20 * lu, .90)
        poner(img, s.tronco, D(.55), luz(.34, .80), .55); vb = .55 + .45 * br * (.7 + .3 * lu); poner(img, s.vetas, D(.55), vb); dx, dy = -80 + cx * .55, -80 + cy * .55; h = cv2.warpAffine(s.vetas_h, np.float32([[1, 0, dx], [0, 1, dy]]), (W, H)); img += h * (.5 * vb)
        poner(img, s.nido_a, B, luz(.5, .8), .5); s.ave(img, t, ph, op, ll, lu, B, LB); poner(img, s.nido_b, B, LB, .5); s.salpicar(img, t, ll, op, B)
        s.llover(img, 2, t, ph, ll, luz(.4, 1.3), D(.8))
        poner(img, s.cor[2], D(.85), luz(.20, .74), .6); s.gotear(img, t); poner(img, s.cor[3], D(1.35), luz(.07, .80), .6); s.polvo(img, ph, lu)
        tint = hx('#e9efff') * (1 - lu) + np.ones(3, f32) * lu; s.txt.put(img, hx(COL['texto']) * tint, hx(COL['halo']), .62, hx(COL['acento']) * (.94 + .06 * br)); return img, s.txt.contrast(img, False)

    def ave(s, img, t, ph, op, ll, lu, B, L):
        w1 = lambda k, p=0.: math.sin(TAU * (k * ph + p)); x, y = AVE; res = 2.2 * w1(4); vis = S(7.5, 8.1, t) - S(9.6, 10.1, t); b = B @ giro(x, y + 160, .012 * w1(2), 0, res); poner(img, s.cuerpo, b, L, .5)
        poner(img, s.cabeza['abiertos' if .5 < vis or 5.2 < t < 5.95 else 'cerrados'], b @ giro(x, y - 110, .05 * w1(1) + .16 * vis * math.sin(TAU * (t - 7.5) / 2.6) - .09 * (S(4.9, 5.4, t) - S(5.8, 6.3, t)), 0, 3 * vis + 2 * ll), L, .5)
        for i, dx, (a, z) in [(i, (0, -104, 104)[i], LN.POLLOS[i]) for i in (1, 2, 0)]:
            k = S(a, a + .34, t) - S(z, z + .4, t); pi = any(c == i and p <= t < p + .20 for p, c in LN.PIOS); esp = max(S(1.2, 1.45, t) - S(2.7, 3.0, t), 0) if i == 0 else 0
            sep = .70 + .32 * op; X = x + dx * sep; Y = (1452 if i else 1444) - 34 * k - 12 * esp - (7 if pi else 0) + 2.5 * w1(4, .1 * i); parp = any(q <= t < q + .13 for q in (1.95, 7.9 + .2 * i, 9.1 - .15 * i))
            nm = 'pia' if pi else 'duerme' if parp or (k < .1 and esp < .3 and i) else 'mira'
            poner(img, s.pollo[nm], B @ giro(0, 0, (.10 * w1(6, i * .3) + .08 * (-1 if dx < 0 else 1 if dx else 0)) * k + (.16 * (1 - k) * (1 if dx < 0 else -1 if dx else 0)), X, Y), L, .45)
        for d in (-1, 1):                                                                                              # alas: carpa ↔ abiertas
            for k, p in enumerate(s.alas):
                o = S(0, 1, min(max(op * 1.25 - .10 * k, 0), 1)); ang = d * (.47 + .05 * k + (1.42 + .10 * k) * o + .02 * w1(4, .1 * k) + .035 * op * w1(3, .12 * k)) ; poner(img, p, b @ giro(0, 0, -ang, x + d * 98, y - 66), L, .5)
            poner(img, s.hombro, b @ giro(0, 0, 0, x + d * 84, y - 72), L, .35)

    def llover(s, img, k, t, ph, ll, L, D):
        g = s.gota[k]; y0, y1 = 860, 1900
        for x, f, c, um in s.lluvia[k]:
            a = min(max((ll * 1.15 - um) / .15, 0), 1)
            if a <= 0: continue
            y = y0 + (y1 - y0) * ((f + c * ph) % 1); X = x + (y - y0) * -.05
            if k == 2 and abs(X - 480) < 210 and y > 1010: continue
            if ((X - C[0]) / 520) ** 2 + ((y - C[1]) / 560) ** 2 < 1: poner(img, g, D @ giro(0, 0, .05, X, y), L, .3, alfa=a)

    def salpicar(s, img, t, ll, op, B):
        for t0, u in s.salpica:
            a = (t - t0) / .30
            if not 0 < a < 1 or ll < .5 or op > .02: continue
            th = u * 1.35; x, y = (480 + 168 * math.sin(th), 1290 - 60 * math.cos(th)) if abs(u) > .33 else (480 + 210 * u, 1086)
            for d in (-1, 0, 1): cv2.circle(img, (int((x + d * 20 * a) * 8), int((y - (22 - 6 * abs(d)) * math.sin(math.pi * a)) * 8)), int(8 * 3.4 * (1 - a * .6)), (.80, .90, 1.), -1, cv2.LINE_AA, 3)

    def gotear(s, img, t):
        for t0, i in LN.GOTEO:
            x, y = [(235, 1120), (775, 1105), (320, 1010)][i]; a = t - t0
            if -.9 < a < .55: k = S(-.9, -.1, a); poner(img, s.gota[0], giro(0, 0, 0, x, y + 6 + 12 * k + (2400 * a * a if a > 0 else 0), .4 + .6 * k), np.array([1.1, 1.05, .9], f32), .3)

    def polvo(s, img, ph, lu):
        if lu < .02: return
        r = rnd(31)
        for _ in range(46):
            x, y, k, q = r.uniform(130, 880), r.uniform(0, 1), int(r.integers(1, 3)), r.uniform(0, 1); Y = 1700 - 760 * ((y + k * ph) % 1); X = x + 16 * math.sin(TAU * (2 * ph + q)); a = lu * (.35 + .65 * abs(math.sin(TAU * (3 * ph + q)))); z = 1.4 + 1.8 * q
            x0, y0 = int(X) - 9, int(Y) - 9; v = img[y0:y0 + 19, x0:x0 + 19]; yy, xx = np.mgrid[0:19, 0:19]; g = np.exp(-((xx + x0 - X) ** 2 + (yy + y0 - Y) ** 2) / (2 * z * z)) * a * .9; v += (hx('#ffe9b0') - v) * g[..., None].astype(f32)


if __name__ == '__main__': main(Film)
