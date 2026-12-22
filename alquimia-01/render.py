#!/usr/bin/env python3
"""Alquimia Visual — renderizador de Shorts en estilo Chinese Ink Wash (水墨).

Lee config.json (FRASE, AUTOR, GANCHO, PALABRA_CLAVE, METAFORA, ...) y:
  * valida las reglas de ALQUIMIA.md (palabras, líneas, tamaño, zona segura, contraste 7:1);
  * dibuja N cuadros 1080x1920 en los que todo es función de la fase φ = (n mod (N-1)) / (N-1),
    de modo que el último cuadro es, bit a bit, el primero;
  * los envía a ffmpeg (H.264) y guarda la miniatura PNG del cuadro 0 y los MD5 del primer/último cuadro.

Uso:
  python render.py                      # vídeo sin audio → build/video.mp4 + miniatura + build/render.json
  python render.py --stills 0 .1 .3 .6  # cuadros sueltos (fases) → build/stills/
"""
import argparse, hashlib, json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, affine_transform

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
W, H, FPS, DUR = CFG['ANCHO'], CFG['ALTO'], CFG['FPS'], CFG['DURACION_S']
N = int(round(FPS * DUR))
BUILD = os.path.join(HERE, 'build'); os.makedirs(BUILD, exist_ok=True)

# —— Zona segura de Shorts (ALQUIMIA.md §4) ——
SAFE_TOP, SAFE_BOTTOM, SAFE_RIGHT = round(.12 * H), round(.80 * H), round(.85 * W)   # 230, 1536, 918
MARGIN_L = 96
ART_TOP = 860            # la tinta vive por debajo de esta línea; el texto, por encima, sobre papel limpio


def hex2rgb(h): h = h.lstrip('#'); return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255


PAPER = hex2rgb(CFG['colores']['papel']); INK = hex2rgb(CFG['colores']['tinta']); VERM = hex2rgb(CFG['colores']['bermellon'])


def lum(rgb):
    c = np.asarray(rgb, np.float64)
    c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    return c[..., 0] * .2126 + c[..., 1] * .7152 + c[..., 2] * .0722


def contrast(a, b):
    la, lb = lum(a), lum(b)
    return (np.maximum(la, lb) + .05) / (np.minimum(la, lb) + .05)


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)


def ease_in(t): t = min(max(t, 0), 1); return t * t
def ease_out(t): t = min(max(t, 0), 1); return 1 - (1 - t) ** 2
def ease_io(t): t = min(max(t, 0), 1); return t * t * (3 - 2 * t)
def seg(phi, a, b): return min(max((phi - a) / (b - a), 0), 1)


def fnoise(shape, sigma, seed):
    r = np.random.default_rng(seed).standard_normal(shape).astype(np.float32)
    n = gaussian_filter(r, sigma, mode='wrap'); n -= n.mean(); return n / (n.std() + 1e-9)


