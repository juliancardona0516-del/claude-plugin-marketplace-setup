#!/usr/bin/env python3
"""Alquimia Visual — renderizador en estilo Stained Glass (vitral visto desde una nave de piedra en penumbra: el vidrio
solo vive donde lo toca el sol).

Lee config.json y:
  * valida las reglas de ALQUIMIA.md (palabras, líneas, tamaño, zona segura, contraste ≥ 7:1 en cada cuadro);
  * el texto vive en la ventana: la frase en grisalla parda sobre una filacteria de vidrio blanco (una sola pieza, sin
    plomos que crucen las letras), «golondrina» en grisalla rubí; el gancho, en capitales romanas incisas y doradas
    en el dintel de piedra;
  * METAFORA "golondrina-de-vidrio-y-bandada" (protagonista: un animal; ALQUIMIA.md §9): tres lancetas cuentan el
    campo de invierno a primavera; un rayo de sol las enciende una a una; una golondrina de vidrio las cruza y en cada
    lancetal encendida se le suman otras hasta formar una bandada; una nube tapa el sol y la bandada vuelve a ser una
    sola golondrina, que sale por la derecha y vuelve a entrar por la izquierda;
  * capas con profundidad: la ventana (cielo, campo, árbol, sol de vidrio), las barras de hierro y el plomo delante,
    el muro y el derrame de piedra que recogen la luz de color, el suelo de losas con las manchas de color proyectadas
    y, delante, haces de luz con polvo; el color del sol es el reloj (azul blanco del alba → oro → rosa → alba);
  * las golondrinas se mueven a 8 cuadros por segundo, pieza rígida a pieza rígida; la luz y el polvo, a 30;
  * todo es cíclico: φ = (n mod (N-1)) / (N-1); el último cuadro es, bit a bit, el primero;
  * codifica en H.264 (-qp 14) y guarda la miniatura PNG del cuadro 0.
El relato corre en τ = (t + TAU0) mod T; EVENTOS da los tiempos en segundos del vídeo: efectos.py los lee de aquí.
"""
import argparse, hashlib, json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, distance_transform_edt, map_coordinates, maximum_filter, minimum_filter, zoom

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
W, H, FPS, DUR = CFG['ANCHO'], CFG['ALTO'], CFG['FPS'], CFG['DURACION_S']
N = int(round(FPS * DUR))
SS = 2
BUILD = os.path.join(HERE, 'build'); os.makedirs(BUILD, exist_ok=True)
SAFE_TOP, SAFE_BOTTOM, SAFE_RIGHT = round(.12 * H), round(.80 * H), round(.85 * W)
TAU = 2 * math.pi
FONTS = os.path.join(HERE, 'fonts')
F_HOOK, F_TXT, F_SIG = (os.path.join(FONTS, f) for f in ('Cinzel-VF.ttf', 'CormorantGaramond-VF.ttf', 'CormorantGaramond-Italic-VF.ttf'))
f32 = np.float32


def hx(h): h = h.lstrip('#'); return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], f32) / 255


def lum(rgb):
    c = np.asarray(rgb, np.float64); c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    return c[..., 0] * .2126 + c[..., 1] * .7152 + c[..., 2] * .0722


def cratio(a, b): return (max(a, b) + .05) / (min(a, b) + .05)
def c01(x): return np.clip(x, 0., 1.)
def ss(a, b, x): u = c01((np.asarray(x, np.float64) - a) / (b - a)); return u * u * (3 - 2 * u)
def sss(a, b, x): return float(ss(a, b, x))
def down(a):
    h, w = a.shape[0] // SS, a.shape[1] // SS
    return a.reshape(h, SS, w, SS, *a.shape[2:]).mean((1, 3)).astype(f32)


C = {k: hx(v) for k, v in CFG['colores'].items()}

# ═══════════════════ geometría ═══════════════════
LW, GAP, LX0 = 250, 40, 125
LANCETS = [(LX0 + k * (LW + GAP), LX0 + k * (LW + GAP) + LW) for k in range(3)]
L_TOP, L_SPRING, L_BOT = 78, 300, 880
HORIZON = 655
LINTEL = (L_BOT, 962)
PANEL = (104, 962, 976, 1500)        # panel de la filacteria (vidrio)
SILL = 1500
FLOOR_Y = 1548
SEASON = ['invierno', 'deshielo', 'primavera']

# ═══════════════════ calendario (τ) ═══════════════════
TAU0 = 7.5                          # el cuadro 0: las tres lancetas encendidas y la bandada de siete sobre la primavera
BAND = (.8, 6.5)                    # el rayo de sol barre las lancetas de izquierda a derecha
CLOUD = (10.0, 11.4)                # una nube tapa el sol
HERO = [(0., 3.1, 0), (3.1, 5.0, 1), (5.0, 12., 2)]
MERGE = (10.0, 11.2)
EXIT = 11.2
SWEEP = (.30, 1.40)                 # (t del vídeo) una banda de luz recorre la filacteria: las letras ya se leen
STEP = 8                            # las figuras de vidrio se mueven a 8 cuadros por segundo


def vt(tau): return round((tau - TAU0) % DUR, 3)


def edge(tau):
    if tau < BAND[0]: return -400.
    if tau >= BAND[1]: return 1500.
    return -400 + 1900 * (tau - BAND[0]) / (BAND[1] - BAND[0])


def lit_at(x, y, tau):
    """Cuánto sol recibe el vidrio en (x, y): borde de banda blando e inclinado; la nube lo apaga."""
    e = edge(tau); cl = 1 - sss(*CLOUD, tau)
    return c01((e - (x - .35 * (y - 300))) / 140.) * cl


def lancet_wake(k):
    """τ en que el borde del rayo pasa el centro de la lanceta k."""
    x = (LANCETS[k][0] + LANCETS[k][1]) / 2 - .35 * (480 - 300) + 140 * .5
    return BAND[0] + (x + 400) / 1900 * (BAND[1] - BAND[0])


WAKE = [lancet_wake(k) for k in range(3)]


def sun_col(tau):
    keys = [(0., (.80, .90, 1.10)), (3., (.95, .98, 1.02)), (6., (1.06, .98, .86)), (8.5, (1.14, .94, .70)), (10.3, (1.12, .84, .80)), (12., (.80, .90, 1.10))]
    for (a, ca), (b, cb) in zip(keys[:-1], keys[1:]):
        if a <= tau <= b:
            u = (tau - a) / (b - a); u = u * u * (3 - 2 * u); return (np.array(ca) * (1 - u) + np.array(cb) * u).astype(f32)
    return np.array(keys[0][1], f32)


