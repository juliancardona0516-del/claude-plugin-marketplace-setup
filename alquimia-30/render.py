#!/usr/bin/env python3
"""Alquimia 30 — «Una casa no se mide en metros, sino en la luz que te espera al llegar.» en Scratchboard Long Take.
1080×1920, 30 fps, 12 s, loop perfecto.

  * un mundo en 3D (mundo.py) dibujado con marcas planas de tinta y papel ancladas al mundo, al doble de resolución;
  * un solo plano: la cámara avanza a ras de nieve por el sendero hacia la única ventana encendida, se detiene,
    sube en grúa y retrocede, y baja otra vez al comienzo del sendero (linea.py);
  * las palabras: una plancha de tipos tallada en el cielo (bloque de tinta, letras de papel). La cámara no gira,
    así que el cielo y la plancha quedan quietos; ningún objeto la cruza;
  * la impresión: fibra del papel, tinta moteada que cambia a 12 Hz, viñeta suave;
  * φ = (n mod (N−1))/(N−1): el último cuadro se dibuja en t = 0 y es idéntico al primero.
Uso: python render.py [--jobs 4] [--stills 0 60 150 …]
"""
import argparse, hashlib, json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, maximum_filter, minimum_filter, zoom
import linea as LN
import mundo as M
from mundo import INK, PAPER, YEL, RED, SS

HERE = os.path.dirname(os.path.abspath(__file__)); BUILD = os.path.join(HERE, 'build')
CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
W, H, FPS, DUR = CFG['ANCHO'], CFG['ALTO'], CFG['FPS'], CFG['DURACION_S']
N = int(round(FPS * DUR)); T = float(DUR)
SAFE_TOP, SAFE_BOTTOM, SAFE_RIGHT = 230, 1536, 918
f32 = np.float32


def hx(h):
    h = h.lstrip('#'); return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], f32) / 255


COL = CFG['colores']
PAL = np.stack([hx(COL['tinta']), hx(COL['papel']), hx(COL['amarillo']), hx(COL['rojo'])])


def lum(rgb):
    c = np.asarray(rgb, np.float64); c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    return c[..., 0] * .2126 + c[..., 1] * .7152 + c[..., 2] * .0722


def cratio(a, b): return (max(a, b) + .05) / (min(a, b) + .05)


def smooth_noise(shape, cell, seed):
    r = np.random.default_rng(seed); h, w = shape
    sm = r.standard_normal((int(h / cell) + 3, int(w / cell) + 3)).astype(f32)
    sm = gaussian_filter(sm, 1.0)
    z = zoom(sm, (h / (sm.shape[0] - 2), w / (sm.shape[1] - 2)), order=1)[:h, :w]
    return (z / (np.abs(z).max() + 1e-6)).astype(f32)


# ═══════════════════ la plancha de tipos en el cielo ═══════════════════
FONT = os.path.join(HERE, 'fonts', 'NotoSerif.ttf')
TX = 94                                                      # borde izquierdo del bloque de texto


def font(px, wght):
    F_ = ImageFont.truetype(FONT, px); F_.set_variation_by_axes([wght, 100]); return F_


