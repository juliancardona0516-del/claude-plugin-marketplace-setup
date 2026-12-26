#!/usr/bin/env python3
"""Alquimia · «Respira 2027» — Watercolor Brush nocturno, 34 s (1020 cuadros), loop. φ = (n mod (N−1)) / (N−1).
Uso:  python placas.py && python render.py [--stills 0 60 …] [--jobs 4]"""
import argparse, hashlib, json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, minimum_filter, maximum_filter
from acuarela import *
import kitsu as K, linea as LN, placas as PL

HERE = os.path.dirname(os.path.abspath(__file__)); BUILD = os.path.join(HERE, 'build'); CFG = LN.CFG; TIP = CFG['tipografia']; COL = CFG['colores']
W, H, FPS, T = CFG['ANCHO'], CFG['ALTO'], CFG['FPS'], LN.T; N = int(round(T * FPS)); TAU = 2 * math.pi; M = PL.M
SAFE = (0, 230, 918, 1536); CREAM, ACC = hx(COL['claro']), hx(COL['acento']); FADE = .30
KX, KY, KR = 428, 1420, 100; CX, CY = 432, 1218; R0, R1 = 280, 372                        # Kitsu; centro y radios del círculo de respiración
FX, FB = PL.FAROL[0], PL.FAROL[1] - 34                                                      # base de la llama
S = LN.ss; osc = lambda k, t, p=0.: math.sin(TAU * k * t / T + p)
def lum(c): c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4); return .2126 * c[..., 0] + .7152 * c[..., 1] + .0722 * c[..., 2]
def fuente(px, w, it=False): F = ImageFont.truetype(os.path.join(HERE, 'fonts', 'CormorantGaramond-%sVF.ttf' % ('Italic-' if it else '')), px); F.set_variation_by_axes([w]); return F


