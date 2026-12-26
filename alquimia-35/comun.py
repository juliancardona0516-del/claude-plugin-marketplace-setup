"""Base común de los Shorts: configuración, texto con validación de ALQUIMIA.md, contraste y codificación."""
import argparse, hashlib, json, math, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '.venv', 'cv'))
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, maximum_filter, minimum_filter
cv2.setNumThreads(1)
BUILD = os.path.join(HERE, 'build'); os.makedirs(BUILD, exist_ok=True)
CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8')); COL, TIP = CFG['colores'], CFG['tipografia']
W, H, FPS, T = CFG['ANCHO'], CFG['ALTO'], CFG['FPS'], float(CFG['DURACION_S']); N = int(round(T * FPS)); TAU = 2 * math.pi; f32 = np.float32
SAFE = (0, 230, 918, 1536)
def hx(h): h = h.lstrip('#'); return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], f32) / 255
def S(a, b, x): x = min(max((x - a) / (b - a), 0.), 1.); return x * x * (3 - 2 * x)
def lum(c): c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4); return .2126 * c[..., 0] + .7152 * c[..., 1] + .0722 * c[..., 2]
def fuente(fn, px, w=None):
    F = ImageFont.truetype(os.path.join(HERE, 'fonts', fn), px)
    if w is not None: F.set_variation_by_axes(w if isinstance(w, list) else [w])
    return F


class Texto:
    """Gancho, frase y firma, fijos y completos desde el cuadro 0. F: fuentes (gancho, frase, firma)."""
    def __init__(s, F, x=84, y=246, align='left', cx=480, salto=.98, espacio=9, firma_dx=0, sep=34, regla=True):
        im = Image.new('L', (W, H), 0); ac = Image.new('L', (W, H), 0); d = ImageDraw.Draw(im); da = ImageDraw.Draw(ac); s.items = []; kw = CFG.get('PALABRA_CLAVE')
        G = CFG['GANCHO']; f = F[0]; w = sum(d.textlength(c, font=f) + espacio for c in G) - espacio; q = x if align == 'left' else cx - w / 2; q0 = q
        for c in G: d.text((q, y), c, font=f, fill=255); q += d.textlength(c, font=f) + espacio
        bb = d.textbbox((q0, y), G, font=f); s.items.append(((q0, bb[1], q - espacio, bb[3]), 'gancho')); y = bb[3] + 20
        if regla: rx = q0 if align == 'left' else cx - 60; d.line([(rx, y), (rx + 120, y)], fill=255, width=3)
        y += sep - 20; f = F[1]; px = TIP['frase_px']; a0 = d.textbbox((0, 0), 'Aqpé', font=f)[1]; y -= a0 * .75
        for ln in [l.strip() for l in CFG['FRASE'].split('|')]:
            w = d.textlength(ln, font=f); q = x if align == 'left' else cx - w / 2; d.text((q, y), ln, font=f, fill=255); s.items.append((d.textbbox((q, y), ln, font=f), f'«{ln}»'))
            if kw and kw in ln: i = ln.index(kw); da.text((q + d.textlength(ln[:i], font=f), y), kw, font=f, fill=255)
            y += px * salto
        f = F[2]; y = s.items[-1][0][3] + 30; w = d.textlength(CFG['AUTOR'], font=f); q = x if align == 'left' else cx - w / 2; q += firma_dx
        b = d.textbbox((q, y), CFG['AUTOR'], font=f); y -= b[1] - y; d.text((q, y), CFG['AUTOR'], font=f, fill=255); s.items.append((d.textbbox((q, y), CFG['AUTOR'], font=f), 'firma'))
        s.m = np.asarray(im, f32) / 255; s.ac = (np.asarray(ac, f32) / 255)[..., None]; s.y1 = int(s.items[-1][0][3]) + 60
        s.halo = np.clip(gaussian_filter(s.m, 18) * 1.5 + gaussian_filter(s.m, 5) * .7, 0, 1)

    def validate(s):
        e = []; ls = CFG['FRASE'].split('|')
        if len(CFG['FRASE'].replace('|', ' ').split()) > 20: e.append('más de 20 palabras')
        if not 3 <= len(ls) <= 4: e.append('la frase debe ir en 3–4 líneas')
        if TIP['frase_px'] < 64: e.append('frase < 64 px')
        for (a, b, c, d), nm in s.items:
            if a < SAFE[0] or b < SAFE[1] or c > SAFE[2] or d > SAFE[3]: e.append(f'{nm} fuera de la zona segura: {[round(v) for v in (a, b, c, d)]}')
        return e

    def put(s, img, color, halo, k=.5, acento=None):
        y1 = s.y1; a = (s.halo[:y1] * k)[..., None]; m = s.m[:y1, :, None]; c = np.asarray(color, f32)
        if acento is not None: c = c * (1 - s.ac[:y1]) + acento * s.ac[:y1]
        img[:y1] = (img[:y1] * (1 - a) + halo * a) * (1 - m) + c * m; return img

    def contrast(s, img, dark):
        """Peor contraste (texto contra su entorno inmediato); dark = texto oscuro sobre fondo claro."""
        worst = (99., '')
        for bb, nm in s.items:
            x0, y0, x1, y1 = (int(round(v)) for v in bb); x0, y0, x1, y1 = max(x0 - 8, 0), y0 - 8, min(x1 + 8, W), y1 + 8
            t = s.m[y0:y1, x0:x1]; core = minimum_filter(t, 3) > .95
            if core.sum() < 200: core = t > .9
            bg = (maximum_filter(t, 7) < .02) & (maximum_filter(t, 13) > .02); l = lum(np.clip(img[y0:y1, x0:x1], 0, 1))
            a, b = (np.percentile(l[bg], 2), np.percentile(l[core], 98)) if dark else (np.percentile(l[core], 2), np.percentile(l[bg], 98))
            worst = min(worst, (float((a + .05) / (b + .05)), nm))
        return worst