def camx(t): return 4 * math.sin(TAU * t / DUR + .3)


# ── golondrinas ──
def hero_pos(tau):
    for a, b, k in HERO:
        if a <= tau < b: break
    x0, x1 = LANCETS[k][0] + 62, LANCETS[k][1] - 62
    if k < 2:
        u = (tau - a) / (b - a)
        return k, x0 + (x1 - x0) * u + 26 * math.sin(TAU * 2 * u), 470 + 85 * math.sin(TAU * u * 1.5 + .4), 1
    cxl, cyl, R, RY = (x0 + x1) / 2, 430, 28, 110
    if tau < 5.8:                                                 # entra y se une al círculo
        u = sss(5.0, 5.8, tau); ang = -math.pi
        return k, x0 + (cxl + R * math.cos(ang) - x0) * u, 470 + (cyl + RY * math.sin(ang) - 470) * u, 1
    ang = -math.pi + TAU * (tau - 5.8) / 1.8                     # vueltas de 1,8 s
    if tau < EXIT:
        return k, cxl + R * math.cos(ang), cyl + RY * math.sin(ang), (1 if math.sin(ang) < 0 else -1)
    a_e = -math.pi + TAU * (EXIT - 5.8) / 1.8; xs, ys = cxl + R * math.cos(a_e), cyl + RY * math.sin(a_e)
    u = (tau - EXIT) / (DUR - EXIT)
    return k, xs + (x1 + 30 - xs) * u, ys + (470 - ys) * u, 1


COMP = [  # (lanceta donde nace, posición de nacimiento (u, v) en la lanceta, desfase en la bandada (dx, dy))
    (1, (.70, 300), (-30, -125)), (1, (.30, 640), (30, 120)),
    (2, (.25, 250), (34, -235)), (2, (.80, 620), (-32, 235)), (2, (.20, 560), (-36, 55)), (2, (.75, 330), (36, -60)),
]


def comp_state(j, tau):
    """(x, y, alfa, dirección) de la compañera j, o None."""
    k, (u, v), (ox, oy) = COMP[j]
    born = WAKE[k]
    if tau < born or tau >= MERGE[1]: return None
    hk, hx_, hy, hd = hero_pos(tau)
    bx = LANCETS[k][0] + 66 + (LW - 132) * u; by = v
    w = math.sin(TAU * (tau + j * .37) / 1.3)
    fx, fy = hx_ + ox + 8 * w, hy + oy * (.55 if hk == 2 else .8) + 6 * w
    join = sss(born + .5, born + 1.4, tau)
    if k == 1 and hk == 2: join = 1.                              # siguen a la golondrina a la siguiente lanceta
    x, y = bx + (fx - bx) * join, by + (fy - by) * join
    mg = sss(*MERGE, tau); x, y = x + (hx_ - x) * mg, y + (hy - y) * mg
    if k == 1 and hk == 2:
        pass
    lanc = 2 if (k == 1 and hk == 2) else k
    x0, x1 = LANCETS[lanc][0] + 66, LANCETS[lanc][1] - 66; x = min(max(x, x0), x1)
    alpha = sss(born - .1, born + .35, tau) * (1 - sss(MERGE[1] - .25, MERGE[1], tau))
    d = hd if join > .5 else 1
    return x, y, alpha, d


# ═══════════════════ eventos (segundos del vídeo) ═══════════════════
EVENTOS = {
    'brillo_letras': list(SWEEP),
    'lancetas': [vt(w) for w in WAKE],
    'nace': [vt(WAKE[COMP[j][0]]) for j in range(len(COMP))],
    'salta': [vt(HERO[1][0]), vt(HERO[2][0])],
    'se_une': [vt(MERGE[0]), vt(MERGE[1])],
    'nube': [vt(CLOUD[0]), vt(CLOUD[1])],
    'sale': vt(EXIT), 'entra': vt(0.0),
    'TAU0': TAU0, 'STEP': STEP,
}


# ═══════════════════ texto ═══════════════════
def vfont(path, px, wght):
    f = ImageFont.truetype(path, px)
    try: f.set_variation_by_axes([wght])
    except Exception: pass
    return f


def layout_text():
    T = CFG['tipografia']; kw = (CFG.get('PALABRA_CLAVE') or '').lower()
    f_ph = vfont(F_TXT, T['frase_px'] * SS, 680); f_hook = vfont(F_HOOK, T['gancho_px'] * SS, 700); f_sig = vfont(F_SIG, T['firma_px'] * SS, 600)
    lines = [l.strip() for l in CFG['FRASE'].split('|')]
    groups = {k: Image.new('L', (W * SS, H * SS), 0) for k in ('gancho', 'frase', 'clave', 'firma')}
    D = {k: ImageDraw.Draw(v) for k, v in groups.items()}; items = []
    # gancho, centrado en el dintel
    tr = .18 * T['gancho_px']; wd = sum(f_hook.getlength(c) / SS + tr for c in CFG['GANCHO'].upper()) - tr
    x = (LANCETS[0][0] + LANCETS[2][1]) / 2 - wd / 2; y = LINTEL[0] + 58
    x0h = x
    for ch in CFG['GANCHO'].upper():
        D['gancho'].text((x * SS, y * SS), ch, font=f_hook, fill=255, anchor='ls'); x += f_hook.getlength(ch) / SS + tr
    items.append(((x0h, y - int(T['gancho_px'] * .75), x - tr, y + 2), 'gancho'))
    XL = PANEL[0] + 50; lh = int(T['frase_px'] * 1.0); y = PANEL[1] + 54 + int(lh * .78)
    for ln in lines:
        x = XL
        for w in ln.split(' '):
            core = ''.join(c for c in w.lower() if c.isalpha())
            g = 'clave' if (kw and core == kw) else 'frase'
            D[g].text((x * SS, y * SS), w, font=f_ph, fill=255, anchor='ls')
            bb = D[g].textbbox((x * SS, y * SS), w, font=f_ph, anchor='ls')
            items.append((tuple(v / SS for v in bb), f'frase:{w}'))
            x += f_ph.getlength(w + ' ') / SS
        y += lh
    y += int(T['firma_px'] * .1) - int(lh * .25)
    xf = SAFE_RIGHT - 16 - f_sig.getlength(CFG['AUTOR']) / SS                  # firma a la derecha, lejos de las perlas
    D['firma'].text((xf * SS, y * SS), CFG['AUTOR'], font=f_sig, fill=255, anchor='ls')
    bb = D['firma'].textbbox((xf * SS, y * SS), CFG['AUTOR'], font=f_sig, anchor='ls')
    items.append((tuple(v / SS for v in bb), 'firma'))
    masks = {k: down(np.asarray(im, f32) / 255) for k, im in groups.items()}
    return masks, items, lines