class Texto:
    """Un letrero por fase, centrado en la zona segura (x = 470)."""
    def __init__(s):
        s.f = []
        for f in CFG['FASES']:
            if not f.get('texto'): s.f.append(None); continue
            im = Image.new('L', (W, H), 0); d = ImageDraw.Draw(im); ac = Image.new('L', (W, H), 0); da = ImageDraw.Draw(ac); items = []; cx = 470; y = 262
            if f.get('rotulo'):
                F = fuente(TIP['rotulo_px'], 600); sp = 15; g = f['rotulo']; w = sum(d.textlength(c, font=F) + sp for c in g) - sp; x = cx - w / 2; x0 = x
                for c in g: d.text((x, y), c, font=F, fill=255, anchor='ls'); x += d.textlength(c, font=F) + sp
                y0 = 262 + 48
                im.paste(0, (0, 0, W, H)); x = x0
                for c in g: d.text((x, y0), c, font=F, fill=255, anchor='ls'); x += d.textlength(c, font=F) + sp
                items.append(((x0, y0 - 50, x - sp, y0 + 2), f['rotulo'])); d.line([(cx - 62, y0 + 34), (cx + 62, y0 + 34)], fill=255, width=3); y = y0 + 150
            else: y = 345
            px = TIP['sosten_px'] if f['tipo'] == 'sosten' else TIP['frase_px']; F = fuente(px, 700, f['tipo'] == 'sosten'); y += 90 if f['tipo'] == 'sosten' else 0
            for ln in [q.strip() for q in f['texto'].split('|')]:
                w = d.textlength(ln, font=F, features=['lnum']); x = cx - w / 2; d.text((x, y), ln, font=F, features=['lnum'], fill=255, anchor='ls'); items.append((d.textbbox((x, y), ln, font=F, features=['lnum'], anchor='ls'), f'«{ln}»'))
                k = f.get('clave')
                if k and k in ln: da.text((x + d.textlength(ln[:ln.index(k)], font=F, features=['lnum']), y), k, font=F, features=['lnum'], fill=255, anchor='ls')
                y += int(px * .98)
            if f.get('firma'):
                F = fuente(TIP['firma_px'], 600, True); w = d.textlength(CFG['AUTOR'], font=F); y -= 14; d.text((cx - w / 2, y), CFG['AUTOR'], font=F, fill=255, anchor='ls'); items.append((d.textbbox((cx - w / 2, y), CFG['AUTOR'], font=F, anchor='ls'), 'firma'))
            m = np.asarray(im, f32) / 255; a = np.asarray(ac, f32) / 255; halo = np.clip(gaussian_filter(m, 34) * 1.6 + gaussian_filter(m, 9) * .7, 0, 1)
            zona = np.clip(gaussian_filter(maximum_filter(m[::4, ::4], 15), 5) * 1.25, 0, 1); zona = np.asarray(Image.fromarray(zona).resize((W, H), Image.BICUBIC), f32).clip(0, 1)      # donde no entra ninguna luz
            s.f.append(dict(m=m, a=a, halo=halo, zona=zona, items=items))

    def validate(s):
        e = [f'{k} < 64 px' for k, v in TIP.items() if v < 64]
        for q, f in zip(s.f, CFG['FASES']):
            if not q: continue
            if len(f['texto'].replace('|', ' ').split()) > 20: e.append('más de 20 palabras')
            for (a, b, c, d), nm in q['items']:
                if a < 60 or b < SAFE[1] or c > SAFE[2] - 10 or d > CY - R1 - 12: e.append(f'{nm} fuera de la zona segura o sobre el círculo: {[round(v) for v in (a, b, c, d)]}')
        return e

    def alfa(s, t):
        """(letrero, opacidad). El primero está completo en el cuadro 0; por eso vuelve a entrar justo antes del final."""
        if t > T - .62: return s.f[0], S(T - .62, T - .06, t)
        for q, f in zip(s.f, CFG['FASES']):
            if f['ini'] <= t < f['fin']:
                if not q: return None, 0.
                return q, (1. if f['ini'] == 0 else S(f['ini'], f['ini'] + FADE, t)) * (1 - S(f['fin'] - FADE, f['fin'], t))
        return None, 0.

    def contrast(s, q, img):
        L = lum(img); worst = (99., '')
        for bb, nm in q['items']:
            x0, y0, x1, y1 = (int(round(v)) for v in bb); x0, y0, x1, y1 = max(x0 - 8, 0), y0 - 8, min(x1 + 8, W), y1 + 8
            t = q['m'][y0:y1, x0:x1]; core = minimum_filter(t, 3) > .95
            if core.sum() < 200: core = t > .9
            bg = (maximum_filter(t, 7) < .02) & (maximum_filter(t, 13) > .02); l = L[y0:y1, x0:x1]
            worst = min(worst, (float((np.percentile(l[core], 2) + .05) / (np.percentile(l[bg], 98) + .05)), nm))
        return worst


def crop(P, off, wrap=False):
    """Ventana de W px con desplazamiento subpíxel."""
    i = int(math.floor(off)); f = off - i; w = P.shape[1]; idx = np.arange(i, i + W + 1); idx = idx % w if wrap else np.clip(idx, 0, w - 1)
    a = P[:, idx].astype(f32); return a[:, :W] * (1 - f) + a[:, 1:] * f


def patch(img, x, y, rx, ry):
    x0, y0, x1, y1 = max(int(x - rx), 0), max(int(y - ry), 0), min(int(x + rx) + 1, W), min(int(y + ry) + 1, H)
    if x1 <= x0 or y1 <= y0: return None
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(f32); return np.s_[y0:y1, x0:x1], xx - x, yy - y


def luzp(img, sl, c, a): img[sl] = 1 - (1 - img[sl]) * (1 - np.clip(a, 0, 1)[..., None] * c)          # suma en pantalla