FILM = None
def _work(n):
    img, c = FILM.frame((n % (N - 1)) / (N - 1)); b = (np.clip(img, 0, 1) * 255 + .5).astype(np.uint8).tobytes(); return n, b, c, hashlib.md5(b).hexdigest() if n in (0, N - 1) else None


def main(Film, cortes=()):
    """Film() con .txt (Texto) y .frame(φ) → (imagen, contraste)."""
    global FILM
    ap = argparse.ArgumentParser(); ap.add_argument('--stills', nargs='*', type=int); ap.add_argument('--jobs', type=int, default=4); a = ap.parse_args()
    FILM = Film(); e = FILM.txt.validate()
    if e: sys.exit('✗ reglas de ALQUIMIA.md:\n  ' + '\n  '.join(e))
    print('✓ texto dentro de la zona segura:', ', '.join(f'{nm} x {b[0]:.0f}–{b[2]:.0f} y {b[1]:.0f}–{b[3]:.0f}' for b, nm in FILM.txt.items), flush=True)
    import multiprocessing as mp
    if a.stills is not None:
        os.makedirs(os.path.join(BUILD, 'stills'), exist_ok=True)
        with mp.get_context('fork').Pool(a.jobs) as p:
            for n, b, c, _ in p.imap(_work, a.stills): Image.frombytes('RGB', (W, H), b).save(os.path.join(BUILD, 'stills', f'f{n:03d}.png'), compress_level=1); print(n, '%.2f %s' % c, flush=True)
        return
    keys = '+'.join(f'eq(n,{k})' for k in (0, *cortes, N - 1))
    ff = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-', '-c:v', 'libx264', '-preset', 'slow', '-qp', '14', '-pix_fmt', 'yuv420p',
                           '-force_key_frames', 'expr:' + keys, '-x264-params', 'keyint=400:min-keyint=1:scenecut=0', '-r', str(FPS), '-movflags', '+faststart', os.path.join(BUILD, 'video.mp4')], stdin=subprocess.PIPE)
    md = {}; cm = (99., '')
    with mp.get_context('fork').Pool(a.jobs) as p:
        for n, b, c, h in p.imap(_work, range(N), chunksize=1):
            if n == 0: Image.frombytes('RGB', (W, H), b).save(os.path.join(HERE, CFG['SALIDA'] + '_miniatura.png'))
            if h: md[n] = h
            cm = min(cm, (c[0], f'{c[1]} (cuadro {n})')); ff.stdin.write(b)
            if n % 60 == 0: print(f'  cuadro {n}/{N}', flush=True)
    ff.stdin.close(); ff.wait()
    if ff.returncode: sys.exit('✗ ffmpeg falló')
    rep = dict(cuadros=N, md5_primero=md[0], md5_ultimo=md[N - 1], identicos=md[0] == md[N - 1], contraste_min=round(cm[0], 2), contraste_min_en=cm[1])
    json.dump(rep, open(os.path.join(BUILD, 'render.json'), 'w'), ensure_ascii=False); print(json.dumps(rep, ensure_ascii=False))
    if cm[0] < 7 or md[0] != md[N - 1]: sys.exit('✗ contraste < 7:1 o el último cuadro no es igual al primero')
