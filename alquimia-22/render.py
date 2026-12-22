#!/usr/bin/env python3
"""Alquimia Visual — renderizador en estilo Gilded Illumination (miniatura pintada con pigmentos planos, tinta firme,
blanco de plomo y pan de oro en cuadrados que solo brilla cuando una luz del cuadro lo cruza).

Lee config.json y:
  * valida las reglas de ALQUIMIA.md (palabras, líneas, tamaño, zona segura, contraste ≥ 7:1 en cada cuadro);
  * el texto vive dentro del cuadro: una filacteria de vitela con tinta parda (gancho en Uncial, frase en IM Fell,
    «ingenio» en bermellón oscuro) y un filete de oro;
  * METAFORA "engranaje-oxidado-y-maquina-voladora" (protagonista: un objeto; ALQUIMIA.md §9): en un taller de noche,
    un engranaje oxidado empieza a girar solo, el óxido salta y aparece el oro, que se enciende con la vela; mueve
    un piñón y una cuerda que pone en marcha la máquina voladora de madera, que despliega las alas y aletea; palomas
    cruzan la luna; luego la máquina pliega las alas, el engranaje se detiene en su sitio y el óxido vuelve
    («el hierro se oxida si no se usa»);
  * capas con profundidad: cielo de ultramar con estrellas de oro, luna y nubes festoneadas (paralaje lento),
    la pared y la ventana, la máquina colgada, la filacteria, la mesa con el engranaje y la vela (primer plano)
    y polvo dorado en la luz de la vela; la luz cambia de color en el ciclo (ámbar → oro blanco → plata → ámbar);
  * todo es cíclico: φ = (n mod (N-1)) / (N-1); el último cuadro es, bit a bit, el primero;
  * codifica en H.264 (-qp 14) y guarda la miniatura PNG del cuadro 0.
El relato corre en τ = (t + TAU0) mod T; EVENTOS da los tiempos en segundos del vídeo: efectos.py los lee de aquí.
"""
import argparse, hashlib, json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, distance_transform_edt, map_coordinates

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
W, H, FPS, DUR = CFG['ANCHO'], CFG['ALTO'], CFG['FPS'], CFG['DURACION_S']
N = int(round(FPS * DUR))
SS = 2
BUILD = os.path.join(HERE, 'build'); os.makedirs(BUILD, exist_ok=True)
SAFE_TOP, SAFE_BOTTOM, SAFE_RIGHT = round(.12 * H), round(.80 * H), round(.85 * W)
TAU = 2 * math.pi
FONTS = os.path.join(HERE, 'fonts')
F_HOOK, F_TXT, F_SIG = (os.path.join(FONTS, f) for f in ('UncialAntiqua-Regular.ttf', 'IMFellEnglish-Regular.ttf', 'IMFellEnglish-Italic.ttf'))
f32 = np.float32


def hx(h): h = h.lstrip('#'); return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], f32) / 255


def lum(rgb):
    c = np.asarray(rgb, np.float64); c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    return c[..., 0] * .2126 + c[..., 1] * .7152 + c[..., 2] * .0722


def cratio(a, b): return (max(a, b) + .05) / (min(a, b) + .05)
def c01(x): return np.clip(x, 0., 1.)
def ss(a, b, x): u = c01((np.asarray(x, np.float64) - a) / (b - a)); return u * u * (3 - 2 * u)
def sss(a, b, x): return float(ss(a, b, x))
def bump(a, b, c, d, x): return sss(a, b, x) * (1 - sss(c, d, x))


C = {k: hx(v) for k, v in CFG['colores'].items()}
INK, VELLUM, GOLD_MID = C['tinta'], C['vitela'], C['oro']
WL = hx('#f3eee0')                                   # blanco de plomo
ULTRA_D, ULTRA_L = hx('#14205e'), hx('#2c45b4')
LILAC, LILAC_R = hx('#b2a8c4'), hx('#7d7494')
STONE, STONE_R = hx('#a79fb4'), hx('#6f6784')
VERD, VERD_R = hx('#2d6457'), hx('#1c4239')
WOOD, WOOD_R = hx('#8a5a32'), hx('#5a3518')
ROSE, ROSE_R = hx('#d9918f'), hx('#a65e63')
VERM, VERM_R = C['bermellon'], hx('#8e2214')
RUST, RUST_R, RUST_L = hx('#8c4a24'), hx('#5c2a12'), hx('#c0703a')
LDIR = np.array([.62, -.78])                         # la luz principal (la vela) llega desde la derecha y abajo… y la luna
                                                     # desde arriba: los toques de blanco miran arriba a la derecha

# ═══════════════════ calendario (τ = tiempo del relato) ═══════════════════
TAU0 = 6.6                     # el cuadro 0 (la miniatura): alas abiertas, el engranaje de oro girando, palomas ante la luna
TWITCH = (1.0, 1.25)           # el engranaje oxidado se estremece
SPIN = (1.25, 3.0, 8.4, 10.0)  # arranca, gira, frena; da exactamente TURNS vueltas y queda en su sitio
TURNS = 3
RUST_OFF = (2.0, 3.6)          # el óxido salta
RUST_ON = (9.6, 11.6)          # y vuelve cuando deja de usarse
TOUCH = (3.2, 3.45)            # dos anillos de luz de oro salen del engranaje
WINGS = (4.2, 5.6, 8.5, 9.7)   # la máquina despliega las alas y las vuelve a plegar
FLAP = (5.4, 5.9, 8.0, 8.6)    # aleteo
FLAP_P = .9
DOVES = (5.9, 8.7)             # las palomas cruzan la luna
SWEEP = (.30, 1.40)            # (en t del vídeo) una banda de luz de oro recorre la filacteria: las letras ya se leen


def vt(tau): return round((tau - TAU0) % DUR, 3)         # τ → segundos del vídeo


def _spin_table():
    ts = np.linspace(0, DUR, 6001); v = ss(SPIN[0], SPIN[1], ts) * (1 - ss(SPIN[2], SPIN[3], ts))
    s = np.concatenate([[0], np.cumsum((v[1:] + v[:-1]) / 2)]); return ts, s / s[-1]


_ST, _SS = _spin_table()


def gear_angle(tau):
    a = TURNS * TAU * float(np.interp(tau, _ST, _SS))
    if TWITCH[0] <= tau < TWITCH[1]: a += .045 * math.sin(TAU * 2 * (tau - TWITCH[0]) / (TWITCH[1] - TWITCH[0]))
    return a


def gear_speed(tau): return float(ss(SPIN[0], SPIN[1], tau) * (1 - ss(SPIN[2], SPIN[3], tau)))
def rust_cov(tau): return float(1 - ss(*RUST_OFF, tau) + ss(*RUST_ON, tau))
def wing_open(tau): return bump(*WINGS, tau)
def flap(tau): return bump(*FLAP, tau) * math.sin(TAU * (tau - FLAP[1]) / FLAP_P)


def light_col(tau):
    amber, gw, silver = np.array([1.0, .70, .40]), np.array([1.0, .90, .66]), np.array([.80, .84, 1.0])
    act = bump(3.0, 4.0, 8.6, 9.8, tau); moon = bump(6.2, 6.9, 7.7, 8.4, tau)
    c = amber * (1 - act) + gw * act
    return (c * (1 - .6 * moon) + silver * .6 * moon).astype(f32)


def candle_I(t):
    """Llama: parpadeo periódico (frecuencias enteras por ciclo)."""
    return .88 + .06 * math.sin(TAU * 17 * t / DUR + .4) + .04 * math.sin(TAU * 41 * t / DUR + 1.3) + .03 * math.sin(TAU * 89 * t / DUR + 2.2)


def camx(t): return 5 * math.sin(TAU * t / DUR) + 1.5 * math.sin(TAU * 2 * t / DUR + .7)