class Film:
    def __init__(s):
        z = np.load(os.path.join(BUILD, 'placas.npz')); s.P = {k: z[k] for k in z.files}; s.paper = s.P['papel'].astype(f32); s.tooth = s.P['diente'].astype(f32); s.txt = Texto()
        rng = np.random.default_rng(2027); yy, xx = np.mgrid[0:H, 0:W].astype(f32); s.xx, s.yy = xx, yy; s.r = np.hypot(xx - CX, yy - CY); s.qx, s.qy = xx[2::4, 2::4], yy[2::4, 2::4]
        an = np.arctan2(yy - CY, xx - CX); s.wob = (2.6 * np.sin(5 * an + 1) + 1.8 * np.sin(11 * an) + 1.2 * np.sin(17 * an + 2)).astype(f32)
        s.star = [s.campo(rng, 95, False) for _ in range(5)]; s.mas = [s.campo(rng, 165, True) for _ in range(8)]; s.ph = rng.uniform(0, TAU, 13); s.kt = rng.integers(9, 26, 13)
        s.chis = []
        for e, (a, b) in enumerate(LN.EXH):
            for i in range(30 if e == 0 else 38):
                u = i / (29 if e == 0 else 37); te = a + .35 + (4.0 if e == 0 else 4.1) * u ** 1.1 + rng.uniform(-.06, .06)
                fin = b + .25 + 1.35 * rng.uniform(.0, 1) if e == 0 else min(te + rng.uniform(2.3, 3.0), b + .1)
                lado = rng.uniform(); X = 540 + 470 * (2 * lado - 1); Y = rng.uniform(150, 830) if e == 0 else rng.uniform(110, 860)
                s.chis.append(dict(e=e, te=te, fin=fin, X=X, Y=Y, p=rng.uniform(0, TAU), k=rng.uniform(.5, .9), am=rng.uniform(10, 26), z=rng.uniform(.55, 1.25), tono=rng.uniform()))
        s.mot = [(rng.uniform(60, 1020), rng.uniform(1330, 1660), int(rng.integers(1, 4)), int(rng.integers(5, 13)), rng.uniform(0, TAU), rng.uniform(.6, 1.2)) for _ in range(16)]

    @staticmethod
    def campo(rng, n, nueva):
        """Placa de estrellas: puntos de papel reservado, algunos con destello en cruz."""
        hh = 1180; a = np.zeros((hh, W + 2 * M, 3), f32); tin = [hx('#fff6e0'), hx('#dfe8ff'), hx('#ffe6b8'), hx('#e6dcff')]
        for i in range(n):
            x, y = rng.uniform(6, W + 2 * M - 6), hh * rng.uniform(.01, 1) ** 1.25; r = rng.choice([.8, 1.1, 1.5, 2.1], p=[.42, .33, .18, .07]) * (1.12 if nueva else 1); b = rng.uniform(.4, 1) * (1 - .55 * ss(700, 1180, y)); c = tin[rng.integers(4)]
            R = int(r * 11) + 3; X, Y = int(x), int(y); x0, y0, x1, y1 = max(X - R, 0), max(Y - R, 0), min(X + R + 1, W + 2 * M), min(Y + R + 1, hh); v, u = np.mgrid[y0:y1, x0:x1].astype(f32); u -= x; v -= y; d2 = u * u + v * v
            g = np.exp(-d2 / (2 * r * r)) + .13 * np.exp(-d2 / (2 * (r * 3.6) ** 2))
            if r > 1.4: g += .32 * (np.exp(-np.abs(u) / (r * 2.6) - (v / .8) ** 2) + np.exp(-np.abs(v) / (r * 2.6) - (u / .8) ** 2))
            a[y0:y1, x0:x1] = np.maximum(a[y0:y1, x0:x1], np.clip(g * b, 0, 1)[..., None] * c)
        return a.astype(np.float16)

    def kitsu(s, t, st):
        sh = Sheet(560, 620, 2.0, KX - 310, KY - 560, 11); f = K.Fig(sh, KX, KY, KR, light=(1., .35), seed=11); m = LN.mira(t)
        oreja = .3 + .25 * m + .5 * max(1 - abs(t - 2.9) / .16, 0) + .5 * max(1 - abs(t - 16.1) / .16, 0)
        x = [q for q in s.chis if q['te'] < t < q['fin']]; gx = .55 + .35 * osc(3, t)
        tip = K.respira(f, t, aire=st['aire'], head=.03 + .15 * m + .012 * osc(5, t), wag=.55 * osc(9, t), face=dict(eyes='normal', ear=oreja, gaze=(gx, .25 + 1.1 * m), blink=LN.parpado(t)))
        return sh, tip

    def frame(s, n):
        n = n % (N - 1); t = n * T / (N - 1); P = s.P; ll, tb = LN.llama(t), LN.temblor(t); st = dict(aire=LN.aire(t)); E = LN.estrellas(t, .5)
        q, al = s.txt.alfa(t); hal = q['halo'] * al if q else np.zeros((H, W), f32)
        fl = 1 + tb * (.026 * osc(71, t) + .016 * osc(113, t, 1) + .016 * osc(47, t, 2)); nivel = (.42 + .95 * ll) * fl
        # ── capas de acuarela, de atrás adelante ──
        A = np.zeros((H, W, 3), f32); vis = np.ones((H, W), f32); luz = np.zeros((H, W), f32); pan = 11 * osc(1, t)
        def over(c, y0):
            h = min(c.shape[0], H - y0); c = c[:h]; k = 1 - c[..., 3]; sl = np.s_[y0:y0 + h]; A[sl] = A[sl] * k[..., None] + c[..., :3]; vis[sl] *= k; luz[sl] = luz[sl] * k + c[..., 4]
        c = crop(P['cielo'], M + pan * .15); A[:1500] = c[..., :3]; A[1500:] = c[-1:, :, :3]
        over(crop(P['lejos'], M + pan * .35), int(P['lejos_pos'])); over(crop(P['medio'], M + pan * .6), int(P['medio_pos']))
        wn = P['bruma'].shape[1]; over(crop(P['bruma'], wn * t / T, True), int(P['bruma_pos'])); over(crop(P['cerca'], M + pan), int(P['cerca_pos'])); over(crop(P['mar'], -wn * t / T, True), int(P['mar_pos']))
        lej = vis.copy(); over(P['cima'].astype(f32), int(P['cima_pos'])); lejos = luz * (lej > 0); fx0, fy0 = P['farol_pos']; fa = P['farol'].astype(f32)
        sh, tip = s.kitsu(t, st); k = int(sh.k); ka, kc = down(sh.A, k), down(sh.cov, k); kx, ky = int(sh.ox), int(sh.oy); hh, ww = kc.shape
        # sombras en el suelo: Kitsu a la izquierda del farol
        d2 = ((s.xx - KX + 105) / 235) ** 2 + ((s.yy - 1446) / 20) ** 2; A += (np.exp(-d2) * (.55 + .35 * ll) * (1 - vis) * (s.yy > 1405))[..., None] * pig('#2a2450')
        sl = np.s_[ky:ky + hh, kx:kx + ww]; A[sl] = A[sl] * (1 - kc[..., None]) + ka; covk = np.zeros((H, W), f32); covk[sl] = kc; vis *= 1 - covk; luz *= 1 - covk; luz += covk * .8
        sl = np.s_[fy0:fy0 + fa.shape[0], fx0:fx0 + fa.shape[1]]; A[sl] = A[sl] * (1 - fa[..., 3:4]) + fa[..., :3]; vis[sl] *= 1 - fa[..., 3]; pap = fa[..., 4]
        h = P['delante'].shape[0]; y0 = int(P['delante_pos']); v = 1 - np.arange(h) / h; ctr = P['delante']; sway = 15 * osc(4, t) + 6 * osc(9, t, 1); off = M + pan * 2 + sway * v ** 1.6; idx = np.arange(W)[None] + off[:, None]; i0 = np.clip(np.floor(idx).astype(int), 0, ctr.shape[1] - 2); fr = (idx - np.floor(idx)).astype(f32)[..., None]; rr = np.arange(h)[:, None]
        over(ctr[rr, i0].astype(f32) * (1 - fr) + ctr[rr, i0 + 1].astype(f32) * fr, y0)
        # ── luz: noche azul + farol + llama de la cola, a un cuarto de resolución ──
        fy = FB - 72 - 26 * ll; d2 = (s.qx - FX) ** 2 + ((s.qy - fy) * 1.1) ** 2; warm = hx('#ffa04c'); amb = np.array([.52, .58, .84], f32) * (1 + .10 * E)
        L = np.ones_like(s.qx)[..., None] * amb + ((np.exp(-d2 / (2 * 150 ** 2)) * .95 + np.exp(-d2 / (2 * (330 + 120 * ll) ** 2)) * (.56 + .22 * ll)) * nivel)[..., None] * warm * 1.0
        tf = 1 + .06 * osc(61, t) + .04 * osc(97, t, 1); d2t = (s.qx - tip[0]) ** 2 + (s.qy - tip[1]) ** 2; L += (np.exp(-d2t / (2 * 130 ** 2)) * .60 * tf)[..., None] * warm
        halo = (np.exp(-d2 / (2 * (95 + 50 * ll) ** 2)) * .30 * nivel + np.exp(-d2 / (2 * (300 + 160 * ll) ** 2)) * .10 * nivel + np.exp(-d2t / (2 * 52 ** 2)) * .26 * tf)[..., None] * hx('#ffb060')
        up = lambda a: np.stack([np.asarray(Image.fromarray(a[..., i]).resize((W, H), Image.BICUBIC), f32) for i in range(3)], 2)
        leja = np.exp(-(((s.xx - FX) / 900) ** 2 + ((s.yy - 1360) / 400) ** 2)); LL = up(L) + (luz * leja * (.10 + 1.15 * ll) * fl * (1 - .75 * covk))[..., None] * hx('#ff8a3a')
        img = s.paper * np.exp(-A) * LL; mx = img.max(2); img *= (np.where(mx > .62, .62 + .33 * (1 - np.exp(-(mx - .62) / .33)), mx) / np.maximum(mx, 1e-4))[..., None]   # hombro suave que conserva el tono
        # ── estrellas ──
        ate = 1 - .93 * np.clip(hal * 1.5, 0, 1); libre = 1 - .985 * q['zona'] * min(al * 2.5, 1) if q else np.ones((H, W), f32); g = np.zeros((1180, W, 3), f32); x = M + pan * .15; i0 = int(math.floor(x)); f = x - i0
        def suma(p, b):
            if b > .004: g[:] += (p[:, i0:i0 + W].astype(f32) * (1 - f) + p[:, i0 + 1:i0 + W + 1].astype(f32) * f) * b
        for i, p in enumerate(s.star): suma(p, .74 + .26 * osc(s.kt[i], t, s.ph[i]))
        for i, p in enumerate(s.mas): suma(p, LN.estrellas(t, i / 8) * (.80 + .20 * osc(s.kt[i + 5], t, s.ph[i + 5])))
        img[:1180] = 1 - (1 - img[:1180]) * (1 - np.clip(g * (vis[:1180] * ate[:1180])[..., None], 0, 1)); img = 1 - (1 - img) * (1 - np.clip(up(halo), 0, .85) * (1 - .6 * covk[..., None]) * (1 - .8 * np.clip(hal * 1.4, 0, 1))[..., None])
        # ── círculo de respiración: detrás de Kitsu, delante del paisaje ──
        a = st['aire']; r = s.r - (R0 + (R1 - R0) * a) - s.wob * .45; col = hx('#cfe0ff') * (1 - a) + hx('#ffdf9e') * a; tx = np.clip(1 + .30 * s.tooth, .4, 1.6)
        ring = (.46 + .14 * a) * np.exp(-(r / 4.2) ** 2) * tx + (.17 + .07 * a) * np.exp(-(r / 24) ** 2) + (.05 + .07 * a) * np.exp(-np.maximum(-r, 0) / 85) * (r < 0) * np.exp(-np.maximum(r, 0)); ring *= (1 - covk) * (1 - .55 * np.exp(-((s.xx - FX) / 80) ** 2 - ((s.yy - 1320) / 120) ** 2))
        img = 1 - (1 - img) * (1 - np.clip(ring, 0, 1)[..., None] * col)
        # ── farol: papel encendido y llama ──
        yy, xx = np.mgrid[0:fa.shape[0], 0:fa.shape[1]].astype(f32); xx += fx0; yy += fy0; g = np.exp(-((xx - FX) / 62) ** 2 - ((yy - (FB - 45 - 40 * ll)) / (62 + 42 * ll)) ** 2); sl = np.s_[fy0:fy0 + fa.shape[0], fx0:fx0 + fa.shape[1]]
        img[sl] = 1 - (1 - img[sl]) * (1 - np.clip(pap * (.16 + .22 * ll + g * (.46 + .20 * ll)) * fl, 0, 1)[..., None] * hx('#ffc06a')); s.llama(img, FX, FB, ll, tb, t)
        q2 = patch(img, tip[0], tip[1], 60, 80); luzp(img, q2[0], hx('#ffcf70'), .55 * tf * np.exp(-(q2[1] ** 2 + q2[2] ** 2) / (2 * 17 ** 2)))
        # ── chispas que suben como farolitos ──
        for c in s.chis: s.farolito(img, c, t, libre)
        for x, y, kx_, kb, p, z in s.mot:
            b = max(osc(kb, t, p), 0) ** 2 * .75; q2 = patch(img, x + 34 * osc(kx_, t, p), y + 16 * osc(kx_ + 1, t, p * 2), 14, 14)
            if b > .02 and q2: luzp(img, q2[0], hx('#ffe39a'), b * (np.exp(-(q2[1] ** 2 + q2[2] ** 2) / (2 * (1.7 * z) ** 2)) + .22 * np.exp(-(q2[1] ** 2 + q2[2] ** 2) / 40)))
        # ── texto ──
        ctr = None
        if q and al > 0:
            k = (hal * al * .62)[..., None]; img = img * (1 - k) + hx('#0f1434') * k; tin = 1 - (1 - np.array([.985, .955, .90], f32)) * ll; c = CREAM * tin; c = c * (1 - q['a'][..., None]) + ACC * q['a'][..., None]; m = (q['m'] * al)[..., None]; img = img * (1 - m) + c * m
            if al > .995: ctr = s.txt.contrast(q, img)
        return np.clip(img, 0, 1), ctr

    def llama(s, img, x, yb, ll, tb, t):
        """Lengua de fuego: sube de 58 a 190 px y asoma por la boca del farol cuando los pulmones están llenos."""
        hh = (62 + 168 * ll) * (1 + tb * (.07 * osc(89, t) + .05 * osc(131, t, 1))); w = 19 + 17 * ll; q = patch(img, x, yb - hh / 2, 90, hh / 2 + 40)
        sl, u, v = q; v = (hh / 2 - v) / hh; sw = tb * (7 * osc(53, t) + 5 * osc(79, t, 2)) * (.5 + .6 * ll); vv = np.clip(v, 0, 1); u = u - sw * vv ** 1.6 - 3 * np.sin(vv * 5)
        p = np.clip(vv, 1e-3, 1) ** .42 * (1 - vv) ** .85 * 1.62; o = (v > -.04) & (v < 1.0)
        for c, kw, kh, a in (('#ff8a2e', 1.0, 1.0, .85), ('#ffc64f', .68, .80, .95), ('#fff4cf', .36, .52, 1.0)):
            z = np.clip(v / kh, 0, 1); pr = np.clip(z, 1e-3, 1) ** .42 * (1 - z) ** .85 * 1.62; m = ss(2.4, -2.4, np.abs(u) - w * kw * pr) * (v > -.02) * (v < kh); m = gaussian_filter(m.astype(f32), 1.3); img[sl] = img[sl] * (1 - m[..., None] * a) + hx(c) * m[..., None] * a

    def farolito(s, img, c, t, ate):
        if not c['te'] < t < c['fin']: return
        a = t - c['te']; D = c['fin'] - c['te']; u = a / D; e = 1 - (1 - u) ** (1.55 if c['e'] == 0 else 1.9); y0 = FB - 205; sway = c['am'] * math.sin(TAU * c['k'] * a + c['p']) * min(a / 1.2, 1)
        x = FX + (c['X'] - FX) * ss(0, 1, e) * 1.0 + sway - sway * ss(.8, 1, u); y = y0 + (c['Y'] - y0) * e
        naz = S(0, .35, a); apa = 1 - S(.80 if c['e'] == 0 else .90, 1., u); r = (3.5 + 11.5 * S(.05, .9, a)) * c['z'] * (1 - .55 * S(.35, 1, u)) * (1 if c['e'] == 0 else 1 - .45 * S(.7, 1, u))
        X, Y = min(max(int(x), 0), W - 1), min(max(int(y), 0), H - 1); b = naz * apa * float(ate[Y, X]); q = patch(img, x, y, r * 7, r * 7)
        if b < .01 or q is None: return
        sl, dx, dy = q; d2 = dx * dx + dy * dy; at = ate[sl]; k = naz * apa * at; ca = hx('#ff9d3c') * (1 - c['tono']) + hx('#ffc45e') * c['tono']
        luzp(img, sl, ca, k * (.34 * np.exp(-d2 / (2 * (r * 2.3) ** 2)))); w = r * (.80 + .20 * np.clip(-dy / r, -1, 1)); m = ss(1.1, -1.1, np.maximum(np.abs(dx) - w, np.abs(dy) - r * 1.18)) * k
        cu = np.clip(.5 + .5 * dy / r, 0, 1)[..., None]; cc = hx('#f58a35') * (1 - cu) + hx('#fff0b4') * cu; img[sl] = img[sl] * (1 - m[..., None] * .95) + cc * m[..., None] * .95