class Texto:
    def __init__(s):
        tp = CFG['tipografia']
        let = Image.new('L', (W, H), 0); dl = ImageDraw.Draw(let)
        s.items = []
        # gancho: versalitas espaciadas
        Fg = font(tp['gancho_px'], 700); txt = CFG['GANCHO']; sp = tp['gancho_px'] * .16
        y = 270; x = TX; bb_all = None
        for ch in txt:
            dl.text((x, y), ch, font=Fg, fill=255)
            if ch.strip():
                bb = dl.textbbox((x, y), ch, font=Fg)
                bb_all = bb if bb_all is None else (min(bb_all[0], bb[0]), min(bb_all[1], bb[1]), max(bb_all[2], bb[2]), max(bb_all[3], bb[3]))
            x += dl.textlength(ch, font=Fg) + sp
        s.items.append((bb_all, 'gancho'))
        s.rule_y = bb_all[3] + 18; s.rule = (TX, bb_all[2])                  # filete bajo el gancho (lo vuelve a cortar la cuchilla)
        # frase
        Fp = font(tp['frase_px'], 700); y = s.rule_y + 26
        s.lines = [l.strip() for l in CFG['FRASE'].split('|')]
        for line in s.lines:
            bb = dl.textbbox((0, 0), line, font=Fp); x = TX - bb[0]
            dl.text((x, y - bb[1] + 4), line, font=Fp, fill=255)
            s.items.append((dl.textbbox((x, y - bb[1] + 4), line, font=Fp), f'«{line}»'))
            y += tp['frase_px'] * 1.28
        Fs = font(tp['firma_px'], 400)
        yy = s.items[-1][0][3] + 26
        dl.text((TX, yy), CFG['AUTOR'], font=Fs, fill=255)
        s.items.append((dl.textbbox((TX, yy), CFG['AUTOR'], font=Fs), 'firma'))
        s.rect = (56, 236, 948, int(s.items[-1][0][3] + 40))                    # la plancha
        s.letters = np.asarray(let, f32) / 255
        # plancha: bloque de tinta con borde de cuchilla irregular y un filete de papel por dentro
        rng = np.random.default_rng(9)
        x0, y0, x1, y1 = s.rect; e = lambda a, b, n: np.linspace(a, b, n)
        poly = ([(x, y0 + rng.uniform(-1.5, 1.5)) for x in e(x0, x1, 60)] + [(x1 + rng.uniform(-1.5, 1.5), y) for y in e(y0, y1, 30)] +
                [(x, y1 + rng.uniform(-1.5, 1.5)) for x in e(x1, x0, 60)] + [(x0 + rng.uniform(-1.5, 1.5), y) for y in e(y1, y0, 30)])
        s.poly = poly
        s.keep = np.zeros((H, W), bool); s.keep[y0 - 4:y1 + 5, x0 - 4:x1 + 5] = True

    def draw(s, dr, t):
        """En la imagen de índices (×SS): el bloque, el filete de borde, el filete del gancho y la cuchilla."""
        dr.polygon([(x * SS, y * SS) for x, y in s.poly], fill=INK)
        x0, y0, x1, y1 = s.rect; m = 12
        for (a, b) in (((x0 + m, y0 + m), (x1 - m, y0 + m)), ((x1 - m, y0 + m), (x1 - m, y1 - m)), ((x1 - m, y1 - m), (x0 + m, y1 - m)),
                       ((x0 + m, y1 - m), (x0 + m, y0 + m))):
            M.quad(dr, (a[0] * SS, a[1] * SS), (b[0] * SS, b[1] * SS), 2.0 * SS, 1.6 * SS, PAPER)
        r0, r1 = s.rule; k0, k1 = LN.KNIFE
        M.quad(dr, (r0 * SS, s.rule_y * SS), (r1 * SS, s.rule_y * SS), 2.4 * SS, 1.0 * SS, PAPER)
        if k0 <= t <= k1:                                                         # la cuchilla: corte fresco y virutas
            u = (t - k0) / (k1 - k0); xk = r0 + (r1 - r0) * u
            M.quad(dr, ((r0 + (xk - r0) * .7) * SS, s.rule_y * SS), (xk * SS, s.rule_y * SS), 3.6 * SS, 2.6 * SS, PAPER)
            rng = np.random.default_rng(int(t * 30))
            for j in range(5):
                a = rng.uniform(.4, 2.6); d = rng.uniform(6, 22)
                cx, cy = xk - d * math.cos(a) * .6, s.rule_y - d * math.sin(a) * .9 - 3
                if cy < s.rule_y - 3:
                    M.quad(dr, (cx * SS, cy * SS), ((cx + 3) * SS, (cy - 1.5) * SS), 2.2 * SS, .8 * SS, PAPER)


