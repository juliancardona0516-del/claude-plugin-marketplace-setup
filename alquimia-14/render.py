#!/usr/bin/env python3
"""Alquimia 14 · árbol en la última puesta de sol del año — Silhouette Rhythm, 12 s, loop."""
from comun import *
import linea as LN
rnd = np.random.default_rng
FIG = hx('#090307')
def rampa(*p): ys = [a for a, _ in p]; c = np.array([hx(b) for _, b in p]); y = np.arange(H); return np.stack([np.interp(y, ys, c[:, k]) for k in range(3)], 1).astype(f32)
DIA = rampa((0, '#26093a'), (420, '#4a1144'), (760, '#601644'), (880, '#7d1a44'), (990, '#b82d40'), (1100, '#ea4b35'), (1230, '#ff8431'), (1380, '#ffb84a'), (1520, '#ffe092'), (1920, '#ffe092'))
NOCHE = rampa((0, '#080520'), (420, '#120836'), (760, '#220f4e'), (890, '#2c115a'), (1020, '#481868'), (1180, '#6c1f74'), (1380, '#a83270'), (1520, '#dd6a72'), (1920, '#dd6a72'))
def sv(a, b, x): u = np.clip((x - a) / (b - a), 0, 1); return u * u * (3 - 2 * u)