to8 = lambda i: (np.clip(i, 0, 1) * 255 + .5).astype(np.uint8)
FILM = None
def _work(n): img, c = FILM.frame(n); b = to8(img).tobytes(); return n, b, c, hashlib.md5(b).hexdigest() if n in (0, N - 1) else None


def main():
    global FILM
    ap = argparse.ArgumentParser(); ap.add_argument('--stills', nargs='*', type=int); ap.add_argument('--jobs', type=int, default=4); a = ap.parse_args()
    FILM = Film(); e = FILM.txt.validate()
    if e: sys.exit('✗ reglas de texto:\n  ' + '\n  '.join(e))
    print('✓ texto en la zona segura y por encima del círculo:', ', '.join(f'{nm} x {b[0]:.0f}–{b[2]:.0f} y {b[1]:.0f}–{b[3]:.0f}' for q in FILM.txt.f if q for b, nm in q['items']), flush=True)
    import multiprocessing as mp
    if a.stills is not None:
        os.makedirs(os.path.join(BUILD, 'stills'), exist_ok=True)
        with mp.get_context('fork').Pool(a.jobs) as p:
            for n, b, c, _ in p.imap(_work, a.stills): Image.frombytes('RGB', (W, H), b).save(os.path.join(BUILD, 'stills', f'f{n:03d}.png')); print(n, '%.1fs' % (n / FPS), 'contraste mín. %.2f (%s)' % c if c else 'sin texto completo', flush=True)
        return
    ff = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-', '-c:v', 'libx264', '-preset', 'slow', '-qp', '14',
                           '-pix_fmt', 'yuv420p', '-force_key_frames', f'expr:eq(n,0)+eq(n,{N - 1})', '-x264-params', 'keyint=1200:min-keyint=1:scenecut=0', '-r', str(FPS), '-movflags', '+faststart', os.path.join(BUILD, 'video.mp4')], stdin=subprocess.PIPE)
    md = {}; cm = (99., ''); medidos = 0
    with mp.get_context('fork').Pool(a.jobs) as p:
        for n, b, c, h in p.imap(_work, range(N), chunksize=1):
            if n == 0: Image.frombytes('RGB', (W, H), b).save(os.path.join(HERE, CFG['SALIDA'] + '_miniatura.png'))
            if h: md[n] = h
            if c: cm = min(cm, (c[0], f'{c[1]} (cuadro {n})')); medidos += 1
            ff.stdin.write(b)
            if n % 60 == 0: print(f'  cuadro {n}/{N}', flush=True)
    ff.stdin.close(); ff.wait()
    if ff.returncode: sys.exit('✗ ffmpeg falló')
    rep = dict(cuadros=N, md5_primero=md[0], md5_ultimo=md[N - 1], identicos=md[0] == md[N - 1], contraste_min=round(cm[0], 2), contraste_min_en=cm[1], cuadros_con_texto_medidos=medidos)
    json.dump(rep, open(os.path.join(BUILD, 'render.json'), 'w'), ensure_ascii=False); print(json.dumps(rep, ensure_ascii=False))
    if cm[0] < 7 or md[0] != md[N - 1]: sys.exit('✗ contraste < 7:1 o el último cuadro no es igual al primero')


if __name__ == '__main__': main()