# ═══════════════════════════ Papel de arroz (procedural, estático) ═══════════════════════════
def make_paper():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    cloud = .55 * fnoise((H // 4, W // 4), 18, 1) + .3 * fnoise((H // 4, W // 4), 6, 2)
    cloud = np.kron(cloud, np.ones((4, 4), np.float32))[:H, :W]
    cloud = gaussian_filter(cloud, 2)
    grain = fnoise((H, W), .7, 3)
    fib = np.zeros((H, W), np.float32)                                # fibras largas
    im = Image.fromarray(np.zeros((H, W), np.uint8)); d = ImageDraw.Draw(im); rng = np.random.default_rng(4)
    for _ in range(900):
        x0, y0 = rng.uniform(0, W), rng.uniform(0, H); a = rng.uniform(0, math.pi); L = rng.uniform(20, 90)
        pts = [(x0 + math.cos(a) * L * t + 4 * math.sin(t * 5 + x0), y0 + math.sin(a) * L * t) for t in np.linspace(0, 1, 8)]
        d.line(pts, fill=int(rng.uniform(40, 110)), width=1)
    fib = gaussian_filter(np.asarray(im, np.float32) / 255, .6)
    fleck = (fnoise((H, W), 1.2, 5) > 3.1).astype(np.float32) * .5      # motas de pulpa
    vig = ((x - W / 2) / (W * .75)) ** 2 + ((y - H / 2) / (H * .75)) ** 2
    shade = 1 + .018 * cloud + .006 * grain - .035 * fib - .05 * fleck - .05 * vig
    return np.clip(PAPER[None, None, :] * shade[..., None], 0, 1).astype(np.float32)


# ═══════════════════════════ Texto (gancho, frase, firma) ═══════════════════════════
FONT_IT = os.path.join(HERE, 'fonts', 'CormorantGaramond-Italic-VF.ttf')
FONT_SC = os.path.join(HERE, 'fonts', 'CormorantSC-SemiBold.ttf')


def italic(px, wght=600):
    f = ImageFont.truetype(FONT_IT, px)
    try: f.set_variation_by_axes([wght])
    except Exception: pass
    return f


def layout_text():
    """Devuelve una capa RGBA con el texto, la lista de cajas (bbox, color) y las métricas para validar."""
    T = CFG['tipografia']; key = CFG.get('PALABRA_CLAVE', '').lower()
    frase = CFG['FRASE']
    lines = [l.strip() for l in frase.split('|')] if '|' in frase else None
    f_ph, f_hook, f_sig = italic(T['frase_px']), ImageFont.truetype(FONT_SC, T['gancho_px']), italic(T['firma_px'], 560)
    maxw = SAFE_RIGHT - MARGIN_L - 8
    if lines is None:                                   # salto automático
        lines, cur = [], ''
        for w in frase.split():
            t = (cur + ' ' + w).strip()
            if f_ph.getlength(t) <= maxw: cur = t
            else: lines.append(cur); cur = w
        lines.append(cur)
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(layer)
    boxes = []; ink = tuple(int(c * 255) for c in INK); verm = tuple(int(c * 255) for c in VERM)

    # Gancho: versalitas (Cormorant SC con minúsculas = todo en versalitas), espaciado amplio
    y = SAFE_TOP + 62
    hook = CFG['GANCHO'].lower(); x = MARGIN_L; track = .16 * T['gancho_px']
    for ch in hook:
        d.text((x, y), ch, font=f_hook, fill=ink, anchor='ls'); x += f_hook.getlength(ch) + track
    hb = (MARGIN_L, y - int(T['gancho_px'] * .55), int(x - track), y + 4); boxes.append((hb, INK, 'gancho'))
    # línea fina de tinta bajo el gancho (detalle de 题跋)
    d.line([(MARGIN_L, y + 26), (MARGIN_L + 120, y + 26)], fill=ink + (200,), width=3)

    # Frase
    lh = int(T['frase_px'] * 1.04); y += 34 + lh
    for ln in lines:
        x = MARGIN_L
        for i, w in enumerate(ln.split(' ')):
            core = w.strip('.,;:¡!¿?«»"\'').lower()
            col = verm if key and core == key else ink
            txt = w + (' ' if i < len(ln.split(' ')) - 1 else '')
            d.text((x, y), w, font=f_ph, fill=col, anchor='ls')
            bb = d.textbbox((x, y), w, font=f_ph, anchor='ls')
            boxes.append((bb, VERM if col == verm else INK, f'frase:{w}'))
            x += f_ph.getlength(txt)
        y += lh
    # Firma
    y += int(T['firma_px'] * .25)
    d.text((MARGIN_L, y), CFG['AUTOR'], font=f_sig, fill=ink, anchor='ls')
    boxes.append((d.textbbox((MARGIN_L, y), CFG['AUTOR'], font=f_sig, anchor='ls'), INK, 'firma'))
    return layer, boxes, lines


def validate_static(boxes, lines):
    errs = []
    words = [w for w in CFG['FRASE'].replace('|', ' ').split() if any(c.isalnum() for c in w)]
    if len(words) > 20: errs.append(f'la frase tiene {len(words)} palabras (máx. 20)')
    if not 3 <= len(lines) <= 4: errs.append(f'la frase ocupa {len(lines)} líneas (deben ser 3-4)')
    if CFG['tipografia']['frase_px'] < 64: errs.append('cuerpo de la frase < 64 px')
    for (x0, y0, x1, y1), _, name in boxes:
        if y0 < SAFE_TOP or y1 > SAFE_BOTTOM or x1 > SAFE_RIGHT or x0 < 0:
            errs.append(f'{name} fuera de la zona segura: {(x0, y0, x1, y1)}')
        if y1 > ART_TOP - 20: errs.append(f'{name} invade la zona de tinta (y={y1})')
    return errs, len(words)


# ═══════════════════════════ Metáfora: gota → montaña → gota ═══════════════════════════
class GotaMontana:
    """Una gota de tinta cae, florece en montaña y vuelve a ser gota. Espacio local: lienzo de tinta (W x AH)."""
    def __init__(self):
        self.AH = H - ART_TOP
        AH = self.AH; self.cx, self.wy = 540.0, 620.0              # punto de impacto (línea de agua)
        self.hang = 78.0                                           # gota suspendida
        y, x = np.mgrid[0:AH, 0:W].astype(np.float32); self.x, self.y = x, y
        dx, dy = x - self.cx, (y - self.wy) * 1.15
        self.d0 = np.sqrt(dx * dx + dy * dy)
        th = np.arctan2(dy, dx)
        ang = fnoise((720,), 26, 21); ang2 = fnoise((720,), 8, 22)
        idx = ((th + math.pi) / (2 * math.pi) * 720).astype(int) % 720
        self.angn = (.75 * ang[idx] + .25 * ang2[idx]).astype(np.float32)
        self.layers = self._mountains()
        self.Rmax = [float(self.d0[l > .004].max()) + 40 if (l > .004).any() else 10 for l in self.layers]
        self.mist_band = self._mist()
        self.mist_noise = fnoise((self.AH, W * 2), (30, 70), 31)

    # — cordilleras —
    def _ridge(self, base, peaks, rough, seed):
        x = np.arange(W, dtype=np.float32); h = np.full(W, base, np.float32)
        for (xp, amp, wdt) in peaks: h -= amp * np.exp(-((x - xp) / wdt) ** 2)
        n1 = fnoise((W,), 30, seed); n2 = fnoise((W,), 7, seed + 1); n3 = fnoise((W,), 2, seed + 2)
        return h + rough * (n1 * 1.0 + n2 * .35 + n3 * .08)

    def _body(self, ridge, tone, depth, edge, cun, seed):
        y = self.y; d = y - ridge[None, :]
        inside = smooth(-1.2, 1.2, d)
        fall = (1 - smooth(0, depth, d)) ** .9                               # se disuelve hacia abajo en niebla
        streak = fnoise((self.AH, W), (24, 1.8), seed)                       # 披麻皴: fibras de cáñamo
        tex = 1 + cun * (.38 * streak) * smooth(0, 40, d) * (1 - smooth(depth * .4, depth, d))
        a = tone * inside * fall * np.clip(tex, 0, 2)
        a += edge * inside * np.exp(-np.maximum(d, 0) / 9) * (.75 + .25 * fnoise((W,), 4, seed + 5)[None, :])   # borde cargado (没骨)
        a = gaussian_filter(a, 1.6)                                            # sangrado húmedo
        a *= 1 + .18 * fnoise((self.AH, W), 2.5, seed + 9)
        acc = np.clip(a - gaussian_filter(a, 6), 0, 1) * .9                    # pigmento acumulado en el borde
        return np.clip(a + acc, 0, 1).astype(np.float32)

    def _mountains(self):
        far = self._body(self._ridge(330, [(180, 90, 160), (760, 120, 190), (1010, 60, 120)], 14, 40), .16, 240, .10, .2, 41)
        mid = self._body(self._ridge(420, [(90, 70, 140), (640, 150, 150), (900, 90, 130)], 18, 50), .34, 260, .22, .5, 51)
        near = self._body(self._ridge(560, [(400, 420, 170), (250, 210, 120), (560, 260, 110)], 22, 60), .58, 330, .82, 1.0, 61)
        # 苔点: puntos de musgo en la cresta cercana (tinta 焦)
        r = self._ridge(560, [(400, 420, 170), (250, 210, 120), (560, 260, 110)], 22, 60)
        im = Image.new('L', (W, self.AH), 0); dr = ImageDraw.Draw(im); rng = np.random.default_rng(77)
        for _ in range(46):
            xx = rng.uniform(170, 680); yy = r[int(xx)] + rng.uniform(4, 60); rr = rng.uniform(2.5, 6)
            dr.ellipse([xx - rr, yy - rr * .8, xx + rr, yy + rr * .8], fill=int(rng.uniform(200, 245)))
        near = np.clip(near + gaussian_filter(np.asarray(im, np.float32) / 255, .9) * .96, 0, 1)
        # agua = papel en blanco, movida por trazos secos horizontales
        im = Image.new('L', (W, self.AH), 0); dr = ImageDraw.Draw(im)
        for i in range(9):
            yy = self.wy + 24 + i * 34 + rng.uniform(-8, 8); x0 = rng.uniform(60, 600); L = rng.uniform(120, 360)
            dr.line([(x0, yy), (x0 + L, yy + rng.uniform(-3, 3))], fill=int(rng.uniform(60, 110)), width=int(rng.uniform(2, 4)))
        water = gaussian_filter(np.asarray(im, np.float32) / 255, .8) * np.clip(1 + .9 * fnoise((self.AH, W), (1, 14), 88), 0, 1)
        return [far, mid, near, water.astype(np.float32)]

    def _mist(self):
        y = np.arange(self.AH, dtype=np.float32)
        b = np.exp(-((y - 470) / 34) ** 2) + .8 * np.exp(-((y - 585) / 26) ** 2) + .5 * np.exp(-((y - 360) / 30) ** 2)
        return b.astype(np.float32)[:, None]

    # — elementos animados —
    def _bloom(self, R, grow):
        """Máscara de florecimiento: frente ruidoso con línea de marea oscura."""
        if R <= 0: return 0.0, 0.0
        front = R * (1 + .09 * self.angn)
        m = 1 - smooth(front - 70, front, self.d0)
        tide = np.exp(-((self.d0 - front + 8) / 7) ** 2) * grow
        return m, tide

    def _ellipse(self, cx, cy, rx, ry, soft=7):
        dx, dy = (self.x - cx) / rx, (self.y - cy) / ry
        r = np.sqrt(dx * dx + dy * dy)
        return 1 - smooth(1 - soft / max(rx, ry), 1, r), r

    def _drop(self, cy, stretch, size=1.0):
        rx, ry = 15 * size / math.sqrt(stretch), 18 * size * stretch
        y0, y1 = int(max(cy - ry * 2.6, 0)), int(min(cy + ry * 1.4, self.AH))
        a = np.zeros((self.AH, W), np.float32)
        if y1 <= y0: return a
        xs = slice(int(self.cx - 40), int(self.cx + 40)); ys = slice(y0, y1)
        X, Y = self.x[ys, xs] - self.cx, self.y[ys, xs] - cy
        up = np.clip(-Y / ry, 0, 2.4)                                          # cola superior en punta (lágrima)
        rxe = rx * np.maximum(1 - .42 * up ** 1.3, .02)
        rr = np.sqrt((X / rxe) ** 2 + (np.where(Y < 0, Y / (ry * 2.4), Y / ry)) ** 2)
        core = 1 - smooth(.9, 1.0, rr)
        a[ys, xs] = core * (.80 + .16 * smooth(.35, .95, rr))                  # borde algo más oscuro
        return a

    def _rings(self, p, strength):
        a = 0
        for k, (delay, rmax) in enumerate([(0, 330), (.12, 250), (.24, 170)]):
            q = (p - delay) / (1 - delay)
            if not 0 < q < 1: continue
            rx = 20 + rmax * ease_out(q); ry = rx * .16
            _, r = self._ellipse(self.cx, self.wy + 6, rx, ry)
            band = np.exp(-((r - 1) * rx / 2.6) ** 2)
            br = .55 + .45 * (self.angn > -.4)
            a = a + strength * .30 * (1 - q) ** 1.5 * band * br
        return a

    def alpha(self, phi):
        AH = self.AH; out = 1 - np.zeros((AH, W), np.float32)               # producto de (1 - a)
        T_HANG, T_FALL, T_GROW0, T_GROW1, T_RET0, T_RET1, T_LIFT, T_TOP = .042, .142, .15, .45, .70, .885, .905, .97
        # mezcla de niebla, cíclica: desplazamiento entero (φ=0 → 0)
        shift = int(round(46 * math.sin(2 * math.pi * phi)))
        mist = 1 - .62 * self.mist_band * np.clip(.65 + .35 * self.mist_noise[:, W // 2 + shift: W // 2 + shift + W], 0, 1.3)
        # montañas: crecen por capas (lejos → cerca) y se retiran en orden inverso
        for i, L in enumerate(self.layers):
            g0, g1 = T_GROW0 + .035 * i, T_GROW1 + .035 * i
            r0, r1 = T_RET0 + .03 * (3 - i), T_RET1 - .03 * i
            if phi < g0 or phi >= r1: continue
            if phi < g1: k = ease_out(seg(phi, g0, g1)); grow = 1 - k
            elif phi < r0: k, grow = 1.0, 0.0
            else: k = 1 - ease_in(seg(phi, r0, r1)); grow = .7 * (1 - k)
            m, tide = self._bloom(k * self.Rmax[i], grow)
            a = L * m * (mist if i < 3 else 1) * (1 + .9 * tide * (i < 3))
            out *= 1 - np.clip(a, 0, 1)
        # mancha central: nace con el impacto y se gasta; al volver se recoge y se hace gota
        if T_FALL <= phi < .40:
            q = seg(phi, T_FALL, T_FALL + .05); fade = 1 - ease_io(seg(phi, .20, .40))
            m, _ = self._ellipse(self.cx, self.wy, 12 + 58 * ease_out(q), (12 + 58 * ease_out(q)) * .38)
            h, _ = self._ellipse(self.cx, self.wy, (12 + 58 * ease_out(q)) * 1.7, (12 + 58 * ease_out(q)) * .65, soft=40)
            out *= (1 - .9 * fade * m) * (1 - .22 * fade * h)
        if .74 <= phi < T_LIFT:
            q = seg(phi, .74, .86); c = seg(phi, .86, T_LIFT)
            rx = (70 - 55 * ease_io(c)); m, _ = self._ellipse(self.cx, self.wy, rx, rx * (.38 + .62 * ease_io(c)))
            h, _ = self._ellipse(self.cx, self.wy, rx * 1.7, rx * 1.7 * .38, soft=40)
            out *= (1 - .92 * ease_io(q) * m) * (1 - .22 * ease_io(q) * h)
        # anillos
        if T_FALL <= phi < .34: out *= 1 - np.clip(self._rings(seg(phi, T_FALL, .34), 1.0), 0, 1)
        if T_LIFT - .01 <= phi < T_TOP: out *= 1 - np.clip(self._rings(seg(phi, T_LIFT - .01, T_TOP), .5), 0, 1)
        # la gota
        if phi < T_FALL:
            if phi < T_HANG:
                sw = math.sin(math.pi * seg(phi, 0, T_HANG)); cy, st = self.hang + 3 * sw, 1 + .06 * sw
            else:
                q = seg(phi, T_HANG, T_FALL); cy = self.hang + (self.wy - self.hang) * q * q; st = 1 + 1.1 * q
            out *= 1 - self._drop(cy, st)
        elif phi >= T_LIFT:
            q = seg(phi, T_LIFT, T_TOP); e = 1 - (1 - q) ** 2
            cy = self.wy + (self.hang - self.wy) * e; st = 1 + 1.1 * (1 - e) if q < 1 else 1.0
            out *= 1 - self._drop(cy, st)
        a = 1 - out
        a *= smooth(0, 40, self.y)                                            # nada de tinta pegada al texto
        return a


METAFORAS = {'gota-montana': GotaMontana}


# ═══════════════════════════ Composición ═══════════════════════════
class Film:
    def __init__(self):
        self.paper = make_paper()
        self.text, self.boxes, self.lines = layout_text()
        t = np.asarray(self.text, np.float32) / 255
        self.ta, self.tc = t[..., 3:4], t[..., :3]
        meta = CFG['METAFORA']
        if meta not in METAFORAS: sys.exit(f'METAFORA desconocida: {meta!r} (disponibles: {", ".join(METAFORAS)})')
        self.meta = METAFORAS[meta]()

    def phase(self, n): return (n % (N - 1)) / (N - 1)      # n = N-1 → φ = 0: último cuadro = primero

    def frame(self, phi, with_text=True):
        a = self.meta.alpha(phi)
        s = 1 + .015 * (1 - math.cos(2 * math.pi * phi)) / 2             # la cámara respira (cíclico)
        if abs(s - 1) > 1e-7:
            c = np.array([self.meta.wy, self.meta.cx])
            a = affine_transform(a, [1 / s, 1 / s], offset=c - c / s, order=1, mode='constant')
        img = self.paper.copy()
        reg = img[ART_TOP:]
        img[ART_TOP:] = reg * (1 - a[..., None]) + INK[None, None, :] * a[..., None]
        bg = img
        if with_text: img = bg * (1 - self.ta) + self.tc * self.ta
        return img, bg

    def contrast_check(self, bg):
        worst = []
        for bb, col, name in self.boxes:
            x0, y0, x1, y1 = (int(round(v)) for v in bb)
            region = bg[max(y0, 0):y1, max(x0, 0):x1].reshape(-1, 3)
            c = contrast(col, region).min() if len(region) else 99
            worst.append((float(c), name))
        return min(worst)


def to8(img): return (np.clip(img, 0, 1) * 255 + .5).astype(np.uint8)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--stills', nargs='*', type=float)
    a = ap.parse_args()
    film = Film()
    errs, nw = validate_static(film.boxes, film.lines)
    if errs: sys.exit('✗ reglas de ALQUIMIA.md:\n  ' + '\n  '.join(errs))
    print(f'✓ texto: {nw} palabras, {len(film.lines)} líneas, {CFG["tipografia"]["frase_px"]} px, dentro de la zona segura')

    if a.stills is not None:
        os.makedirs(os.path.join(BUILD, 'stills'), exist_ok=True)
        for phi in a.stills:
            img, bg = film.frame(phi)
            p = os.path.join(BUILD, 'stills', f'phi_{phi:.3f}.png'); Image.fromarray(to8(img)).save(p)
            print(p, 'contraste mín. %.2f (%s)' % film.contrast_check(bg))
        return

    out = os.path.join(BUILD, 'video.mp4')
    ff = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS),
                           '-i', '-', '-c:v', 'libx264', '-preset', 'slow', '-qp', '14', '-pix_fmt', 'yuv420p',
                           '-force_key_frames', f'expr:eq(n,0)+eq(n,{N - 1})', '-x264-params', 'keyint=400:min-keyint=1:scenecut=0',
                           '-r', str(FPS), '-movflags', '+faststart', out], stdin=subprocess.PIPE)
    md5 = {}; cmin = (99, '')
    for n in range(N):
        img, bg = film.frame(film.phase(n))
        b = to8(img)
        if n in (0, N - 1):
            md5[n] = hashlib.md5(b.tobytes()).hexdigest()
            if n == 0: Image.fromarray(b).save(os.path.join(HERE, f'{CFG["SALIDA"]}_miniatura.png'))
        cmin = min(cmin, film.contrast_check(bg))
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