# ═══════════════════ la impresión ═══════════════════
class Print:
    def __init__(s):
        Y, X = np.mgrid[0:H, 0:W].astype(f32)
        s.fibre = (1 + .03 * smooth_noise((H, W), 80, 1) + .018 * smooth_noise((H, W), 4, 2) + .01 * (np.random.default_rng(3).random((H, W)) - .5)).astype(f32)
        s.mott = [smooth_noise((H, W), 6, 10 + i) for i in range(2)]
        s.blot = c01(smooth_noise((H, W), 160, 20) - .3) * np.exp(-Y / 600)
        r2 = ((X - W / 2) / (W * .75)) ** 2 + ((Y - H / 2) / (H * .7)) ** 2
        s.vig = (1 - .07 * r2).astype(f32)

    def apply(s, cov, t, nt=0.0):
        pal = PAL.copy(); pal[1] = PAL[1] + (hx(COL['papel_luna']) - PAL[1]) * .5 * nt     # el papel se enfría de noche
        img = np.tensordot(cov, pal, axes=([0], [0]))                             # (H, W, 3)
        k = int(math.floor(t * 12 + 1e-6)) % 144
        ink = cov[0][..., None]
        img = img * s.fibre[..., None] * (1 - .04 * s.blot[..., None] * (1 - ink))
        img = img + ink * (.012 + .014 * s.mott[k % 2][..., None]) * np.array([1, .98, .94], f32)
        img = img * (1 + .006 * math.sin(k * 2.39)) * s.vig[..., None]
        return np.clip(img, 0, 1)


def c01(x): return np.clip(x, 0, 1)


# ═══════════════════ la película ═══════════════════
class Film:
    def __init__(s):
        s.txt = Texto(); s.world = M.World(s.txt.rect); s.pr = Print()

    def frame(s, phi):
        t = phi * T
        im = Image.new('L', (W * SS, H * SS), INK); dr = ImageDraw.Draw(im)
        s.world.draw(dr, t)
        s.txt.draw(dr, t)
        idx = np.asarray(im)
        cov = np.stack([(idx == k).reshape(H, SS, W, SS).mean((1, 3)) for k in range(4)]).astype(f32)
        # las letras: papel, con un poco del calor de la ventana al llegar
        L = s.txt.letters
        cov = cov * (1 - L)[None]; cov[1] += L
        img = s.pr.apply(cov, t, LN.night(t))
        warm = .35 * (LN.glow(t) - .35) / .65
        if warm > 0:
            img = img * (1 - (L * warm)[..., None]) + (L * warm)[..., None] * hx(COL['papel_calido'])[None, None]
        return img.astype(f32)

    def contrast(s, img):
        Lm = lum(img); worst = (99., '')
        tx = s.txt
        for bb, name in tx.items:
            x0, y0, x1, y1 = (int(round(v)) for v in bb)
            x0, y0 = max(x0 - 8, 0), max(y0 - 8, 0); x1, y1 = min(x1 + 8, W), min(y1 + 8, H)
            tm = tx.letters[y0:y1, x0:x1]
            core = minimum_filter(tm, 3) > .95
            if not core.any(): core = tm > .9
            bgm = (maximum_filter(tm, 7) < .02) & (maximum_filter(tm, 13) > .02)
            lt, lb = Lm[y0:y1, x0:x1][core], Lm[y0:y1, x0:x1][bgm]
            if not (len(lt) and len(lb)): continue
            c = cratio(np.percentile(lt, 2), np.percentile(lb, 98))
            worst = min(worst, (c, name))
        return worst


def validate(txt):
    errs = []; tp = CFG['tipografia']
    words = [w for w in CFG['FRASE'].replace('|', ' ').split() if w.strip()]
    if len(words) > 20: errs.append(f'la frase tiene {len(words)} palabras (> 20)')
    nl = len(CFG['FRASE'].split('|'))
    if not 3 <= nl <= 4: errs.append(f'la frase ocupa {nl} líneas (3–4)')
    if tp['frase_px'] < 64: errs.append('cuerpo de la frase < 64 px')
    for (x0, y0, x1, y1), name in txt.items:
        if y0 < SAFE_TOP or y1 > SAFE_BOTTOM or x1 > SAFE_RIGHT or x0 < 0: errs.append(f'{name} fuera de la zona segura: {(x0, y0, x1, y1)}')
    return errs, len(words), nl


