"""Papel recortado: hojas con grano, canto iluminado arriba, sombra abajo y sombra proyectada; se colocan con una matriz afín."""
from comun import *
SUP = 2


def fibra(h, w, seed):
    r = np.random.default_rng(seed); n = r.standard_normal((h, w)).astype(f32)
    f = cv2.GaussianBlur(n, (0, 0), 7, sigmaY=.8); f /= f.std(); g = cv2.GaussianBlur(n[::-1], (0, 0), .8); g /= g.std(); c = cv2.resize(cv2.GaussianBlur(r.standard_normal((h // 8 + 2, w // 8 + 2)).astype(f32), (0, 0), 5), (w, h)); c /= c.std()
    return f * .5 + g * .35 + c * .55
GRANO = fibra(2100, 1500, 5)


class Hoja:
    """Lienzo de w×h px con origen (ox, oy) en coordenadas de pantalla."""
    def __init__(s, w, h, ox=0, oy=0): s.w, s.h, s.ox, s.oy = int(w), int(h), ox, oy; s.im = Image.new('L', (s.w * SUP, s.h * SUP), 0); s.d = ImageDraw.Draw(s.im)
    def P(s, p): return [((x - s.ox) * SUP, (y - s.oy) * SUP) for x, y in p]
    def poly(s, p, v=255): s.d.polygon(s.P(p), fill=v); return s
    def disk(s, x, y, rx, ry=None, v=255): ry = ry or rx; s.d.ellipse([*s.P([(x - rx, y - ry)])[0], *s.P([(x + rx, y + ry)])[0]], fill=v); return s
    def cinta(s, pts, ws, v=255):
        p = np.asarray(pts, float); n = max(int(np.hypot(*np.diff(p, axis=0).T).sum() / 4), 8); u = np.linspace(0, len(p) - 1, n); q = catmull(p, n); w = np.interp(u, np.linspace(0, len(p) - 1, len(ws)), ws) / 2
        t = np.gradient(q, axis=0); t /= np.hypot(*t.T)[:, None] + 1e-9; m = np.stack([-t[:, 1], t[:, 0]], 1) * w[:, None]; s.poly(np.vstack([q + m, (q - m)[::-1]]), v)
        for k in (0, -1): s.disk(*q[k], w[k], v=v)
        return s
    def hoja(s, x, y, L, ang, w=.34, v=255, nervio=0):
        s.poly(hoja_pts(x, y, L, ang, w), v)
        if nervio: c, k = math.cos(ang), math.sin(ang); s.cinta([(x + c * L * .22, y + k * L * .22), (x + c * L * .78, y + k * L * .78)], [nervio, nervio * .4], 0)
        return s
    def alfa(s): return np.asarray(s.im.resize((s.w, s.h), Image.BOX), f32) / 255
    def hornear(s, color, **k): return Pieza(s.alfa(), color, s.ox, s.oy, **k)


def catmull(p, n):
    p = np.asarray(p, float); q = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]]); u = np.linspace(0, len(p) - 1 - 1e-9, n); i = u.astype(int); f = (u - i)[:, None]; a, b, c, d = q[i], q[i + 1], q[i + 2], q[i + 3]
    return .5 * (2 * b + (c - a) * f + (2 * a - 5 * b + 4 * c - d) * f ** 2 + (3 * b - a - 3 * c + d) * f ** 3)


def hoja_pts(x, y, L, ang, w=.34, n=16):
    u = np.linspace(0, 1, n); e = np.sin(np.pi * u ** .8) ** .9 * w * L / 2; b = .10 * L * np.sin(np.pi * u); p = np.vstack([np.stack([u * L, b + e], 1), np.stack([u * L, b - e], 1)[::-1]]); c, k = math.cos(ang), math.sin(ang)
    return p @ np.array([[c, k], [-k, c]]) + [x, y]


class Pieza:
    def __init__(s, a, color, ox=0, oy=0, grano=.075, canto=.55, base=.35, sombra=9, seed=0, desenfoque=0, relieve=None):
        h, w = a.shape; y, x = (seed * 131) % 150, (seed * 77) % 200; g = GRANO[y:y + h, x:x + w] if h + y <= 2100 and w + x <= 1500 else cv2.resize(GRANO, (w, h))
        c = np.broadcast_to(hx(color) if isinstance(color, str) else np.asarray(color, f32), (h, w, 3)) * (1 + grano * g)[..., None]
        up = lambda k: np.vstack([np.zeros((k, w), f32), a[:-k]]); dn = lambda k: np.vstack([a[k:], np.zeros((k, w), f32)])
        r = np.clip(a - up(2), 0, 1) + .35 * np.clip(a - up(4), 0, 1); b = np.clip(a - cv2.GaussianBlur(dn(5), (0, 0), 2), 0, 1); c = c * (1 + canto * r - base * b)[..., None] + (canto * .10 * r)[..., None]
        if relieve is not None: c = c * relieve[..., None]
        s.q = np.dstack([np.clip(c, 0, 1.5) * a[..., None], a]).astype(f32); s.ox, s.oy = ox, oy; s.sr = sombra
        if desenfoque: s.q = cv2.GaussianBlur(s.q, (0, 0), desenfoque)
        s.pad = p = int(sombra * 3); s.s = cv2.GaussianBlur(cv2.copyMakeBorder(a, p, p, p, p, cv2.BORDER_REPLICATE if h >= H else cv2.BORDER_CONSTANT), (0, 0), sombra) if sombra else None

    def sobre(s, o, M=None):
        """Pega otra pieza sobre esta (con sombra), en las mismas coordenadas; para armar piezas compuestas."""
        dx, dy = o.ox - s.ox, o.oy - s.oy; m = np.float32([[1, 0, dx], [0, 1, dy]]) if M is None else M; h, w = s.q.shape[:2]
        if o.s is not None: k = cv2.warpAffine(o.s, m @ np.float32([[1, 0, -o.pad], [0, 1, -o.pad + o.sr * .7], [0, 0, 1]]), (w, h)); s.q[..., :3] *= (1 - .55 * k)[..., None]
        q = cv2.warpAffine(o.q, m, (w, h)); s.q = s.q * (1 - q[..., 3:]) + q; return s

    def sombrear(s): a = s.q[..., 3]; s.s = cv2.GaussianBlur(cv2.copyMakeBorder(a, s.pad, s.pad, s.pad, s.pad, cv2.BORDER_CONSTANT), (0, 0), s.sr); return s


def giro(px, py, ang, dx=0., dy=0., k=1.):
    """Matriz (pantalla→pantalla): escala k y rota ang (rad) sobre (px, py), y desplaza."""
    c, n = math.cos(ang) * k, math.sin(ang) * k; return np.float32([[c, -n, px - c * px + n * py + dx], [n, c, py - n * px - c * py + dy], [0, 0, 1]])
QUIETO = np.eye(3, dtype=f32)


def poner(img, p, M=QUIETO, luz=1., sombra=.5, caida=1.0, alfa=1.):
    """Compone la pieza sobre img. luz: escalar, color o campo HxWx3 que multiplica el papel."""
    h, w = p.q.shape[:2]; A = M @ np.float32([[1, 0, p.ox], [0, 1, p.oy], [0, 0, 1]]); c = np.array([[0, 0, 1], [w, 0, 1], [w, h, 1], [0, h, 1]], f32) @ A.T; e = p.pad + 14 if p.s is not None else 2
    x0, y0 = max(int(c[:, 0].min()) - e, 0), max(int(c[:, 1].min()) - e, 0); x1, y1 = min(int(c[:, 0].max()) + e, W), min(int(c[:, 1].max()) + e + 10, H)
    if x1 <= x0 or y1 <= y0: return img
    R = np.float32([[1, 0, -x0], [0, 1, -y0], [0, 0, 1]]); sz = (x1 - x0, y1 - y0); v = img[y0:y1, x0:x1]; g = w >= W
    if p.s is not None and sombra: k = cv2.warpAffine(p.s, (R @ np.float32([[1, 0, 2], [0, 1, p.sr * .9 * caida], [0, 0, 1]]) @ A @ np.float32([[1, 0, -p.pad], [0, 1, -p.pad], [0, 0, 1]]))[:2], sz, borderMode=cv2.BORDER_REPLICATE if g else cv2.BORDER_CONSTANT); v *= (1 - sombra * alfa * k)[..., None]
    q = cv2.warpAffine(p.q, (R @ A)[:2], sz, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE if g else cv2.BORDER_CONSTANT)
    L = luz[y0:y1, x0:x1] if isinstance(luz, np.ndarray) and luz.ndim == 3 else luz; v *= 1 - q[..., 3:] * alfa; v += q[..., :3] * L * alfa; return img