def validate_static(items, lines):
    errs = []
    words = [w for w in CFG['FRASE'].replace('|', ' ').split() if any(c.isalnum() for c in w)]
    if len(words) > 20: errs.append(f'la frase tiene {len(words)} palabras (máx. 20)')
    if not 3 <= len(lines) <= 4: errs.append(f'la frase ocupa {len(lines)} líneas (deben ser 3-4)')
    if CFG['tipografia']['frase_px'] < 64: errs.append('cuerpo de la frase < 64 px')
    for (x0, y0, x1, y1), name in items:
        if y0 < SAFE_TOP or y1 > SAFE_BOTTOM or x1 > SAFE_RIGHT or x0 < 0: errs.append(f'{name} fuera de la zona segura: {(x0, y0, x1, y1)}')
    return errs, len(words)


# ═══════════════════ vidrio ═══════════════════
def arch_poly(x0, x1, top, spring, bot, n=40):
    hw = (x1 - x0) / 2; h = spring - top; R = (h * h + hw * hw) / (2 * hw)
    xm = (x0 + x1) / 2; cL, cR = x0 + R, x1 - R
    aL = math.atan2(h, xm - cL); aR = math.atan2(h, xm - cR)
    pts = [(x0, bot), (x0, spring)]
    pts += [(cL + R * math.cos(th), spring - R * math.sin(th)) for th in np.linspace(math.pi, aL, n)]
    pts += [(cR + R * math.cos(th), spring - R * math.sin(th)) for th in np.linspace(aR, 0, n)]
    return pts + [(x1, spring), (x1, bot)]


def noise(h, w, s, seed):
    r = np.random.default_rng(seed); g = gaussian_filter(r.standard_normal((h, w)), s); return (g / (np.abs(g).max() + 1e-9)).astype(f32)


def streaks(h, w, seed):
    """Cuatro campos de vetas (0°, 45°, 90°, 135°) para la textura de cada pieza."""
    out = []
    for k, sg in enumerate([(14, 1.2), None, (1.2, 14), None]):
        if sg is None:
            g = noise(h + w, h + w, 1.0, seed + k); g = gaussian_filter(g, (10, 10)) * 0 + g
            from scipy.ndimage import rotate
            g = rotate(gaussian_filter(noise(h, w, 1.0, seed + k + 10), (1.2, 14)), 45 if k == 1 else -45, reshape=False, mode='wrap')
        else:
            g = gaussian_filter(noise(h, w, 1.0, seed + k), sg)
        out.append((g / (np.abs(g).max() + 1e-9)).astype(f32))
    return out


class Glass:
    """Piezas cortadas a mano en una imagen de etiquetas (2×): el plomo va solo donde cambia la pieza."""

    def __init__(self, w, h, ox=0, oy=0):
        self.w, self.h, self.ox, self.oy = w, h, ox, oy
        self.im = Image.new('I', (w * SS, h * SS), 0); self.d = ImageDraw.Draw(self.im)
        self.cols = [np.zeros(3, f32)]; self.kind = [0]; self.seed = [0]

    def piece(self, poly=None, col=None, ellipse=None, kind=1):
        pid = len(self.cols); self.cols.append(np.asarray(col, f32)); self.kind.append(kind); self.seed.append(pid * 7919 % 1000)
        if poly is not None: self.d.polygon([((x - self.ox) * SS, (y - self.oy) * SS) for x, y in poly], fill=pid)
        if ellipse is not None:
            cx, cy, rx, ry = ellipse; self.d.ellipse([(cx - rx - self.ox) * SS, (cy - ry - self.oy) * SS, (cx + rx - self.ox) * SS, (cy + ry - self.oy) * SS], fill=pid)
        return pid

    def build(self, lead_w=4.2, seed=1, tex=.09, outline=True):
        lab2 = np.asarray(self.im, np.int32); h2, w2 = lab2.shape
        b = np.zeros_like(lab2, bool)
        b[:, 1:] |= lab2[:, 1:] != lab2[:, :-1]; b[1:, :] |= lab2[1:, :] != lab2[:-1, :]
        if not outline: b &= (lab2 != 0)
        d = distance_transform_edt(~b) / SS
        lead = down(c01(lead_w / 2 + .5 - d).astype(f32))
        lab = lab2[::SS, ::SS]
        cols = np.stack(self.cols); r = np.random.default_rng(seed)
        drift = (1 + r.uniform(-.09, .09, (len(cols), 3))).astype(f32); thick = (1 + r.uniform(-.09, .09, len(cols))).astype(f32)
        T = cols[lab] * drift[lab] * thick[lab][..., None]
        S = streaks(self.h, self.w, seed + 5); sk = r.integers(0, 4, len(cols))[lab]
        st = np.choose(sk, S) if True else 0
        T *= (1 + tex * st)[..., None]
        dl = distance_transform_edt(lead < .5).astype(f32)
        T *= (1 - .30 * np.exp(-dl / 5.))[..., None]                                   # cantos envejecidos junto al plomo
        bub = (r.uniform(0, 1, (self.h, self.w)) < .0012).astype(f32)
        T *= (1 + .35 * gaussian_filter(bub, .7)[..., None] * 4)
        cloud = noise(self.h, self.w, 22, seed + 9)
        T *= (1 + .06 * cloud)[..., None]
        self.lab = lab; self.T = np.clip(T, 0, 1.2).astype(f32); self.lead = lead
        self.alpha = down((lab2 != 0).astype(f32))
        return self