def franjas(seed, sy, sx):
    """Ruido alargado que se repite en horizontal."""
    r = rnd(seed); a = sum(gaussian_filter(r.standard_normal((H // 2, W // 2)), (sy / 2 / k, sx / 2 / k), mode=('reflect', 'wrap')) * sy * sx / k ** 2.6 for k in (1, 2.2, 5)); a = (a - a.mean()) / a.std(); return cv2.resize(a.astype(f32), (W, H), interpolation=cv2.INTER_CUBIC)


class Film:
    def __init__(s):
        s.txt = Texto((fuente('BarlowCondensed-SemiBold.ttf', TIP['gancho_px']), fuente('Anton-Regular.ttf', TIP['frase_px']), fuente('BarlowCondensed-MediumItalic.ttf', TIP['firma_px'])), x=84, y=234, salto=1.02, sep=38)
        s.n1, s.n2 = franjas(3, 15, 260), franjas(4, 8, 150); s.arbol(); s.hojas(); s.terreno(); r = rnd(8); s.gr = r.standard_normal((H, W)).astype(f32); n = 420; s.ex, s.ey = r.uniform(0, W, n), 1280 * r.random(n) ** 1.2; s.ea = .15 + .85 * r.random(n) ** 4; s.ep, s.ek = r.random(n), r.integers(4, 11, n); yy, xx = np.mgrid[0:H, 0:W].astype(f32); s.xx, s.yy = xx, yy

    # --- árbol: segmentos con padre; cada uno se dobla un poco y arrastra a los hijos
    def arbol(s):
        r = rnd(41); P, A, L, R, D, PH = [], [], [], [], [], []
        def rama(p, ang, l, w, d):
            m = max(2, int(l / 24)); cur = r.normal(0, .035) - .018 * np.sign(math.cos(ang)) * (d > 0)
            for i in range(m):
                k = len(P); P.append(p); A.append(ang if i == 0 else cur * (1 + d * .4) + r.normal(0, .035)); L.append(l / m); R.append(w * (1 - .30 * i / m)); D.append(d); PH.append(r.random()); p = k; ang_abs[k] = (ang if i == 0 else ang_abs[k - 1] + A[-1]); A[k] = ang_abs[k] - (ang_abs[P[k]] if P[k] >= 0 else 0)
                if d > 0 and i > 0 and r.random() < .42 and d < 6: rama(k, ang_abs[k] + r.choice([-1, 1]) * r.uniform(.5, 1.0), l * r.uniform(.42, .62), w * .42, d + 2)
            if d >= 6 or w < 1.5: return
            q = 3 if d in (0, 1) else 2; ab = {0: 1.75, 1: 1.25}.get(d, .95)
            for j in range(q): t = (j + .5) / q - .5; na = ang_abs[p] + t * ab * 1.25 + r.normal(0, .10); na += (-math.pi / 2 - na) * (.05 if d < 3 else -.02); rama(p, na, l * r.uniform(.70, .86) * (1 if d else .80), w * (.66 if q == 2 else .58), d + 1)
        ang_abs = {}; rama(-1, -math.pi / 2 + .05, 215, 34, 0); L = [l * .92 for l in L]
        s.P, s.A, s.L, s.R, s.D, s.PH = map(np.array, (P, A, L, R, D, PH)); s.ns = len(P); s.base = (590., 1622.); s.niv = np.zeros(s.ns, int)
        for i in range(s.ns): s.niv[i] = s.niv[P[i]] + 1 if P[i] >= 0 else 0
        s.grupos = [np.where(s.niv == k)[0] for k in range(s.niv.max() + 1)]

    def viento(s, t):
        g = sum(np.exp(-((t - a - .22) / .30) ** 2) for a in LN.RAFAGAS); return .22 + .10 * math.sin(TAU * 2 * t / T) + .80 * g

    def pose(s, ph):
        t = ph * T; v = s.viento(t); fl = np.array([.0006, .0022, .004, .007, .011, .016, .022, .022, .022])[np.minimum(s.D, 8)]
        da = fl * (v * 1.2 + (.35 + .75 * v) * np.sin(TAU * (6 * ph + .30 * s.PH - s.D * .05)) + .35 * v * np.sin(TAU * (17 * ph + s.PH))); X0, Y0, X1, Y1, AA = (np.zeros(s.ns) for _ in range(5))
        for g in s.grupos:
            p = s.P[g]; r = p < 0; a = s.A[g] + np.where(r, 0, AA[p]); a = a + da[g] * np.sign(-np.sin(a) + .3); AA[g] = a; X0[g] = np.where(r, s.base[0], X1[p]); Y0[g] = np.where(r, s.base[1], Y1[p]); X1[g] = X0[g] + np.cos(a) * s.L[g]; Y1[g] = Y0[g] + np.sin(a) * s.L[g]
        return X0, Y0, X1, Y1, AA

    def hojas(s):
        r = rnd(12); X0, Y0, X1, Y1, AA = s.pose(0); c = np.where(s.D >= 4)[0]; pr = np.where(s.D[c] >= 5, 1., .45); n = s.nh = 2100; s.hs = r.choice(c, n, p=pr / pr.sum()); s.hu = r.random(n); s.ha = r.uniform(-1.5, 1.5, n); s.hl = r.uniform(12, 22, n); hx0 = X0[s.hs]; hy0 = Y0[s.hs]
        q = r.integers(0, 4, n); s.td = np.array(LN.RAFAGAS)[q] + .10 + .55 * r.random(n) ** 1.3 + .25 * (hx0 - 250) / 700; s.td = np.clip(s.td, .15, 4.6); s.tb = LN.YEMAS[0] + (LN.YEMAS[1] - LN.YEMAS[0]) * r.random(n); s.ta = LN.ABRE[0] + 1.1 * r.random(n); s.tl = s.ta + .9 + .4 * r.random(n)
        s.tl = np.minimum(s.tl, 11.85); s.du = r.uniform(2.6, 4.2, n); s.dx = np.clip(hx0 + r.normal(170, 250, n), -60, W + 60); s.dy = 1230 * r.random(n) ** .9 + 20; s.ce = r.normal(0, 60, (n, 2)); s.br = (.25 + .75 * r.random(n) ** 3); s.hp, s.hk = r.random(n), r.integers(3, 10, n); s.fin = 9.0 + 1.9 * r.random(n)

    def terreno(s):
        r = rnd(6); x = np.arange(-120, W + 121); f = lambda k, a, sd: sum(a / (i + 1) ** 1.1 * np.sin(x / W * TAU * k * (i + 1) * .5 + rnd(sd + i).uniform(0, 6)) for i in range(7)); s.sierras = [(x, 1440 - f(1.3, 34, 10) - 26 * np.exp(-((x - 860) / 170) ** 2), .10, .62), (x, 1500 - f(1.9, 26, 30) - 30 * np.exp(-((x - 130) / 200) ** 2), .22, .40), (x, 1560 - f(1.5, 22, 50), .42, .20)]
        s.col = (x, 1622 + 150 * ((x - 590) / 640.) ** 2 - 14 * np.exp(-((x - 590) / 120) ** 2)); n = 520; s.px = r.uniform(-110, W + 110, n); s.pl = r.uniform(12, 40, n); s.pb = r.normal(0, .25, n); s.pp = r.random(n); m = 46; s.fx = r.uniform(-60, W + 60, m); s.fl = r.uniform(120, 330, m) * (.55 + .8 * np.abs(s.fx / W - .5) * 2); s.fb = r.normal(0, .22, m); s.fp = r.random(m)

    def pasto(s, M, x, y, l, b, ph, v, w):
        for i in range(len(x)):
            a = b[i] + .30 * v * (.6 + .4 * math.sin(TAU * (5 * ph + x[i] / 420 + b[i]))) ; h = l[i]; p = np.array([[x[i] - w, y[i] + 4], [x[i] + math.sin(a * .5) * h * .5 - w * .7, y[i] - h * .5], [x[i] + math.sin(a) * h, y[i] - math.cos(a) * h], [x[i] + math.sin(a * .5) * h * .5 + w * .7, y[i] - h * .5], [x[i] + w, y[i] + 4]]); cv2.fillPoly(M, [np.round(p * 16).astype(np.int32)], 255, cv2.LINE_AA, 4)

    def frame(s, ph):
        t = ph * T; w = lambda k, p=0.: math.sin(TAU * (k * ph + p)); no = float(sv(*LN.OCASO, t) - sv(*LN.ALBA, t)); cam = 16 * w(1); v = s.viento(t)
        rp = DIA * (1 - no) + NOCHE * no; img = np.repeat(rp[:, None], W, 1)
        sol = (590 - cam * .05, 1215 + 420 * float(sv(1.0, 5.4, t) - sv(8.6, 11.9, t))); d = np.hypot(s.xx - sol[0], s.yy - sol[1]); calor = 1 - no
        # nubes: dos copias del mismo ruido que avanzan y se relevan
        D = 200; q = lambda a, o: np.roll(a, int(round(o)), 1); n1 = q(s.n1, D * ph) * (1 - ph) + q(s.n1, D * (ph - 1)) * ph; n1 = n1 / math.sqrt((1 - ph) ** 2 + ph ** 2); n2 = q(s.n2, 1.7 * D * ph) * (1 - ph) + q(s.n2, 1.7 * D * (ph - 1)) * ph; n2 = n2 / math.sqrt((1 - ph) ** 2 + ph ** 2)
        env = np.exp(-((s.yy - 1170) / 230) ** 2) * np.clip((s.yy - 900) / 110, 0, 1); c = np.clip(n1 * .7 + n2 * .45 - .25, 0, 1.6) * env; luz = (hx('#ffd890') * calor + hx('#ff8fa0') * no); osc = hx('#a02848') * calor + hx('#2a0d4a') * no; k = np.clip(c, 0, 1)[..., None]; borde = np.clip((c - np.roll(c, -7, 0)) * 5, 0, 1)[..., None]
        img = img * (1 - k * .42) + osc * k * .42; img = img + luz * borde * (.20 + .5 * np.exp(-d / 330))[..., None] * .8
        g = calor * .9 + .1; img = img + hx('#ffb052') * (np.exp(-d / 210) * .55 * g)[..., None] + hx('#ff5a30') * (np.exp(-d / 460) * .16 * g * np.clip((s.yy - 880) / 260, 0, 1))[..., None]
        R = 212; m = np.clip(R - d + .5, 0, 1)[..., None]; cs = hx('#fff6dc') * 1.02 + (hx('#ffd070') - hx('#fff6dc')) * np.clip((s.yy - sol[1]) / R, 0, 1)[..., None] * .6; img = img * (1 - m) + cs * m
        # estrellas
        E = np.zeros((H, W, 3), f32); hal = np.zeros((H // 4, W // 4, 3), f32); br = no * s.ea * (.65 + .35 * np.sin(TAU * (s.ek * ph + s.ep)))
        self_t = s.txt.halo
        def punto(x, y, r, c):
            if not (2 < x < W - 3 and 2 < y < H - 3): return
            i, j = int(x), int(y); fx, fy = x - i, y - j; q = max(1, int(r * 2.4 + 1)); a, b = max(i - q, 0), max(j - q, 0); e, f = min(i + q + 2, W), min(j + q + 2, H); X = np.arange(a, e) - x; Y = np.arange(b, f) - y; G = np.exp(-(X[None] ** 2 + Y[:, None] ** 2) / (2 * r * r)); E[b:f, a:e] += G[..., None] * c * (1 - .94 * self_t[j, i])
        for x, y, b in zip(s.ex, s.ey, br):
            if b > .02: punto(x - cam * .03, y, .8 + .7 * b, hx('#ffe9ea') * b)
        # sierras con bruma
        for j, (x, y, par, br_) in enumerate(s.sierras):
            M = np.zeros((H, W), np.uint8); pts = np.stack([np.r_[x - cam * par, W + 200, -200], np.r_[y, H, H]], 1); cv2.fillPoly(M, [np.round(pts * 16).astype(np.int32)], 255, cv2.LINE_AA, 4); m = (M / 255.).astype(f32)[..., None]; base = rp[1330] * [.60, .34, .16][j] + (hx('#5a1238') * calor + hx('#1c0a3c') * no) * [.35, .5, .6][j]
            yb = np.clip((s.yy - (1440 + 58 * j)) / 95, 0, 1); nb = np.clip(q(s.n1, (90 + 60 * j) * ph) * (1 - ph) + q(s.n1, (90 + 60 * j) * (ph - 1)) * ph, -1, 1) * .25 + .75; cc = base + (rp[1500] * (.52 - .10 * j)) * (yb * nb)[..., None]; img = img * (1 - m) + cc * m
        # árbol, colina y hojas: una sola silueta
        X0, Y0, X1, Y1, AA = s.pose(ph); dx = -cam * .60; M = np.zeros((H * 2, W * 2), np.uint8); P = lambda *a: tuple(int(round(v * 2 * 16)) for v in a); rr = np.where(s.P < 0, s.R, s.R[s.P]) * .5 + s.R * .5
        for i in range(s.ns): cv2.line(M, P(X0[i] + dx, Y0[i]), P(X1[i] + dx, Y1[i]), 255, max(1, int(round(rr[i] * 2))), cv2.LINE_AA, 4)
        for a, b in ((-62, -30), (-34, -46), (30, -46), (66, -30)): q_ = np.array([[590 + a * 1.4, 1632], [590 + a * .45, 1604], [590 + a * .20, 1604 + b * 1.9], [590 - a * .2, 1610], [590, 1640]]) + [dx, 0]; cv2.fillPoly(M, [np.round(q_ * 32).astype(np.int32)], 255, cv2.LINE_AA, 4)
        hx_ = X0[s.hs] + (X1 - X0)[s.hs] * s.hu + dx; hy_ = Y0[s.hs] + (Y1 - Y0)[s.hs] * s.hu; al = AA[s.hs] + s.ha + .25 * v * np.sin(TAU * (s.hk * 2 * ph + s.hp)); u = np.clip((t - s.td) / s.du, 0, 1); suelta = (t > s.td) & (t < s.fin); esc = np.where(t < s.td, 1., np.where(t < s.tb, 0., .20 * sv(s.tb, s.tb + .7, t) + .80 * sv(s.ta, s.tl, t)))
        def hoja(M, x, y, a, l, z=2):
            c, n = math.cos(a), math.sin(a); p = np.array([[0, 0], [.35, .21], [.7, .19], [1, 0], [.7, -.19], [.35, -.21]]) * l; q = np.stack([x + p[:, 0] * c - p[:, 1] * n, y + p[:, 0] * n + p[:, 1] * c], 1); cv2.fillConvexPoly(M, np.round(q * z * 16).astype(np.int32), 255, cv2.LINE_AA, 4)
        for i in np.where(esc > .02)[0]: hoja(M, hx_[i], hy_[i], al[i], s.hl[i] * esc[i] * (1.15 if esc[i] > .3 else 1.5))
        # hojas que vuelan: sombra → luz → estrella
        e = 1 - (1 - u) ** 1.7; tw = .70 + .30 * np.sin(TAU * (s.hk * ph + s.hp)); X0r, Y0r = hx_, hy_; B = np.sin(np.pi * np.minimum(u * 1.15, 1)); fx = X0r + (s.dx - X0r) * e + B * (130 + s.ce[:, 0]) ; fy = Y0r + (s.dy - Y0r) * u ** 1.25 + B * s.ce[:, 1] * .8 + 16 * np.sin(TAU * (u * 2.2 + s.hp)) * B; lz = sv(.05, .24, u); vida = np.where(suelta, 1 - sv(s.fin - .9, s.fin, t), 0.)
        for i in np.where(suelta)[0]:
            if u[i] < .30: hoja(M, fx[i], fy[i], al[i] + u[i] * 30 * (1 if s.hp[i] > .5 else -1), s.hl[i] * (1 - .8 * lz[i]))
            b = lz[i] * vida[i] * (s.br[i] * tw[i] if u[i] >= 1 else s.br[i] * tw[i] + .45 * (1 - u[i])) * (.35 + .65 * min(1, u[i] / .5)); 
            if b > .02:
                fr = u[i]; punto(fx[i], fy[i], 1.0 + 1.5 * (1 - fr) + .5 * s.br[i], (hx('#ffd58a') * (1 - fr * .6) + hx('#fff0dc') * fr * .6) * min(b, 1.5)); X, Y = int(fx[i] / 4), int(fy[i] / 4)
                if 0 <= X < W // 4 and 0 <= Y < H // 4: hal[Y, X] += hx('#ffab52') * b * (.42 * (1 - fr) + .20) * (1 - .95 * self_t[min(Y * 4, H - 1), min(X * 4, W - 1)])
        x, y = s.col; pts = np.stack([np.r_[x + dx, W + 200, -200], np.r_[y, H, H]], 1); cv2.fillPoly(M, [np.round(pts * 32).astype(np.int32)], 255, cv2.LINE_AA, 4); m = cv2.resize(M, (W, H), interpolation=cv2.INTER_AREA); s.pasto(m, s.px + dx, np.interp(s.px, x, y) + 3, s.pl, s.pb, ph, v, 2.2); m = (m / 255.).astype(f32)
        # rayos: la luz del fondo, tapada por la silueta, corrida hacia afuera del sol
        z = 4; src = cv2.resize(np.exp(-d / 150) * (1 - m), (W // z, H // z), interpolation=cv2.INTER_AREA); ray = src
        for f in (1.03, 1.06, 1.12, 1.24, 1.5): A = np.array([[f, 0, sol[0] / z * (1 - f)], [0, f, sol[1] / z * (1 - f)]], f32); ray = (ray + cv2.warpAffine(ray, A, (W // z, H // z), flags=cv2.INTER_LINEAR)) * .5
        ray = cv2.resize(cv2.GaussianBlur(ray, (0, 0), 1.2), (W, H), interpolation=cv2.INTER_LINEAR); lw = cv2.resize(cv2.GaussianBlur(cv2.resize(np.exp(-d / 170) * (1 - m), (W // 2, H // 2), interpolation=cv2.INTER_AREA), (0, 0), 3.2), (W, H)); lw2 = m * np.clip(lw - .20, 0, 1)
        tierra = FIG + (rp[1500] * .050) * np.clip((s.yy - 1600) / 300, 0, 1)[..., None]; img = img * (1 - m[..., None]) + tierra * m[..., None]; img = img + hx('#ff9a45') * ((ray * .50 * (.25 + .75 * calor)) * np.clip((s.yy - 900) / 160, 0, 1))[..., None] + hx('#ff7a35') * (lw2 * .55 * (.2 + .8 * calor))[..., None]
        # yemas: un punto tibio en cada una mientras es de noche
        yb = sv(s.tb, s.tb + .6, t) * (1 - sv(s.ta - .5, s.ta + .5, t)); 
        for i in np.where((yb > .03) & (s.hp > .45))[0]:
            X, Y = hx_[i] + math.cos(al[i]) * 4, hy_[i] + math.sin(al[i]) * 4; b = yb[i] * (.55 + .45 * s.br[i]) * tw[i]; punto(X, Y, 1.7, hx('#ffc07a') * b); 
            if 0 <= X < W and 0 <= Y < H: hal[int(Y / 4), int(X / 4)] += hx('#ff8a48') * b * .34
        halo = cv2.GaussianBlur(hal, (0, 0), 2.2) * 6 + cv2.GaussianBlur(hal, (0, 0), 7) * 14; img = img + (E + cv2.resize(halo, (W, H), interpolation=cv2.INTER_LINEAR)) * (1 - .92 * np.clip(s.txt.halo * 1.6, 0, 1))[..., None]
        # primer plano desenfocado
        F = np.zeros((H // 2, W // 2), np.uint8); s.pasto(F, (s.fx - cam * 1.8) / 2, np.full(len(s.fx), 975.), s.fl / 2, s.fb, ph, v, 4); fm = cv2.resize(cv2.GaussianBlur(F, (0, 0), 3.6), (W, H), interpolation=cv2.INTER_LINEAR).astype(f32)[..., None] / 255; img = img * (1 - fm) + FIG * .8 * fm
        img = 1 - np.exp(-np.maximum(img, 0) * 1.0) if False else np.where(img > .85, .85 + .15 * np.tanh((img - .85) / .3), img)
        c = hx(COL['texto']) * (hx('#fff4e2') * calor + hx('#f6e6ff') * no); s.txt.put(img, c, hx(COL['halo']) * calor + hx('#0c0624') * no, .62, hx(COL['acento'])); j = int(ph * (N - 1)); img += (np.roll(s.gr, (j * 37 % H, j * 71 % W), (0, 1)) * .010)[..., None]; return img, s.txt.contrast(img, False)


if __name__ == '__main__': main(Film)
