#!/usr/bin/env python3
"""Alquimia 35 · raíces — Watercolor Brush, 12 s, loop. Todo en absorbancia: color = papel · exp(−A)."""
from comun import *
from acuarela import pig, noise
import linea as LN, placas as PL
M = PL.M; BX, BY = PL.BX, PL.BY
def sv(a, b, x): u = np.clip((x - a) / (b - a), 0, 1); return u * u * (3 - 2 * u)


class Film:
    def __init__(s):
        fn = os.path.join(BUILD, 'placas.npz')
        if not os.path.exists(fn) or os.path.getmtime(fn) < os.path.getmtime(os.path.join(HERE, 'placas.py')): PL.pintar(fn)
        s.L = {k: v.astype(f32) for k, v in np.load(fn).items()}; g = 'CormorantGaramond-VF.ttf'; s.txt = Texto((fuente(g, TIP['gancho_px'], 700), fuente(g, TIP['frase_px'], 700), fuente('CormorantGaramond-Italic-VF.ttf', TIP['firma_px'], 700)), x=80, y=236, salto=.96, sep=42, espacio=7)
        yy, xx = np.mgrid[0:H, 0:W].astype(f32); s.xx, s.yy = xx, yy; s.nz = noise(H, W, 70, 77, 3); s.nf = noise(H, W, 9, 78, 2); s.borr = (.62 * yy / H + .38 * xx / W) + .045 * s.nz + .008 * s.nf; s.rad = np.hypot((xx - BX) / 1.05, (yy - BY)) / 760 + .10 * s.nz + .012 * s.nf
        gy, gx = np.mgrid[0:s.L['arbol'].shape[0], 0:s.L['arbol'].shape[1]].astype(f32); s.gx, s.gy = gx, gy; s.alt = np.clip((BY - 60 - (gy + 700)) / 400, 0, 1) ** 1.3

    @staticmethod
    def nace(tb, u, w=.05):
        """Cuánto está pintado cada punto y el borde húmedo que lleva el pincel."""
        d = (u - tb) / w; m = np.clip(d, 0, 1); return m, np.exp(-((d - .7) / .7) ** 2) * (d > -.2) * (tb < 5)

    def corr(s, a, x):
        """Ventana de W px de una lámina con margen, corrida x píxeles."""
        o = (a.shape[1] - W) / 2 + x; i = int(math.floor(o)); f = o - i; return a[:, i:i + W] * (1 - f) + a[:, i + 1:i + W + 1] * f

    def frame(s, ph):
        t = ph * T; L = s.L; w = lambda k, p=0.: math.sin(TAU * (k * ph + p)); cam = 14 * w(1); lin = lambda ab: (t - ab[0]) / (ab[1] - ab[0])
        e = lin(LN.AGUADA) * 1.22 - .11; E = np.clip((e - s.borr) / .035, 0, 1); rim = np.exp(-((e - s.borr + .004) / .012) ** 2) * (0 < lin(LN.AGUADA) < 1); oro = float(sv(6.0, 10.5, t)) if t > 3 else float(1 - sv(1.4, 2.6, t))
        A = np.zeros((H, W, 3), f32)
        def capa(n, ab, x, y0=0, gan=1., extra=None):
            nonlocal A
            a, c = s.corr(L[n], x), s.corr(L[n + '_c'], x); h = a.shape[0]; m, b = s.nace(s.corr(L[n + '_t'], x), lin(ab) * 1.06); q = E[y0:y0 + h]; m = 1 - q + q * m; b = q * b * (0 < lin(ab) < 1.05); A[y0:y0 + h] = A[y0:y0 + h] * (1 - (c * m)[..., None]) + a * (m * gan + b * .35)[..., None]
        capa('cielo', LN.CIELO, cam * .1)
        # la luz cambia: mañana fría → tarde dorada
        g = np.clip(A[:1440, :, 0:1], 0, None) * 0 + (np.exp(-((s.yy[:1440] - 1100) / 330) ** 2) * oro * .42)[..., None] * pig('#ffb878'); vis = 1 - E + E * np.clip(lin(LN.CIELO) * 1.3 - s.yy / 1440, 0, 1) if t > LN.CIELO[0] else 1 - E; A[:1440] += g * vis[:1440, :, None]
        nb = L['nubes']; x = 300 + 110 * w(1, .1); i = int(x); f = x - i; n = nb[:, i:i + W] * (1 - f) + nb[:, i + 1:i + W + 1] * f; A[:900] *= (1 - .55 * n)[..., None]
        capa('loma0', LN.LOMAS, cam * .25)
        # pájaros, detrás del árbol
        a, b = LN.PAJAROS; u = (t - a) / (b - a)
        if 0 < u < 1:
            D = np.zeros((H, W), f32)
            for i in range(5):
                v = u * 1.25 - .06 * i; x = -80 + 1240 * v; y = 905 + 50 * math.sin(v * 5 + i) - 90 * v + [0, 36, -28, 62, 20][i]; k = [1., .85, .8, .7, .75][i] * 1.25; al = math.sin(TAU * (t * 2.6 + .21 * i)); 
                for sg in (-1, 1): p = np.array([(0, -2), (sg * 13, -12 * al - 5), (sg * 32, -19 * al + 4), (sg * 15, -7 * al + 4), (0, 6)]) * k + [x, y]; cv2.fillPoly(D, [np.round(p * 16).astype(np.int32)], .9, cv2.LINE_AA, 4)
                p = np.array([(-16, 2), (-4, -4), (12, -4), (20, 0), (10, 5), (-6, 5)]) * k + [x, y]; cv2.fillPoly(D, [np.round(p * 16).astype(np.int32)], 1., cv2.LINE_AA, 4)
            A += D[..., None] * (.75 + .25 * s.nf[..., None]) * pig('#3f4d6b')
        capa('loma1', LN.LOMAS, cam * .45)
        # suelo: prado cerrado que se aclara desde el tronco
        x = cam * .8; pa, pc, ca = s.corr(L['prado'], x), s.corr(L['prado_c'], x), s.corr(L['corte'], x); ab = float(lin(LN.TIERRA)); fr = ab * 1.5 - .1; op = np.clip((fr - s.rad) / .16, 0, 1); br = np.exp(-((fr - s.rad) / .035) ** 2) * (0 < ab < 1.1); ab_ = 1 - E + E * op; m, bb = s.nace(s.corr(L['prado_t'], x), lin(LN.PRADO) * 1.06); m = 1 - E + E * m
        A = A * (1 - (pc * m)[..., None]) + (pa * (1 - ab_)[..., None] + ca * ab_[..., None]) * (m + E * bb * .3 * (0 < lin(LN.PRADO) < 1.05))[..., None]; bajo = np.clip((s.yy - PL.suelo(s.xx[0] + x)[None] - 6) / 20, 0, 1); A += (br * E * bajo * .30)[..., None] * pig('#8fa35a')
        # raíces y savia
        tb = s.corr(L['raiz_t'], x) if False else L['raiz_t'][:, M + int(round(x)):M + int(round(x)) + W]; ra, rc = s.corr(L['raiz'], x), s.corr(L['raiz_c'], x); m, b = s.nace(tb, float(lin(LN.RAICES)) * 1.05, .035); m = 1 - E + E * m; b = b * E * (0 < lin(LN.RAICES) < 1.05); A = A * (1 - (rc * m)[..., None]) + ra * (m + b * .15)[..., None]
        sa = lin(LN.SAVIA); lz = np.zeros((H, W), f32)
        if -.1 < sa < 1.2: lz = np.exp(-(((1 - tb) - (sa * 2.0 - .1)) / .09) ** 2) * rc * m * (tb < 5) * np.clip((tb - .02) / .16, .25, 1)
        quieta = .30 + .12 * w(2, .1); 
        # árbol y flores, con viento
        ta, tc = L['arbol'], L['arbol_c']; m, b = s.nace(L['arbol_t'], lin(LN.ARBOL) * 1.05, .04); m2, b2 = s.nace(L['flor_t'], lin(LN.FLORES) * 1.02, .06); q = np.pad(E[700:1460], ((0, 0), (M, M)), mode='edge'); m = 1 - q + q * m; m2 = 1 - q + q * m2
        a = ta * (m + q * b * .35 * (0 < lin(LN.ARBOL) < 1.05))[..., None]; c = tc * m; fc = L['flor_c'] * m2; a = a * (1 - fc[..., None]) + L['flor'] * m2[..., None]; c = np.maximum(c, fc); vi = .65 + .35 * w(2, .3)
        dx = s.alt * (7 * w(2) + 5 * vi * np.sin(TAU * (4 * ph - s.gx / 520)) + 3.0 * np.sin(TAU * (9 * ph + s.gx / 130 + s.gy / 170))); dy = s.alt * 2.6 * np.sin(TAU * (7 * ph + s.gx / 150 - s.gy / 200)); mx, my = (s.gx - dx)[:, M:M + W] + x, (s.gy - dy)[:, M:M + W]; q4 = cv2.remap(np.dstack([a, c]), mx, my, cv2.INTER_LINEAR); A[700:1460] = A[700:1460] * (1 - q4[..., 3:]) + q4[..., :3]
        # hojas y pétalos al viento
        r = np.random.default_rng(12); D = np.zeros((H, W, 3), f32); K = np.zeros((H, W), f32)
        for i in range(44):
            pt = i % 3 == 0; p0 = r.random(); k = 1; u = (ph * k + p0) % 1; tt_ = ((u - 0) * T); x0 = r.uniform(120, 900); y0 = r.uniform(840, 1180); X = x0 + 700 * u * r.uniform(.6, 1.2) - 60; Y = y0 + (PL.suelo(X) + 10 - y0) * u ** 1.5 - 60 * math.sin(math.pi * u) + 16 * math.sin(TAU * (3 * u + p0)); al = min(1, u * 8, (1 - u) * 10); an = TAU * (4 * u + p0); l = r.uniform(7, 12); col = pig(['#e97f9b', '#6c9a48', '#c9a545'][0 if pt else 1 + i % 2]); 
            if not (0 < X < W) or Y > H: continue
            al *= float(1 - E[int(Y), int(X)]) if t < 5.2 else 1.
            if t >= 5.2: al *= float(sv(5.2, 6.4, t)) 
            if al < .03: continue
            c_, n_ = math.cos(an), math.sin(an); p = np.array([(-l, 0), (-l * .2, -l * .42 * abs(math.cos(an * .7)) - 1), (l, 0), (-l * .1, l * .42 * abs(math.cos(an * .7)) + 1)]); p = p @ np.array([[c_, n_], [-n_, c_]]) + [X, Y]; P_ = [np.round(p * 16).astype(np.int32)]; cv2.fillPoly(D, P_, tuple(float(v * al * .95) for v in col), cv2.LINE_AA, 4); cv2.fillPoly(K, P_, float(al * .8), cv2.LINE_AA, 4)
        A = A * (1 - K[..., None]) + D
        z = cam * 1.9; ce = 1 - E + E * float(sv(4.3, 5.6, t)); A = A * (1 - (s.corr(L['cerca_c'], z) * ce)[..., None]) + s.corr(L['cerca'], z) * ce[..., None]
        # aguada: papel que avanza, con el pigmento empujado en el borde
        A += (rim * .42 * (1 + .5 * s.nf))[..., None] * pig('#8d9fb0') * (1 - np.clip(s.txt.halo * 2.2, 0, 1))[..., None]
        img = L['papel'] * np.exp(-np.maximum(A, 0) * (1 + .13 * np.clip(L['diente'], -2, 2))[..., None]); img = img * (1 + (np.array((1.02, .985, .93), f32) - 1) * oro)
        h = cv2.resize(cv2.GaussianBlur(cv2.resize(lz, (W // 4, H // 4), interpolation=cv2.INTER_AREA), (0, 0), 5), (W, H)); img = img + (hx('#ffd97a') - img) * np.clip(lz * .70 + h * .45, 0, .8)[..., None]
        s.txt.put(img, hx(COL['texto']) * (1 - .25 * oro) + hx('#3a1d12') * .25 * oro, hx(COL['halo']), .93, hx(COL['acento'])); return img, s.txt.contrast(img, True)


if __name__ == '__main__': main(Film)
