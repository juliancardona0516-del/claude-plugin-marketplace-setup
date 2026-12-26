#!/usr/bin/env python3
"""Alquimia 37 · la cometa y el hilo — Chinese Ink Wash, 12 s, loop. Tinta = densidad sobre papel; el rojo solo es de la cometa."""
from comun import *
from acuarela import pig, noise
import linea as LN, placas as PL
M, V = PL.M, PL.V; CX, CY = PL.CX, PL.CY; MANO = np.array([CX + 152., CY - 60.])
def pol(im, P, c): cv2.fillPoly(im, [np.round(np.asarray(P, float) * 16).astype(np.int32)], c, cv2.LINE_AA, 4)
def lin(im, P, c, g): cv2.polylines(im, [np.round(np.asarray(P, float) * 16).astype(np.int32)], False, c, max(1, int(round(g))), cv2.LINE_AA, 4)
def sua(u): u = min(max(u, 0.), 1.); return u * u * u * (u * (6 * u - 15) + 10)


class Film:
    def __init__(s):
        fn = os.path.join(BUILD, 'placas.npz')
        if not os.path.exists(fn) or os.path.getmtime(fn) < os.path.getmtime(os.path.join(HERE, 'placas.py')): PL.pintar(fn)
        s.L = dict(np.load(fn)); g = 'CormorantGaramond-Italic-VF.ttf'; s.txt = Texto((fuente('CormorantGaramond-VF.ttf', TIP['gancho_px'], 700), fuente(g, TIP['frase_px'], 700), fuente(g, TIP['firma_px'], 700)), x=80, y=240, salto=1., sep=40, espacio=8)
        s.yy, s.xx = np.mgrid[0:H, 0:W].astype(f32); s.nz = noise(H + 2 * V, W + 2 * M, 95, 70, 4); s.nf = noise(H, W, 5, 71, 2); s.tin = pig(COL['tinta']); s.rojo = pig(COL['rojo'])

    def ver(s, a, x, y): return cv2.warpAffine(a, np.float32([[1, 0, -M - x], [0, 1, -V + y]]), (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

    def alto(s, t): return sua((t - LN.ALZA[0]) / (LN.ALZA[1] - LN.ALZA[0])) - sua((t - LN.BAJA[0]) / (LN.BAJA[1] - LN.BAJA[0]))

    def frame(s, ph):
        t = ph * T; L = s.L; w = lambda k, p=0.: math.sin(TAU * (k * ph + p)); al = s.alto(t); cam = 15 * w(1); sube = 46 * al; D = np.zeros((H, W), f32)
        # sol: papel sin pintar, con un cerco de tinta muy clara
        sx, sy = 372 - cam * .05, 905 + 30 * al * .4 - 26 * w(1, .1); r = np.hypot(s.xx - sx, s.yy - sy); D += (.13 * np.exp(-np.maximum(r - 60, 0) / 85) * np.clip((r - 58) / 3, 0, 1)) * (1 + .3 * s.nf)
        a, b = LN.DIFUMINA; q = (t - a) / (b - a)
        for i, pr in enumerate((.18, .38, .62, 1.)):
            x, y = cam * pr, sube * pr * (1.5 if i < 3 else 1.); d, c = s.ver(L[f's{i}'], x, y), s.ver(L[f's{i}_c'], x, y); p0, p1 = LN.PINTA[i]; u = (t - p0) / (p1 - p0)
            if -.05 < q - .10 * i and t < p1:                                             # se difumina y se vuelve a pintar
                z = min(max((q - .08 * i) / .76, 0), 1); nz = s.ver(s.nz, x, y); f = np.clip((z * 1.9 - .45 - nz * .42), 0, 1); f = f * f * (3 - 2 * f); k = min(1, z * 1.7); d0 = (d * (1 - k) + s.ver(L[f's{i}_b'], x, y) * k) * (1 - f); c0 = (c * (1 - k) + s.ver(L[f's{i}_cb'], x, y) * k) * (1 - f)
                o = s.ver(L[f's{i}_o'], x, y); g = np.clip((u * 1.1 - o) / .09, 0, 1); moj = np.exp(-((u * 1.1 - o - .05) / .05) ** 2) * (0 < u < 1); d1 = d * g * (1 + .5 * moj); c1 = c * g
                if i == 3: h = s.ver(L['queda'], x, y); dn, cn = np.maximum(d0, d1) * (1 - h) + d * h, np.maximum(c0, c1) * (1 - h) + c * h
                else: dn, cn = np.maximum(d0, d1), np.maximum(c0, c1)
                d, c = dn, cn
            D = D * (1 - c) + d
            if i < 3:                                                                   # niebla entre sierras: papel que se desliza
                n = L['niebla']; o = int((ph * [1, 1, 2][i] + .3 * i) * n.shape[1]) % n.shape[1]; n = np.roll(n, -o, 1)[:, :W]; yb = [1130, 1290, 1470][i] + y; h0 = int(yb - 210); pr_ = np.exp(-((np.arange(700)[:, None] - 330) / [120, 105, 90][i]) ** 2) * np.clip(.62 + .75 * n, 0, 1); y0 = h0 - 120; e = min(H, y0 + 700); D[y0:e] *= 1 - .88 * pr_[:e - y0]
            if i == 1: s.grullas(D, t, ph)
        C = np.zeros((H, W, 3), f32); K = np.zeros((H, W), f32); s.cometa(D, C, K, t, ph, al, w, cam, sube)
        # motas de tinta y hojas que lleva el viento
        r_ = np.random.default_rng(8); G = np.zeros((H, W), f32)
        for i in range(46):
            p0, k = r_.random(), 1 + i % 2; u = (ph * k + p0) % 1; x = -60 + 1220 * u + 24 * w(3, p0); y = r_.uniform(870, 1800) - 150 * u * (1 + al) + 26 * math.sin(TAU * (2 * u + p0)); l = r_.uniform(4, 10); a_ = TAU * (3 * u + p0); v = np.array([math.cos(a_), math.sin(a_) * .6]) * l; n_ = np.array([-v[1], v[0]]) * .32; A_ = min(1, u * 8, (1 - u) * 8) * r_.uniform(.4, .95); pol(G, [np.array([x, y]) - v, np.array([x, y]) + n_, np.array([x, y]) + v, np.array([x, y]) - n_], float(A_))
        D += G * .9
        bx = 17 * w(2, .1) + 9 * w(5, .3) + 12 * al; x = cam * 2.1; m = np.float32([[1, .030 * bx / 10, -M - x - .030 * bx / 10 * 1950], [0, 1, -V + sube * 1.5]]); d, c = (cv2.warpAffine(L[k], m, (W, H), flags=cv2.INTER_LINEAR, borderValue=0) for k in ('b', 'b_c')); D = D * (1 - c) + d
        fr = np.array((1.012, 1.0, .965), f32) * (.5 + .5 * w(1, .25)) + np.array((.955, .985, 1.0), f32) * (.5 - .5 * w(1, .25))                            # alba cálida ↔ bruma fría
        luz = 1 - .055 * (.5 - .5 * w(1, .25)) * np.clip((s.yy - 500) / 1400, 0, 1); D = np.maximum(D, 0); T_ = np.clip(1 + .16 * L['diente'], .5, 1.5); img = L['papel'] * fr * luz[..., None] * np.exp(-(D * T_)[..., None] * s.tin * .52 - (C * T_[..., None]))
        s.txt.put(img, hx(COL['texto']), hx(COL['halo']) * fr, .75); return img, s.txt.contrast(img, True)

    def cometa(s, D, C, K, t, ph, al, w, cam, sube):
        P = np.array([742 + 164 * al + 15 * w(2, .1) + 7 * w(5, .4) * (1 + al), 985 - 440 * al + 13 * w(3, .2) + 6 * w(7)]); k = 1.18 - .20 * al; gi = -.20 + .10 * w(2, .3) + .05 * w(5, .1) - .10 * al; vib = .045 * math.sin(TAU * 36 * ph) * (.4 + .6 * al)
        h = MANO + [-cam, sube]; m = (P + h) / 2 + np.array([.45, .9]) * (128 - 96 * al + 10 * w(2)); v = np.linspace(0, 1, 70)[:, None]; Q = (1 - v) ** 2 * h + 2 * v * (1 - v) * m + v * v * P; hal = np.zeros((H, W), f32); lin(hal, Q, 1., 9); hal = cv2.GaussianBlur(hal, (0, 0), 3); D *= 1 - .75 * hal; F = np.zeros((H, W), f32); lin(F, Q, 1., 3); np.maximum(D, F * 2.1, out=D)
        c, n = math.cos(gi), math.sin(gi); R = lambda q: np.asarray(q, float) @ np.array([[c, n], [-n, c]]) * k + P; a, b, d, e = (0, -118), (84 * (1 + vib), -26), (0, 104), (-84 * (1 - vib), -26)
        # cola: cinta y lazos
        u = np.linspace(0, 1, 46); L_ = 330; tx = (46 - 40 * al) * u + (18 + 34 * u) * np.sin(TAU * (1.35 * u - 4 * ph)) * u ** .6; ty = 104 + L_ * u * (1 - .10 * al); q = np.stack([tx, ty], 1); q = R(q); lin(F, q, 1., 3); np.maximum(D, F * 1.7, out=D); KK = np.zeros((H, W), f32); sh = np.zeros((H, W), f32)
        for j in range(5):
            i = 8 + 9 * j; z = q[min(i, 45)]; dr = q[min(i + 1, 45)] - q[i - 1]; dr = dr / (np.hypot(*dr) + 1e-6); no = np.array([-dr[1], dr[0]]); l = (27 - 2.6 * j) * k * (1 + .12 * math.sin(TAU * (9 * ph + j * .3)))
            for sg in (-1, 1): pol(KK, [z, z + no * sg * l - dr * l * .42, z + no * sg * l * .92 + dr * l * .46], 1.)
        pol(KK, R([a, b, d, e]), 1.); pol(sh, R([a, (0, -26), d, e]), .30); pol(sh, R([(-84, -26), (0, -26), d]), .18); D *= 1 - KK; tex = 1 + .10 * s.nf; C += (KK * (1.12 + sh) * tex)[..., None] * s.rojo; G = np.zeros((H, W), f32); lin(G, R([a, d]), 1., 3); lin(G, R([e, (0, -36 - 9 * vib * 20), b]), 1., 3); lin(G, R([a, b, d, e, a]), .7, 2)
        for x, y, r in ((-26, -48, 8), (26, -48, 8)): X = R([(x, y)])[0]; cv2.circle(G, tuple(int(o * 16) for o in X), int(r * k * 16), .85, -1, cv2.LINE_AA, 4)                 # dos ojos pintados, como las cometas de papel
        D += G * 1.7 * KK
        # dos siluetas en la puerta: una sujeta el hilo, la otra mira
        h = h + [0, 0]; F = np.zeros((H, W), f32); mv = 1.5 * w(2, .2)
        for x, y, g, br in ((h[0] - 19, h[1] + 76, 1.42, 1), (h[0] + 23, h[1] + 79, 1.28, 0)):
            b_ = np.array([x, y]); f = lambda q: np.asarray(q, float) * g + b_ + np.array([[mv * -.02 * v[1], 0] for v in np.asarray(q, float)]); X = f([(2, -48)])[0]; pol(F, f([(-11, 0), (-10, -12), (-7, -27), (-7, -37), (-2, -42), (4, -41), (7, -36), (8, -24), (11, -10), (13, 0)]), 1.); cv2.circle(F, tuple(int(o * 16) for o in X), int(5.6 * g * 16), 1., -1, cv2.LINE_AA, 4)
            if br: lin(F, [f([(4, -36)])[0], f([(12, -38)])[0], h], 1., 6)
            else: X = f([(-3, -52)])[0]; cv2.circle(F, tuple(int(o * 16) for o in X), int(3.2 * g * 16), 1., -1, cv2.LINE_AA, 4); lin(F, [f([(-4, -34)])[0], f([(-14, -30)])[0], f([(-20, -34)])[0]], 1., 5)
        ha = cv2.GaussianBlur(F, (0, 0), 4); D *= 1 - np.clip(ha * 1.3, 0, .9); np.maximum(D, F * 2.2, out=D)

    def grullas(s, D, t, ph):
        a, b = LN.GRULLAS; u = (t - a) / (b - a)
        if not 0 < u < 1: return
        for i in range(6):
            v = u * 1.75 - .135 * i; x = -120 + 1330 * v; y = 1110 - 190 * v + [0, -74, 52, -30, 96, 20][i] + 9 * math.sin(TAU * (t * .5 + i * .3)); k = [1.42, 1.22, 1.3, 1.12, 1.18, 1.04][i]; f = math.sin(TAU * (t * 1.1 + .17 * i)) * .62 + .30; g = .13
            if not -130 < x < W + 130: continue
            R = lambda q: np.asarray(q, float) @ np.array([[math.cos(g), math.sin(g)], [-math.sin(g), math.cos(g)]]) * k + [x, y]; B, N_ = np.zeros((H, W), f32), np.zeros((H, W), f32)
            for sg in (-1, 1):                                                       # ala lejana (gris) y cercana (papel), con las remeras negras
                e = f * (74 if sg > 0 else 66); o = 0 if sg > 0 else 11; ala = [(15 + o, -4), (17 + o, -e * .45 - 3), (9 + o, -e * .95), (-3 + o, -e * 1.32), (-15 + o, -e * 1.30), (-27 + o, -e * 1.02), (-29 + o, -e * .62 + 4), (-22 + o, -e * .25 + 4), (-15 + o, 3)]; pol(B, R(ala), 1.); pol(N_, R(ala), 0. if sg > 0 else .16)
                for z in range(6): u_ = z / 5; pu = np.array([-5 + o - 27 * u_ - 5, -e * (1.46 - .56 * u_)]); q_ = np.array([2 + o - 17 * u_, -e * (.95 - .34 * u_)]); pol(N_, R([q_ + [3.4, 0], (pu + q_) / 2 + [2.6, 0], pu, (pu + q_) / 2 - [2.6, 0], q_ - [3.0, 0]]), 1. if sg > 0 else .8)
                lin(N_, R(ala[:4]), .75, 2); lin(N_, R(ala[5:]), .4, 2)
            CU_ = [(26, -5), (12, -8), (-12, -5), (-34, 4), (-12, 8), (12, 7), (22, 2), (26, -5)]; pol(B, R(CU_), 1.); pol(N_, R([(-14, -3), (-40, 6), (-14, 6)]), .9); lin(N_, R(CU_[3:]), .75, 2); lin(B, R([(22, -3), (44, -9), (64, -7)]), 1., 5 * k); lin(N_, R([(24, -5), (45, -11), (66, -8)]), .7, 2); lin(N_, R([(24, 0), (44, -6), (64, -6)]), .95, 2); lin(N_, R([(64, -7), (80, -4)]), 1., 2); lin(N_, R([(-26, 3), (-66, 9)]), .95, 2); lin(N_, R([(-28, 4), (12, 8), (26, -3)]), .5, 2)
            D *= 1 - .97 * B; np.maximum(D, N_ * 1.75, out=D)


if __name__ == '__main__': main(Film)