# geometría
WIN = (150, 930, 470, 850)                 # ventana: x0, x1, arranque del arco, alféizar
SCROLL = (64, 872, 958, 1530)              # filacteria: x0, y0, x1, y1
TABLE_Y = 1610
GEAR_C, GEAR_R = (380., 1735.), (122, 150)                 # raíz y punta, 12 dientes (radio primitivo 136)
PIN_C, PIN_R = (380. + 204, 1735.), (58, 76)               # piñón de 6 dientes (radio primitivo 68)
CANDLE_X = 990
FLAME_C = (990., 1520.)
MACH_C = (540., 575.)
MOON = (760., 200., 78.)
PULLEYS = [(1016., 1575.), (1016., 640.)]
CRANK = (MACH_C[0] + 150, MACH_C[1] + 6, 30)


def dove_path(tau, k):
    """Paloma k: (x, y, fase del aleteo) o None."""
    a, b = DOVES; a += .35 * k; b += .35 * k
    if not a <= tau < b: return None
    u = (tau - a) / (b - a)
    x = 120 + (WIN[1] + 40 - 120) * u; y = 250 + [0, -70, 50][k] - 60 * math.sin(math.pi * u) + 10 * math.sin(TAU * 1.5 * u)
    return x, y, TAU * (tau - a) / .36 + k


# ═══════════════════ eventos (segundos del vídeo) para efectos.py ═══════════════════
def _flakes():
    r = np.random.default_rng(5); out = []
    for k in range(70):
        t0 = r.uniform(RUST_OFF[0], RUST_OFF[1] - .2); rr = r.uniform(.45, 1.0) * GEAR_R[1]; a = r.uniform(0, TAU)
        out.append((t0, rr, a, r.uniform(-30, 30), r.uniform(3, 7), r.uniform(0, TAU)))
    return out


FLAKES = _flakes()
EVENTOS = {
    'brillo_letras': list(SWEEP),
    'estremece': vt(TWITCH[0]), 'arranca': vt(SPIN[0]), 'gira_lleno': vt(SPIN[1]), 'frena': vt(SPIN[2]), 'para': vt(SPIN[3]),
    'oxido_salta': [vt(RUST_OFF[0]), vt(RUST_OFF[1])], 'oxido_vuelve': [vt(RUST_ON[0]), vt(RUST_ON[1])],
    'anillos': [vt(TOUCH[0]), vt(TOUCH[1])],
    'alas_abren': [vt(WINGS[0]), vt(WINGS[1])], 'alas_cierran': [vt(WINGS[2]), vt(WINGS[3])],
    'aleteo': [vt(FLAP[1] + k * FLAP_P) for k in range(int((FLAP[2] - FLAP[1]) / FLAP_P) + 1)],
    'palomas': [vt(DOVES[0] + .35 * k) for k in range(3)], 'palomas_fin': vt(DOVES[1] + .7),
    'escamas': [vt(f[0]) for f in FLAKES],
    'TAU0': TAU0, 'TURNS': TURNS, 'SPIN': [vt(s) for s in SPIN],
}


# ═══════════════════ dibujo: máscaras y capas pintadas ═══════════════════
def mask2(polys, box, holes=(), ellipses=(), hole_ellipses=(), lines=()):
    """Máscara booleana a 2× en la caja (x0, y0, x1, y1) de pantalla."""
    x0, y0, x1, y1 = box; im = Image.new('L', ((x1 - x0) * SS, (y1 - y0) * SS), 0); d = ImageDraw.Draw(im)
    P = lambda p: [((x - x0) * SS, (y - y0) * SS) for x, y in p]
    for p in polys: d.polygon(P(p), fill=255)
    for cx, cy, rx, ry in ellipses: d.ellipse([(cx - rx - x0) * SS, (cy - ry - y0) * SS, (cx + rx - x0) * SS, (cy + ry - y0) * SS], fill=255)
    for pts, w in lines: d.line(P(pts), fill=255, width=int(round(w * SS)), joint='curve')
    for p in holes: d.polygon(P(p), fill=0)
    for cx, cy, rx, ry in hole_ellipses: d.ellipse([(cx - rx - x0) * SS, (cy - ry - y0) * SS, (cx + rx - x0) * SS, (cy + ry - y0) * SS], fill=0)
    return np.asarray(im) > 127


def down(a):
    h, w = a.shape[0] // SS, a.shape[1] // SS
    return a.reshape(h, SS, w, SS, *a.shape[2:]).mean((1, 3)).astype(f32)


def layers(m2, rim=6., ink=2.8, hi=2.4, ldir=LDIR, hi_th=.25):
    """Pigmento plano: relleno, banda oscura interior, toques de blanco de plomo en los bordes que miran a la luz
    y contorno de tinta firme por fuera. Devuelve alfas a 1×."""
    m2p = np.pad(m2, 8 * SS)
    din = distance_transform_edt(m2p) / SS; dout = distance_transform_edt(~m2p) / SS
    gy, gx = np.gradient(gaussian_filter(din, 1.5))
    nn = np.hypot(gx, gy) + 1e-6; face = (-gx * ldir[0] - gy * ldir[1]) / nn
    sl = (slice(8 * SS, -8 * SS), slice(8 * SS, -8 * SS))
    fill = down(m2.astype(f32))
    rim_a = down((m2p & (din < rim))[sl].astype(f32))
    hi_a = down(((m2p & (din > rim + .6) & (din < rim + .6 + hi)) * c01((face - hi_th) * 3))[sl].astype(f32))
    ink_a = down(((~m2p) & (dout < ink))[sl].astype(f32))
    return dict(fill=fill, rim=rim_a, hi=hi_a, ink=ink_a)


def paint(L, body, rimc, hic=WL, inkc=INK, tint=None):
    """Capas de un pigmento → (RGB premultiplicado, alfa)."""
    f, r, h, k = L['fill'], L['rim'], L['hi'], L['ink']
    body = np.broadcast_to(body, f.shape + (3,)) if np.ndim(body) == 1 else body
    col = body * (1 - r[..., None]) + rimc * r[..., None]
    col = col * (1 - h[..., None]) + hic * h[..., None]
    A = c01(f + k); P = col * f[..., None] + inkc * k[..., None]
    return P.astype(f32), A.astype(f32)


def over(dst, box, P, A, gmask=None, G=None):
    """Compone (P, A) en dst (H×W×3) en la caja; recorta a la pantalla."""
    x0, y0 = int(box[0]), int(box[1]); h, w = A.shape
    X0, Y0, X1, Y1 = max(x0, 0), max(y0, 0), min(x0 + w, dst.shape[1]), min(y0 + h, dst.shape[0])
    if X1 <= X0 or Y1 <= Y0: return
    sl = (slice(Y0 - y0, Y1 - y0), slice(X0 - x0, X1 - x0))
    d = dst[Y0:Y1, X0:X1]; d *= (1 - A[sl][..., None]); d += P[sl]
    if gmask is not None: gmask[Y0:Y1, X0:X1] = np.maximum(gmask[Y0:Y1, X0:X1] * (1 - A[sl]), (G[sl] if G is not None else 0))


def _bbox(polys=(), ellipses=(), lines=(), pad=12):
    xs, ys = [], []
    for p in polys: xs += [q[0] for q in p]; ys += [q[1] for q in p]
    for cx, cy, rx, ry in ellipses: xs += [cx - rx, cx + rx]; ys += [cy - ry, cy + ry]
    for pts, w in lines: xs += [q[0] - w for q in pts] + [q[0] + w for q in pts]; ys += [q[1] - w for q in pts] + [q[1] + w for q in pts]
    return (int(math.floor(min(xs))) - pad, int(math.floor(min(ys))) - pad, int(math.ceil(max(xs))) + pad, int(math.ceil(max(ys))) + pad)


def shape(out, body, rimc, polys=(), ellipses=(), holes=(), hole_ellipses=(), lines=(), rim=6., ink=2.8, hi=2.4, ldir=LDIR,
          seed=None, amt=.06, hic=WL):
    """Pinta una forma de pigmento en out, en su propia caja."""
    box = _bbox(polys, ellipses, lines)
    L = layers(mask2(polys, box, holes, ellipses, hole_ellipses, lines), rim, ink, hi, ldir)
    if seed is not None: body = pigment_tex(L['fill'].shape[0], L['fill'].shape[1], body, seed, amt, coarse=False)
    Pp, Ap = paint(L, body, rimc, hic); over(out, box, Pp, Ap)


