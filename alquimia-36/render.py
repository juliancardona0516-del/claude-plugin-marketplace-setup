#!/usr/bin/env python3
"""Alquimia 36 · «Juntos, el camino pesa menos» — Firefly Pointillism, 12 s, loop. Todo son puntos de luz; ninguno nace ni muere."""
from comun import *
import linea as LN
rnd = np.random.default_rng; SIG = (1.0, 2.1, 4.8, 10.5, 23.); RES = (1, 1, 2, 4, 8); GAN = (1., 1.55, 2.7, 5.2, 10.)
def sv(a, b, x): u = np.clip((x - a) / (b - a), 0, 1); return u * u * u * (u * (6 * u - 15) + 10)
ORO, VERDE, LUCI, FRIO = (np.array(c, f32) for c in ((1., .70, .28), (.34, .62, .24), (.86, 1., .40), (.80, .88, 1.)))
LUZ = np.array((1., .66, .26), f32)


def splat(acc, x, y, foco, e):
    """Suma puntos (x, y) con desenfoque fraccionario 0–4 y energía e (n×3) en cinco niveles."""
    lo = np.clip(np.floor(foco), 0, 3).astype(int); fr = np.clip(foco - lo, 0, 1)
    for l in range(5):
        w = np.where(lo == l, 1 - fr, np.where(lo + 1 == l, fr, 0)); k = w > .004
        if not k.any(): continue
        r = RES[l]; hh, ww = H // r, W // r; X, Y = x[k] / r - .5 * (1 - 1 / r), y[k] / r - .5 * (1 - 1 / r); i, j = np.floor(X).astype(int), np.floor(Y).astype(int); a, b = X - i, Y - j; E = e[k] * w[k][:, None]
        for di, dj, q in ((0, 0, (1 - a) * (1 - b)), (1, 0, a * (1 - b)), (0, 1, (1 - a) * b), (1, 1, a * b)):
            I, J = i + di, j + dj; ok = (I >= 0) & (I < ww) & (J >= 0) & (J < hh); idx = J[ok] * ww + I[ok]
            for c in range(3): acc[l][..., c] += np.bincount(idx, weights=E[ok, c] * q[ok], minlength=hh * ww).reshape(hh, ww)


def revelar(acc, expo=1.):
    out = np.zeros((H, W, 3), f32); src = [a.astype(f32) for a in acc]
    for l in range(3): r = RES[l + 2] // RES[l]; h = src[l]; src[l + 2] = src[l + 2] + .20 * (cv2.resize(h, (W // RES[l + 2], H // RES[l + 2]), interpolation=cv2.INTER_AREA) * r * r if r > 1 else h)
    for l in range(5):
        r = RES[l]; s = SIG[l] / r; b = cv2.GaussianBlur(src[l], (0, 0), s) * (2 * math.pi * s * s) * GAN[l] / (SIG[l] ** 2 if l else 1) * (1 if l else 1.); out += cv2.resize(b, (W, H), interpolation=cv2.INTER_LINEAR) if r > 1 else b
    return out * expo


