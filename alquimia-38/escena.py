"""Geometría compartida: la cámara del corredor, la posición de la mecedora y la luz del sol en cada variante."""
import math
import numpy as np

W, H, PAD = 1080, 1920, 48

# corredor: x → hacia la casa (derecha), y ↑, z → al fondo. Arcada (pilares) en x = XA, pared de la casa en x = XW.
XA, XW, HC, HB = -1.6, 1.8, 3.0, 2.82          # arcada, pared, alto del techo, cara inferior de las vigas
CAM = (0.2, 1.15, 0.0); YAW = math.radians(-4); F = 1000.0; CX, CY = 540.0, 880.0
PILLARS_Z = [0.9 + 2.6 * k for k in range(7)]
BEAMS_Z = [0.3 + 0.8 * k for k in range(22)]
WIN = (3.6, 4.9, 0.9, 2.25)                    # ventana en la pared de la casa: z0, z1, y0, y1
DOOR = (6.2, 7.3, 0.0, 2.35)
END_Z = 16.5
CHAIR = (0.45, 2.8)                           # mecedora (x, z), mira hacia el patio (−x)


def P(X, Y, Z):
    x = X - CAM[0]; y = Y - CAM[1]; z = Z - CAM[2]
    c, s = math.cos(YAW), math.sin(YAW)
    xr = x * c - z * s; zr = x * s + z * c
    zr = max(zr, .05)
    return (CX + F * xr / zr, CY - F * y / zr)


def Pa(pts):
    return np.array([P(*p) for p in pts])


def depth(X, Z):
    c, s = math.cos(YAW), math.sin(YAW); x = X - CAM[0]; z = Z - CAM[2]
    return x * s + z * c


def scale_at(X, Z):
    """Píxeles por metro a esa distancia."""
    return F / depth(X, Z)


# sol: dirección en la que viaja la luz (entra desde el patio, −x, hacia la casa y un poco hacia la cámara)
SUN = {
    'oro': dict(elev=math.radians(17), azim=math.radians(28)),
    'ocaso': dict(elev=math.radians(9), azim=math.radians(34)),
}


def sun_dir(v):
    e, a = SUN[v]['elev'], SUN[v]['azim']
    return np.array([math.cos(e) * math.cos(a), -math.sin(e), -math.cos(e) * math.sin(a)])


HR = 0.72                                      # antepecho (muro bajo) entre los pilares


def _k(v):
    e, a = SUN[v]['elev'], SUN[v]['azim']; return math.tan(e) / math.cos(a), math.tan(a)


def light_patches(v, z_min=-3, z_max=END_Z + 4):
    """Cuadriláteros 3D de luz en el suelo y en la pared, uno por hueco entre pilares.
    El rayo de un punto (x, y, z) hacia el sol cruza la arcada a la altura y + (x − XA)·te y en z + (x − XA)·ta.
    Hay luz si esa altura está entre el antepecho (HR) y la viga (HB) y ese z cae en un hueco."""
    te, ta = _k(v); out = []
    dmin = max(HR / te, 0)                                    # el suelo recibe luz solo a partir de XA + dmin
    pz = [z_min] + PILLARS_Z + [z_max]
    yw0 = max(HR - (XW - XA) * te, 0); yw1 = HB - (XW - XA) * te
    for i in range(len(pz) - 1):
        z0 = pz[i] + .12; z1 = pz[i + 1] - .12
        floor = []
        if dmin < XW - XA:
            xa = XA + dmin
            floor = [(xa, 0, z0 - dmin * ta), (xa, 0, z1 - dmin * ta), (XW, 0, z1 - (XW - XA) * ta), (XW, 0, z0 - (XW - XA) * ta)]
        dz = (XW - XA) * ta
        wall = [(XW, yw0, z0 - dz), (XW, yw0, z1 - dz), (XW, yw1, z1 - dz), (XW, yw1, z0 - dz)]
        out.append(dict(floor=floor, wall=wall, z=(z0, z1)))
    return out


def lit_range(v, x, z):
    """Alturas (y0, y1) al sol en la vertical (x, z), o None."""
    te, ta = _k(v); d = x - XA; zo = z + d * ta
    pz = [-99] + PILLARS_Z + [99]
    if not any(pz[i] + .12 <= zo <= pz[i + 1] - .12 for i in range(len(pz) - 1)): return None
    return max(HR - d * te, 0), HB - d * te