def stroke(out, pts, w, col, ink_w=2.2):
    """Trazo con contorno de tinta (cuerdas, costillas): sin transformada de distancias, más barato."""
    box = _bbox(lines=[(pts, w / 2 + ink_w + 2)], pad=4); x0, y0, x1, y1 = box
    ims = [Image.new('L', ((x1 - x0) * SS, (y1 - y0) * SS), 0) for _ in range(2)]
    P_ = [((x - x0) * SS, (y - y0) * SS) for x, y in pts]
    ImageDraw.Draw(ims[0]).line(P_, fill=255, width=int(round((w + 2 * ink_w) * SS)), joint='curve')
    ImageDraw.Draw(ims[1]).line(P_, fill=255, width=int(round(w * SS)), joint='curve')
    for q in (P_[0], P_[-1]):
        r0, r1 = (w + 2 * ink_w) * SS / 2, w * SS / 2
        ImageDraw.Draw(ims[0]).ellipse([q[0] - r0, q[1] - r0, q[0] + r0, q[1] + r0], fill=255)
        ImageDraw.Draw(ims[1]).ellipse([q[0] - r1, q[1] - r1, q[0] + r1, q[1] + r1], fill=255)
    a_o, a_c = (down(np.asarray(im, f32) / 255) for im in ims)
    Pp = INK * (a_o - a_c)[..., None] + col * a_c[..., None]; over(out, box, Pp.astype(f32), a_o)


def grain(h, w, seed, s=.9):
    r = np.random.default_rng(seed); g = gaussian_filter(r.standard_normal((h, w)), s); return (g / (np.abs(g).max() + 1e-9)).astype(f32)


def pigment_tex(h, w, body, seed, amt=.10, coarse=True):
    """Pigmento granular (granos, no ruido liso)."""
    g = grain(h, w, seed, .8); gc = grain(h, w, seed + 1, 3.0) if coarse else 0
    sp = (np.random.default_rng(seed + 2).uniform(0, 1, (h, w)) < .006).astype(f32)
    t = 1 + amt * g + amt * .8 * gc - .18 * gaussian_filter(sp, .6) * 3
    return (body[None, None, :] * t[..., None]).astype(f32)