def swallow_sprites():
    """Golondrina de vidrio en 4 poses de ala, mirando a la derecha y a la izquierda: (T, alfa, plomo, grisalla)."""
    out = {}
    body_c, belly_c, throat_c, wing_c, tail_c = hx('#1d2156'), hx('#dfe8d8'), C['rubi'], hx('#26307a'), hx('#1a1c4a')
    for pose, wy in enumerate([-30, -8, 22, -8]):
        S = 130; g = Glass(S, S)
        cx, cy = 66, 70
        wing_far = [(cx - 6, cy - 4), (cx + 14, cy - 6), (cx + 2, cy + wy * .7 - 18), (cx - 20, cy + wy * .6 - 6)]
        g.piece(wing_far, wing_c * .8)
        tail = [(cx - 22, cy + 2), (cx - 58, cy - 10), (cx - 46, cy + 2), (cx - 62, cy + 14), (cx - 22, cy + 9)]
        g.piece(tail, tail_c)
        body = [(cx - 26, cy + 2), (cx - 8, cy - 9), (cx + 18, cy - 10), (cx + 28, cy - 4), (cx + 20, cy + 6), (cx - 6, cy + 9)]
        g.piece(body, body_c)
        belly = [(cx - 16, cy + 6), (cx + 4, cy + 1), (cx + 20, cy + 4), (cx + 4, cy + 10), (cx - 14, cy + 11)]
        g.piece(belly, belly_c)
        head = (cx + 30, cy - 6, 11, 10); g.piece(ellipse=head, col=body_c)
        throat = [(cx + 22, cy + 0), (cx + 34, cy + 1), (cx + 30, cy + 7), (cx + 20, cy + 6)]
        g.piece(throat, throat_c)
        beak = [(cx + 40, cy - 7), (cx + 49, cy - 4), (cx + 40, cy - 2)]; g.piece(beak, hx('#2a1c10'))
        wing = [(cx - 10, cy - 6), (cx + 12, cy - 8), (cx + 26, cy + wy - 22 if wy < 0 else cy + wy), (cx + 2, cy + wy * 1.1 - (14 if wy < 0 else -10)),
                (cx - 30, cy + wy * .9 - (6 if wy < 0 else -4))]
        g.piece(wing, wing_c)
        g.build(lead_w=2.6, seed=300 + pose, tex=.06)
        gr = Image.new('L', (S * SS, S * SS), 0); dg = ImageDraw.Draw(gr)
        dg.ellipse([(cx + 31) * SS, (cy - 9) * SS, (cx + 35) * SS, (cy - 5) * SS], fill=255)     # ojo
        for k in range(3):                                                                    # plumas: trazos de grisalla
            u = (k + 1) / 4; a = (cx - 10 + (cx + 26 - cx + 10) * u, cy - 6); bpt = (cx - 30 + 40 * u, cy + wy * .9 * (1 - u * .3))
            dg.line([(a[0] * SS, a[1] * SS), (bpt[0] * SS, bpt[1] * SS)], fill=200, width=2 * SS)
        gm = down(np.asarray(gr, f32) / 255)
        z = lambda a_: zoom(a_, (.74, .74) + (1,) * (a_.ndim - 2), order=1).astype(f32)
        g.T, g.alpha, g.lead, gm = z(g.T), z(g.alpha), z(g.lead), z(gm)
        out[(pose, 1)] = (g.T, g.alpha, g.lead, gm)
        out[(pose, -1)] = (g.T[:, ::-1], g.alpha[:, ::-1], g.lead[:, ::-1], gm[:, ::-1])
    return out