class Film:
    def __init__(s):
        g = 'CormorantGaramond-VF.ttf'; s.txt = Texto((fuente(g, TIP['gancho_px'], 600), fuente(g, TIP['frase_px'], 700), fuente('CormorantGaramond-Italic-VF.ttf', TIP['firma_px'], 600)), x=84, y=240, salto=.90, sep=44)
        s.camino(); s.bosque(); s.enjambre(); s.globo_(); s.bicho_(); r = rnd(99); s.gr = r.standard_normal((H, W)).astype(f32)

    # el camino: curva en S con perspectiva; u = 0 abajo, 1 en el globo
    def camino(s):
        P = np.array([(250, 1800), (520, 1700), (760, 1590), (640, 1490), (370, 1420), (330, 1345), (520, 1280), (650, 1225), (668, 1165)], float); u = np.linspace(0, 1, 9); q = np.linspace(0, 1, 400)
        from scipy.interpolate import CubicSpline
        c = CubicSpline(u, P); p = c(q); d = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]; d /= d[-1]; s.cu = np.stack([np.interp(q, d, p[:, 0]), np.interp(q, d, p[:, 1])], 1); t = np.gradient(s.cu, axis=0); s.ct = t / np.hypot(*t.T)[:, None]

    def pc(s, u, sube):
        """Punto del camino; al subir el globo, el tramo final se estira con él."""
        x = np.interp(u, np.linspace(0, 1, 400), s.cu[:, 0]); y = np.interp(u, np.linspace(0, 1, 400), s.cu[:, 1]); k = sv(.80, 1.0, u); return x + s.gx(sube) * k + 26 * np.sin(6 * u) * k * sube, y + s.gy(sube) * k
    gx = staticmethod(lambda q: 62 * q); gy = staticmethod(lambda q: -215 * q)
    esc = staticmethod(lambda y: np.interp(y, [900, 1165, 1350, 1600, 1850], [.17, .20, .36, .72, 1.12]))

    def bosque(s):
        r = rnd(7); X, Y, F, E, C, Z = [], [], [], [], [], []
        def put(x, y, foco, e, c, z): n = len(x); X.append(x); Y.append(y); F.append(np.full(n, foco) + r.uniform(-.25, .25, n)); E.append(e * np.exp(r.normal(0, .55, n))); C.append(np.broadcast_to(c, (n, 3)) * r.uniform(.8, 1.2, (n, 3))); Z.append(np.full(n, z))
        def tronco(x, y0, y1, w, foco, e, z, n):
            v = r.uniform(0, 1, n); lad = r.choice([-1, 1], n); inc = r.uniform(-30, 30); f = lambda v: x + inc * v + w * .25 * np.sin(v * 5 + x); an = w * (.5 - .22 * v + .55 * np.exp(-v * 16)); put(f(v) + lad * an + r.normal(0, w * .018 + .4, n), y0 + (y1 - y0) * v, foco, e, VERDE * .8 + ORO * .25, z)
            m = n // 2; v = r.uniform(0, 1, m); k = np.floor(r.uniform(-3, 4, m)) / 3.4; an = w * (.5 - .22 * v); put(f(v) + k * an + w * .05 * np.sin(v * 40 + k * 9), y0 + (y1 - y0) * v, foco, e * .32, VERDE * .7 + ORO * .3, z)
            return f
        def copa(x, y, R, n, foco, e, z, c=VERDE):
            for _ in range(7):
                a = r.uniform(0, TAU); q = R * r.uniform(.2, .9); cx, cy, rr = x + q * math.cos(a) * 1.2, y + q * math.sin(a) * .85, R * r.uniform(.36, .66); m = n // 7; th = r.uniform(0, TAU, m); rad = rr * np.where(r.random(m) < .5, 1 + r.normal(0, .05, m), np.sqrt(r.random(m))); put(cx + rad * np.cos(th), cy + rad * np.sin(th) * .8, foco, e * np.where(np.sin(th) < 0, 1.25, .6), c, z)
        for i in range(17): x = -60 + i * 74 + r.uniform(-24, 24); h = r.uniform(170, 290); tronco(x, 1262, 1262 - h, 13, .7, .10, .25, 90); copa(x, 1250 - h, 64, 380, .8, .075, .25, VERDE * .8 + FRIO * .12)
        for x, y0, w, h, n in ((90, 1410, 44, 440, 700), (232, 1352, 30, 330, 480), (860, 1390, 40, 420, 700), (1000, 1452, 52, 500, 760), (452, 1306, 22, 240, 340), (800, 1318, 24, 270, 360)): f = tronco(x, y0, y0 - h, w, .35, .27, .6, n); copa(f(1.), y0 - h - 26, w * 3.1, int(n * 2.8), .45, .17, .6)
        n = 9500; y = 1262 + 660 * r.random(n) ** .62; x = r.uniform(-80, W + 80, n); d = np.abs(x - np.interp(-y, -s.cu[:, 1], s.cu[:, 0])); put(x, y + 5 * np.sin(x / 30), .4, .085 * s.esc(y) ** .4, VERDE, .8)                 # suelo
        for _ in range(620):                                                                               # briznas
            y0 = 1300 + 600 * r.random() ** .8; k = float(s.esc(y0)); x0 = r.uniform(-60, W + 60); m = int(6 + 11 * k); v = np.linspace(0, 1, m); L = 62 * k * r.uniform(.6, 1.4); b = r.uniform(-.5, .5) * L; put(x0 + b * v * v, y0 - L * v, .3 + .5 * (k > .9), (.09 + .13 * v) * k ** .3, VERDE * (1 - .3 * v[:, None]) + LUCI * .3 * v[:, None], .8 + .3 * k)
        for x, w, h in ((-14, 150, 1000), (1092, 170, 1050)): f = tronco(x, 1920, 1920 - h, w, 2.6, .15, 1.9, 1000); copa(f(1.) + (60 if x < 0 else -60), 1920 - h, 170, 900, 2.7, .10, 1.9)
        for _ in range(110):
            x0 = r.uniform(-60, W + 60); m = 26; v = np.linspace(0, 1, m); L = r.uniform(130, 300); b = r.uniform(-.4, .4) * L; put(x0 + b * v * v, 1950 - L * v, 2.2, .075, VERDE, 2.1)
        s.fx, s.fy = np.concatenate(X), np.concatenate(Y); s.ff, s.fe, s.fc, s.fz = np.concatenate(F), np.concatenate(E).astype(f32), np.concatenate(C).astype(f32), np.concatenate(Z)
        dn = (s.fx > -30) & (s.fx < W + 30) & (s.fy > 0) & (s.fy < H); ii = np.clip(s.fx.astype(int), 0, W - 1), np.clip(s.fy.astype(int), 0, H - 1); s.fe *= 1 - .80 * np.clip(s.txt.halo[ii[1], ii[0]] * 1.3, 0, 1) * dn      # el bosque se apaga detrás del texto
        s.K = 40; ku = np.linspace(0, 1, s.K); kx, ky = s.pc(ku, 0); a = s.esc(ky) * 210 + 46; d2 = (s.fx[:, None] - kx) ** 2 + ((s.fy[:, None] - ky) * 1.25) ** 2; s.WK = np.exp(-d2 / (2 * a ** 2)).astype(f32) * (1 + 1.2 * np.exp(-d2 / (2 * (a * .4) ** 2))).astype(f32); s.fp = r.uniform(0, 1, len(s.fx)); s.fk = r.integers(2, 6, len(s.fx))
        n = 900; s.sx, s.sy = r.uniform(-30, W + 30, n), 1240 * r.random(n) ** 1.15; s.se = (.05 + .5 * r.random(n) ** 6).astype(f32); s.sp, s.sk = r.uniform(0, 1, n), r.integers(3, 9, n)
        ii = np.clip(s.sx.astype(int), 0, W - 1), np.clip(s.sy.astype(int), 0, H - 1); s.se *= 1 - .92 * s.txt.halo[ii[1], ii[0]]

    def enjambre(s):
        r = rnd(21); n = s.n = 3000; ua = r.random(n) / (1 - (LN.CAMINO[1] - LN.CAMINO[0] - .1) / T); s.lat = r.normal(0, .42, n); s.hy = 1250 + 620 * r.random(n) ** .8; s.hx = r.uniform(-40, W + 40, n); m = r.random(n) < .16; s.hy[m] = r.uniform(900, 1250, m.sum())
        s.arr = LN.CAMINO[0] - .5 + (LN.CAMINO[1] - LN.CAMINO[0] - .1) * ua + r.normal(0, .16, n); s.dep = LN.DISPERSA[0] + 1.0 * r.random(n); s.dur = r.uniform(.9, 1.3, n); s.u0 = ua - (s.arr + s.dur) / T + .5; s.curl = r.normal(0, 130, n); s.eb = (.35 + 1.5 * r.random(n) ** 3).astype(f32); s.pp, s.pk = r.random(n), r.integers(4, 10, n); s.hk = r.integers(1, 4, n); s.fq = r.random(n)

    def globo_(s):
        r = rnd(5); X, Y, E = [], [], []; prof = lambda v: np.interp(v, [0, .06, .25, .5, .75, .94, 1], [.30, .52, .92, 1., .86, .44, .22])      # v: 0 boca, 1 punta
        for k in np.linspace(-1, 1, 7): v = np.linspace(0, 1, 62); X.append(prof(v) * np.sin(k * math.pi / 2)); Y.append(-v * 2.5); E.append(np.full(62, 1.0 if abs(k) == 1 else .55))
        for v in (0, .06, .5, .94): a = np.linspace(-1, 1, 46); X.append(a * prof(v)); Y.append(-v * 2.5 + .10 * np.sqrt(1 - a * a)); E.append(np.full(46, .8))
        v = r.random(420); a = r.uniform(-1, 1, 420); X.append(a * prof(v)); Y.append(-v * 2.5); E.append(np.full(420, .30) * (1.6 - v)); X.append(r.normal(0, .10, 60)); Y.append(r.normal(.02, .07, 60)); E.append(np.full(60, 1.8)); s.bx, s.by, s.be = np.concatenate(X), np.concatenate(Y), np.concatenate(E).astype(f32)
        s.bn = len(s.bx); s.br = r.random((s.bn, 3))

    def bicho_(s):
        P = []; r = rnd(2); a = np.linspace(0, TAU, 30, endpoint=False)
        P.append((np.stack([.98 + .17 * np.cos(a), -.02 + .16 * np.sin(a)], 1), .8, 0)); a = np.linspace(0, TAU, 44, endpoint=False); P.append((np.stack([.56 + .30 * np.cos(a), .20 * np.sin(a)], 1), .8, 0)); a = np.linspace(0, TAU, 74, endpoint=False); P.append((np.stack([-.18 + .54 * np.cos(a), .04 + .25 * np.sin(a)], 1), 1.1, 0))
        q = r.normal(0, 1, (120, 2)); P.append((np.stack([-.30 + .20 * q[:, 0], .06 + .09 * q[:, 1]], 1), 2.6, 1))                                     # farol
        for d in (-1, 1): v = np.linspace(0, 1, 18); P.append((np.stack([1.10 + .42 * v, -.12 - .30 * v ** .6 + .10 * d * v], 1), .6, 0))
        for d in (0, 1, 2): v = np.linspace(0, 1, 9); P.append((np.stack([.42 + .16 * d + .06 * v, .18 + .22 * v], 1), .4, 0))
        s.cp = np.concatenate([p for p, *_ in P]); s.ce = np.concatenate([np.full(len(p), e) for p, e, _ in P]).astype(f32); s.cl = np.concatenate([np.full(len(p), l) for p, _, l in P]) > 0
        a = np.linspace(0, TAU, 64, endpoint=False); s.wing = np.concatenate([np.stack([-.62 + .62 * np.cos(a), .20 * np.sin(a) * (1.1 - .5 * np.cos(a))], 1), np.stack([-np.linspace(.05, 1.1, 16), .02 * np.sin(np.linspace(0, 6, 16))], 1)])

    def bicho(s, acc, x, y, k, dirx, inc, brillo, t, sub, e=1., foco=.2):
        """Una luciérnaga de puntos: k = px por unidad; dirx −1…1; brillo de su farol."""
        def tr(p): X, Y = p[:, 0] * k * dirx, p[:, 1] * k; c, n = math.cos(inc * np.sign(dirx or 1)), math.sin(inc * np.sign(dirx or 1)); return x + X * c - Y * n, y + X * n + Y * c
        q = np.where(s.cl, brillo * 1.5, .20 + .55 * brillo) * s.ce; col = np.where(s.cl[:, None], LUCI * .7 + ORO * .5, ORO * .9 + LUCI * .15); X, Y = tr(s.cp); splat(acc, X, Y, np.full(len(X), foco), (col * (q * e)[:, None]) / sub * min(1, (k / 60) ** .6))
        for i, b in enumerate((-1, 1)):
            a = .62 + .34 * math.sin(TAU * (t * 12 + .12 * i)) + .16 * i; c, n = math.cos(a), math.sin(a); w = s.wing @ np.array([[c, n], [-n, c]]) * 1.05 + [.52, -.14]; w[:, 1] = -np.abs(w[:, 1]) - .10; X, Y = tr(w); splat(acc, X, Y, np.full(len(X), foco + .15), np.broadcast_to((LUCI * .5 + ORO * .3) * (.22 + .5 * brillo) * e / sub * min(1, (k / 60) ** .6), (len(X), 3)))
        splat(acc, *tr(np.array([[-.30, .06]])), np.array([3.2]), (LUCI * .6 + ORO * .6)[None] * 26 * brillo * e / sub * (k / 60) ** 1.2); splat(acc, *tr(np.array([[-.30, .06]])), np.array([4.]), ORO[None] * 42 * brillo * e / sub * (k / 60) ** 1.2)

    def estado(s, t):
        """Vuelo de la protagonista: espera, guía el camino hasta el globo y vuelve."""
        w = lambda k, p=0.: math.sin(TAU * (k * t / T + p)); x0, y0 = 300 + 30 * w(2) + 10 * w(5), 1490 + 26 * w(3, .2) + 8 * w(7); g = S(3.3, 6.2, t); b = S(3.1, 3.9, t) - S(9.5, 11.6, t); su = sv(*LN.SUBE, t) - sv(9.9, 11.3, t); u = .06 + .84 * g; x, y = s.pc(np.array([u]), su); arco = math.sin(math.pi * S(9.5, 11.6, t)); return x0 + (float(x[0]) - x0) * b - 150 * arco, y0 + (float(y[0]) - 34 * s.esc(float(y[0])) - y0) * b - 60 * arco

    def frame(s, ph):
        acc = [np.zeros((H // r, W // r, 3)) for r in RES]; sub = 3
        for k in range(sub): s.pintar(acc, ((ph + (k - 1) / 3 * .5 / N) % 1), sub, k)
        img = revelar(acc, 1.25); t = ph * T; yy = np.linspace(0, 1, H, dtype=f32)[:, None, None]; img = img + (np.array((.0010, .0022, .0040), f32) * (1 - yy) + np.array((.0014, .0026, .0014), f32) * yy); img = (1 - np.exp(-img)) ** (1 / 2.2)
        am = float(sv(3., 6.4, t) - sv(9.3, 11.4, t)); c = hx(COL['texto']) * (hx('#f0f6e4') * (1 - am) + am); s.txt.put(img, c, hx(COL['halo']), .88, hx(COL['acento']) * (.96 + .04 * am)); q = np.roll(s.gr, (int(ph * (N - 1)) * 37 % H, int(ph * (N - 1)) * 71 % W), (0, 1)); img += (q * .006)[..., None]; return img, s.txt.contrast(img, False)

    def pintar(s, acc, ph, sub, k):
        t = ph * T; w = lambda k, p=0.: np.sin(TAU * (k * ph + p)); cam = 26 * w(1); su = float(sv(LN.SUBE[0], LN.SUBE[1], t) - sv(9.9, 11.3, t)); quieto = k == 1; des = float(sv(*LN.DISPERSA, t)); destello = lambda u: 2.2 * np.exp(-((t - LN.GLOBO - .15 - 1.1 * (1 - u)) / .13) ** 2)
        ku = np.linspace(0, 1, s.K); am = (sv(LN.CAMINO[0] + .25 + 2.6 * ku, LN.CAMINO[0] + 1.1 + 2.6 * ku, t) - sv(LN.DISPERSA[0] + .2, LN.DISPERSA[0] + 1.7, t)) * (1 + .5 * destello(ku)); px, py = s.estado(t)
        gl = float(sv(LN.GLOBO - .1, LN.GLOBO + .5, t) * (1 - des)); solo = .5 + .5 * float(w(6, -.25)) ** 2
        if quieto: s.fondo(acc, ph, t, w, cam, su, am, px, py, solo, gl)
        # enjambre: cada luz tiene su casa en la hierba y su lugar en el camino
        b = sv(s.arr, s.arr + s.dur, t) - sv(s.dep, s.dep + s.dur * 1.15, t); u = (s.u0 + 1 * ph - .5) % 1; cx, cy = s.pc(u, su); q = np.linspace(0, 1, 400); tx, ty = np.interp(u, q, s.ct[:, 0]), np.interp(u, q, s.ct[:, 1]); k = s.esc(cy); an = s.lat * 66 * k * (1 - .75 * sv(.8, 1., u)); cx = cx - ty * an + 5 * k * np.sin(TAU * (s.hk * 2 * ph + s.pp)); cy = cy + tx * an * .55 - 12 * k * np.abs(np.sin(TAU * (s.hk * ph + s.fq)))
        hx_ = s.hx + 22 * np.sin(TAU * (s.hk * ph + s.pp)); hy_ = s.hy + 14 * np.sin(TAU * (s.hk * ph + s.fq)); ar = np.sin(np.pi * b) * s.curl; x = hx_ + (cx - hx_) * b + ar; y = hy_ + (cy - hy_) * b - np.abs(ar) * .5
        casa = np.exp(-((np.sin(np.pi * ((s.hk + 1) * ph + s.pp))) / .22) ** 2) * .55 * (s.fq < .20) + .015; borde = np.clip(np.minimum(u, 1 - u) / .03, 0, 1); br = casa * (1 - b) + b * borde * (.62 + .38 * np.sin(TAU * (s.pk * ph + s.pp))) * (1 + destello(u)) * (.5 + .7 * k); col = LUCI * (1 - b)[:, None] + (ORO * .85 + LUCI * .15) * b[:, None]
        splat(acc, x - cam * .8, y, .25 + .9 * np.clip(k - .7, 0, 1) * b + .5 * (1 - b), col * (br * s.eb * 1.35)[:, None] / sub); g = s.fq < .16; splat(acc, x[g] - cam * .8, y[g], np.full(g.sum(), 2.6), col[g] * (br[g] * b[g] * 4.6 * (.3 + k[g]))[:, None] / sub)
        # globo de papel
        gx, gy = 668 + s.gx(su) + 9 * w(2) * su, 1160 + s.gy(su) + 5 * w(3); R = 54 + 5 * su; bl = 1 + .10 * w(13) + .06 * w(19); X, Y = gx + s.bx * R + .06 * R * w(2) * s.by, gy + s.by * R; vu = np.sin(np.pi * des); X = X + (s.br[:, 0] - .5) * 520 * vu; Y = Y + (s.br[:, 1] - .2) * 260 * vu
        splat(acc, X - cam * .5, Y, np.full(s.bn, .15) + 1.2 * vu, (np.array((1., .60, .24), f32) * (.24 + 1.25 * gl * bl) + FRIO * .05 * (1 - gl)) * (s.be * (1 - .5 * vu))[:, None] / sub); splat(acc, np.array([gx, gx]) - cam * .5, np.array([gy - R * .9, gy - R * .9]), np.array([4., 3.4]), np.stack([LUZ * 190, LUZ * 60]) * gl * bl / sub)
        # compañeras: llegan una a una y siguen a la primera
        for i, a in enumerate(LN.AMIGAS):
            v = float(sv(a - 1.0, a, t)); f = float(sv(9.3 + .16 * i, 10.9 + .1 * i, t)); lx, ly = [(1, -110), (150, -30), (-120, 10), (90, 110), (-60, -190), (210, 80)][i]; fuera = [(1150, 1180), (-80, 1200), (1160, 1560), (-90, 1700), (-90, 1330), (1170, 1360)][i]; aw = v * (1 - f)
            ug = max(.06 + .84 * S(3.55 + .16 * i, 6.45 + .16 * i, t) - .05 * i, .02); bx, by = s.pc(np.array([ug]), su); j = S(3.3 + .1 * i, 4.1 + .1 * i, t); kk = float(s.esc(float(by[0]))); X0, Y0 = 300 + lx + 14 * w(3, .2 * i), 1490 + ly + 12 * w(4, .3 * i); X1, Y1 = float(bx[0]) + lx * .3 * kk, float(by[0]) + (ly * .25 - 34) * kk
            X, Y = X0 + (X1 - X0) * j, Y0 + (Y1 - Y0) * j; X, Y = fuera[0] + (X - fuera[0]) * aw + 120 * math.sin(math.pi * aw) * (1 if i % 2 else -1), fuera[1] + (Y - fuera[1]) * aw - 90 * math.sin(math.pi * aw)
            if aw > .01: K = 44 * (1 - j) + 62 * kk * j; s.bicho(acc, X - cam * .8, Y, K, (-1 if fuera[0] > 500 else 1) * (1 - 2 * j * (fuera[0] > 500)) if v > .99 else (-1 if fuera[0] > 500 else 1), -.25, .75 + .25 * float(w(6 + i, .1 * i)), t, sub, e=1.1)
        kk = float(s.esc(py)); K = 74 * (1 - S(3.3, 4.2, t) + S(10., 11.4, t)) + 80 * kk * (S(3.3, 4.2, t) - S(10., 11.4, t)); dirx = 1. if t < 9.4 or t > 11.7 else -math.cos(math.pi * S(11.45, 11.7, t)) if t > 11.45 else math.cos(math.pi * S(9.4, 9.6, t)); s.bicho(acc, px - cam * .8, py, max(K, 13), dirx or .01, -.22 + .06 * w(3), (.50 + .50 * solo) * (1 + .4 * am.mean()), t, sub, e=1.5)


    def fondo(s, acc, ph, t, w, cam, su, am, px, py, solo, gl):
        # bosque: apenas se ve hasta que lo alumbran
        L = s.WK @ (am * .30).astype(f32); kp = float(s.esc(py)); d2 = (s.fx - px) ** 2 + (s.fy - py) ** 2; L = L + np.exp(-d2 / (2 * (150 * (.35 + kp)) ** 2)) * 1.5 * solo; L = L + np.exp(-((s.fx - 668 - s.gx(su)) ** 2 + (s.fy - 1100 - s.gy(su)) ** 2) / (2 * 210 ** 2)) * 1.6 * gl
        viento = (3.2 * w(3, 0) * np.sin(s.fx / 90 + TAU * 2 * ph)) * np.clip((1500 - s.fy) / 500, 0, 1) + 1.2 * w(5, s.fp); tit = 1 + .30 * np.sin(TAU * (s.fk * ph + s.fp)); L = np.minimum(L, 2.4)
        e = s.fc * (s.fe * tit * .56)[:, None] + (s.fe * tit * L)[:, None] * (LUZ * 1.15 + s.fc * .5); splat(acc, s.fx - cam * s.fz + viento, s.fy, np.clip(s.ff, 0, 4), e )
        tw = 1 + .55 * np.sin(TAU * (s.sk * ph + s.sp)); splat(acc, s.sx - cam * .06, s.sy, np.where(s.se > .3, .5, .1), FRIO * (s.se * tw)[:, None]  * 1.6)


if __name__ == '__main__': main(Film)
