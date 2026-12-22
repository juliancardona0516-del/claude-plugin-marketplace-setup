#!/usr/bin/env python3
"""Alquimia Visual — Short 26 en estilo CRT ASCII Terminal: un robot de caracteres recalcula su ruta.

Todo lo que se ve son caracteres reales de VT323 sobre una rejilla, encendidos por un fósforo verde P1:
  * cuarto oscuro (rejilla de 10×20 px, la imagen sale de la densidad de tinta de cada carácter): la pared, un
    monitor CRT sobre el escritorio, el teclado, una taza con vapor, y una ventana con lluvia nocturna;
  * capas con profundidad que se mueven a distinta velocidad: cielo (nubes que derivan, ciudad lejana, relámpagos)
    → lluvia lejana y lluvia cercana → gotas que corren por el vidrio → cuarto → polvo del primer plano en una
    rejilla más grande y desenfocada;
  * en la pantalla del monitor (rejilla de 16×32 px) un robot [o] recorre un mapa, se topa con un muro que no estaba
    en el plan, recalcula (la búsqueda se expande como una onda) y sigue la ruta nueva, en ámbar: el único segundo
    color, que se enciende una vez, en el pulso de 5,5 s, y tiñe la luz del cuarto y la palabra «cambiar.»; al final
    el cursor parpadea, la pantalla se borra y redibuja el mapa del inicio;
  * la frase está escrita desde el cuadro 0 y recibe la luz del cuarto (relámpagos, ámbar);
  * física CRT: brillo de fósforo, líneas de barrido, curvatura leve del vidrio, parpadeo ≈1 %, grano;
  * todo es cíclico: φ = (n mod (N-1)) / (N-1); el último cuadro es, bit a bit, el primero;
  * valida ALQUIMIA.md (palabras, líneas, tamaño, zona segura, contraste ≥ 7:1 en cada cuadro), codifica en H.264
    (-qp 14) y guarda la miniatura PNG del cuadro 0.
Los tiempos de los eventos (pasos, tecleo, muro, relámpagos…) los usa también efectos.py.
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
FONT = os.path.join(HERE, 'fonts', 'VT323-Regular.ttf')
MARGIN_L = 72
f32 = np.float32


def lum(rgb):
    c = np.asarray(rgb, np.float64); c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    return c[..., 0] * .2126 + c[..., 1] * .7152 + c[..., 2] * .0722


def cratio(a, b): return (max(a, b) + .05) / (min(a, b) + .05)
def sst(e0, e1, x): t = np.clip((np.asarray(x, np.float64) - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)
def ss(e0, e1, x): return float(sst(e0, e1, x))
def ero(m, r): return minimum_filter(m, size=2 * r + 1)
def dil(m, r): return maximum_filter(m, size=2 * r + 1)
def frac(x): return x - math.floor(x)
def decay(t, t0, tau=.1): return math.exp(-(t - t0) / tau) if t >= t0 else 0.


# ═══════════════════ el reloj: eventos del ciclo (los usa también efectos.py) ═══════════════════
STEP1 = [round(.30 * (k + 1), 3) for k in range(9)]                 # el robot avanza 9 casillas: 0,3 … 2,7 s
WALL_T0, WALL_DT = 2.72, .016                                        # el muro aparece, carácter a carácter
BUMP = (2.95, 3.03)                                                  # el robot choca
LIGHTNING = [(3.10, 1.0), (8.05, .55)]                               # relámpagos (t0, fuerza)
OLD_ERASE = (3.55, 3.80)                                             # la ruta vieja se borra
FLOOD = (3.85, 4.95)                                                 # búsqueda: la onda se expande
NEWPATH = (4.95, 5.45)                                               # la ruta nueva se traza (ámbar)
AMBER_ON = 5.45                                                      # el segundo color, en el pulso de 5,5 s
STEP2 = [round(5.70 + .19 * k, 3) for k in range(19)]                # 19 pasos por la ruta nueva
ARRIVE = STEP2[-1]                                                   # 9,12 s: llega
CLEAR0, DRAW0 = 10.90, 11.10                                         # borrar y redibujar la pantalla, fila a fila
STATUS = [(2.90, 'ERROR: MURO', .03), (3.55, 'RECALCULANDO...', .05), (5.45, 'NUEVA RUTA: OK', .03),
          (9.25, 'DESTINO ALCANZADO', .03), (10.45, 'REINICIAR', .06)]
INIT_STATUS = 'RUTA TRAZADA'
MROWS, MCOLS = 12, 28                                                # pantalla del monitor: 11 filas de mapa + estado


def char_times(t0, text, dt):
    """Momento en que aparece cada carácter de una línea de estado (los puntos suspensivos, más lentos)."""
    out, tt = [], t0
    for i, ch in enumerate(text):
        out.append(tt); tt += .22 if (text.endswith('...') and i >= len(text) - 4) else dt
    return out


def typed_events():
    """[(t, carácter)] de todo lo que se teclea en el ciclo (para el sonido y las teclas que se iluminan)."""
    ev = []
    for t0, s, dt in STATUS:
        ev += [(tc, ch) for tc, ch in zip(char_times(t0, s, dt), s)]
    return ev


def flash(t):
    """Luz de los relámpagos: (total, por relámpago). Dos destellos rápidos y una caída."""
    out = []
    for t0, a in LIGHTNING:
        v = 0.
        for d, g in ((0., 1.), (.13, .7), (.29, .35)):
            x = t - t0 - d
            if x >= 0: v += g * math.exp(-x / .085) * min(1., x / .02 + .35)
        out.append(a * v)
    return min(1.6, out[0] + .6 * out[1]), out


def amber_on(t): return ss(NEWPATH[0], AMBER_ON, t) * (1 - ss(CLEAR0, CLEAR0 + .3, t))
def kw_amber(t): return ss(AMBER_ON, AMBER_ON + .12, t) * (1 - ss(CLEAR0, CLEAR0 + .25, t))


# ═══════════════════ rejillas y atlas de glifos ═══════════════════
class Atlas:
    """Glifos de VT323 con la proporción de celda 0,4 em × 0,8 em y un leve ensanchamiento del haz."""
    def __init__(self, size, chars):
        self.cw, self.ch = round(.4 * size), round(.8 * size)
        f = ImageFont.truetype(FONT, size); off = round(.1 * size)
        self.idx = {' ': 0}; imgs = [np.zeros((self.ch, self.cw), f32)]
        for c in chars:
            if c in self.idx: continue
            if c == '\x7f':                                           # cursor de bloque
                g = np.zeros((self.ch, self.cw), f32); g[1:-1, 1:-1] = 1
            else:
                im = Image.new('L', (self.cw, self.ch + off + 4), 0)
                ImageDraw.Draw(im).text((0, 0), c, font=f, fill=255, anchor='la')
                g = np.asarray(im, f32)[off:off + self.ch] / 255
            g = np.clip(g + .45 * gaussian_filter(g, .7), 0, 1)        # el haz se ensancha un poco
            self.idx[c] = len(imgs); imgs.append(g)
        self.g = np.stack(imgs)
        self.cov = self.g.mean(axis=(1, 2))

    def render(self, G, I):
        r, c = G.shape
        return (self.g[G] * I[..., None, None]).transpose(0, 2, 1, 3).reshape(r * self.ch, c * self.cw)

    def codes(self, chars):
        return np.vectorize(lambda s: self.idx.get(s, 0), otypes=[np.int32])(chars)


PRINT = ''.join(chr(i) for i in range(33, 127)) + '\x7f'
RAMP_CHARS = " .'`,:;-~=+*o%#@"
LEVELS = (.38, .66, 1.)                                               # tenue · normal · intenso
CW, CH = 10, 20; COLS, ROWS = W // CW, H // CH                         # rejilla del cuarto: 108 × 96
SPX = 5                                                                # muestras del negativo cada 5 px (2×4 por celda)


def build_ramp(at):
    ent = sorted((at.cov[at.idx[c]] * lv, c, lv) for c in RAMP_CHARS.strip() for lv in LEVELS)
    vmax = ent[-1][0]; keep = [(0., ' ', 0.)]
    for v, c, lv in ent:
        if v / vmax - keep[-1][0] >= 1 / 30: keep.append((v / vmax, c, lv))
    return np.array([k[0] for k in keep], f32), at.codes(np.array([k[1] for k in keep])), np.array([k[2] for k in keep], f32)


# ═══════════════════ el mapa del monitor ═══════════════════
WALL_CELLS = [(r, c) for r in range(3, 10) for c in (14, 15)]
ROUTE = [(11, 5)]                                                      # posiciones (x, y) del robot en la ruta nueva
for dx, dy, n in ((0, -1, 4), (1, 0, 5), (0, 1, 4), (1, 0, 6)):
    for _ in range(n): x, y = ROUTE[-1]; ROUTE.append((x + dx, y + dy))
NEWP = []                                                              # casillas de la ruta nueva (pies del robot)
for (x0, y0), (x1, y1) in zip(ROUTE[:-1], ROUTE[1:]):
    NEWP.append((y1 + 1, x1 + 1, '^' if y1 < y0 else 'v' if y1 > y0 else '>'))
GOAL = (5, 25)


def bfs():
    free = np.ones((11, MCOLS), bool); free[0] = free[10] = False; free[:, 0] = free[:, -1] = False
    for r, c in WALL_CELLS: free[r, c] = False
    D = np.full(free.shape, -1); D[6, 12] = 0; q = [(6, 12)]
    for r, c in q:
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            rr, cc = r + dr, c + dc
            if free[rr, cc] and D[rr, cc] < 0: D[rr, cc] = D[r, c] + 1; q.append((rr, cc))
    return D


DIST = bfs(); DMAX = DIST.max()


def robot_pos(t):
    s1 = sum(1 for s in STEP1 if s <= t); s2 = sum(1 for s in STEP2 if s <= t)
    x, y = ROUTE[s2] if s2 else (2 + s1, 5)
    if BUMP[0] <= t < BUMP[1]: x += 1
    return x, y, (s1 + s2) % 2


def status_at(t):
    cur = None
    for t0, s, dt in STATUS:
        if t >= t0: cur = (t0, s, dt)
    if cur is None: return INIT_STATUS, len(INIT_STATUS), False
    t0, s, dt = cur; ct = char_times(t0, s, dt)
    nv = sum(1 for x in ct if x <= t)
    return s, nv, t < ct[-1] + .08


def map_state(t, tb):
    """Caracteres, brillo y ámbar de la pantalla del monitor en el instante t (tb: reloj del cursor)."""
    C = np.full((MROWS, MCOLS), ' ', '<U1'); I = np.zeros((MROWS, MCOLS), f32); A = np.zeros_like(I)

    def put(r, c, ch, i, a=0.):
        if 0 <= r < MROWS and 0 <= c < MCOLS: C[r, c] = ch; I[r, c] = i; A[r, c] = a
    for r in range(1, 10):
        for c in range(2, 26, 2):
            if r % 2 == 1: put(r, c, '.', .11)
    for c in range(MCOLS): put(0, c, '#', .42); put(10, c, '#', .42)
    for r in range(11): put(r, 0, '#', .42); put(r, MCOLS - 1, '#', .42)
    x, y, par = robot_pos(t)
    # la ruta del plan (recta), que se borra desde el final hacia el robot
    if t < OLD_ERASE[1] + .5:
        for c in range(x + 3, 25):
            te = OLD_ERASE[0] + (24 - c) / 10 * (OLD_ERASE[1] - OLD_ERASE[0])
            k = 1. if t < te else decay(t, te, .1)
            if k > .02: put(6, c, '>' if c % 3 == 1 else '-', .55 * k)
    # la onda de búsqueda
    if FLOOD[0] <= t < 5.7:
        d = (t - FLOOD[0]) / (FLOOD[1] - FLOOD[0]) * DMAX; fade = 1 - ss(4.95, 5.6, t)
        for (r, c), D in np.ndenumerate(DIST):
            if 0 <= D <= d:
                age = d - D
                if age < 1.3: put(r, c, '+', (.42 + .4 * (1.3 - age) / 1.3) * fade)
                else: put(r, c, ':' if (r + c) % 2 else '.', .2 * fade)
    # el muro (no estaba en el plan)
    for k, (r, c) in enumerate(WALL_CELLS):
        tr = WALL_T0 + WALL_DT * k
        if t >= tr: put(r, c, '#', .74 + .26 * decay(t, tr, .15) + .25 * (BUMP[0] <= t < BUMP[1] + .1))
    # la ruta nueva, en ámbar
    s2 = sum(1 for s in STEP2 if s <= t)
    for j, (r, c, g) in enumerate(NEWP):
        tj = NEWPATH[0] + (NEWPATH[1] - NEWPATH[0]) * j / len(NEWP)
        if t >= tj:
            if j < s2: put(r, c, '.', .26, 1.)
            else: put(r, c, g, .78 + .22 * decay(t, tj, .12), 1.)
    # la meta
    gl = .78 + .14 * math.sin(TAU * 6 * t / DUR) + .5 * decay(t, ARRIVE, .25) * (t < CLEAR0)
    put(GOAL[0], GOAL[1], '*', min(1.2, gl)); put(GOAL[0] + 1, GOAL[1], '|', .45)
    # el robot
    head = '[o]'
    if 2.85 <= t < 3.55: head = '[!]'
    elif 3.55 <= t < AMBER_ON: head = '[?]'
    elif t >= ARRIVE + .05: head = '[^]'
    body = '/H\\' if par == 0 else '|H|'
    for i in range(3): put(y, x + i, head[i], 1.); put(y + 1, x + i, body[i], .92)
    if 2.85 <= t < 3.55 and frac((t - 2.85) / .2) < .6: put(y - 1, x + 1, '!', 1.)
    # la línea de estado y el cursor
    s, nv, typing = status_at(t)
    line = '> ' + s[:nv]
    for i, ch in enumerate(line): put(11, i, ch, .9 if i > 1 else .55)
    if typing or frac(tb / 1.) < .5: put(11, len(line), '\x7f', .85)
    return C, I, A


def map_frame(t):
    """La pantalla con su redibujado del final: se borra fila a fila y vuelve el mapa del inicio."""
    if t < CLEAR0: return map_state(t, t)
    new = map_state(0., t)
    if t >= DRAW0 + .02 * (MROWS - 1): return new
    old = map_state(min(t, CLEAR0 + .2), t)
    C, I, A = (a.copy() for a in new)
    for r in range(MROWS):
        tc, td = CLEAR0 + .018 * r, DRAW0 + .02 * r
        if t < tc: C[r], I[r], A[r] = old[0][r], old[1][r], old[2][r]
        elif t < td: C[r], I[r], A[r] = old[0][r], old[1][r] * decay(t, tc, .08), old[2][r]
    return C, I, A


# ═══════════════════ el cuarto: geometría (en px) ═══════════════════
WIN = dict(c0=65, c1=103, r0=24, r1=70, mul=84, tra=47)                # marco de la ventana (celdas)
WIN_IN = (66, 102, 25, 69)                                             # interior: columnas y filas
SILL_R = 71
BEZEL = (40, 840, 630, 1400)                                           # monitor (px)
GLASS = (90, 880, 580, 1320)                                           # vidrio de la pantalla
MAP_O = (106, 904); MCW, MCH = 16, 32                                  # rejilla del mapa
STAND = ((250, 410), (200, 460), 1400, 1440)
DESK_TOP, DESK_EDGE_R = 1440, 81
SCREEN_C = (330, 1096)
KEYS = ['[1][2][3][4][5][6][7][8][9][0][-][=]',
        ' [Q][W][E][R][T][Y][U][I][O][P][<]',
        '  [A][S][D][F][G][H][J][K][L][;][\']',
        '   [Z][X][C][V][B][N][M][,][.][/]',
        '         [_____________]']
KEY_R0, KEY_C0 = 74, 9
MUG = ['.-----.', '|     |)', '|     |\'', "'-----'"]
MUG_R0, MUG_C0 = 69, 72


def rrect(X, Y, box, rad):
    x0, y0, x1, y1 = box
    dx = np.maximum(np.maximum(x0 + rad - X, X - (x1 - rad)), 0); dy = np.maximum(np.maximum(y0 + rad - Y, Y - (y1 - rad)), 0)
    return (X >= x0) & (X <= x1) & (Y >= y0) & (Y <= y1) & (dx * dx + dy * dy <= rad * rad)


def pnoise(h, w, beta, seed):
    r = np.random.default_rng(seed)
    fy = np.fft.fftfreq(h)[:, None]; fx = np.fft.fftfreq(w)[None, :]; f = np.sqrt(fx * fx + fy * fy); f[0, 0] = 1
    X = (r.standard_normal((h, w)) + 1j * r.standard_normal((h, w))) / f ** beta; X[0, 0] = 0
    n = np.real(np.fft.ifft2(X)); return ((n - n.min()) / (n.max() - n.min())).astype(f32)


def layout_text():
    T = CFG['tipografia']; kw = (CFG.get('PALABRA_CLAVE') or '').lower()
    f_ph = ImageFont.truetype(FONT, T['frase_px']); f_sm = ImageFont.truetype(FONT, T['gancho_px'])
    lines = [l.strip() for l in CFG['FRASE'].split('|')]
    base, acc, sig, tag, tagtxt = (Image.new('L', (W, H), 0) for _ in range(5))
    db, da, ds, dt, dtt = (ImageDraw.Draw(i) for i in (base, acc, sig, tag, tagtxt))
    items = []
    # gancho: etiqueta en vídeo inverso, en versalitas
    g = CFG['GANCHO'].upper(); y = SAFE_TOP + 62
    x1 = MARGIN_L + 14 + f_sm.getlength(g) + 14
    dt.rectangle((MARGIN_L, y - 44, x1, y + 10), fill=255)
    dtt.text((MARGIN_L + 14, y), g, font=f_sm, fill=255, anchor='ls')
    items.append(((MARGIN_L + 14, y - 30, x1 - 14, y), 'gancho'))
    lh = int(T['frase_px'] * 1.07); y += 28 + lh
    for ln in lines:
        x = MARGIN_L
        for w in ln.split(' '):
            core = ''.join(c for c in w.lower() if c.isalpha())
            d = da if (kw and core == kw) else db
            d.text((x, y), w, font=f_ph, fill=255, anchor='ls')
            items.append((d.textbbox((x, y), w, font=f_ph, anchor='ls'), f'frase:{w}'))
            x += f_ph.getlength(w + ' ')
        y += lh
    y += int(T['firma_px'] * .55) - int(lh * .35)
    ds.text((MARGIN_L, y), CFG['AUTOR'], font=f_sm, fill=255, anchor='ls')
    items.append((ds.textbbox((MARGIN_L, y), CFG['AUTOR'], font=f_sm, anchor='ls'), 'firma'))
    m = lambda im: np.asarray(im, f32) / 255
    return dict(base=m(base), acc=m(acc), sig=m(sig), tag=m(tag), tagtxt=m(tagtxt)), items, lines


def validate_static(items, lines):
    errs = []
    words = [w for w in CFG['FRASE'].replace('|', ' ').split() if any(c.isalnum() for c in w)]
    if len(words) > 20: errs.append(f'la frase tiene {len(words)} palabras (máx. 20)')
    if not 3 <= len(lines) <= 4: errs.append(f'la frase ocupa {len(lines)} líneas (deben ser 3-4)')
    if CFG['tipografia']['frase_px'] < 64: errs.append('cuerpo de la frase < 64 px')
    for (x0, y0, x1, y1), name in items:
        if y0 < SAFE_TOP or y1 > SAFE_BOTTOM or x1 > SAFE_RIGHT or x0 < 0: errs.append(f'{name} fuera de la zona segura: {(x0, y0, x1, y1)}')
    return errs, len(words)


# ═══════════════════ fósforo ═══════════════════
GREEN = [(0, (.010, .024, .014)), (.08, (.016, .10, .042)), (.25, (.045, .36, .12)), (.5, (.12, .72, .28)),
         (.75, (.36, .95, .50)), (1., (.80, 1., .84)), (1.6, (.95, 1., .96))]
AMBER = [(0, (.010, .024, .014)), (.08, (.09, .045, .012)), (.25, (.34, .16, .035)), (.5, (.80, .44, .11)),
         (.75, (.98, .68, .27)), (1., (1., .90, .70)), (1.6, (1., .97, .90))]


def ramp(v, stops):
    xs = np.array([s[0] for s in stops], f32); cs = np.array([s[1] for s in stops], f32)
    return np.stack([np.interp(v, xs, cs[:, i]).astype(f32) for i in range(3)], -1)


class Film:
    def __init__(self):
        self.at = Atlas(25, PRINT); self.atm = Atlas(40, PRINT); self.atd = Atlas(50, ".'*+")
        self.rv, self.rg, self.rl = build_ramp(self.at)
        self.tx, self.items, self.lines = layout_text()
        tm = np.maximum.reduce([self.tx[k] for k in ('base', 'acc', 'sig', 'tag')])
        self.tmask_src = tm
        tz = gaussian_filter(dil((tm > .05).astype(f32), 22), 9)
        self.tz_px = np.clip(tz * 1.6, 0, 1)
        self.tz_s = self.tz_px[SPX // 2::SPX, SPX // 2::SPX]
        self.tz_c = self.tz_px[CH // 2::CH, CW // 2::CW]
        self.tz_d = self.tz_px[20::40, 10::20]
        # muestras del negativo
        ys = (np.arange(H // SPX) + .5) * SPX; xs = (np.arange(W // SPX) + .5) * SPX
        X, Y = np.meshgrid(xs, ys); self.X, self.Y = X.astype(f32), Y.astype(f32)
        r = np.random.default_rng(26)
        # campos fijos
        d2 = ((X - SCREEN_C[0]) / 430) ** 2 + ((Y - SCREEN_C[1]) / 400) ** 2
        self.glow = np.exp(-d2 * .5).astype(f32)                                   # luz del monitor
        self.glow_c = self.glow.reshape(ROWS, 4, COLS, 2).mean(axis=(1, 3))
        self.fl_shape = (.07 + .25 * np.clip((X - 120) / 950, 0, 1) * (1 - .45 * np.clip((Y - 500) / 1300, 0, 1))).astype(f32)
        self.wall_tex = (pnoise(H // SPX, W // SPX, 1.2, 3) - .5).astype(f32)
        self.body = rrect(X, Y, BEZEL, 46); self.glass = rrect(X, Y, GLASS, 26)
        (sx0, sx1), (sb0, sb1), sy0, sy1 = STAND
        u = np.clip((Y - sy0) / (sy1 - sy0), 0, 1)
        self.stand = (Y >= sy0) & (Y <= sy1) & (X >= sx0 + (sb0 - sx0) * u) & (X <= sx1 + (sb1 - sx1) * u)
        b = self.body.astype(f32)
        gx0, gy0, gx1, gy1 = GLASS
        self.glass_d = np.maximum(np.maximum(gx0 - X, X - gx1), np.maximum(gy0 - Y, Y - gy1)).astype(f32)
        self.body_rim = (dil(b, 2) - ero(b, 2)) > 0
        self.glass_rim = (dil(self.glass.astype(f32), 4) > 0) & ~self.glass
        c0, c1, r0, r1 = WIN_IN
        self.win = (X >= c0 * CW) & (X < (c1 + 1) * CW) & (Y >= r0 * CH) & (Y < (r1 + 1) * CH)
        self.desk = Y >= DESK_TOP
        # cielo: nubes periódicas (se desplazan un mosaico por ciclo), ciudad
        self.wy0, self.wy1 = r0 * CH // SPX, (r1 + 1) * CH // SPX
        self.wx0, self.wx1 = c0 * CW // SPX, (c1 + 1) * CW // SPX
        self.cloud = pnoise(self.wy1 - self.wy0, 2 * (self.wx1 - self.wx0), 1.35, 7)
        cols = list(range(c0, c1 + 1)); bh = np.zeros(len(cols), int); i = 0
        while i < len(cols):
            w = int(r.integers(4, 8)); h = int(r.integers(5, 16)); bh[i:i + w] = h; bst = i; i += w
            self.bstart = getattr(self, 'bstart', []) + [(bst, min(i, len(cols)))]
        self.bh = bh
        sky_top = np.array([(r1 + 1 - bh[min(max(int(x // CW) - c0, 0), len(cols) - 1)]) * CH for x in xs])
        self.bldg = self.win & (Y >= sky_top[None, :])
        self.city_glow = np.exp(-np.clip(sky_top[None, :] - Y, 0, None) / 190).astype(f32)
        # ventanas encendidas de la ciudad
        self.cw_list = []
        for k, cc in enumerate(cols):
            for rr in range(r1 + 1 - bh[k], r1 + 1):
                st = next(a for a, b in self.bstart if a <= k < b)
                if cc != WIN['mul'] and (k - st) % 2 == 1 and rr % 2 == 0 and rr <= r1 - 1 and r.uniform() < .6:
                    self.cw_list.append((rr, cc, r.choice(list("=.:")), r.uniform(.30, .55),
                                         int(r.integers(1, 4)) if r.uniform() < .3 else 0, r.uniform()))
        icols = [c for c in cols if c != WIN['mul']]
        self.rain_far = [(int(r.choice(icols)), r.uniform(), 5) for _ in range(64)]
        self.rain_near = [(int(r.choice(icols)), r.uniform(), int(r.choice([8, 9]))) for _ in range(36)]
        self.drops = [(int(r.choice(icols)), r.uniform(), int(r.choice([1, 1, 2])), r.uniform()) for _ in range(15)]
        self.bolts = [self.bolt(r, 26, 74, 61, 67, 83), self.bolt(r, 26, 95, 44, 86, 101)]
        self.steam = [(r.uniform(), int(r.integers(3, 6)), r.uniform(-1, 1), r.uniform(), r.uniform(.7, 1.)) for _ in range(16)]
        self.dust = [(r.uniform(0, W), r.uniform(780, 1760), int(r.integers(1, 3)), int(r.integers(1, 3)), r.uniform(0, TAU),
                      r.uniform(0, TAU), r.uniform(35, 80), r.uniform(25, 60), int(r.integers(2, 6)), r.uniform(0, TAU),
                      r.choice(list(".'.*+"))) for _ in range(40)]
        self.bayer = (np.array([[0, 2], [3, 1]], f32) / 4)[np.arange(ROWS)[:, None] % 2, np.arange(COLS)[None, :] % 2]
        self.hash = r.uniform(-.5, .5, (ROWS, COLS)).astype(f32)
        self.typed = typed_events()
        self.keypos = {}
        for i, row in enumerate(KEYS):
            for j, ch in enumerate(row):
                if row[j - 1:j] == '[' and ch not in '[]': self.keypos.setdefault(ch, (KEY_R0 + i, KEY_C0 + j))
        self.keypos[' '] = (KEY_R0 + 4, KEY_C0 + 16); self.keypos[':'] = self.keypos[';']
        # curvatura del vidrio: coordenadas de origen para cada píxel de destino
        yy, xx = np.mgrid[0:H, 0:W].astype(f32); cx, cy = W / 2 - .5, H / 2 - .5
        u, v = (xx - cx) / (H / 2), (yy - cy) / (H / 2); f = (1 + .02 * (u * u + v * v)) * .985
        self.warp = np.stack([cy + (yy - cy) * f, cx + (xx - cx) * f])
        rr = 46; dx = np.maximum(np.maximum(rr - xx, xx - (W - 1 - rr)), 0); dy = np.maximum(np.maximum(rr - yy, yy - (H - 1 - rr)), 0)
        corner = np.clip(rr + .5 - np.sqrt(dx * dx + dy * dy), 0, 1)
        vig = 1 - .28 * np.clip(u * u * 1.6 + v * v * .55 - .25, 0, 1) ** 1.4
        self.mask = (corner * vig).astype(f32)
        self.sheen = (.016 * np.exp(-(((xx - 260) / 520) ** 2 + ((yy - 300) / 700) ** 2))).astype(f32)
        self.scan = (.5 + .5 * np.cos(TAU * np.arange(H) / 4)).astype(f32)[:, None]
        self.tmask = self.wp(tm); self.tagtxt_w = self.wp(self.tx['tagtxt']); self.tag_w = self.wp(self.tx['tag'])
        self.item_masks = []
        for (x0, y0, x1, y1), name in self.items:
            m = np.zeros((H, W), f32); x0, y0, x1, y1 = (int(round(v)) for v in (x0, y0, x1, y1))
            m[max(y0 - 8, 0):y1 + 8, max(x0 - 8, 0):x1 + 8] = tm[max(y0 - 8, 0):y1 + 8, max(x0 - 8, 0):x1 + 8]
            wm = self.wp(m); ys_, xs_ = np.nonzero(wm > .05)
            self.item_masks.append((ys_.min(), xs_.min(), ys_.max() + 1, xs_.max() + 1, name))

    @staticmethod
    def bolt(r, r0, c0, r1, cmin, cmax):
        pts, c = [], c0
        for rr in range(r0, r1 + 1):
            d = int(r.choice([-1, 0, 1, 1, -1])) if rr > r0 else 0
            c = int(np.clip(c + d, cmin, cmax))
            pts.append((rr, c, '/' if d < 0 else '\\' if d > 0 else '|'))
        return pts

    def wp(self, img):
        return map_coordinates(img, self.warp, order=1, mode='constant', cval=0., prefilter=False).astype(f32)

    # ─── el negativo del cuarto (escala de grises por muestra) ───
    def negative(self, t, glow_amp, fl, fls):
        X, Y = self.X, self.Y
        # pared: casi negra; un halo de puntos alrededor del monitor, y el relámpago la revela un instante
        neg = .02 * self.wall_tex + .13 * glow_amp * self.glow ** 2.2 + .42 * fl * self.fl_shape * (.7 + .6 * self.wall_tex)
        # escritorio: plano iluminado por el monitor; el frente queda a oscuras
        neg = np.where(self.desk, .02 + .24 * glow_amp * self.glow ** 1.5 + .22 * fl * self.fl_shape, neg)
        neg = np.where(Y >= (DESK_EDGE_R + 1) * CH, .0, neg)
        # carcasa del monitor: oscura, con la luz de su propia pantalla cerca del vidrio
        near = np.exp(-np.clip(self.glass_d, 0, None) / 26)
        body = .03 + .08 * near * glow_amp + .22 * fl * self.fl_shape
        neg = np.where(self.body, body, neg)
        neg = np.where(self.glass | self.stand, 0., neg)
        # afuera: nubes que derivan, resplandor de la ciudad, relámpagos
        y0, y1, x0, x1 = self.wy0, self.wy1, self.wx0, self.wx1; ww = x1 - x0; tw = self.cloud.shape[1]
        off = tw * t / DUR; xi = (np.arange(ww) + off) % tw; i0 = np.floor(xi).astype(int); fr = (xi - i0).astype(f32)
        cl = self.cloud[:, i0 % tw] * (1 - fr) + self.cloud[:, (i0 + 1) % tw] * fr
        Xw, Yw = X[y0:y1, x0:x1], Y[y0:y1, x0:x1]
        hgt = np.clip(1 - (Yw - WIN_IN[2] * CH) / ((WIN_IN[3] - WIN_IN[2]) * CH), 0, 1)
        cloud = sst(.50, .80, cl) * np.clip((hgt - .35) / .5, 0, 1) ** 1.2
        sky = .06 * self.city_glow[y0:y1, x0:x1] + .42 * cloud
        for (bt0, a), f, pts in zip(LIGHTNING, fls, self.bolts):
            if f > .01:
                br, bc = pts[len(pts) // 3][:2]
                sky = sky + f * (.06 + .42 * np.exp(-(((Xw - bc * CW) / 170) ** 2 + ((Yw - br * CH) / 320) ** 2))) * (.25 + .75 * cloud)
        sky = np.where(self.bldg[y0:y1, x0:x1], 0., sky)
        neg[y0:y1, x0:x1] = np.where(self.win[y0:y1, x0:x1], sky, neg[y0:y1, x0:x1])
        return neg * (1 - self.tz_s)

    def picture(self, neg):
        m = neg.reshape(ROWS, 4, COLS, 2).mean(axis=(1, 3))
        m = m + .45 * (m - gaussian_filter(m, 2.))                     # contraste local: conserva los contornos
        d = np.clip(m, 0, None) ** (1 / 1.1)
        d = d + (self.bayer - .375) * .05 + self.hash * .02
        i = np.clip(np.searchsorted(self.rv, d) , 0, len(self.rv) - 1)
        G, L = self.rg[i], self.rl[i].copy()
        G = np.where(d < .10, 0, G); L = np.where(d < .10, 0, L)
        return G.astype(np.int32), L.astype(f32)

    def frame(self, phi):
        t = phi * DUR; nn = int(round(phi * (N - 1))) % (N - 1)
        fl, fls = flash(t)
        C, MI, MA = map_frame(t)
        lit = float(MI.sum()); amb_frac = float((MI * MA).sum() / max(lit, 1e-6))
        glow_amp = .78 + lit / (MROWS * MCOLS) * 2.2
        amb = amber_on(t) * min(1., amb_frac * 5.)                      # cuánto ámbar tiñe la luz del cuarto
        # ── rejilla del cuarto ──
        neg = self.negative(t, glow_amp, fl, fls)
        G, I = self.picture(neg)
        A = (.9 * amb * np.clip(self.glow_c * 1.7, 0, 1)).astype(f32)
        A[WIN_IN[2]:WIN_IN[3] + 1, WIN_IN[0]:WIN_IN[1] + 1] = 0
        GX = np.full((ROWS, COLS), -1, np.int32); IX = np.zeros((ROWS, COLS), f32); AX = np.full((ROWS, COLS), -1., f32)
        at = self.at

        def put(r, c, ch, i, a=None):
            if 0 <= r < ROWS and 0 <= c < COLS and i > .01:
                GX[r, c] = at.idx.get(ch, 0); IX[r, c] = min(i, 1.3)
                if a is not None: AX[r, c] = a
        c0, c1, r0, r1 = WIN_IN; RW = r1 - r0 + 1
        frame_cells = set()
        for rr in range(r0 - 1, r1 + 2):
            for cc in (WIN['c0'], WIN['mul'], WIN['c1']): frame_cells.add((rr, cc))
        for cc in range(WIN['c0'], WIN['c1'] + 1):
            for rr in (WIN['r0'], WIN['tra'], WIN['r1']): frame_cells.add((rr, cc))
        # ciudad
        for rr, cc, ch, iv, k, p in self.cw_list:
            if k == 0 or frac(k * t / DUR + p) < .72: put(rr, cc, ch, iv + .3 * fl, 0.)
        # lluvia lejana y cercana (caracteres que caen de celda en celda; la cercana deja una estela)
        for cc, p, k in self.rain_far:
            rr = r0 + int(math.floor((p + k * t / DUR) * RW)) % RW
            if (rr, cc) not in frame_cells: put(rr, cc, '.', .2 + .3 * fl, 0.)
        for cc, p, k in self.rain_near:
            q = (p + k * t / DUR) * RW; rr = r0 + int(math.floor(q)) % RW; rp = r0 + (int(math.floor(q)) - 1) % RW
            if (rp, cc) not in frame_cells: put(rp, cc, '|', .15 + .15 * fl, 0.)
            if (rr, cc) not in frame_cells: put(rr, cc, '|', .38 + .4 * fl, 0.)
        # relámpagos
        for f, pts in zip(fls, self.bolts):
            if f > .1:
                for rr, cc, ch in pts:
                    if (rr, cc) not in frame_cells and rr <= r1 - self.bh[cc - c0]: put(rr, cc, ch, min(1.25, .25 + 1.1 * f), 0.)
        # gotas en el vidrio: corren con paradas y arrancones y dejan un rastro
        for cc, p, k, p2 in self.drops:
            u = frac(p + k * t / DUR); u2 = u + .9 / (TAU * 3) * math.sin(TAU * 3 * u)
            q = int(math.floor(u2 * RW)) % RW
            for j in range(1, 7):
                rr = r0 + (q - j) % RW
                if (rr, cc) not in frame_cells: put(rr, cc, ':' if j < 3 else '.', .30 * (1 - j / 7) + .15 * fl, 0.)
            rr = r0 + q
            if (rr, cc) not in frame_cells: put(rr, cc, 'o', .55 + .45 * fl, 0.)
        # marco, travesaño, alféizar
        lf = .30 + .45 * fl
        for rr, cc in frame_cells:
            onv = cc in (WIN['c0'], WIN['mul'], WIN['c1']); onh = rr in (WIN['r0'], WIN['tra'], WIN['r1'])
            put(rr, cc, '+' if (onv and onh) else '|' if onv else '-', lf + .1 * (cc == WIN['c0']), 0.)
        for cc in range(WIN['c0'] - 3, min(WIN['c1'] + 4, COLS)): put(SILL_R, cc, '=', .38 + .35 * fl, 0.)
        # chasis del monitor: piloto, perillas, rejilla de ventilación
        bc0, br0, bc1, br1 = BEZEL[0] // CW, BEZEL[1] // CH, BEZEL[2] // CW - 1, BEZEL[3] // CH - 1
        gc0, gr0, gc1, gr1 = GLASS[0] // CW - 1, GLASS[1] // CH - 1, GLASS[2] // CW, GLASS[3] // CH
        top = .34 + .6 * fl
        for cc in range(bc0 + 1, bc1): put(br0, cc, '_', top); put(br1, cc, '-', .26 + .2 * fl)
        for rr in range(br0 + 1, br1):
            put(rr, bc0, '|', .30 + .1 * glow_amp + .35 * fl); put(rr, bc1, '|', .26 + .5 * fl)
        put(br0, bc0, '.', top); put(br0, bc1, '.', top); put(br1, bc0, "'", .3); put(br1, bc1, "'", .3)
        rim = .30 + .22 * glow_amp + .2 * fl
        for cc in range(gc0 + 1, gc1): put(gr0, cc, '-', rim); put(gr1, cc, '-', rim)
        for rr in range(gr0 + 1, gr1): put(rr, gc0, '|', rim); put(rr, gc1, '|', rim)
        for rr, cc in ((gr0, gc0), (gr0, gc1), (gr1, gc0), (gr1, gc1)): put(rr, cc, '+', rim)
        put(67, 55, '*', .85); put(67, 47, 'o', .5); put(67, 50, 'o', .5)
        (sx0, sx1), (sb0, sb1), sy0, sy1 = STAND
        for k, rr in enumerate(range(sy0 // CH, sy1 // CH)):
            a, b = (sx0 + (sb0 - sx0) * k) // CW, (sx1 + (sb1 - sx1) * k) // CW
            put(rr, a, '/', .3 + .3 * fl); put(rr, b, '\\', .3 + .3 * fl)
            if k == sy1 // CH - sy0 // CH - 1:
                for cc in range(a + 1, b): put(rr, cc, '_', .28 + .2 * glow_amp)
        # siluetas de los edificios: azoteas y aristas tenues
        prev = 0
        for k, cc in enumerate(range(c0, c1 + 1)):
            h = self.bh[k]; rt = r1 + 1 - h
            if cc != WIN['mul']:
                put(rt - 1, cc, '_', .24 + .3 * fl, 0.)
                if h != prev:
                    for rr in range(r1 + 1 - max(h, prev), r1 + 1 - min(h, prev)): put(rr, cc, '|', .20 + .3 * fl, 0.)
            prev = h
        for cc in range(8, 24):
            if cc % 4: put(67, cc, '=', .26 + .1 * glow_amp)
        # escritorio: canto
        for cc in range(COLS): put(DESK_EDGE_R, cc, '=', .22 + .28 * float(self.glow_c[DESK_EDGE_R, cc]) * glow_amp + .3 * fl)
        # teclado, con las teclas que se iluminan cuando la máquina teclea
        press = {}
        for tc, ch in self.typed:
            if 0 <= t - tc < .25:
                kp = self.keypos.get(ch.upper())
                if kp: press[kp] = max(press.get(kp, 0), decay(t, tc, .08))
        for i, row in enumerate(KEYS):
            for j, ch in enumerate(row):
                if ch == ' ': continue
                rr, cc = KEY_R0 + i, KEY_C0 + j
                base = .16 + .5 * float(self.glow_c[rr, cc]) * glow_amp + .25 * fl
                pk = max(press.get((rr, cc + (ch == '[') - (ch == ']')), 0), press.get((rr, cc), 0))
                if ch == '_' : pk = press.get(self.keypos[' '], 0)
                put(rr, cc, ch, base * (.75 if ch in '[]' else 1.) + .8 * pk)
        # taza y vapor
        for i, row in enumerate(MUG):
            for j, ch in enumerate(row):
                put(MUG_R0 + i, MUG_C0 + j, ch, .34 + .2 * glow_amp * .5 + .3 * fl if ch != ' ' else 1.)
        for p, k, s, p2, gain in self.steam:
            u = frac(p + k * t / DUR)
            x = 750 + 14 * math.sin(TAU * (1.5 * u + p2)) + 34 * u * s; y = 1365 - 290 * u
            ch = ('(' if math.sin(TAU * (1.5 * u + p2)) > 0 else ')') if u < .35 else (':' if u < .7 else "'")
            put(int(y // CH), int(x // CW), ch, gain * (.40 * math.sin(math.pi * u) ** 1.3 * (1 + .6 * fl)))
        # mezcla: lo explícito sustituye al negativo; nada dentro de la zona del texto
        sel = GX >= 0
        G = np.where(sel, GX, G); I = np.where(sel, IX, I) * (1 - self.tz_c)
        A = np.where(AX >= 0, AX, A)
        L = at.render(G, I); Lam = np.repeat(np.repeat(A, CH, 0), CW, 1)
        # ── pantalla del monitor (rejilla de 16×32) ──
        mx, my = MAP_O; gx0, gy0, gx1, gy1 = GLASS
        L[gy0:gy1, gx0:gx1] = .028
        Mg = self.atm.codes(C); Ml = self.atm.render(Mg, MI); Ma = np.repeat(np.repeat(MA, MCH, 0), MCW, 1)
        L[my:my + MROWS * MCH, mx:mx + MCOLS * MCW] = np.maximum(L[my:my + MROWS * MCH, mx:mx + MCOLS * MCW], Ml)
        Lam[my:my + MROWS * MCH, mx:mx + MCOLS * MCW] = np.where(Ml > .02, Ma, Lam[my:my + MROWS * MCH, mx:mx + MCOLS * MCW])
        # ── polvo del primer plano (rejilla de 20×40, desenfocada) ──
        DG = np.zeros((H // 40, W // 20), np.int32); DI = np.zeros((H // 40, W // 20), f32)
        for x0, y0, kx, ky, p1, p2, ax, ay, k3, p3, ch in self.dust:
            for dtt, g in ((0., 1.), (-1 / FPS, .3)):
                tt = t + dtt
                x = x0 + ax * math.sin(TAU * kx * tt / DUR + p1); y = y0 + ay * math.sin(TAU * ky * tt / DUR + p2)
                rr, cc = int(y // 40), int(x // 20)
                if 0 <= rr < DG.shape[0] and 0 <= cc < DG.shape[1]:
                    gl = float(np.interp(math.hypot((x - SCREEN_C[0]) / 430, (y - SCREEN_C[1]) / 400), [0, 1.6], [1, 0]))
                    v = g * (.10 + .62 * gl * glow_amp + .45 * fl) * (.6 + .4 * math.sin(TAU * k3 * t / DUR + p3)) * (1 - self.tz_d[rr, cc])
                    if v > DI[rr, cc]: DG[rr, cc] = self.atd.idx[ch]; DI[rr, cc] = v
        Ld = gaussian_filter(self.atd.render(DG, DI), 1.8) * 1.4
        L = L + Ld
        # ── el texto: escrito desde el cuadro 0, recibe la luz del cuarto ──
        tx = self.tx; kwa = kw_amber(t)
        tl = .93 * (1 + .07 * fl); sl = .62 * (1 + .12 * fl)
        tm = np.maximum.reduce([tx['base'], tx['acc'], tx['sig'], tx['tag']])
        Ltx = tx['base'] * tl + tx['acc'] * tl + tx['sig'] * sl + tx['tag'] * (.80 * (1 - tx['tagtxt']) + .02 * tx['tagtxt'])
        Lt = np.maximum(tx['base'], np.maximum(tx['acc'], np.maximum(tx['sig'], tx['tag'])))
        L = L * (1 - Lt) + Ltx
        Atx = .10 * amb * tx['base'] + kwa * tx['acc'] + .10 * amb * tx['sig']
        Lam = Lam * (1 - tm) + Atx
        # ── vidrio del CRT ──
        L = self.wp(L); Lam = np.clip(self.wp(Lam), 0, 1)
        g = ramp(L, GREEN); a = ramp(L, AMBER)
        rgb = g + (a - g) * Lam[..., None]
        br = np.clip(L, 0, 1)[..., None]
        rgb = rgb * (1 - .32 * (1 - .6 * br) * self.scan[..., None])
        src = rgb * (1 - .9 * self.tag_w)[..., None]                    # la placa del gancho no se derrama sobre sus letras
        small = zoom(src, (.5, .5, 1), order=1); smaller = zoom(src, (.25, .25, 1), order=1)
        b1 = gaussian_filter(src, (2.5, 2.5, 0)); b2 = zoom(gaussian_filter(small, (6, 6, 0)), (2, 2, 1), order=1)
        b3 = zoom(gaussian_filter(smaller, (10, 10, 0)), (4, 4, 1), order=1)
        rgb = rgb + .30 * b1 + .22 * b2[:H, :W] + .16 * b3[:H, :W]
        flick = 1 + .006 * math.sin(TAU * 120 * t / DUR) + .004 * math.sin(TAU * 31 * t / DUR + 1.)
        rgb = rgb * flick + (self.sheen * (1 + .5 * fl))[..., None] * np.array([.5, 1., .7], f32)
        grain = np.random.default_rng(1000 + nn).normal(0, 1, (H // 2, W // 2)).astype(f32)
        grain = np.repeat(np.repeat(grain, 2, 0), 2, 1)
        rgb = rgb + (.010 * grain)[..., None] * np.array([.6, 1., .7], f32)
        rgb = rgb * self.mask[..., None]
        return np.clip(rgb, 0, 1)

    def contrast_check(self, img):
        Lm = lum(img); worst = (99., '')
        for y0, x0, y1, x1, name in self.item_masks:
            y0, x0 = max(y0 - 6, 0), max(x0 - 6, 0); y1, x1 = min(y1 + 6, H), min(x1 + 6, W)
            tm = self.tmask[y0:y1, x0:x1]; core = ero(tm, 1) > .95
            if name == 'gancho':                                          # vídeo inverso: letras oscuras sobre la placa
                tt = self.tagtxt_w[y0:y1, x0:x1]
                core = ero(tt, 1) > .9; bgm = ero(tm, 2) > .97
                bgm &= dil(tt, 3) < .02
            else:
                bgm = (dil(tm, 3) < .02) & (dil(tm, 6) > .02)
            if not core.any(): core = tm > .9
            lt, lb = Lm[y0:y1, x0:x1][core], Lm[y0:y1, x0:x1][bgm]
            if len(lt) and len(lb):
                c = cratio(np.percentile(lt, 2), np.percentile(lb, 98)) if name != 'gancho' else cratio(np.percentile(lt, 98), np.percentile(lb, 2))
                worst = min(worst, (c, name))
        return worst


def to8(img): return (np.clip(img, 0, 1) * 255 + .5).astype(np.uint8)


_FILM = None


def _work(n):
    phi = (n % (N - 1)) / (N - 1)
    img = _FILM.frame(phi); b = to8(img)
    return n, b.tobytes(), _FILM.contrast_check(img), hashlib.md5(b.tobytes()).hexdigest() if n in (0, N - 1) else None


def main():
    global _FILM
    ap = argparse.ArgumentParser(); ap.add_argument('--stills', nargs='*', type=float); ap.add_argument('--jobs', type=int, default=4)
    a = ap.parse_args()
    film = Film(); _FILM = film
    errs, nw = validate_static(film.items, film.lines)
    if errs: sys.exit('✗ reglas de ALQUIMIA.md:\n  ' + '\n  '.join(errs))
    print(f'✓ texto: {nw} palabras, {len(film.lines)} líneas, {CFG["tipografia"]["frase_px"]} px, dentro de la zona segura', flush=True)
    if a.stills is not None:
        os.makedirs(os.path.join(BUILD, 'stills'), exist_ok=True)
        for ts in a.stills:
            img = film.frame(ts / DUR); p = os.path.join(BUILD, 'stills', f't_{ts:05.2f}.png'); Image.fromarray(to8(img)).save(p)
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
            cmin = min(cmin, (float(cc[0]), cc[1]))
            ff.stdin.write(b)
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
