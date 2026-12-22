#!/usr/bin/env python3
"""Alquimia Visual — renderizador en estilo Silhouette Rhythm (siluetas negras contra un atardecer saturado).

Lee config.json y:
  * valida las reglas de ALQUIMIA.md (palabras, líneas, tamaño, zona segura, contraste ≥ 7:1 en cada cuadro);
  * cámara estenopeica nivelada sobre el mar (focal larga): cielo en dos rampas (oro→carmesí, magenta→violeta)
    mezcladas por la fase del cielo, vetas de nubes en perspectiva iluminadas por el lado del sol, disco solar;
    mar que refleja el cielo con oleaje, columna de destellos bajo el sol, olas grandes que rompen contra la roca;
  * METAFORA "roca-frente-al-mar": una persona medita de perfil sobre una roca, contra el sol. No se mueve nunca;
    solo el viento le mueve el pelo. Las olas golpean la roca y salpican gotas a contraluz (cuentas brillantes);
  * EL CONGELADO: en cada golpe se detiene el tiempo del mar (olas, gotas, bruma, destellos, gaviotas, nubes, pelo);
    el cielo sigue y, durante el congelado, cambia de color más deprisa; la cámara sigue derivando (paralaje);
  * rayos de luz cortados por la silueta, borde de luz del lado del sol, halo, reflejo invertido y ondulado;
  * todo es cíclico: φ = (n mod (N-1)) / (N-1); el último cuadro es, bit a bit, el primero;
  * codifica en H.264 (-qp 14) y guarda la miniatura PNG del cuadro 0.
EVENTOS y timeline() dan los tiempos de los golpes, los congelados y las gotas: efectos.py los lee de aquí.
"""
import argparse, hashlib, json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, maximum_filter, minimum_filter, map_coordinates, zoom

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
W, H, FPS, DUR = CFG['ANCHO'], CFG['ALTO'], CFG['FPS'], CFG['DURACION_S']
N = int(round(FPS * DUR))
BUILD = os.path.join(HERE, 'build'); os.makedirs(BUILD, exist_ok=True)
SAFE_TOP, SAFE_BOTTOM, SAFE_RIGHT = round(.12 * H), round(.80 * H), round(.85 * W)
TAU = 2 * math.pi
FONTS = os.path.join(HERE, 'fonts')
F_TIT, F_SMALL, F_IT = (os.path.join(FONTS, f) for f in ('Anton-Regular.ttf', 'BarlowCondensed-SemiBold.ttf', 'BarlowCondensed-MediumItalic.ttf'))
MARGIN_L = 78


def hx(h): h = h.lstrip('#'); return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255


def lum(rgb):
    c = np.asarray(rgb, np.float64); c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    return c[..., 0] * .2126 + c[..., 1] * .7152 + c[..., 2] * .0722