# ═══════════════════ pan de oro ═══════════════════
class Leaf:
    """Pan de oro en cuadrados: tono por cuadrado, juntas oscuras con un canto claro, bol rojo, punzonado.
    Cada cuadrado tiene su inclinación: brilla cuando la dirección hacia la luz coincide con ella."""

    def __init__(self, h, w, sq, seed):
        r = np.random.default_rng(seed)
        yy, xx = np.mgrid[0:h, 0:w].astype(f32)
        iy = (yy // sq).astype(int); off = r.uniform(0, sq, iy.max() + 1)[iy]
        ix = ((xx + off) // sq).astype(int); nx = int(ix.max()) + 1
        self.id = (iy * nx + ix).astype(np.int32); n = int(self.id.max()) + 1
        self.n = n; self.sq = sq
        self.tone = r.uniform(.92, 1.05, n).astype(f32); self.ang = r.uniform(-math.pi, math.pi, n).astype(f32)
        self.ph = r.uniform(0, TAU, n).astype(f32); self.fq = r.integers(2, 6, n)
        cnt = np.bincount(self.id.ravel(), minlength=n).astype(f32) + 1e-6
        self.cx = np.bincount(self.id.ravel(), xx.ravel(), n) / cnt; self.cy = np.bincount(self.id.ravel(), yy.ravel(), n) / cnt
        lx, ly = (xx + off) % sq, yy % sq
        self.seam = (((lx < 1.3) | (ly < 1.3))).astype(f32) * .9
        self.ridge = (((lx >= 1.3) & (lx < 2.6)) | ((ly >= 1.3) & (ly < 2.6))).astype(f32)
        bole = (r.uniform(0, 1, (h, w)) < .004).astype(f32)
        self.bole = c01(gaussian_filter(bole, .8) * 6) * (.4 + .6 * self.seam)
        self.burn = (1 + .06 * grain(h, w, seed + 7, 1.5)).astype(f32)

    def color(self, A_sq, lc, sub=None):
        """A_sq: luz por cuadrado (0…). Oro oscuro y cálido → oro cálido, con tope (nunca blanco)."""
        ids = self.id if sub is None else self.id[sub]
        a = np.minimum(A_sq, .82)[ids][..., None]
        tone = (self.tone[ids] if sub is None else self.tone[ids])[..., None]
        dark = np.array([.40, .28, .11], f32); lit = np.array([.98, .80, .40], f32) * (.55 + .45 * lc / lc.max())
        g = (dark + (lit - dark) * a) * tone
        seam = self.seam if sub is None else self.seam[sub]; ridge = self.ridge if sub is None else self.ridge[sub]
        bole = self.bole if sub is None else self.bole[sub]; burn = self.burn if sub is None else self.burn[sub]
        g = g * (1 - .55 * seam[..., None]) + ridge[..., None] * a * .22
        g = g * (1 - bole[..., None]) + np.array([.52, .16, .08], f32) * bole[..., None]
        return (g * burn[..., None]).astype(f32)


def leaf_light(leaf, lights, cxs=None, cys=None, angs=None):
    """Luz por cuadrado. lights: lista de ('punto', x, y, I, alcance) | ('anillo', x, y, r, ancho, I) | ('banda', x, ancho, I)."""
    cx = leaf.cx if cxs is None else cxs; cy = leaf.cy if cys is None else cys; ang = leaf.ang if angs is None else angs
    A = np.full(leaf.n, .06, f32)
    for L in lights:
        if L[0] == 'punto':
            _, x, y, I, R = L; dx, dy = x - cx, y - cy; d = np.hypot(dx, dy)
            dirn = np.arctan2(dy, dx); da = np.angle(np.exp(1j * (ang - dirn)))
            A += I * (np.exp(-da ** 2 / (2 * .30 ** 2)) * 1.1 + .34) / (1 + (d / R) ** 2)
        elif L[0] == 'anillo':
            _, x, y, rr, wd, I = L; d = np.hypot(cx - x, cy - y); A += I * np.exp(-((d - rr) / wd) ** 2)
        elif L[0] == 'banda':
            _, x, wd, I = L; A += I * np.exp(-((cx + .35 * cy - x) / wd) ** 2) * (.6 + .4 * np.cos(ang))
    return A


# ═══════════════════ texto ═══════════════════
def layout_text():
    T = CFG['tipografia']; kw = (CFG.get('PALABRA_CLAVE') or '').lower()
    f_ph = ImageFont.truetype(F_TXT, T['frase_px'] * SS); f_hook = ImageFont.truetype(F_HOOK, T['gancho_px'] * SS)
    f_sig = ImageFont.truetype(F_SIG, T['firma_px'] * SS)
    lines = [l.strip() for l in CFG['FRASE'].split('|')]
    groups = {k: Image.new('L', (W * SS, H * SS), 0) for k in ('gancho', 'frase', 'clave', 'firma')}
    D = {k: ImageDraw.Draw(v) for k, v in groups.items()}; items = []
    XL = SCROLL[0] + 50; y = SCROLL[1] + 86; x = XL; tr = .10 * T['gancho_px']
    for ch in CFG['GANCHO'].upper():
        D['gancho'].text((x * SS, y * SS), ch, font=f_hook, fill=255, anchor='ls'); x += f_hook.getlength(ch) / SS + tr
    items.append(((XL, y - int(T['gancho_px'] * .78), int(x - tr), y + 6), 'gancho'))
    lh = int(T['frase_px'] * 1.10); y += 18 + int(lh * .92)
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
    y += int(T['firma_px'] * .25) - int(lh * .08)
    D['firma'].text((XL * SS, y * SS), CFG['AUTOR'], font=f_sig, fill=255, anchor='ls')
    bb = D['firma'].textbbox((XL * SS, y * SS), CFG['AUTOR'], font=f_sig, anchor='ls')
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


# ═══════════════════ piezas ═══════════════════
def gear_poly(c, r_root, r_tip, n, phase=0., pts_per=10):
    pts = []
    for k in range(n):
        a0 = phase + TAU * k / n; half = TAU / n / 2
        for a, r in [(a0 - half * .95, r_root), (a0 - half * .42, r_root), (a0 - half * .26, r_tip), (a0 + half * .26, r_tip),
                     (a0 + half * .42, r_root), (a0 + half * .95, r_root)]:
            pts.append((c[0] + r * math.cos(a), c[1] + r * math.sin(a)))
    return pts


def circle(cx, cy, r, n=48, a0=0., a1=TAU):
    return [(cx + r * math.cos(a0 + (a1 - a0) * i / n), cy + r * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]


def scallop_cloud(cx, cy, w, h, n, seed):
    """Nube festoneada medieval: base recta y lóbulos arriba."""
    r = np.random.default_rng(seed); pts = [(cx - w / 2, cy)]
    xs = np.linspace(cx - w / 2, cx + w / 2, n + 1)
    for i in range(n):
        a, b = xs[i], xs[i + 1]; m = (a + b) / 2; rr = (b - a) / 2; hh = h * (.55 + .45 * math.sin(math.pi * (i + .5) / n)) * r.uniform(.85, 1.1)
        for k in range(9):
            th = math.pi * k / 8; pts.append((m - rr * math.cos(th), cy - hh * math.sin(th) ** .8 - (h * .25)))
    pts.append((cx + w / 2, cy)); return pts


def wing_polys(root, o, fl, side, L=400.):
    """Ala de murciélago de madera y tela. o: apertura 0…1, fl: aleteo −1…1, side: +1 derecha, −1 izquierda."""
    base = math.radians(-82 + 78 * o + 16 * fl)          # 0 = horizontal; negativo = hacia arriba
    fan = .25 + .75 * o
    ribs = [(0, 1.0), (20, .86), (40, .70), (58, .54), (74, .38)]
    tips = []
    for deg, ln in ribs:
        a = base + math.radians(deg * fan)
        tips.append((root[0] + side * L * ln * math.cos(a), root[1] + L * ln * math.sin(a)))
    memb = [root, tips[0]]
    for i in range(len(tips) - 1):                        # festón entre puntas: arco hacia dentro
        (ax, ay), (bx, by) = tips[i], tips[i + 1]; mx, my = (ax + bx) / 2, (ay + by) / 2
        px, py = root[0] - mx, root[1] - my; d = math.hypot(px, py) + 1e-6
        for k in range(1, 8):
            u = k / 8; s = math.sin(math.pi * u) * .10 * math.hypot(bx - ax, by - ay)
            memb.append((ax + (bx - ax) * u + px / d * s, ay + (by - ay) * u + py / d * s))
        memb.append(tips[i + 1])
    return memb, tips


def dove_poly(x, y, ph, s=1.0):
    """Paloma de perfil volando a la derecha; ph: fase del aleteo."""
    f = math.sin(ph)
    body = [(x - 30 * s, y + 2 * s), (x - 14 * s, y - 7 * s), (x + 12 * s, y - 8 * s), (x + 22 * s, y - 14 * s), (x + 31 * s, y - 12 * s),
            (x + 36 * s, y - 8 * s), (x + 28 * s, y - 5 * s), (x + 22 * s, y + 4 * s), (x + 4 * s, y + 10 * s), (x - 16 * s, y + 8 * s),
            (x - 40 * s, y + 14 * s), (x - 44 * s, y + 4 * s)]
    wy = -34 * f
    wing = [(x - 8 * s, y - 4 * s), (x + 12 * s, y - 6 * s), (x + 4 * s, y + (wy - 10) * s), (x - 14 * s, y + (wy - 4) * s), (x - 22 * s, y + (wy * .7) * s)]
    return body, wing


# ═══════════════════ la película ═══════════════════
class Film:
    PAD = 16

    def __init__(self):
        self.tmask, self.items, self.lines = layout_text()
        self.tall = np.maximum.reduce([self.tmask[k] for k in self.tmask])
        P = self.PAD; Wp = W + 2 * P
        self.leaf = Leaf(H, Wp, 24, 3)
        self.layers = {}
        self._sky(); self._wall(); self._scroll(); self._table(); self._gear(); self._clouds()
        r = np.random.default_rng(9)
        # polvo de oro: motas que suben en la luz de la vela (periódicas)
        self.dust = [(r.uniform(560, 1080), r.uniform(0, 1), r.uniform(2.0, 4.2), r.integers(1, 3), r.uniform(0, TAU), r.uniform(10, 40)) for _ in range(90)]
        self.dust_near = [(r.uniform(0, W), r.uniform(0, 1), r.uniform(7, 13), r.uniform(0, TAU)) for _ in range(9)]

    # ── capas estáticas (con margen para el paralaje) ──
    def _blank(self):
        P = self.PAD; return np.zeros((H, W + 2 * P, 3), f32), np.zeros((H, W + 2 * P), f32), np.zeros((H, W + 2 * P), f32)

    def _sky(self):
        P = self.PAD; Wp = W + 2 * P; img = np.zeros((H, Wp, 3), f32); A = np.ones((H, Wp), f32); G = np.zeros((H, Wp), f32)
        g = grain(H, Wp, 21, .9); gc = grain(H, Wp, 22, 4)
        u = c01(.5 + .55 * g + .35 * gc)
        img[:] = ULTRA_D * (1 - u[..., None]) + ULTRA_L * u[..., None]
        img *= (.92 + .1 * c01(1 - np.mgrid[0:H, 0:Wp][0] / 900))[..., None]
        r = np.random.default_rng(23)
        for _ in range(26):                                            # estrellas de oro de ocho puntas
            cx, cy, rr = r.uniform(140 + P, 950 + P), r.uniform(30, 860), r.uniform(9, 19)
            if math.hypot(cx - P - MOON[0], cy - MOON[1]) < MOON[2] + 40: continue
            pts = []
            for k in range(16):
                a = TAU * k / 16 + r.uniform(0, .3); rad = rr if k % 2 == 0 else rr * .42
                pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
            box = (int(cx - rr - 8), int(cy - rr - 8), int(cx + rr + 8), int(cy + rr + 8))
            Lr = layers(mask2([pts], box), rim=1.5, ink=1.6, hi=0)
            x0, y0, x1, y1 = box; sl = (slice(y0, y1), slice(x0, x1))
            img[sl] = img[sl] * (1 - Lr['ink'][..., None]) + INK * Lr['ink'][..., None]
            G[sl] = np.maximum(G[sl], Lr['fill'] * (1 - .45 * Lr['rim']))
        for _ in range(60):                                            # tríos de puntos de blanco de plomo
            cx, cy = r.uniform(150 + P, 940 + P), r.uniform(40, 860)
            for k in range(3):
                a = TAU * k / 3 + r.uniform(0, 1); px, py = cx + 4 * math.cos(a), cy + 4 * math.sin(a)
                yy, xx = np.ogrid[int(py) - 4:int(py) + 5, int(px) - 4:int(px) + 5]
                d = np.hypot(xx - px, yy - py); a_ = c01(2.3 - d)[..., None] * .8
                img[int(py) - 4:int(py) + 5, int(px) - 4:int(px) + 5] = img[int(py) - 4:int(py) + 5, int(px) - 4:int(px) + 5] * (1 - a_) + LILAC * 1.1 * a_
        # luna de plata con un toque de blanco
        mx, my, mr = MOON[0] + P, MOON[1], MOON[2]; box = (int(mx - mr - 10), int(my - mr - 10), int(mx + mr + 10), int(my + mr + 10))
        Lm = layers(mask2([], box, ellipses=[(mx, my, mr, mr)]), rim=9, ink=3.2, hi=3, ldir=np.array([-.6, -.8]))
        Pm, Am = paint(Lm, pigment_tex(Lm['fill'].shape[0], Lm['fill'].shape[1], hx('#d9d8e6'), 25, .05), hx('#9c9ab8'))
        over(img, box, Pm, Am)
        cres = mask2([], box, ellipses=[(mx, my, mr - 14, mr - 14)], hole_ellipses=[(mx + 18, my - 6, mr - 12, mr - 6)])
        cr = down(cres.astype(f32)) * .35; x0, y0, x1, y1 = box
        img[y0:y1, x0:x1] = img[y0:y1, x0:x1] * (1 - cr[..., None]) + WL * cr[..., None]
        self.layers['sky'] = (img, A, G, .35)

    def _clouds(self):
        self.clouds = []
        for k, (w_, h_, n_, y_, x_) in enumerate([(300, 46, 5, 470, 0.), (230, 38, 4, 700, .45), (190, 32, 4, 110, .7)]):
            pts = scallop_cloud(w_ / 2 + 14, h_ * 1.4 + 14, w_, h_, n_, 30 + k)
            box = (0, 0, int(w_ + 28), int(h_ * 1.4 + 26))
            Lc = layers(mask2([pts], box), rim=5, ink=2.6, hi=2.2, ldir=np.array([-.4, -.9]))
            Pc, Ac = paint(Lc, pigment_tex(box[3], box[2], hx('#e9e6f0'), 31 + k, .05), hx('#a6a2c2'))
            self.clouds.append((Pc, Ac, y_, x_, w_))

    def _wall(self):
        P = self.PAD; Wp = W + 2 * P; x0w, x1w, ys, sill = WIN
        img = pigment_tex(H, Wp, VERD, 41, .08); A = np.ones((H, Wp), f32); G = np.zeros((H, Wp), f32)
        yy, xx = np.mgrid[0:H, 0:Wp].astype(f32)
        # rombos de oro (diaper) con puntos de bermellón
        s = 92; u, v = (xx + yy) % s, (xx - yy) % s
        line = (np.minimum(u, s - u) < 2.2) | (np.minimum(v, s - v) < 2.2)
        G = line.astype(f32) * .9
        ink_l = ((np.minimum(u, s - u) >= 2.2) & (np.minimum(u, s - u) < 3.4)) | ((np.minimum(v, s - v) >= 2.2) & (np.minimum(v, s - v) < 3.4))
        img[ink_l & ~line] = img[ink_l & ~line] * .55
        dots = c01(4.5 - np.hypot(((xx + yy) % s) - s / 2, ((xx - yy) % s) - s / 2) / 1.2)
        img = img * (1 - dots[..., None]) + VERM * dots[..., None]; G *= (1 - dots)
        # ventana ojival: el hueco deja ver el cielo
        R = (x1w - x0w) * .55
        def arch(x0_, x1_, ys_, sill_, Rr):
            """Arco ojival: dos arcos de radio Rr con centro en la línea de arranque."""
            xm = (x0_ + x1_) / 2; cL, cR = x0_ + Rr, x1_ - Rr
            aL, aR = math.acos((xm - cL) / Rr), math.acos((xm - cR) / Rr)
            pts = [(x0_, sill_), (x0_, ys_)]
            pts += [(cL + Rr * math.cos(th), ys_ - Rr * math.sin(th)) for th in np.linspace(math.pi, aL, 40)]
            pts += [(cR + Rr * math.cos(th), ys_ - Rr * math.sin(th)) for th in np.linspace(aR, 0, 40)]
            return pts + [(x1_, ys_), (x1_, sill_)]
        inner = [(x + P, y) for x, y in arch(x0w, x1w, ys, sill, R)]
        outer = [(x + P, y) for x, y in arch(x0w - 34, x1w + 34, ys, sill + 30, R + 34)]
        hole = down(mask2([inner], (0, 0, Wp, H)).astype(f32))
        Ls = layers(mask2([outer], (0, 0, Wp, H), holes=[inner]), rim=7, ink=3.0, hi=2.6)
        Ps, As = paint(Ls, pigment_tex(H, Wp, STONE, 43, .07), STONE_R)
        img = img * (1 - As[..., None]) + Ps; G *= (1 - As)
        A = c01(1 - hole); G *= (1 - hole)
        self.win_hole = hole
        self.layers['wall'] = (img * A[..., None], A, G * A, .6)

    def _scroll(self):
        P = self.PAD; Wp = W + 2 * P; x0, y0, x1, y1 = SCROLL; x0 += P; x1 += P
        img = np.zeros((H, Wp, 3), f32); A = np.zeros((H, Wp), f32); G = np.zeros((H, Wp), f32)
        top = [(x, y0 + 7 * math.sin(TAU * (x - x0) / 430)) for x in np.linspace(x0, x1, 40)]
        bot = [(x, y1 + 7 * math.sin(TAU * (x - x0) / 430 + 1.4)) for x in np.linspace(x1, x0, 40)]
        body = top + bot
        box = (0, 0, Wp, H)
        Lb = layers(mask2([body], box), rim=8, ink=3.0, hi=2.6)
        vel = pigment_tex(H, Wp, VELLUM, 51, .035, coarse=False)
        Pb, Ab = paint(Lb, vel, hx('#cdb88f'))
        img = img * (1 - Ab[..., None]) + Pb; A = c01(A + Ab)
        # filete de oro con doble línea de tinta, separado del texto
        m_o = mask2([[(x0 + 18, y0 + 20), (x1 - 18, y0 + 20), (x1 - 18, y1 - 18), (x0 + 18, y1 - 18)]], box,
                    holes=[[(x0 + 27, y0 + 29), (x1 - 27, y0 + 29), (x1 - 27, y1 - 27), (x0 + 27, y1 - 27)]])
        Lf = layers(m_o, rim=1.5, ink=1.6, hi=0)
        img = img * (1 - Lf['ink'][..., None]) + INK * Lf['ink'][..., None]; G = np.maximum(G, Lf['fill'] * (1 - .5 * Lf['rim']))
        for cx, cy in [(x0 + 22, y0 + 24), (x1 - 22, y0 + 24), (x0 + 22, y1 - 22), (x1 - 22, y1 - 22)]:   # rosetas de bermellón
            m = mask2([], (int(cx - 16), int(cy - 16), int(cx + 16), int(cy + 16)), ellipses=[(cx, cy, 10, 10)])
            Lr = layers(m, rim=3, ink=2.2, hi=1.5); Pr, Ar = paint(Lr, VERM, VERM_R)
            b = (int(cx - 16), int(cy - 16)); sl = (slice(b[1], b[1] + 32), slice(b[0], b[0] + 32))
            img[sl] = img[sl] * (1 - Ar[..., None]) + Pr; G[sl] *= (1 - Ar)
            for k in range(6):
                a = TAU * k / 6; px, py = cx + 14 * math.cos(a), cy + 14 * math.sin(a)
                yy, xx = np.ogrid[int(py) - 3:int(py) + 4, int(px) - 3:int(px) + 4]; d = c01(2.2 - np.hypot(xx - px, yy - py))[..., None]
                img[int(py) - 3:int(py) + 4, int(px) - 3:int(px) + 4] = img[int(py) - 3:int(py) + 4, int(px) - 3:int(px) + 4] * (1 - d) + WL * d
        # extremos enrollados
        for ex, sgn in [(x0, -1), (x1, 1)]:
            cx = ex + sgn * 8
            roll = [(cx - 22, y0 - 16), (cx + 22, y0 - 16), (cx + 22, y1 + 16), (cx - 22, y1 + 16)]
            Lr = layers(mask2([roll], box), rim=7, ink=3.0, hi=2.4)
            Pr, Ar = paint(Lr, pigment_tex(H, Wp, hx('#e2d2ad'), 52, .04, coarse=False), hx('#b39a6c'))
            img = img * (1 - Ar[..., None]) + Pr; A = c01(A + Ar); G *= (1 - Ar)
            for yy_ in (y0 - 16, y1 + 16):
                m = mask2([], (int(cx - 30), int(yy_ - 12), int(cx + 30), int(yy_ + 12)), ellipses=[(cx, yy_, 22, 8)])
                Le = layers(m, rim=3, ink=2.6, hi=0); Pe, Ae = paint(Le, hx('#b39a6c'), hx('#7d6440'))
                sl = (slice(int(yy_ - 12), int(yy_ + 12)), slice(int(cx - 30), int(cx + 30)))
                img[sl] = img[sl] * (1 - Ae[..., None]) + Pe; A[sl] = c01(A[sl] + Ae)
        # el texto: tinta parda, la palabra clave en bermellón oscuro (sobre la vitela, a 1×, en su sitio de pantalla)
        tm = self.tmask; sl = (slice(0, H), slice(P, P + W))
        for k, col in [('gancho', C['clave']), ('frase', INK), ('clave', C['clave']), ('firma', INK)]:
            m = tm[k][..., None]; img[sl] = img[sl] * (1 - m) + col * m
        self.layers['scroll'] = (img, A, G, 0.)                     # la filacteria no se desplaza: el texto queda fijo

    def _table(self):
        P = self.PAD; Wp = W + 2 * P; img = np.zeros((H, Wp, 3), f32); A = np.zeros((H, Wp), f32); G = np.zeros((H, Wp), f32)
        box = (0, 0, Wp, H)
        top = [(0, TABLE_Y), (Wp, TABLE_Y), (Wp, 1862), (0, 1862)]
        Lt = layers(mask2([top], box), rim=9, ink=3.2, hi=2.8)
        wood = pigment_tex(H, Wp, WOOD, 61, .08)
        yy = np.mgrid[0:H, 0:Wp][0].astype(f32); vein = .05 * np.sin(yy / 7 + 2 * grain(H, Wp, 62, 6) * 6)
        Pt, At = paint(Lt, wood * (1 + vein[..., None]), WOOD_R)
        img = img * (1 - At[..., None]) + Pt; A = c01(A + At)
        front = [(0, 1862), (Wp, 1862), (Wp, H + 10), (0, H + 10)]
        Lf = layers(mask2([front], box), rim=6, ink=3.0, hi=2.4)
        Pf, Af = paint(Lf, pigment_tex(H, Wp, VERM, 63, .06), VERM_R)
        img = img * (1 - Af[..., None]) + Pf; A = c01(A + Af)
        for x in range(20, Wp, 36):                                    # perlas de blanco de plomo en el canto
            yy_, xx_ = np.ogrid[1885:1898, x - 6:x + 7]; d = c01(3.2 - np.hypot(xx_ - x, yy_ - 1891.5))[..., None]
            img[1885:1898, x - 6:x + 7] = img[1885:1898, x - 6:x + 7] * (1 - d) + WL * d
        # soporte del engranaje y del piñón (madera)
        for cx, cy, w_ in [(GEAR_C[0], GEAR_C[1], 30), (PIN_C[0], PIN_C[1], 22)]:
            leg = [(cx - w_ * .4, cy), (cx + w_ * .4, cy), (cx + w_ * 1.6, 1840), (cx - w_ * 1.6, 1840)]
            Ll = layers(mask2([leg], box), rim=6, ink=3.0, hi=2.2)
            Pl, Al = paint(Ll, wood * .82, WOOD_R)
            img = img * (1 - Al[..., None]) + Pl; A = c01(A + Al)
        # candelero de oro y vela
        cx = CANDLE_X + P
        stick = [(cx - 70, 1832), (cx + 70, 1832), (cx + 54, 1806), (cx + 14, 1798), (cx + 10, 1640), (cx + 34, 1632), (cx + 34, 1620),
                 (cx - 34, 1620), (cx - 34, 1632), (cx - 10, 1640), (cx - 14, 1798), (cx - 54, 1806)]
        Ls = layers(mask2([stick], box), rim=4, ink=3.0, hi=0)
        img = img * (1 - Ls['ink'][..., None]) + INK * Ls['ink'][..., None]; A = c01(A + Ls['fill'] + Ls['ink'])
        G = np.maximum(G, Ls['fill'] * (1 - .55 * Ls['rim']))
        candle = [(cx - 17, 1622), (cx + 17, 1622), (cx + 17, 1545), (cx + 4, 1539), (cx - 17, 1543)]
        Lc = layers(mask2([candle], box), rim=6, ink=2.8, hi=2.4)
        Pc, Ac = paint(Lc, pigment_tex(H, Wp, hx('#eee6d2'), 64, .03, coarse=False), hx('#c2b08e'))
        img = img * (1 - Ac[..., None]) + Pc; A = c01(A + Ac); G *= (1 - Ac)
        # tintero y pluma
        ix_ = 760 + P
        pot = [(ix_ - 34, 1838), (ix_ + 34, 1838), (ix_ + 30, 1790), (ix_ + 16, 1780), (ix_ - 16, 1780), (ix_ - 30, 1790)]
        Lp = layers(mask2([pot], box), rim=6, ink=2.8, hi=2.4); Pp, Ap = paint(Lp, pigment_tex(H, Wp, hx('#2e3f86'), 65, .06), hx('#1b2658'))
        img = img * (1 - Ap[..., None]) + Pp; A = c01(A + Ap)
        quill = [(ix_ + 2, 1786), (ix_ + 8, 1784), (ix_ + 150, 1590), (ix_ + 176, 1560), (ix_ + 162, 1600), (ix_ + 120, 1660)]
        Lq = layers(mask2([quill], box), rim=5, ink=2.6, hi=2.2); Pq, Aq = paint(Lq, pigment_tex(H, Wp, hx('#ece7dc'), 66, .04), hx('#b7aea0'))
        img = img * (1 - Aq[..., None]) + Pq; A = c01(A + Aq)
        self.layers['table'] = (img, A, G * (A > 0), 1.0)

    def _gear(self):
        """Engranaje y piñón en su propio espacio (se giran cada cuadro): oro en cuadrados, huecos entre los radios."""
        self.sprites = {}
        for name, (R0, R1), n, holes in [('gear', GEAR_R, 12, 6), ('pin', PIN_R, 6, 0)]:
            S = int(R1 * 2 + 24); c = (S / 2, S / 2); box = (0, 0, S, S)
            poly = gear_poly(c, R0, R1, n)
            hl = []
            if holes:
                for k in range(holes):
                    a0, a1 = TAU * k / holes + .2, TAU * (k + 1) / holes - .2
                    hl.append(circle(c[0], c[1], R0 - 34, 16, a0, a1)[::-1] + circle(c[0], c[1], 52, 8, a0 + .12, a1 - .12))
            m = mask2([poly], box, holes=hl, hole_ellipses=[(c[0], c[1], 14, 14)])
            Lg = layers(m, rim=5, ink=3.0, hi=0)
            leaf = Leaf(S, S, 24 if name == 'gear' else 19, 70 + n)
            hub = down(mask2([], box, ellipses=[(c[0], c[1], 34, 34)], hole_ellipses=[(c[0], c[1], 14, 14)]).astype(f32))
            # óxido: campo de ruido; aparece donde el ruido supera 1 − cobertura (empieza en las juntas y crece)
            rn = grain(S, S, 80 + n, 3.5) * .7 + grain(S, S, 81 + n, 1.2) * .3
            rn = (rn - rn.min()) / (rn.max() - rn.min())
            rtex = pigment_tex(S, S, RUST, 82 + n, .18)
            spots = c01((grain(S, S, 83 + n, 1.0) - .35) * 4)[..., None]
            rtex = rtex * (1 - spots * .5) + RUST_L * spots * .5
            pits = c01((grain(S, S, 84 + n, .7) - .55) * 5)[..., None]
            rtex = rtex * (1 - pits) + RUST_R * pits
            self.sprites[name] = dict(S=S, L=Lg, leaf=leaf, rn=rn.astype(f32), rtex=rtex.astype(f32), hub=hub)

    # ── luz por cuadro ──
    def lights(self, t, tau, shift=0.):
        I = candle_I(t); fx, fy = FLAME_C[0] + self.PAD - shift, FLAME_C[1]
        L = [('punto', fx, fy, 1.15 * I, 520), ('punto', MOON[0] + self.PAD, MOON[1], .25, 500)]
        for t0 in TOUCH:
            if t0 <= tau < t0 + 1.4:
                L.append(('anillo', GEAR_C[0] + self.PAD, GEAR_C[1], (tau - t0) * 620, 46, .9 * (1 - (tau - t0) / 1.4)))
        if SWEEP[0] <= t < SWEEP[1]:
            u = (t - SWEEP[0]) / (SWEEP[1] - SWEEP[0])
            L.append(('banda', -200 + u * 2000, 90, .9 * math.sin(math.pi * u)))
        return L

    def frame(self, phi, n=0):
        t = phi * DUR; tau = (t + TAU0) % DUR; cx = camx(t); lc = light_col(tau); P = self.PAD
        out = np.zeros((H, W, 3), f32)
        leaf = self.leaf
        A_sq = leaf_light(leaf, self.lights(t, tau))
        tw = .5 + .5 * np.sin(TAU * leaf.fq * t / DUR + leaf.ph)                      # titileo de las estrellas
        A_sky = A_sq + .55 * tw ** 3

        def put(name, extra=None):
            img, A, G, par = self.layers[name]
            s = int(round(-cx * par)); sl = slice(P + s, P + s + W)
            im, a, g = img[:, sl], A[:, sl], G[:, sl]
            res = out * (1 - a[..., None]) + im
            gi = g > .01
            if gi.any():
                ys, xs = np.nonzero(gi); sub = (ys, xs + P + s)
                gc = leaf.color(A_sky if name == 'sky' else A_sq, lc, sub=sub)
                gg = g[gi][..., None]; res[gi] = res[gi] * (1 - gg) + gc * gg
            out[:] = res

        # cielo, nubes, palomas
        put('sky')
        for Pc, Ac, y_, x_, w_ in self.clouds:
            span = WIN[1] - WIN[0] + w_ + 80; xx = WIN[0] - w_ - 40 + ((x_ + t / DUR) % 1) * span - cx * .45
            over(out, (int(round(xx)), int(y_ - Ac.shape[0] / 2)), Pc, Ac)
        for k in range(3):
            d = dove_path(tau, k)
            if d is None: continue
            body, wing = dove_poly(d[0] - cx * .45, d[1], d[2], .95)
            shape(out, hx('#efece6'), hx('#9e9ab4'), polys=[body], rim=4, ink=2.6, hi=1.8, ldir=np.array([-.3, -.95]))
            shape(out, hx('#f4f1ea'), hx('#a8a3bf'), polys=[wing], rim=4, ink=2.6, hi=1.8, ldir=np.array([-.3, -.95]))
            ex, ey = d[0] - cx * .45 + 24, d[1] - 10
            out[int(ey) - 1:int(ey) + 2, int(ex) - 1:int(ex) + 2] = INK
        # pared y ventana
        put('wall')
        # la máquina voladora colgada ante la ventana
        self.draw_machine(out, tau, cx * .75)
        # cuerda desde el piñón: polea de la pared, sube, polea alta, manivela de la máquina
        self.draw_cord(out, tau, cx)
        # la filacteria con el texto
        put('scroll')
        # la mesa (vela, candelero, tintero)
        put('table')
        # engranaje y piñón
        ang = gear_angle(tau); cov = rust_cov(tau)
        self.draw_gear(out, 'gear', (GEAR_C[0] - cx, GEAR_C[1]), ang, cov, t, tau, lc)
        self.draw_gear(out, 'pin', (PIN_C[0] - cx, PIN_C[1]), -2 * ang + math.pi / 6, cov, t, tau, lc)
        # escamas de óxido que caen
        for t0, rr, a, vx, sz, sp in FLAKES:
            age = tau - t0
            if not 0 <= age < 1.6: continue
            a2 = a + gear_angle(t0); x = GEAR_C[0] - cx + rr * math.cos(a2) + vx * age; y = GEAR_C[1] + rr * math.sin(a2) + 600 * age * age
            if y > 1850: continue
            s_ = sz * (.6 + .4 * abs(math.cos(sp + 9 * age)))
            x0, y0 = int(x - s_ / 2), int(y - sz / 2)
            out[y0 - 1:y0 + int(sz) + 1, x0 - 1:x0 + int(s_) + 2] = INK
            out[y0:y0 + int(sz), x0:x0 + int(s_) + 1] = RUST_L if (int(sp * 10) % 2) else RUST
        # llama de la vela
        self.draw_flame(out, t, cx)
        # polvo de oro en la luz de la vela
        self.draw_dust(out, t, tau, cx, lc)
        # luz: la vela tiñe con su color (la miniatura no se aclara: el brillo lo pone el oro)
        yy, xx = np.ogrid[0:H, 0:W]
        I = candle_I(t); d2 = ((xx - FLAME_C[0] + cx) ** 2 + (yy - FLAME_C[1]) ** 2) / (2 * 520. ** 2)
        warm = (np.exp(-d2) * .10 * I).astype(f32)
        tint = (lc / lc.mean()).astype(f32)
        out *= (1 + warm[..., None] * (tint - .7)[None, None, :] + .035 * (tint - 1)[None, None, :])
        # textura de pintura y viñeta muy suave hacia el ultramar
        vig = c01(np.hypot((xx - W / 2) / (W * .8), (yy - H * .5) / (H * .62)) - .55)
        out = out * (1 - .22 * vig[..., None]) + ULTRA_D * .22 * vig[..., None] * .4
        gr = np.random.default_rng(n % (N - 1)).normal(0, 1, (H // 2, W // 2)).astype(f32)
        out += np.repeat(np.repeat(gr, 2, 0), 2, 1)[..., None] * .005
        return np.clip(out, 0, 1).astype(f32)

    def draw_machine(self, out, tau, sh):
        o = wing_open(tau); fl = flap(tau); lift = 16 * bump(*FLAP, tau) + 6 * fl * o
        mx, my = MACH_C[0] - sh, MACH_C[1] - lift
        for ax in (-120, 120):                                                   # cuerdas de las que cuelga
            stroke(out, [(mx + ax * 1.4, 0), (mx + ax, my - 30)], 3.2, hx('#c2a473'), 1.6)
        membs, ribs = [], []
        for side in (-1, 1):                                                     # alas: tela rosada, costillas de madera
            root = (mx + side * 100, my - 12); memb, tips = wing_polys(root, o, fl, side)
            membs.append(memb); ribs.append((root, tips))
        shape(out, ROSE, ROSE_R, polys=membs, rim=7, ink=3.0, hi=2.4, seed=91, amt=.05)
        for root, tips in ribs:
            for i, tp in enumerate(tips): stroke(out, [root, tp], 6.5 if i == 0 else 4.0, WOOD, 2.0)
            for tp in tips[1:]:
                x, y = int(tp[0]), int(tp[1])
                if 3 <= x < W - 3 and 3 <= y < H - 3:
                    yy, xx = np.ogrid[y - 3:y + 4, x - 3:x + 4]; d = c01(2.4 - np.hypot(xx - tp[0], yy - tp[1]))[..., None]
                    out[y - 3:y + 4, x - 3:x + 4] = out[y - 3:y + 4, x - 3:x + 4] * (1 - d) + WL * d
        hull = [(mx - 150, my - 22), (mx + 150, my - 22), (mx + 128, my + 22), (mx + 80, my + 40), (mx - 80, my + 40), (mx - 128, my + 22)]
        shape(out, WOOD, WOOD_R, polys=[hull], rim=7, ink=3.2, hi=2.6, seed=92, amt=.07)
        shape(out, VERM, VERM_R, polys=[[(mx - 140, my - 6), (mx + 140, my - 6), (mx + 136, my + 4), (mx - 136, my + 4)]], rim=2, ink=1.6, hi=0)
        shape(out, WOOD, WOOD_R, polys=[[(mx - 7, my - 22), (mx + 7, my - 22), (mx + 5, my - 150), (mx - 5, my - 150)]], rim=2, ink=2.4, hi=1.5)
        shape(out, VERM, VERM_R, polys=[[(mx + 5, my - 150), (mx + 54, my - 138), (mx + 5, my - 122)]], rim=3, ink=2.4, hi=1.5)
        ca = 2 * gear_angle(tau); kx, ky, kr = CRANK[0] - sh, CRANK[1] - lift, CRANK[2]
        spokes = [([(kx, ky), (kx + kr * math.cos(ca + TAU * k / 6), ky + kr * math.sin(ca + TAU * k / 6))], 3.5) for k in range(6)]
        shape(out, hx('#7a4f2c'), WOOD_R, ellipses=[(kx, ky, kr, kr)], hole_ellipses=[(kx, ky, kr - 7, kr - 7)], lines=spokes, rim=1.5, ink=2.4, hi=0)

    def draw_cord(self, out, tau, cx):
        P1, P2 = PULLEYS; lift = 16 * bump(*FLAP, tau) + 6 * flap(tau) * wing_open(tau)
        pts = [(PIN_C[0] + 40 - cx, PIN_C[1] - 30), (P1[0] - cx, P1[1]), (P2[0] - cx * .7, P2[1]), (CRANK[0] - cx * .75, CRANK[1] - CRANK[2] - lift)]
        stroke(out, pts, 4.0, hx('#c5a676'), 1.7)
        s0 = gear_angle(tau) * 40                                                # marcas que corren con la cuerda
        for (ax, ay), (bx_, by) in zip(pts[:-1], pts[1:]):
            Lseg = math.hypot(bx_ - ax, by - ay)
            for k in range(int(Lseg // 34) + 1):
                u = ((k * 34 + s0) % Lseg) / Lseg; x, y = ax + (bx_ - ax) * u, ay + (by - ay) * u
                out[int(y) - 1:int(y) + 2, int(x) - 1:int(x) + 2] = INK
        for (px, py), f in [(P1, 1.), (P2, .7)]:
            px -= cx * f
            shape(out, hx('#8a8496'), hx('#5d5768'), ellipses=[(px, py, 16, 16)], hole_ellipses=[(px, py, 5, 5)], rim=4, ink=2.6, hi=1.8)

    def draw_gear(self, out, name, c, ang, cov, t, tau, lc):
        sp = self.sprites[name]; S = sp['S']; Lg = sp['L']; leaf = sp['leaf']
        # luz en el espacio del engranaje: cada cuadrado gira con él
        ca, sa = math.cos(ang), math.sin(ang)
        ux, uy = leaf.cx - S / 2, leaf.cy - S / 2
        cxs = c[0] + ca * ux - sa * uy + self.PAD; cys = c[1] + sa * ux + ca * uy
        A_sq = leaf_light(leaf, self.lights(t, tau), cxs, cys, leaf.ang + ang)
        gold = leaf.color(A_sq, lc)
        rust = c01((sp['rn'] - (1 - cov)) * 14 + (cov > .999) * 9)[..., None] * (cov > 1e-3)
        body = gold * (1 - rust) + sp['rtex'] * rust
        hub = sp['hub'][..., None]; body = body * (1 - hub * .45) + hx('#3b2a1c') * hub * .45
        P_, A_ = paint(Lg, body, gold * .55 * (1 - rust) + RUST_R * rust)
        # pernos: puntos punzonados alrededor del cubo
        # gira el sprite a pantalla
        R = S / 2 + 2; x0, y0 = int(c[0] - R), int(c[1] - R); x1, y1 = int(c[0] + R) + 1, int(c[1] + R) + 1
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(f32); dx, dy = xx - c[0], yy - c[1]
        sx = ca * dx + sa * dy + S / 2 - .5; sy = -sa * dx + ca * dy + S / 2 - .5
        def warp(a): return map_coordinates(a, [sy, sx], order=1, mode='constant', cval=0.)
        Aw = warp(A_); Pw = np.stack([warp(P_[..., k]) for k in range(3)], -1)
        over(out, (x0, y0), Pw.astype(f32), Aw.astype(f32))

    def draw_flame(self, out, t, cx):
        fx, fy = FLAME_C[0] - cx, FLAME_C[1]; I = candle_I(t)
        sw = 4 * math.sin(TAU * 7 * t / DUR) + 2.5 * math.sin(TAU * 23 * t / DUR + 1)
        hgt = 46 * (.85 + .3 * (I - .88) / .13)
        outer = [(fx - 13, fy + 12), (fx - 15, fy), (fx - 8, fy - hgt * .5), (fx + sw, fy - hgt), (fx + 8, fy - hgt * .5), (fx + 15, fy), (fx + 13, fy + 12), (fx, fy + 17)]
        inner = [(fx - 6, fy + 10), (fx - 7, fy + 2), (fx + sw * .5, fy - hgt * .55), (fx + 7, fy + 2), (fx + 6, fy + 10), (fx, fy + 13)]
        bx = (int(fx - 90), int(fy - 120), int(fx + 90), int(fy + 60))
        # halo pequeño y cálido (la vela es la fuente de luz)
        yy, xx = np.mgrid[bx[1]:bx[3], bx[0]:bx[2]].astype(f32)
        hal = np.exp(-((xx - fx) ** 2 + (yy - fy + 14) ** 2) / (2 * 34. ** 2)) * .20 * I
        Y0, Y1, X0, X1 = max(bx[1], 0), min(bx[3], H), max(bx[0], 0), min(bx[2], W)
        out[Y0:Y1, X0:X1] += (hal[Y0 - bx[1]:Y1 - bx[1], X0 - bx[0]:X1 - bx[0]])[..., None] * np.array([1., .62, .25], f32)
        shape(out, hx('#ee7a26'), hx('#c4421a'), polys=[outer], rim=4, ink=2.2, hi=0)
        shape(out, hx('#fbe7a6'), hx('#f6c55c'), polys=[inner], rim=2, ink=0, hi=0)
        out[int(fy + 12):int(fy + 22), int(fx) - 1:int(fx) + 2] = INK            # pabilo

    def draw_dust(self, out, t, tau, cx, lc):
        I = candle_I(t); gold_lit = np.array([.98, .82, .44], f32) * (.6 + .4 * lc / lc.max())
        txm = self.tall
        for x0, y0, v, sz, ph, amp in self.dust:
            y = 1880 - ((y0 + v * t / DUR) % 1) * 1300                        # sube en ciclos enteros
            x = x0 + amp * math.sin(TAU * 2 * t / DUR + ph) - cx * 1.2
            d = math.hypot(x - FLAME_C[0], y - FLAME_C[1]); g = math.exp(-(d / 420) ** 2) * I
            tw = .5 + .5 * math.sin(TAU * 5 * t / DUR + ph * 3)
            if g * tw < .05 or not (0 <= x < W - 4 and 0 <= y < H - 4): continue
            xi, yi = int(x), int(y)
            if txm[yi - 4:yi + 6, xi - 4:xi + 6].max() > .01: continue           # el polvo no tapa las letras
            a = min(1., g * (.4 + .9 * tw))
            out[yi:yi + sz + 1, xi:xi + sz + 1] = out[yi:yi + sz + 1, xi:xi + sz + 1] * (1 - a) + gold_lit * a
        for x0, y0, r_, ph in self.dust_near:                                 # motas cercanas, desenfocadas
            y = H - ((y0 + 1 * t / DUR) % 1) * (H + 200) + 100; x = x0 + 30 * math.sin(TAU * t / DUR + ph) - cx * 2.2
            b = (int(x - 3 * r_), int(y - 3 * r_), int(x + 3 * r_), int(y + 3 * r_))
            if b[0] < 0 or b[1] < 0 or b[2] >= W or b[3] >= H: continue
            yy, xx = np.mgrid[b[1]:b[3], b[0]:b[2]].astype(f32)
            m = np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * r_ ** 2)) * .16
            m *= (1 - txm[b[1]:b[3], b[0]:b[2]] * 0) * (1 - c01(gaussian_filter(txm[b[1]:b[3], b[0]:b[2]], 6) * 40))
            out[b[1]:b[3], b[0]:b[2]] += m[..., None] * gold_lit

    def contrast_check(self, img):
        Lm = lum(img); worst = (99., '')
        from scipy.ndimage import minimum_filter, maximum_filter
        for bb, name in self.items:
            x0, y0, x1, y1 = (int(round(v)) for v in bb)
            x0, y0 = max(x0 - 6, 0), max(y0 - 6, 0); x1, y1 = min(x1 + 6, W), min(y1 + 6, H)
            tm = self.tall[y0:y1, x0:x1]; core = minimum_filter(tm, 3) > .95
            if not core.any(): core = tm > .9
            bgm = (maximum_filter(tm, 7) < .02) & (maximum_filter(tm, 13) > .02)
            lt, lb = Lm[y0:y1, x0:x1][core], Lm[y0:y1, x0:x1][bgm]
            if len(lt) and len(lb): worst = min(worst, (cratio(np.percentile(lt, 98), np.percentile(lb, 2)), name))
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