# ═══════════════════ la película ═══════════════════
class Film:
    def __init__(self):
        self.tmask, self.items, self.lines = layout_text()
        self.tall = np.maximum.reduce([self.tmask[k] for k in self.tmask])
        self.yy, self.xx = np.mgrid[0:H, 0:W].astype(f32)
        self._window(); self._room(); self._floor()
        self.sw = swallow_sprites()
        r = np.random.default_rng(17)
        self.dust = [(r.uniform(60, 1020), r.uniform(0, 1), r.integers(1, 3), r.uniform(0, TAU), r.uniform(8, 30), r.integers(1, 3)) for _ in range(140)]

    def _window(self):
        g = Glass(W, H); r = np.random.default_rng(4)
        pal = dict(sky0=hx('#8ea3c4'), sky1=hx('#4f78c8'), sky2=C['cobalto'], snow=hx('#c9d6e6'), earth=hx('#6b4a22'),
                   grass1=hx('#6f8a2e'), grass2=C['verde'], trunk=hx('#4a2a26'), bud=hx('#9bc04a'), bloom=hx('#efc4cf'))
        self.lancet_polys = []
        for k, (x0, x1) in enumerate(LANCETS):
            outer = arch_poly(x0, x1, L_TOP, L_SPRING, L_BOT); self.lancet_polys.append(outer)
            # interior: rombos tallados a mano (vértices compartidos con desplazamiento)
            s = 56; n_i = int((x1 - x0) / s * 1.5) + 4; n_j = int((L_BOT - L_TOP) / s * 1.5) + 6
            V = {}
            for i in range(-n_i, n_i + 1):
                for j in range(-2, n_j * 2 + 1):
                    V[(i, j)] = ((x0 + x1) / 2 + (i - j * 0) * s * .5 + r.uniform(-6, 6), L_TOP - 40 + j * s * .5 + r.uniform(-6, 6))
            hor = lambda x: HORIZON + 22 * math.sin((x - x0) / 60 + k)
            for i in range(-n_i, n_i):
                for j in range(-2, n_j * 2):
                    if (i + j) % 2: continue
                    a, b_, c_, d_ = V[(i, j)], V.get((i + 1, j + 1)), V.get((i, j + 2)), V.get((i - 1, j + 1))
                    if b_ is None or c_ is None or d_ is None: continue
                    cxp, cyp = (a[0] + c_[0]) / 2, (a[1] + c_[1]) / 2
                    if not (x0 - 40 < cxp < x1 + 40 and L_TOP - 50 < cyp < L_BOT + 50): continue
                    sky = [pal['sky0'], pal['sky1'], pal['sky2']][k] * r.uniform(.9, 1.1)
                    g.piece([a, b_, c_, d_], sky)
            # campo: por debajo del horizonte, piezas grandes en bandas
            xs = np.linspace(x0 - 10, x1 + 10, 6)
            for i in range(5):
                for band, (ya, yb) in enumerate([(0, 70), (70, 150), (150, 260)]):
                    p = [(xs[i], hor(xs[i]) + ya + r.uniform(-8, 8) * (ya > 0)), (xs[i + 1], hor(xs[i + 1]) + ya + r.uniform(-8, 8) * (ya > 0)),
                         (xs[i + 1], hor(xs[i + 1]) + yb + r.uniform(-8, 8)), (xs[i], hor(xs[i]) + yb + r.uniform(-8, 8))]
                    if k == 0: col = pal['snow'] * r.uniform(.92, 1.06)
                    elif k == 1: col = [pal['snow'], pal['earth'], pal['grass1']][int(r.integers(0, 3))] * r.uniform(.9, 1.08)
                    else: col = pal['grass2'] * r.uniform(.85, 1.15)
                    g.piece(p, col)
            # árbol: tronco y copa
            tx = x0 + (x1 - x0) * (.30 if k != 1 else .68)
            trunk = [(tx - 9, HORIZON + 20), (tx + 9, HORIZON + 20), (tx + 6, HORIZON - 70), (tx + 22, HORIZON - 120), (tx + 14, HORIZON - 122),
                     (tx + 1, HORIZON - 88), (tx - 12, HORIZON - 128), (tx - 20, HORIZON - 122), (tx - 6, HORIZON - 70)]
            g.piece(trunk, pal['trunk'])
            if k >= 1:
                for e in range(5 if k == 2 else 3):
                    ex, ey = tx + r.uniform(-40, 40), HORIZON - 150 + r.uniform(-30, 25)
                    g.piece(ellipse=(ex, ey, r.uniform(20, 30), r.uniform(16, 24)), col=(pal['bloom'] if k == 2 else pal['bud']) * r.uniform(.9, 1.1))
            if k == 2:                                                         # flores en el prado y el sol de oro
                for _ in range(9):
                    fx, fy = r.uniform(x0 + 20, x1 - 20), r.uniform(HORIZON + 60, L_BOT - 30)
                    g.piece(ellipse=(fx, fy, 9, 9), col=[C['rubi'], C['oro']][int(r.integers(0, 2))])
                sx, sy = x1 - 70, 220
                for q in range(8):
                    a0 = TAU * q / 8; g.piece([(sx + 40 * math.cos(a0 - .2), sy + 40 * math.sin(a0 - .2)), (sx + 70 * math.cos(a0), sy + 70 * math.sin(a0)),
                                              (sx + 40 * math.cos(a0 + .2), sy + 40 * math.sin(a0 + .2))], C['oro'] * .9)
                g.piece(ellipse=(sx, sy, 42, 42), col=C['oro'])
            if k == 1:
                g.piece(ellipse=(x0 + 70, 210, 34, 34), col=hx('#f0dc9c'))        # sol bajo y pálido
            if k == 0:
                g.piece(ellipse=(x1 - 60, 190, 26, 26), col=hx('#e4e8ee'))        # sol de invierno, casi blanco
            # cenefa: banda rubí con segmentos y filete blanco
            inner = arch_poly(x0 + 22, x1 - 22, L_TOP + 24, L_SPRING + 6, L_BOT - 22)
            fil = arch_poly(x0 + 30, x1 - 30, L_TOP + 34, L_SPRING + 10, L_BOT - 30)
            self._band(g, outer, inner, C['rubi'], 64)
            self._band(g, inner, fil, C['blanco'], 160)
        # filacteria de vidrio blanco (una sola pieza) en un fondo de rombos azules
        x0, y0, x1, y1 = PANEL
        s = 60
        for j in range(-1, int((y1 - y0) / (s / 2)) + 2):
            for i in range(-1, int((x1 - x0) / s) + 2):
                cx, cy = x0 + i * s + (j % 2) * s / 2, y0 + j * s / 2
                g.piece([(cx, cy - s / 2), (cx + s / 2, cy), (cx, cy + s / 2), (cx - s / 2, cy)], [C['cobalto'], C['murrey']][(i + j) % 3 == 0] * r.uniform(.85, 1.1))
        rect = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        sc = [(x0 + 34, y0 + 26)] + [(x, y0 + 26 + 6 * math.sin((x - x0) / 140)) for x in np.linspace(x0 + 60, x1 - 60, 20)] + [(x1 - 34, y0 + 26),
              (x1 - 26, y1 - 26)] + [(x, y1 - 26 + 6 * math.sin((x - x0) / 140 + 1)) for x in np.linspace(x1 - 60, x0 + 60, 20)] + [(x0 + 26, y1 - 26)]
        self.scroll_id = g.piece(sc, C['blanco'], kind=2)
        for ex, sgn in [(x0 + 30, -1), (x1 - 30, 1)]:                       # extremos enrollados
            g.piece(ellipse=(ex, y0 + 40, 20, 26), col=C['blanco'] * .82)
            g.piece(ellipse=(ex, y1 - 40, 20, 26), col=C['blanco'] * .82)
        self.panel_poly = rect
        # máscara de la ventana: todo lo que es vidrio
        mw = Image.new('L', (W * SS, H * SS), 0); dm = ImageDraw.Draw(mw)
        for p in self.lancet_polys: dm.polygon([(x * SS, y * SS) for x, y in p], fill=255)
        dm.polygon([(x * SS, y * SS) for x, y in rect], fill=255)
        self.glass_mask = down(np.asarray(mw, f32) / 255)
        # recorta las piezas fuera de la ventana
        lab2 = np.asarray(g.im, np.int32).copy(); lab2[np.asarray(mw) < 128] = 0; g.im = Image.fromarray(lab2)
        g.build(lead_w=4.4, seed=11)
        self.g = g
        self.scroll_mask = (g.lab == self.scroll_id).astype(f32)
        # la filacteria no lleva textura fuerte: las letras se leen igual en todo el vidrio
        sm = self.scroll_mask[..., None]
        base = C['blanco'] * (1 + .025 * noise(H, W, 18, 41))[..., None]
        g.T = g.T * (1 - sm) + base * sm
        # grisalla: letras, ramas, contorno de colinas, perlas en la cenefa
        gri = np.zeros((H, W), f32); gk = np.zeros((H, W), f32)
        gri = np.maximum(gri, self.tmask['frase'] + self.tmask['firma']); gk = self.tmask['clave']
        im = Image.new('L', (W * SS, H * SS), 0); d = ImageDraw.Draw(im)
        for k, (x0, x1) in enumerate(LANCETS):
            tx = x0 + (x1 - x0) * (.30 if k != 1 else .68)
            for q in range(7):                                           # ramas
                a = -math.pi / 2 + r.uniform(-1.1, 1.1); L_ = r.uniform(30, 60); sx_, sy_ = tx + r.uniform(-10, 10), HORIZON - 110 + r.uniform(-10, 20)
                d.line([(sx_ * SS, sy_ * SS), ((sx_ + L_ * math.cos(a)) * SS, (sy_ + L_ * math.sin(a)) * SS)], fill=150, width=int(2.4 * SS))
            for q in range(5):                                           # trazos del campo
                yq = HORIZON + 40 + q * 40; d.arc([(x0 + 10) * SS, (yq - 10) * SS, (x1 - 10) * SS, (yq + 30) * SS], 200, 340, fill=110, width=int(2 * SS))
        gl = down(np.asarray(im, f32) / 255)
        self.gris_static = gl
        T = g.T * (1 - .95 * gri[..., None]) * (1 - .9 * gl[..., None])
        T = T * (1 - gk[..., None]) + (C['clave'] * .55)[None, None, :] * gk[..., None]
        T *= (1 - .93 * gk[..., None] * 0)
        self.T = T.astype(f32); self.lead = g.lead
        # barras de hierro horizontales
        bars = np.zeros((H, W), f32)
        for yb in (450, 700):
            for x0, x1 in LANCETS: bars[yb - 4:yb + 4, x0 - 8:x1 + 8] = 1
        self.bars = gaussian_filter(bars, .6)
        self.T4 = zoom(self.T * self.glass_mask[..., None], (.25, .25, 1), order=1)

    @staticmethod
    def _band(g, outer, inner, col, seg):
        """Banda entre dos arcos, cortada en segmentos (cada segmento es una pieza)."""
        n = len(outer)
        # repartir por longitud de arco
        def resample(p, m):
            p = np.array(p, float); dd = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
            u = np.linspace(0, dd[-1], m); return np.stack([np.interp(u, dd, p[:, 0]), np.interp(u, dd, p[:, 1])], 1)
        Lp = np.array(outer, float); perim = np.sum(np.hypot(*np.diff(Lp, axis=0).T)); m = max(4, int(perim / seg))
        A, B = resample(outer, m + 1), resample(inner, m + 1)
        r = np.random.default_rng(int(perim) % 997)
        for i in range(m):
            g.piece([tuple(A[i]), tuple(A[i + 1]), tuple(B[i + 1]), tuple(B[i])], col * r.uniform(.9, 1.08))

    def _room(self):
        r = np.random.default_rng(8); yy, xx = self.yy, self.xx
        bh, bw = 64, 150; row = (yy // bh).astype(int); off = (row % 2) * bw / 2; colb = ((xx + off) // bw).astype(int)
        mort = ((yy % bh) < 3) | (((xx + off) % bw) < 3)
        v = r.uniform(.85, 1.12, (60, 20))[row % 60, colb % 20]
        stone = C['piedra'][None, None, :] * (v * (1 + .07 * noise(H, W, 1.2, 81)))[..., None]
        alb = np.where(mort[..., None], C['piedra'] * .45, stone)
        # derrame: piedra más clara alrededor de la ventana
        emb = np.zeros((H, W), f32)
        emb[max(L_TOP - 40, 0):SILL + 10, LANCETS[0][0] - 60:LANCETS[2][1] + 60] = 1
        emb = gaussian_filter(emb, 18)
        alb = alb * (1 + .25 * emb[..., None])
        # dintel con el gancho inciso y dorado
        y0, y1 = LINTEL; lin = np.zeros((H, W), f32); lin[y0:y1, LANCETS[0][0] - 20:LANCETS[2][1] + 20] = 1
        alb = alb * (1 - lin[..., None]) + C['piedra'][None, None, :] * .55 * (1 + .05 * noise(H, W, 1.0, 82))[..., None] * lin[..., None]
        hook = self.tmask['gancho']; groove = c01(maximum_filter(hook, 13) - hook)
        alb = alb * (1 - .92 * groove[..., None])
        self.hook = hook; self.groove = groove
        # parteluces entre lancetas: piedra
        self.alb = alb.astype(f32)
        # alféizar
        sill = np.zeros((H, W), f32); sill[SILL:FLOOR_Y, :] = 1
        self.sill = sill

    def _floor(self):
        r = np.random.default_rng(9); yy, xx = self.yy, self.xx
        fy = c01((yy - FLOOR_Y) / (H - FLOOR_Y))
        # losas en perspectiva: juntas horizontales que se abren hacia delante y juntas que fugan a un punto alto
        VP = (W / 2, FLOOR_Y - 900.)
        zf = 1 / (1e-3 + (yy - VP[1]) / (H - VP[1]))                   # profundidad (1 delante, mayor al fondo)
        xr = (xx - VP[0]) / (yy - VP[1] + 1e-3) * (H - VP[1])           # x en el plano, en píxeles del borde inferior
        cu, cv = xr / 230 + 50, zf * 5.2
        sh = (np.floor(cv) % 2) * .5; cu = cu + sh
        jit = r.uniform(.82, 1.15, (200, 200))[np.floor(cu).astype(int) % 200, np.floor(cv).astype(int) % 200]
        du = np.minimum(cu % 1, 1 - cu % 1) * 230 / (zf); dv = np.minimum(cv % 1, 1 - cv % 1) / (5.2 * np.gradient(zf, axis=0).__abs__() + 1e-6)
        jt = (du < 1.6) | (dv < 1.4)
        flo = C['piedra'] * .9 * (jit * (1 + .08 * noise(H, W, 1.3, 91)))[..., None]
        flo = np.where(jt[..., None], C['piedra'] * .4, flo)
        self.floor_alb = flo.astype(f32); self.floor_m = (yy >= FLOOR_Y).astype(f32)
        # proyección de las lancetas en el suelo (a 1/2): reflejada, la punta de la ventana cae más cerca
        h2, w2 = (H - FLOOR_Y) // 2 + 1, W // 2
        Y2, X2 = np.mgrid[0:h2, 0:w2].astype(f32)
        s = Y2 * 2 / (H - FLOOR_Y)
        wy = L_BOT - 10 - s * (L_BOT - L_TOP)                           # fila de la ventana
        wx = W / 2 + (X2 * 2 - W / 2 - 140 * s) / (.85 + .75 * s)       # el sol bajo de la izquierda alarga y desplaza
        self.proj_coords = np.stack([wy / 4, wx / 4])
        self.proj_h = h2

    # ── luz ──
    def backlight(self, tau, t):
        """Luz detrás del vidrio (por canal)."""
        sc = sun_col(tau); xx, yy = self.xx, self.yy
        lit = lit_at(xx, yy, tau)
        e = edge(tau); band = np.exp(-((e - (xx - .35 * (yy - 300)) - 70) / 80.) ** 2) * (BAND[0] < tau < BAND[1] + .3)
        B = (.36 + 2.05 * lit + .7 * band)[..., None] * sc[None, None, :]
        # la filacteria recibe una luz propia y estable (las letras se leen en todo el ciclo)
        x0, y0, x1, y1 = PANEL
        pm = ((yy >= y0) & (yy < y1) & (xx >= x0) & (xx < x1)).astype(f32)
        scn = sc / (sc @ np.array([.2126, .7152, .0722], f32))
        Bp = (1.62 + .06 * lit)[..., None] * (scn * .5 + .5)[None, None, :]
        if SWEEP[0] <= t < SWEEP[1]:
            u = (t - SWEEP[0]) / (SWEEP[1] - SWEEP[0]); xb = -200 + u * 1500
            Bp = Bp + (np.exp(-((xx + .4 * (yy - 1200) - xb) / 70.) ** 2) * .30 * math.sin(math.pi * u))[..., None]
        return B * (1 - pm[..., None]) + Bp * pm[..., None]

    def frame(self, phi, n=0):
        t = phi * DUR; tau = (t + TAU0) % DUR; tq = math.floor(tau * STEP) / STEP          # figuras a 8 fps
        cx = camx(t); sc = sun_col(tau)
        T = self.T.copy(); lead = self.lead.copy()
        # golondrinas: se componen en el vidrio (pieza y plomo)
        pose = int(tq * STEP) % 4
        birds = []
        k, x, y, d = hero_pos(tq); birds.append((x, y, 1., d, pose))
        for j in range(len(COMP)):
            s_ = comp_state(j, tq)
            if s_: birds.append((s_[0], s_[1], s_[2], s_[3], (pose + j + 1) % 4))
        for x, y, a, d, ps in birds:
            Ts, As, Ls, Gs = self.sw[(ps, d)]; S = As.shape[0]
            x0, y0 = int(round(x - S / 2)), int(round(y - S / 2))
            gm = self.glass_mask[y0:y0 + S, x0:x0 + S] * (self.scroll_mask[y0:y0 + S, x0:x0 + S] < .5)
            if gm.shape != As.shape: continue
            aa = As * a * (gm > .5)
            T[y0:y0 + S, x0:x0 + S] = T[y0:y0 + S, x0:x0 + S] * (1 - aa[..., None]) + (Ts * (1 - .9 * Gs[..., None])) * aa[..., None]
            lead[y0:y0 + S, x0:x0 + S] = np.maximum(lead[y0:y0 + S, x0:x0 + S] * (1 - aa), Ls * a * (gm > .5))
        B = self.backlight(tau, t)
        E = B * T                                                                      # luz que atraviesa el vidrio
        # tono que conserva el color (el cobalto sigue siendo cobalto), por canal solo arriba
        m = E.max(-1, keepdims=True) + 1e-6
        hp_ = E * (1 - np.exp(-m * 1.15)) / m; pc = 1 - np.exp(-E * 1.15)
        wgt = c01((m - 1.8) / 1.6); glass = hp_ * (1 - wgt) + pc * wgt
        # niebla de la intemperie iluminada por la sala (vidrio apagado: fantasmal pero legible)
        glass += .035 * (1 - c01(B.mean(-1, keepdims=True) / 1.2)) * np.array([.55, .55, .6], f32)
        # luz de color que se derrama sobre la piedra (desenfocada) + ambiente
        E4 = zoom(E * self.glass_mask[..., None], (.125, .125, 1), order=1)
        spill = zoom(gaussian_filter(E4, (14, 14, 0)), (H / E4.shape[0], W / E4.shape[1], 1), order=1)[:H, :W]
        room = self.alb * (.10 + .55 * spill + .04 * sc[None, None, :])
        # dintel: letras doradas que reciben la luz del sol (oro pálido, siempre más claras que la piedra en sombra)
        gold = np.array([1.0, .84, .48], f32) * (.86 + .14 * sc / sc.max())
        room = room * (1 - self.hook[..., None]) + gold * self.hook[..., None]
        # suelo: losas con la proyección de color
        P = zoom(gaussian_filter(E[::4, ::4] * self.glass_mask[::4, ::4, None], (5, 5, 0)), 1, order=0)
        proj = np.stack([map_coordinates(P[..., c], self.proj_coords, order=1, mode='constant') for c in range(3)], -1)
        gry = proj.mean(-1, keepdims=True); proj = proj * .8 + gry * .2
        proj = zoom(proj, (2, 2, 1), order=1)[:H - FLOOR_Y, :W]
        fl = self.floor_alb[FLOOR_Y:] * (.08 + .05 * sc + proj * .9 + gaussian_filter(proj, (20, 20, 0)) * .5)
        room[FLOOR_Y:] = fl
        # alféizar de piedra (luz rasante)
        sl = slice(SILL, FLOOR_Y)
        room[sl] = C['piedra'] * (.25 + .5 * spill[sl])
        room[SILL:SILL + 4] *= .5
        # compón: piedra alrededor, vidrio dentro, plomo encima (gris tenue en el ala; la luz intensa lo come)
        gm = self.glass_mask[..., None]
        img = room * (1 - gm) + glass * gm
        bloom = zoom(gaussian_filter(zoom(glass * gm, (.25, .25, 1), order=1), (2.2, 2.2, 0)), (4, 4, 1), order=1)[:H, :W]
        lead_col = np.array([.05, .05, .06], f32) + .10 * spill + .55 * bloom * c01(bloom.max(-1, keepdims=True) - .35)
        Ld = (lead * (1 - self.scroll_mask * 0))[..., None]
        img = img * (1 - Ld) + lead_col * Ld
        bars = self.bars[..., None]; img = img * (1 - bars) + (np.array([.04, .04, .05], f32) + .05 * spill) * bars
        # haces de luz con polvo, sobre el suelo
        self.shafts(img, tau, t, sc, cx)
        # cámara: un vaivén de pocos píxeles (la ventana y la sala son una sola capa; el polvo, más cerca)
        img = c01(img)
        gr = np.random.default_rng(n % (N - 1)).normal(0, 1, (H // 2, W // 2)).astype(f32)
        img += np.repeat(np.repeat(gr, 2, 0), 2, 1)[..., None] * .006
        return np.clip(img, 0, 1).astype(f32)

    def shafts(self, img, tau, t, sc, cx):
        yy, xx = self.yy[SILL - 60:], self.xx[SILL - 60:]
        acc = np.zeros(yy.shape, f32)
        for k, (x0, x1) in enumerate(LANCETS):
            L = lit_at((x0 + x1) / 2, 500, tau)
            if L < .02: continue
            s = c01((yy - (SILL - 60)) / (H - SILL + 60))
            cxk = (x0 + x1) / 2 + 160 * s; hw = (x1 - x0) / 2 * (.8 + .9 * s)
            prof = np.exp(-((s - .45) / .34) ** 2) * c01(s * 6)
            acc += L * prof * c01((hw - np.abs(xx - cxk)) / 40.)
        img[SILL - 60:] += (acc * .10)[..., None] * sc[None, None, :]
        for x0, y0, sz, ph, amp, sp in self.dust:                                    # polvo en los haces
            y = SILL - 40 + ((y0 + sp * t / DUR) % 1) * (H - SILL + 40); x = x0 + amp * math.sin(TAU * t / DUR + ph) + cx * 1.6
            xi, yi = int(x), int(y)
            if not (0 <= xi < W - 3 and SILL - 60 <= yi < H - 3): continue
            a = acc[yi - (SILL - 60), xi] * (.5 + .5 * math.sin(TAU * 3 * t / DUR + ph * 5))
            if a < .03: continue
            img[yi:yi + sz, xi:xi + sz] += (a * .9) * sc

    def contrast_check(self, img):
        Lm = lum(img); worst = (99., '')
        for bb, name in self.items:
            x0, y0, x1, y1 = (int(round(v)) for v in bb)
            x0, y0 = max(x0 - 8, 0), max(y0 - 8, 0); x1, y1 = min(x1 + 8, W), min(y1 + 8, H)
            tm = self.tall[y0:y1, x0:x1]; core = minimum_filter(tm, 3) > .95
            if not core.any(): core = tm > .9
            bgm = (maximum_filter(tm, 7) < .02) & (maximum_filter(tm, 13) > .02)
            lt, lb = Lm[y0:y1, x0:x1][core], Lm[y0:y1, x0:x1][bgm]
            if not (len(lt) and len(lb)): continue
            if np.median(lt) < np.median(lb): c = cratio(np.percentile(lt, 98), np.percentile(lb, 2))
            else: c = cratio(np.percentile(lt, 2), np.percentile(lb, 98))
            worst = min(worst, (c, name))
        return worst


def to8(img): return (np.clip(img, 0, 1) * 255 + .5).astype(np.uint8)


_FILM = None


def _work(n):
    phi = (n % (N - 1)) / (N - 1); img = _FILM.frame(phi, n % (N - 1)); b = to8(img)
    return n, b.tobytes(), _FILM.contrast_check(img), (hashlib.md5(b.tobytes()).hexdigest() if n in (0, N - 1) else None)


def main():
    global _FILM
    ap = argparse.ArgumentParser(); ap.add_argument('--stills', nargs='*', type=float); ap.add_argument('--jobs', type=int, default=4); a = ap.parse_args()
    film = Film(); _FILM = film
    errs, nw = validate_static(film.items, film.lines)
    if errs: sys.exit('✗ reglas de ALQUIMIA.md:\n  ' + '\n  '.join(errs))
    print(f'✓ texto: {nw} palabras, {len(film.lines)} líneas, {CFG["tipografia"]["frase_px"]} px, dentro de la zona segura', flush=True)
    if a.stills is not None:
        os.makedirs(os.path.join(BUILD, 'stills'), exist_ok=True)
        for phi in a.stills:
            img = film.frame(phi, int(round(phi * (N - 1)))); p = os.path.join(BUILD, 'stills', f'phi_{phi:.3f}.png'); Image.fromarray(to8(img)).save(p)
            print(p, 'contraste mín. %.2f (%s)' % film.contrast_check(img), flush=True)
        return
    out = os.path.join(BUILD, 'video.mp4')
    ff = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS),
                           '-i', '-', '-c:v', 'libx264', '-preset', 'slow', '-qp', '14', '-pix_fmt', 'yuv420p',
                           '-force_key_frames', f'expr:eq(n,0)+eq(n,{N - 1})', '-x264-params', 'keyint=400:min-keyint=1:scenecut=0',
                           '-r', str(FPS), '-movflags', '+faststart', out], stdin=subprocess.PIPE)
    import multiprocessing as mp
    md5 = {}; cmin = (99., '')
    with mp.get_context('fork').Pool(a.jobs) as pool:
        for n, b, cc, h in pool.imap(_work, range(N), chunksize=1):
            if n == 0: Image.frombytes('RGB', (W, H), b).save(os.path.join(HERE, f'{CFG["SALIDA"]}_miniatura.png'))
            if h: md5[n] = h
            cmin = min(cmin, cc); ff.stdin.write(b)
            if n % 30 == 0: print(f'  cuadro {n}/{N}', flush=True)
    ff.stdin.close(); ff.wait()
    if ff.returncode: sys.exit('✗ ffmpeg falló')
    rep = {'cuadros': N, 'md5_primero': md5[0], 'md5_ultimo': md5[N - 1], 'identicos': md5[0] == md5[N - 1],
           'contraste_min': round(cmin[0], 2), 'contraste_min_en': cmin[1]}
    json.dump(rep, open(os.path.join(BUILD, 'render.json'), 'w'), indent=2, ensure_ascii=False)
    print(json.dumps(rep, ensure_ascii=False))
    if not rep['identicos']: sys.exit('✗ el primer y el último cuadro renderizados no son idénticos')
    if cmin[0] < 7: sys.exit(f'✗ contraste {cmin[0]:.2f}:1 < 7:1 en {cmin[1]}')


if __name__ == '__main__':
    main()