def to8(img): return (np.clip(img, 0, 1) * 255 + .5).astype(np.uint8)


_FILM = None


def _work(n):
    phi = (n % (N - 1)) / (N - 1)
    b = to8(_FILM.frame(phi))
    return n, b.tobytes(), _FILM.contrast(b.astype(f32) / 255), hashlib.md5(b.tobytes()).hexdigest() if n in (0, N - 1) else None


def main():
    global _FILM
    ap = argparse.ArgumentParser(); ap.add_argument('--stills', nargs='*', type=int); ap.add_argument('--jobs', type=int, default=4); a = ap.parse_args()
    film = Film(); _FILM = film
    errs, nw, nl = validate(film.txt)
    if errs: sys.exit('✗ reglas de ALQUIMIA.md:\n  ' + '\n  '.join(errs))
    print(f'✓ texto: {nw} palabras en {nl} líneas, {CFG["tipografia"]["frase_px"]} px, plancha {film.txt.rect} · {len(film.world.pines)} pinos '
          f'({", ".join(f"{nm} x {b[0]:.0f}–{b[2]:.0f} y {b[1]:.0f}–{b[3]:.0f}" for b, nm in film.txt.items)})', flush=True)
    if a.stills is not None:
        os.makedirs(os.path.join(BUILD, 'stills'), exist_ok=True)
        for n in a.stills:
            phi = (n % (N - 1)) / (N - 1)
            b = to8(film.frame(phi)); p = os.path.join(BUILD, 'stills', f'f{n:03d}.png'); Image.fromarray(b).save(p)
            print(p, 'contraste mín. %.2f (%s)' % film.contrast(b.astype(f32) / 255), flush=True)
        return
    out = os.path.join(BUILD, 'video.mp4')
    ff = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS),
                           '-i', '-', '-c:v', 'libx264', '-preset', 'slow', '-qp', '14', '-pix_fmt', 'yuv420p',
                           '-force_key_frames', f'expr:eq(n,0)+eq(n,{N - 1})', '-x264-params', 'keyint=400:min-keyint=1:scenecut=0',
                           '-r', str(FPS), '-movflags', '+faststart', out], stdin=subprocess.PIPE)
    import multiprocessing as mp
    md5 = {}; cmin = (99., ''); cmin_n = 0
    with mp.get_context('fork').Pool(a.jobs) as pool:
        for n, b, cc, h in pool.imap(_work, range(N), chunksize=1):
            if n == 0: Image.frombytes('RGB', (W, H), b).save(os.path.join(HERE, f'{CFG["SALIDA"]}_miniatura.png'))
            if h: md5[n] = h
            if cc < cmin: cmin, cmin_n = cc, n
            ff.stdin.write(b)
            if n % 30 == 0: print(f'  cuadro {n}/{N}', flush=True)
    ff.stdin.close(); ff.wait()
    if ff.returncode: sys.exit('✗ ffmpeg falló')
    rep = {'cuadros': N, 'md5_primero': md5[0], 'md5_ultimo': md5[N - 1], 'identicos': md5[0] == md5[N - 1],
           'contraste_min': round(cmin[0], 2), 'contraste_min_en': f'{cmin[1]} (cuadro {cmin_n})'}
    json.dump(rep, open(os.path.join(BUILD, 'render.json'), 'w'), indent=2, ensure_ascii=False)
    print(json.dumps(rep, ensure_ascii=False))
    if md5[0] != md5[N - 1]: sys.exit('✗ el primer y el último cuadro no son idénticos')
    if cmin[0] < 7: sys.exit(f'✗ contraste {cmin[0]:.2f}:1 < 7:1 en {cmin[1]}')


if __name__ == '__main__':
    main()