def cratio(a, b): return (max(a, b) + .05) / (min(a, b) + .05)
def sst(e0, e1, x): t = np.clip((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)
def ss(x): x = min(max(x, 0.), 1.); return x * x * (3 - 2 * x)
def ero(m, r): return minimum_filter(m, size=2 * r + 1)
def dil(m, r): return maximum_filter(m, size=2 * r + 1)


# ═══════════════════ tiempo: el mar se congela, el cielo no ═══════════════════
CYCLE = 4.0          # una ola cada 4 s reales (3 olas en 12 s)
SUBJ = 3.0           # cada ola dura 3 s de «tiempo del mar»
HIT = 1.9            # golpe contra la roca (tiempo del mar dentro de la ola)
FREEZE_AT = HIT + .45  # se congela cuando las gotas ya están en el aire
FREEZE = 1.0         # dura 1 s real
OFF = 2.5            # el cuadro 0 cae en mitad de un congelado (la miniatura: gotas colgadas contra el sol)
TS = 3 * SUBJ        # periodo del mar: 9 s


def timeline(t):
    """t real (s) → (τ mar ∈ [0,9), ola w, s dentro de la ola, congelado?, σ cielo ∈ [0,12))."""
    a = (t + OFF) % DUR; k = int(a // CYCLE); c = a - k * CYCLE
    if c < FREEZE_AT: s, fr, sg = c, False, .5 * c
    elif c < FREEZE_AT + FREEZE: s, fr, sg = FREEZE_AT, True, .5 * FREEZE_AT + 2.5 * (c - FREEZE_AT)
    else: s, fr, sg = c - FREEZE, False, .5 * FREEZE_AT + 2.5 * FREEZE + .5 * (c - FREEZE_AT - FREEZE)
    return k * SUBJ + s, k, s, fr, k * CYCLE + sg


def real_time(w, s):
    """Tiempo real (s, en [0,12)) en que la ola w llega al tiempo del mar s (s fuera del congelado)."""
    c = s if s <= FREEZE_AT else s + FREEZE
    return (w * CYCLE + c - OFF) % DUR


EVENTOS = {
    'golpes': [round(real_time(w, HIT), 3) for w in range(3)],                     # la ola golpea la roca
    'congelados': [[round(real_time(w, FREEZE_AT), 3), round((real_time(w, FREEZE_AT) + FREEZE) % DUR, 3)] for w in range(3)],
    'olas_llegan': [round(real_time(w, .35), 3) for w in range(3)],               # la ola se empieza a oír
}


def pulse_at(t):
    """Brillo del golpe (tiempo real: la luz sigue durante el congelado)."""
    d = min(((t - g) % DUR) for g in EVENTOS['golpes'])
    return (1 - math.exp(-d / .04)) * math.exp(-d / .8)


def sky_phase(sigma): return .5 - .5 * math.cos(TAU * sigma / DUR)       # 0 oro → 1 magenta → 0


# ═══════════════════ cámara ═══════════════════
FPX = 4000.0         # focal en px (teleobjetivo)
HOR = 1300.0         # horizonte
CAMH = 1.2           # altura de la cámara (m)
SUN_U, SUN_V, SUN_R = .00125, .032, .05
VS = 3.9             # compresión vertical de las rampas (focal larga)
ZR = 12.0            # la roca
SUN_PX = (W / 2 + SUN_U * FPX, HOR - SUN_V * FPX)


def cam_x(phi): return .08 * math.sin(TAU * phi)        # deriva lateral (m), tiempo real: sigue en el congelado


def proj(X, Y, Z, cx):
    X, Y, Z = (np.asarray(a, np.float64) for a in (X, Y, Z))
    return W / 2 + (X - cx) / Z * FPX, HOR - (Y - CAMH) / Z * FPX


# ═══════════════════ cielo (puerto a numpy del sombreador del estilo) ═══════════════════
def _ramp(v, stops):
    c = np.empty(v.shape + (3,)); c[:] = stops[0]
    for (e0, e1), col in zip([(0, .035), (.02, .11), (.08, .22), (.18, .38), (.34, .65)], stops[1:]):
        c = c + (np.array(col) - c) * sst(e0, e1, v)[..., None]
    return c


RA = [(1., .70, .28), (1., .50, .12), (.99, .30, .17), (.88, .14, .36), (.50, .07, .42), (.20, .035, .30)]
RB = [(1., .50, .18), (.97, .24, .24), (.80, .10, .40), (.50, .07, .48), (.26, .05, .40), (.09, .028, .22)]
LUT_V = np.linspace(-.2, 2.5, 6000)
LUT_A, LUT_B = _ramp(LUT_V, RA), _ramp(LUT_V, RB)


def ramp(v, ph):
    lut = LUT_A * (1 - ph) + LUT_B * ph
    return np.stack([np.interp(v, LUT_V, lut[:, i]) for i in range(3)], -1).astype(np.float32)


def cloud_texture(seed=7):
    """Textura periódica de vetas (FFT): x = dirección de la veta (periodo 16), z = profundidad del plano de nubes."""
    r = np.random.default_rng(seed); nz, nx = 512, 2048
    fz = np.fft.fftfreq(nz, 24 / nz)[:, None]; fx = np.fft.fftfreq(nx, 16 / nx)[None, :]
    amp = 1 / (1 + (fx / .35) ** 2 + (fz / .9) ** 2) ** 1.15
    amp[0, 0] = 0
    x = np.real(np.fft.ifft2(np.fft.fft2(r.standard_normal((nz, nx))) * amp))
    x = (x - x.mean()) / x.std()
    return (.5 + .12 * x).astype(np.float32)


CLOUD = cloud_texture()


def ctex(qx, qz):
    return map_coordinates(CLOUD, [np.clip(qz, 0, 24) * (512 / 24), (qx % 16) * 128], order=1, mode='wrap')


def island(u):
    a = sst(-.15, -.12, u) * (1 - sst(-.075, -.06, u))
    b = sst(.06, .075, u) * (1 - sst(.115, .14, u)) * .6
    m = a + b
    wob = .5 + .25 * np.sin(u * 210 + 1.3) + .15 * np.sin(u * 530 + .2) + .1 * np.sin(u * 1300)
    return m * (.0012 + .0075 * wob ** 1.6)


def sky(u, v, P):
    """Color del cielo en las direcciones (u, v): rampa, halo del sol, banda de destello y nubes."""
    ph, pul = P['ph'], 1 + .25 * P['pulse']
    c = ramp(v * VS, ph) * (1 - .55 * sst(.07, .13, v))[..., None]
    r = np.hypot(u - SUN_U, v - SUN_V)
    c += (np.array([1., .50, .16]) * (np.exp(-r / (.09 / VS)) * .45 * pul)[..., None]
          + np.array([1., .75, .40]) * (np.exp(-r / (SUN_R * .9)) * .6 * pul)[..., None]).astype(np.float32)
    c += (np.array([1., .45, .2]) * (np.exp(-np.abs(v - SUN_V) / .004) * np.exp(-np.abs(u - SUN_U) / .3) * .18)[..., None]).astype(np.float32)
    # nubes en un plano en perspectiva (vetas largas), solo en la banda entre la frase y el horizonte
    band = sst(.002, .02, v) * (1 - sst(.075, .1, v))
    sel = band > .002
    if sel.any():
        us, vs_, rs = u[sel], v[sel], r[sel]
        z = 1 / (np.maximum(vs_, 0) + .022)
        qx, qz = us * z * .75, z * .42
        tox, toy = SUN_U - us, SUN_V - vs_; n_ = np.hypot(tox, toy) + 1e-6; tox, toy = tox / n_, toy / n_
        d, wgt = P['drift'], P['xfade']
        def fld(ox, oz, sx=1., sz=1.):
            return ((1 - wgt) * ctex((qx + d) * sx + ox, qz * sz + oz) + wgt * ctex((qx + d - CL_D) * sx + ox, qz * sz + oz))
        dn = fld(0, 0); dn2 = fld(tox * .05, -toy * .08); det = fld(5, 5, 2, 3.5)
        cov = .47 - .05 * sst(.02, .1, vs_)
        cl = sst(cov, cov + .18, dn) * band[sel]
        lit = np.clip((dn - dn2) * 10 + .4, 0, 1)
        near = np.exp(-rs / .06)
        dark = ramp((vs_ + .04) * VS, ph) * np.array([.62, .45, .62]) * (1 + .6 * near)[:, None]
        litc = (np.array([1., .42, .30]) * (1 - near)[:, None] + np.array([1., .66, .28]) * near[:, None]) * 1.15
        k = (lit ** 1.3 * (.55 + .45 * near))[:, None]
        cc = (dark * (1 - k) + litc * k) * (.86 + .28 * det)[:, None]
        cs = c[sel]; c[sel] = cs + (cc - cs) * (cl * .9)[:, None]
    return c


CL_D = .45           # deriva de las nubes en un ciclo del mar (unidades del plano)


# ═══════════════════ mar ═══════════════════
def _waves_def(seed=3):
    r = np.random.default_rng(seed); out = []
    for i in range(9):
        lam = 1.6 * .78 ** i; ang = r.uniform(-.6, .6); k = TAU / lam
        m = max(1, int(round(TS * math.sqrt(9.8 * k) / TAU * .55)))                # frecuencia entera en el ciclo
        out.append((k * math.sin(ang), k * math.cos(ang), TAU * m / TS, r.uniform(0, TAU), .85 ** i))
    return out


WAVES = _waves_def()
GLIT = [(r_[0], r_[1], r_[2], r_[3]) for r_ in [(9.1, 20.3, TAU * 13 / TS, .3), (14.7, 31., -TAU * 17 / TS, 1.9), (6.3, 41.7, TAU * 22 / TS, 4.1), (21.9, 12.2, -TAU * 9 / TS, 2.6)]]


# ═══════════════════ la ola grande ═══════════════════
def swell(s):
    """Ola de esta vuelta: (profundidad de la cresta, altura m, opacidad, espuma)."""
    if s < HIT:
        f = s / HIT; dv = CAMH / 90 + (CAMH / 12.6 - CAMH / 90) * f ** 1.6
        return CAMH / dv, .12 + .48 * f ** 1.5, ss(s / .4), 0.
    a = s - HIT
    return 12.6 - 7.5 * a, .6 * math.exp(-a / .12), math.exp(-a / .1), math.exp(-a / .9)


# ═══════════════════ las gotas: una simulación por ola ═══════════════════
G = 9.8


def drops(w):
    """Gotas que salta la ola w al golpear (tiempo desde el golpe): origen, velocidad, salida, radio, aterrizaje."""
    r = np.random.default_rng(100 + w)
    # chorros: (x de salida, ángulo desde la vertical (+ = derecha), rapidez media, n.º de gotas); cada ola, otros
    jets = [(-.6, -.36, 4.9, 90), (-.36, -.16, 5.3, 55), (.0, .0, 4.3, 35), (.45, .18, 5.4, 55), (.72, .38, 4.9, 90), (-.15, -.05, 3.7, 30), (.3, .08, 3.9, 30)]
    X0, Y0, vx, vy, vz = [], [], [], [], []
    for jx, ang, sp, k in jets:
        ang += r.normal(0, .08); jx += r.normal(0, .06)
        f = np.sqrt(r.uniform(.15, 1, k))                                                 # a lo largo del chorro: rápidas arriba
        a_ = ang + r.normal(0, .07, k); v = sp * (.45 + .65 * f)
        X0.append(jx + r.normal(0, .05, k)); Y0.append(r.uniform(.45, .85, k))
        vx.append(v * np.sin(a_)); vy.append(v * np.cos(a_)); vz.append(r.normal(-.3, .45, k))
    X0, Y0, vx, vy, vz = (np.concatenate(a_) for a_ in (X0, Y0, vx, vy, vz)); n = len(X0)
    Z0 = 12.35 + r.uniform(0, .3, n)
    t0 = r.uniform(0, .06, n); rad = r.uniform(.0022, .006, n) * np.where(r.uniform(0, 1, n) < .07, 2.0, 1)
    tl = t0 + (vy + np.sqrt(vy ** 2 + 2 * G * Y0)) / G
    return dict(X0=X0, Y0=Y0, Z0=Z0, vx=vx, vy=vy, vz=vz, t0=t0, rad=rad, tl=tl,
                Xl=X0 + vx * (tl - t0), Zl=Z0 + vz * (tl - t0))


DROPS = [drops(w) for w in range(3)]


def mist(w):
    r = np.random.default_rng(200 + w); d = DROPS[w]; idx = r.choice(len(d['X0']), 40, replace=False)
    return dict(X0=d['X0'][idx], Y0=d['Y0'][idx], Z=d['Z0'][idx], vx=d['vx'][idx] * .8, vy=d['vy'][idx] * .75,
                sz=r.uniform(.8, 1.5, 40), a=r.uniform(.5, 1, 40))


MIST = [mist(w) for w in range(3)]


def drop_landings(w):
    """Tiempos reales y paneo de las gotas que caen al agua (para efectos.py)."""
    d = DROPS[w]; out = []
    for i in np.argsort(d['tl']):
        out.append((real_time(w, HIT + d['tl'][i]) if HIT + d['tl'][i] < SUBJ else real_time((w + 1) % 3, HIT + d['tl'][i] - SUBJ),
                    float(d['rad'][i]), float(np.clip(d['Xl'][i] / 1.2, -1, 1))))
    return out


# ═══════════════════ siluetas (metros, plano de la roca) ═══════════════════
ROCK = [(-.86, 0.), (-.84, .06), (-.74, .2), (-.66, .38), (-.58, .5), (-.47, .66), (-.38, .8), (-.3, .9), (-.2, .97), (-.05, 1.0),
        (.12, 1.0), (.26, .97), (.36, .9), (.45, .78), (.5, .64), (.6, .57), (.7, .5), (.8, .38), (.88, .24), (.97, .1), (1.04, 0.)]
ROCK2 = [(.66, 0.), (.7, .1), (.78, .22), (.9, .3), (1.02, .28), (1.12, .18), (1.2, .04), (1.24, 0.)]       # piedra baja a la derecha
ROCK3 = [(-1.25, 0.), (-1.2, .05), (-1.1, .12), (-.98, .14), (-.9, .08), (-.86, 0.)]
SEAT = (.04, 1.0)


def rough(pts, amp, seed, k=5):
    r = np.random.default_rng(seed); out = []
    for i in range(len(pts) - 1):
        (x0, y0), (x1, y1) = pts[i], pts[i + 1]
        for j in range(k):
            t = j / k; x, y = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
            f_ = 0 if (y < .02 or y > .96) else 1
            out.append((x + r.normal(0, amp) * f_, y + r.normal(0, amp) * f_))
    out.append(pts[-1]); return out


ROCK, ROCK2, ROCK3 = rough(ROCK, .006, 1, 3), rough(ROCK2, .005, 2, 3), rough(ROCK3, .004, 3, 3)


def _cap(p, q, w, n=10):
    """Contorno de un segmento con extremos redondos (ancho w)."""
    dx, dy = q[0] - p[0], q[1] - p[1]; L = math.hypot(dx, dy) + 1e-9; nx, ny = -dy / L, dx / L
    a0 = math.atan2(ny, nx); pts = []
    for i in range(n + 1):
        a = a0 + math.pi * i / n; pts.append((q[0] + w / 2 * math.cos(a), q[1] + w / 2 * math.sin(a)))
    for i in range(n + 1):
        a = a0 + math.pi + math.pi * i / n; pts.append((p[0] + w / 2 * math.cos(a), p[1] + w / 2 * math.sin(a)))
    return pts


def _ell(cx, cy, rx, ry, n=28, a0=0, a1=TAU):
    return [(cx + rx * math.cos(a0 + (a1 - a0) * i / n), cy + ry * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]


def catmull(pts, k=6, closed=True):
    """Contorno suave (Catmull-Rom) por los puntos clave."""
    P = np.array(pts, np.float64); n = len(P); out = []
    rng_ = range(n) if closed else range(n - 1)
    for i in rng_:
        p0, p1, p2, p3 = P[(i - 1) % n], P[i], P[(i + 1) % n], P[(i + 2) % n]
        if not closed: p0 = P[max(i - 1, 0)]; p3 = P[min(i + 2, n - 1)]
        for j in range(k):
            t = j / k; t2, t3 = t * t, t * t * t
            out.append(tuple(.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3)))
    return out


BODY = [(-.44, .015), (-.465, .07), (-.45, .125), (-.4, .158), (-.3, .172), (-.18, .182), (-.09, .2), (-.05, .25), (-.045, .33),
        (-.055, .42), (-.072, .495), (-.05, .56), (-.012, .6), (.008, .64), (.0, .69), (-.018, .705), (-.03, .722),
        (-.04, .738), (-.06, .762), (-.045, .772), (-.036, .79), (-.035, .825), (-.02, .858), (.02, .884), (.07, .893), (.115, .876),
        (.15, .865), (.19, .87), (.212, .845), (.2, .812), (.165, .8), (.13, .78), (.105, .735), (.093, .68), (.11, .63), (.15, .59),
        (.172, .52), (.168, .44), (.158, .37), (.172, .29), (.205, .2), (.222, .12), (.215, .055), (.18, .012), (.1, 0.), (-.2, 0.)]


def figure_shapes(tau):
    """La persona que medita, de perfil mirando a la izquierda (m, origen en el asiento). Quieta; solo el pelo se mueve."""
    sx, sy = SEAT; P = lambda pts: [(sx + x, sy + y) for x, y in pts]
    S = [P(catmull(BODY)), P(_cap((.055, .575), (-.07, .36), .078)), P(_cap((-.07, .36), (-.31, .195), .066)), P(_ell(-.335, .178, .048, .03))]
    # pelo suelto desde el moño: una cola que ondea con el viento y dos mechones (tiempo del mar: se congela)
    for L, a0, th, ph, amp in [(.36, -.06, .085, 0., .18), (.28, .08, .016, 1.9, .3), (.23, -.2, .013, 3.6, .34)]:
        top, bot = [], []
        cen = []
        for i in range(14):
            l = i / 13; ang = a0 + amp * l * math.sin(TAU * (2 * tau / TS * 9 - 1.3 * l) + ph) - .08 * l * l
            cen.append((.2 + L * l * math.cos(ang), .83 + L * l * math.sin(ang)))
        for i in range(14):
            p, q = cen[max(i - 1, 0)], cen[min(i + 1, 13)]; dx, dy = q[0] - p[0], q[1] - p[1]; d = math.hypot(dx, dy) + 1e-9
            wd = th * (1 - i / 13) ** .8 * .5 + .0015
            top.append((cen[i][0] - dy / d * wd, cen[i][1] + dx / d * wd)); bot.append((cen[i][0] + dy / d * wd, cen[i][1] - dx / d * wd))
        S.append(P(top + bot[::-1]))
    return S


FG_L = rough([(-.7, -.5), (-.7, .74), (-.6, .8), (-.52, .815), (-.45, .79), (-.4, .74), (-.36, .66), (-.335, .5), (-.33, -.5)], .004, 4)   # a 4 m
FG_R = rough([(.36, -.5), (.37, .6), (.4, .68), (.45, .73), (.52, .755), (.6, .75), (.7, .72), (.7, -.5)], .004, 5)
FG_Z = 4.0


def gulls(tau):
    out = []
    for i, (Y, x0, sp, fl, ph) in enumerate([(16.5, .1, 1, 5, .2), (14.8, .55, 1, 6, 2.1), (18.2, .82, 2, 5, 4.0)]):
        x = ((x0 + sp * tau / TS) % 1.0) * (W + 160) - 80
        y = HOR - (Y - CAMH) / 200 * FPX
        out.append((x, y, math.sin(TAU * fl * tau / TS * 3 + ph), 1 - .25 * i))
    return out


# ═══════════════════ texto ═══════════════════
def layout_text():
    T = CFG['tipografia']; kw = (CFG.get('PALABRA_CLAVE') or '').lower()
    f_ph = ImageFont.truetype(F_TIT, T['frase_px']); f_hook = ImageFont.truetype(F_SMALL, T['gancho_px']); f_sig = ImageFont.truetype(F_IT, T['firma_px'])
    lines = [l.strip() for l in CFG['FRASE'].split('|')]
    base = Image.new('L', (W, H), 0); acc = Image.new('L', (W, H), 0)
    db, da = ImageDraw.Draw(base), ImageDraw.Draw(acc); items = []
    y = SAFE_TOP + 52; x = MARGIN_L; tr = .16 * T['gancho_px']
    for ch in CFG['GANCHO'].upper():
        db.text((x, y), ch, font=f_hook, fill=255, anchor='ls'); x += f_hook.getlength(ch) + tr
    items.append(((MARGIN_L, y - int(T['gancho_px'] * .72), int(x - tr), y + 4), 'gancho'))
    lh = int(T['frase_px'] * 1.04); y += 22 + lh
    for ln in lines:
        x = MARGIN_L
        for w in ln.split(' '):
            core = ''.join(c for c in w.lower() if c.isalpha())
            d = da if (kw and core == kw) else db
            d.text((x, y), w, font=f_ph, fill=255, anchor='ls')
            items.append((d.textbbox((x, y), w, font=f_ph, anchor='ls'), f'frase:{w}'))
            x += f_ph.getlength(w + ' ')
        y += lh
    y += int(T['firma_px'] * .1) - int(lh * .35)
    db.text((MARGIN_L, y), CFG['AUTOR'], font=f_sig, fill=255, anchor='ls')
    items.append((db.textbbox((MARGIN_L, y), CFG['AUTOR'], font=f_sig, anchor='ls'), 'firma'))
    return np.asarray(base, np.float32) / 255, np.asarray(acc, np.float32) / 255, items, lines


def validate_static(items, lines):
    errs = []
    words = [w for w in CFG['FRASE'].replace('|', ' ').split() if any(c.isalnum() for c in w)]
    if len(words) > 20: errs.append(f'la frase tiene {len(words)} palabras (máx. 20)')
    if not 3 <= len(lines) <= 4: errs.append(f'la frase ocupa {len(lines)} líneas (deben ser 3-4)')
    if CFG['tipografia']['frase_px'] < 64: errs.append('cuerpo de la frase < 64 px')
    for (x0, y0, x1, y1), name in items:
        if y0 < SAFE_TOP or y1 > SAFE_BOTTOM or x1 > SAFE_RIGHT or x0 < 0: errs.append(f'{name} fuera de la zona segura: {(x0, y0, x1, y1)}')
    return errs, len(words)


# ═══════════════════ la película ═══════════════════
SUP = 2
FIG = hx(CFG['colores']['figura'])


class Film:
    def __init__(self):
        self.tb, self.ta, self.items, self.lines = layout_text()
        self.tmask = np.maximum(self.tb, self.ta)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        self.yy, self.xx = yy, xx
        self.U = (xx - W / 2) / FPX; self.V = (HOR - yy) / FPX
        self.sky_rows = int(math.ceil(HOR)); self.water = yy >= HOR
        # direcciones hacia el sol (para el borde de luz) y geometría de los rayos (resolución 1/4)
        dx, dy = SUN_PX[0] - xx, SUN_PX[1] - yy; dl = np.hypot(dx, dy) + 1e-6
        self.sdx, self.sdy, self.sdl = dx / dl, dy / dl, dl
        q = 4; self.q = q; hy, hxx = np.mgrid[0:H // q, 0:W // q].astype(np.float32)
        self.ly, self.lx = hy * q + q / 2, hxx * q + q / 2
        lu, lv = (self.lx - W / 2) / FPX, (HOR - self.ly) / FPX
        self.lglow = np.exp(-np.hypot(lu - SUN_U, lv - SUN_V) / (SUN_R * 2.2)).astype(np.float32)
        self.zen = np.exp(-np.maximum(self.V - .06, 0) / .03).astype(np.float32)
        self.isl = island(self.U[0])
        self.vig = (1 - ((xx / W - .5) ** 2 + (yy / H - .5) ** 2) * .55).astype(np.float32)
        self.cream, self.gold = hx(CFG['colores']['texto']), hx(CFG['colores']['acento'])

    # ── capas de siluetas ──
    def silhouettes(self, tau, cx):
        Fi = Image.new('L', (W * SUP, H * SUP), 0); Ri = Image.new('L', (W * SUP, H * SUP), 0); Gi = Image.new('L', (W * SUP, H * SUP), 0)
        dF, dR, dG = ImageDraw.Draw(Fi), ImageDraw.Draw(Ri), ImageDraw.Draw(Gi)
        def put(d, pts, Z, mirror=False):
            X = np.array([p[0] for p in pts]); Y = np.array([p[1] for p in pts]) * (-1 if mirror else 1)
            px, py = proj(X, Y, Z, cx); d.polygon(list(zip(px * SUP, py * SUP)), fill=255)
        for shp in [ROCK, ROCK2, ROCK3] + figure_shapes(tau):
            put(dF, shp, ZR); put(dR, shp, ZR, True)
        for x, y, fl, sc in gulls(tau):                                                   # gaviotas lejanas
            s = 20 * sc * SUP; X, Y = x * SUP, y * SUP; up = fl * .55
            wing = [(X - s, Y - s * up * .9), (X - s * .45, Y - s * (.15 + up * .5)), (X, Y), (X + s * .45, Y - s * (.15 + up * .5)), (X + s, Y - s * up * .9)]
            dF.line(wing, fill=255, width=int(2.4 * SUP * sc + 1), joint='curve'); dF.ellipse([X - 3 * SUP, Y - 2 * SUP, X + 3 * SUP, Y + 2 * SUP], fill=255)
        for shp in (FG_L, FG_R): put(dG, shp, FG_Z)
        f = lambda im: np.asarray(im.resize((W, H), Image.BOX), np.float32) / 255
        return f(Fi), f(Ri), f(Gi)

    # ── agua: reflejo del cielo, destellos, ola grande, anillos ──
    def sea(self, P, tau, s, cx):
        y0 = self.sky_rows; U, V = self.U[y0:], self.V[y0:]
        dv = np.maximum(-V, 1e-5); z = CAMH / dv; wx = cx + U * z
        a1 = np.zeros_like(dv); a2 = np.zeros_like(dv)
        for i, (kx, kz, om, ph, amp) in enumerate(WAVES):
            sw = np.sin(kx * wx + kz * z - om * tau + ph) * amp
            if i < 4: a1 += sw
            else: a2 += sw
        a1 = .5 + a1 / 5.2; a2 = .5 + a2 / 3.2
        du = (a1 - .5) * .010 + (a2 - .5) * .006
        rv = dv + (a1 - .5) * dv * .25
        col = sky(U + du, rv, P) * np.array([.80, .66, .72], np.float32)
        isl = island(U + du); col = np.where((rv < isl * .9)[..., None], col * .15 + ramp(np.full_like(rv, .05 * VS), P['ph']) * np.array([.30, .14, .26]) * .85, col)
        gx = np.abs(U - SUN_U); wcol = SUN_R * 1.4 + dv * .6
        g = sum(np.sin(kx * wx + kz * z - om * tau + ph) for kx, kz, om, ph in GLIT) / 4
        sp = sst(.45, .85, .5 + .5 * g * (.7 + .6 * a2))
        col += (np.array([1., .72, .34]) * (np.exp(-gx ** 2 / wcol ** 2) * (.35 + 1.3 * sp) * np.exp(-dv * 4) * (1 + .3 * P['pulse']))[..., None]).astype(np.float32)
        col *= (1 - .38 * sst(0, .16, dv))[..., None]
        col = col + (ramp(np.zeros_like(dv), P['ph']) * .95 - col) * (np.exp(-dv * 260) * .5)[..., None]
        # la ola grande
        zc, A, op, foam = swell(s)
        Y = self.yy[y0:]; X = self.xx[0]
        if zc > 4 and op > 0:
            xw = cx + (X - W / 2) / FPX * zc
            Ax = A * (1 + .12 * np.sin(TAU * xw / 3.1 + 1.3) + .08 * np.sin(TAU * xw / 1.3 + .4))
            yt = HOR + (CAMH - Ax) / zc * FPX; yb = HOR + CAMH / zc * FPX + Ax / zc * FPX * .6
            near = np.exp(-np.abs(X - SUN_PX[0]) / 230)
            hgt = np.maximum(yb - yt, 1.)
            inface = sst(-1., 1., Y - yt[None]) * (Y < yb[None])
            depth = np.clip((Y - yt[None]) / hgt[None], 0, 1)
            face = col * (.26 + .14 * depth[..., None])
            glow = (.6 + 2.0 * near ** 1.3)[None, :, None] * (.35 + .65 * min(A / .6, 1))
            lip = np.exp(-depth / .3)[..., None] * np.array([1., .5, .2]) * glow
            crest = min(1, max(s - 1.2, 0) / .6 + foam)
            rim = np.exp(-((Y - yt[None]) / 2.2) ** 2)[..., None] * np.array([1., .82, .6]) * (.3 + 1.4 * near)[None, :, None] * (.5 + 1.5 * crest)
            fc = face + lip + rim
            k = (inface * op)[..., None]
            col = col * (1 - k) + fc * k
            trough = (Y >= yb[None]) * np.exp(-(Y - yb[None]) / 26)
            col *= (1 - .3 * trough * op)[..., None]
        if foam > .01 and zc > 4:                                                         # espuma que sigue hacia la cámara
            yf = HOR + CAMH / zc * FPX
            xw = cx + (X - W / 2) / FPX * zc
            br = .6 + .4 * np.sin(TAU * xw / .7 + 2) * np.sin(TAU * xw / 2.3)
            band = np.exp(-((Y - yf) / (2.5 + 18 / zc)) ** 2) * foam * br[None]
            band += np.exp(-np.maximum(yf - Y, 0) / (6 + 40 / zc)) * (Y < yf) * foam * .35 * br[None]
            col += (band[..., None] * np.array([1., .7, .45]) * .65 * (1 + 1.5 * np.exp(-np.abs(X - SUN_PX[0]) / 230))[None, :, None]).astype(np.float32)
        out = np.zeros((H, W, 3), np.float32); out[y0:] = col
        return out

    # ── gotas, bruma y anillos ──
    def particles(self, w, s, cx):
        back = np.zeros((H, W), np.float32); front = np.zeros((H, W), np.float32); mistl = np.zeros((H // 4, W // 4), np.float32)
        ring = Image.new('L', (W * SUP, H * SUP), 0); dr = ImageDraw.Draw(ring)
        bi = Image.new('L', (W * SUP, H * SUP), 0); fi = Image.new('L', (W * SUP, H * SUP), 0); db, df = ImageDraw.Draw(bi), ImageDraw.Draw(fi)
        for ww, si in ((w, s - HIT), ((w - 1) % 3, s - HIT + SUBJ)):
            if si < 0: continue
            d = DROPS[ww]; t = si - d['t0']; live = (t > 0) & (t < d['tl'] - d['t0'])
            if live.any():
                X = d['X0'] + d['vx'] * t; Y = d['Y0'] + d['vy'] * t - .5 * G * t * t; Z = d['Z0'] + d['vz'] * t
                px, py = proj(X, Y, Z, cx); rr = np.maximum(d['rad'] / Z * FPX, .9)
                for i in np.nonzero(live)[0]:
                    dd = df if Z[i] < ZR - .05 else db; R = rr[i] * SUP
                    dd.ellipse([px[i] * SUP - R, py[i] * SUP - R, px[i] * SUP + R, py[i] * SUP + R], fill=255)
            age = si - d['tl']; sel = (age > 0) & (age < 1.4)
            for i in np.nonzero(sel)[0][::3]:                                             # anillos donde caen
                a = age[i]; rm = .04 + .42 * a ** .7; Z = d['Zl'][i]
                cxp, cyp = proj(d['Xl'][i], 0, Z, cx); rx = rm / Z * FPX; ry = rx * CAMH / Z
                v = int(255 * (1 - a / 1.4) ** 2 * .8)
                dr.ellipse([(cxp - rx) * SUP, (cyp - ry) * SUP, (cxp + rx) * SUP, (cyp + ry) * SUP], outline=v, width=SUP)
            m = MIST[ww]
            if si < 2.2:                                                                  # bruma de la rompiente
                tt = max(si, 0); k = 2.2; e = (1 - math.exp(-k * tt)) / k
                X = m['X0'] + m['vx'] * e; Y = m['Y0'] + m['vy'] * e - .6 * tt * tt; Z = m['Z']
                px, py = proj(X, Y, Z, cx); rad = (.12 + .5 * (1 - math.exp(-1.6 * tt))) * m['sz'] / Z * FPX / 4
                al = (1 - math.exp(-tt / .05)) * math.exp(-tt / .85) * m['a']
                for i in range(len(X)):
                    x0, x1 = int(max(px[i] / 4 - 3 * rad[i], 0)), int(min(px[i] / 4 + 3 * rad[i] + 1, W // 4))
                    y0, y1 = int(max(py[i] / 4 - 3 * rad[i], 0)), int(min(py[i] / 4 + 3 * rad[i] + 1, H // 4))
                    if x1 <= x0 or y1 <= y0: continue
                    gy, gx = np.mgrid[y0:y1, x0:x1]
                    mistl[y0:y1, x0:x1] += al[i] * np.exp(-((gx - px[i] / 4) ** 2 + (gy - py[i] / 4) ** 2) / (2 * rad[i] ** 2))
        f = lambda im: np.asarray(im.resize((W, H), Image.BOX), np.float32) / 255
        return f(bi), f(fi), f(ring), zoom(gaussian_filter(mistl, 1.5), 4, order=1)

    def frame(self, phi):
        t = phi * DUR; tau, k, s, frozen, sigma = timeline(t); w = k % 3
        cx = cam_x(phi)
        P = dict(ph=sky_phase(sigma), pulse=pulse_at(t), drift=CL_D * tau / TS, xfade=tau / TS)
        img = np.zeros((H, W, 3), np.float32)
        img[:self.sky_rows] = sky(self.U[:self.sky_rows], self.V[:self.sky_rows], P)
        isl = (self.V[:self.sky_rows] < self.isl[None]) & (self.V[:self.sky_rows] >= 0)
        img[:self.sky_rows][isl] = img[:self.sky_rows][isl] * .1 + (ramp(np.array([.05 * VS]), P['ph'])[0] * np.array([.42, .22, .36]) * .9)
        sea = self.sea(P, tau, s, cx); img[self.sky_rows:] = sea[self.sky_rows:]
        # disco solar, recortado por el horizonte y las islas
        r = np.hypot(self.U - SUN_U, self.V - SUN_V)
        disc = sst(SUN_R, SUN_R - 1.5 / FPX, r) * (self.V >= self.isl[None]) * (self.V >= 0)
        sunc = np.array([1.25, 1.08, .82], np.float32) * (1 + .06 * P['pulse'])
        img += (sunc - img) * disc[..., None]
        F, R, FG = self.silhouettes(tau, cx)
        # reflejo de las siluetas, ondulado
        wob = np.zeros(H, np.float32)
        for kk, om, ph in [(.09, 3, 0), (.21, 5, 1.7), (.043, 2, 4.2)]:
            wob += np.sin(np.arange(H) * kk - TAU * om * tau / TS * 3 + ph)
        dv = np.maximum((np.arange(H) - HOR) / FPX, 0)
        wob = wob / 3 * 5 * (.4 + dv * 6)
        Rw = np.empty_like(R)
        for y in range(int(HOR), H): Rw[y] = np.interp(np.arange(W) + wob[y], np.arange(W), R[y])
        Rw[:int(HOR)] = 0
        img = img * (1 - (Rw * .88)[..., None]) + img * np.array([.08, .04, .07]) * (Rw * .88)[..., None]
        # gotas, bruma, anillos (luz del agua, teñida por el cielo)
        bk, fr, ring, mi = self.particles(w, s, cx)
        near_u = np.exp(-np.abs(self.U - SUN_U) / .12)[..., None]
        fxc = np.array([1., .62, .42], np.float32) * (1 - near_u) + np.array([1., .88, .62], np.float32) * near_u
        sunprox = np.exp(-self.sdl / 520)[..., None]
        img += fxc * ((ring * .55)[..., None] + ((1 - np.exp(-mi * .5)) * .3)[..., None] * (.55 + .5 * sunprox))
        img += fxc * (bk[..., None] * (.75 + 1.1 * sunprox) + gaussian_filter(bk, 2.5)[..., None] * (1.4 + 3 * sunprox))
        # rayos: marcha hacia el sol, ocluida por las siluetas (1/4 de resolución)
        q = self.q; occ = 1 - F[q // 2::q, q // 2::q][:H // q, :W // q]
        sx, sy = SUN_PX[0] / q, SUN_PX[1] / q; ly, lx = self.ly / q - .5, self.lx / q - .5
        dxl, dyl = sx - lx, sy - ly; dl = np.hypot(dxl, dyl) + 1e-6; ml = np.minimum(dl, H / q * .75)
        stx, sty = dxl / dl * ml / 40, dyl / dl * ml / 40
        acc = np.zeros_like(lx); acc0 = np.zeros_like(lx); wsum = 0.; dec = 1.
        for i in range(1, 41):
            px, py = lx + stx * i, ly + sty * i
            o = map_coordinates(occ, [py, px], order=1, mode='nearest'); l = map_coordinates(self.lglow, [py, px], order=1, mode='nearest')
            acc += o * l * dec; acc0 += l * dec; wsum += dec; dec *= .965
        acc /= wsum; acc0 /= wsum; sh = np.where(acc0 > .002, acc / np.maximum(acc0, 1e-6), 1.)
        acc, acc0, sh = (zoom(a, q, order=1) for a in (acc, acc0, sh))
        a = F
        dsk = sst(SUN_R * .9, SUN_R * 1.6, r)
        img *= (1 + ((.72 + .28 * sh) - 1) * (1 - a) * sst(0, .08, acc0) * dsk)[..., None]
        img += np.array([1., .62, .30], np.float32) * (acc * .5 * self.zen * (1 - a) * (1 + .4 * P['pulse']))[..., None]
        # borde de luz del lado del sol, halo, silueta
        e = 2.4
        a2 = map_coordinates(F, [self.yy + self.sdy * e, self.xx + self.sdx * e], order=1, mode='nearest')
        rim = a * (1 - a2); near = np.exp(-self.sdl / (H * .55))
        img = img * (1 - a[..., None]) + FIG * a[..., None]
        img += np.array([1., .62, .3], np.float32) * (rim * (.35 + 1.2 * near) * (1 + .3 * P['pulse']))[..., None]
        halo = gaussian_filter(F, 5) * (1 - a)
        img += np.array([1., .5, .25], np.float32) * (halo * .22 * (.3 + near))[..., None]
        # gotas por delante de la roca
        img += fxc * (fr[..., None] * (.75 + 1.1 * sunprox) + gaussian_filter(fr, 2.5)[..., None] * (1.4 + 3 * sunprox))
        # primer plano: rocas cercanas, desenfocadas, con un borde húmedo
        fg = gaussian_filter(FG, 3.0)
        fga2 = map_coordinates(fg, [self.yy + self.sdy * 4, self.xx + self.sdx * 4], order=1, mode='nearest')
        img = img * (1 - fg[..., None]) + FIG * .8 * fg[..., None]
        img += np.array([1., .55, .3], np.float32) * (np.clip(fg - fga2, 0, 1) * .5)[..., None]
        img *= self.vig[..., None]
        knee = .82; img = np.where(img > knee, knee + .18 * (1 - np.exp(-(img - knee) / .18)), img)
        # grano de película (periódico: depende del número de cuadro en el ciclo)
        n = int(round(phi * (N - 1))) % (N - 1)
        img += np.random.default_rng(n).normal(0, .009, (H, W, 1)).astype(np.float32)
        # texto: crema del sol, teñido por la luz del cielo; «fuerza» en oro
        tint = ramp(np.array([.04 * VS]), P['ph'])[0]; tint = tint / max(tint.max(), 1e-3)
        lift = 1 + .05 * P['pulse']
        tc = np.clip((self.cream * .84 + tint * .16) * lift, 0, 1); gc = np.clip((self.gold * .88 + tint * .12) * lift, 0, 1)
        img = img * (1 - self.tb[..., None]) + tc * self.tb[..., None]
        img = img * (1 - self.ta[..., None]) + gc * self.ta[..., None]
        return np.clip(img, 0, 1).astype(np.float32)

    def contrast_check(self, img):
        L = lum(img); worst = (99., '')
        for bb, name in self.items:
            x0, y0, x1, y1 = (int(round(v)) for v in bb)
            x0, y0 = max(x0 - 6, 0), max(y0 - 6, 0); x1, y1 = min(x1 + 6, W), min(y1 + 6, H)
            tm = self.tmask[y0:y1, x0:x1]; core = ero(tm, 1) > .95
            if not core.any(): core = tm > .9
            bgm = (dil(tm, 3) < .02) & (dil(tm, 6) > .02)
            lt, lb = L[y0:y1, x0:x1][core], L[y0:y1, x0:x1][bgm]
            if len(lt) and len(lb): worst = min(worst, (cratio(np.percentile(lt, 2), np.percentile(lb, 98)), name))
        return worst


def to8(img): return (np.clip(img, 0, 1) * 255 + .5).astype(np.uint8)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--stills', nargs='*', type=float); a = ap.parse_args()
    film = Film()
    errs, nw = validate_static(film.items, film.lines)
    if errs: sys.exit('✗ reglas de ALQUIMIA.md:\n  ' + '\n  '.join(errs))
    print(f'✓ texto: {nw} palabras, {len(film.lines)} líneas, {CFG["tipografia"]["frase_px"]} px, dentro de la zona segura')
    if a.stills is not None:
        os.makedirs(os.path.join(BUILD, 'stills'), exist_ok=True)
        for phi in a.stills:
            img = film.frame(phi); p = os.path.join(BUILD, 'stills', f'phi_{phi:.3f}.png'); Image.fromarray(to8(img)).save(p)
            print(p, 'contraste mín. %.2f (%s)' % film.contrast_check(img))
        return
    out = os.path.join(BUILD, 'video.mp4')
    ff = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS),
                           '-i', '-', '-c:v', 'libx264', '-preset', 'slow', '-qp', '14', '-pix_fmt', 'yuv420p',
                           '-force_key_frames', f'expr:eq(n,0)+eq(n,{N - 1})', '-x264-params', 'keyint=400:min-keyint=1:scenecut=0',
                           '-r', str(FPS), '-movflags', '+faststart', out], stdin=subprocess.PIPE)
    md5 = {}; cmin = (99., '')
    for n in range(N):
        phi = (n % (N - 1)) / (N - 1)
        img = film.frame(phi); b = to8(img)
        if n in (0, N - 1):
            md5[n] = hashlib.md5(b.tobytes()).hexdigest()
            if n == 0: Image.fromarray(b).save(os.path.join(HERE, f'{CFG["SALIDA"]}_miniatura.png'))
        cmin = min(cmin, film.contrast_check(img))
        ff.stdin.write(b.tobytes())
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
