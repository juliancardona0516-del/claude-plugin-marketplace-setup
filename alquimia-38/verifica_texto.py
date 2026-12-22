#!/usr/bin/env python3
"""Verifica en el MP4 entregado que cada parte del texto cae en el segundo exacto (Short 38, 28 s, 840 cuadros).

1. Marcas de tiempo: los cuadros donde cambia el texto (0, 330, 420, 630 y la firma) tienen pts = cuadro/30 s.
2. Cortes: los 5 mayores saltos entre cuadros consecutivos caen exactamente en 180, 330, 420, 630 y 720.
3. Fundido: en el MP4 decodificado se mide la opacidad de cada parte (y de la firma), píxel a píxel en el núcleo
   de sus letras, contra el mismo cuadro renderizado sin texto. Debe ser 0 antes de su cuadro y subir 1/12, 2/12 …
   hasta 1 en el cuadro 12 (0,4 s). La parte que termina debe desaparecer en el mismo cuadro del corte.
Uso: python verifica_texto.py alquimia_38_abuela.mp4
"""
import subprocess, sys
import numpy as np
from scipy.ndimage import minimum_filter, maximum_filter
V = sys.argv[1]
import render as R

W, H, N, FPS = R.W, R.H, R.N, R.FPS
DK = R.hx('#20142a'); HALO = .62


def decode(frames):
    sel = '+'.join(f'eq(n\\,{f})' for f in frames)
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', V, '-vf', f"select='{sel}'", '-vsync', '0', '-f', 'rawvideo',
                          '-pix_fmt', 'rgb24', '-'], capture_output=True, check=True).stdout
    a = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)
    assert len(a) == len(frames), (len(a), len(frames))
    return dict(zip(sorted(frames), a.astype(np.float32) / 255))


def fit_alpha(Cn, B, h):
    """Opacidad a que mejor explica el píxel decodificado con el compositor de render.py (halo + letra)."""
    best = (1e9, 0.0)
    for a in np.linspace(0, 1, 241):
        Bh = B * (1 - a * h * HALO) + DK * (a * h * HALO)
        e = np.mean(((Bh * (1 - a) + R.TXT * a) - Cn) ** 2)
        if e < best[0]: best = (e, a)
    return best[1]


def main():
    out = []
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'frame=pts_time', '-of', 'csv=p=0', V],
                       capture_output=True, text=True, check=True).stdout.split()
    pts = [float(x.strip(',')) for x in r if x.strip(',')]
    out.append(f'Cuadros decodificados: {len(pts)} · primero {pts[0]:.6f} s · último {pts[-1]:.6f} s')
    marks = sorted(set(R.SEG_F + R.SEG_END[:-1] + [R.FIRMA_F]))
    ok_ts = len(pts) == N and all(abs(pts[f] - f / FPS) < 1e-6 for f in marks)
    out.append(('✓' if ok_ts else '✗') + ' Marcas de tiempo de los cambios de texto: ' +
               ' · '.join(f'cuadro {f} = {pts[f]:.6f} s' for f in marks))
    # cortes
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', V, '-vf', 'scale=135:240', '-f', 'rawvideo', '-pix_fmt', 'gray', '-'],
                         capture_output=True, check=True).stdout
    g = np.frombuffer(raw, np.uint8).reshape(-1, 240, 135).astype(np.float32)
    d = np.abs(np.diff(g, axis=0)).mean((1, 2))
    want = sorted(R.SC[1:-1] + [R.CUT_5B])
    top = sorted(int(i) + 1 for i in np.argsort(d)[-len(want):])
    ok_cut = top == want
    out.append(('✓' if ok_cut else '✗') + f' Cortes detectados ({len(want)} mayores saltos entre cuadros): {top} · esperados {want}')
    out.append('  salto medio en el corte: ' + ', '.join(f'{f}: {d[f - 1]:.1f}' for f in want) +
               f' · mediana del resto: {np.median(np.delete(d, [f - 1 for f in want])):.2f}')
    # fundidos
    film = R.Film(); tx = film.txt
    ok_fade = True
    jobs = [(k, f0, R.SEG_END[k]) for k, f0 in enumerate(R.SEG_F)] + [('firma', R.FIRMA_F, N)]
    for k, f0, f1 in jobs:
        (m, halo), _ = tx.get(k)
        others = sum(tx.get(j)[0][0] for j, _, _ in jobs if j != k)               # letras de las otras partes en el mismo sitio
        core = (minimum_filter(m, 3) > .97) & (maximum_filter(others, 9) < .01)
        frames = list(range(max(f0 - 2, 0), min(f0 + R.FADE + 2, N)))
        ends = f1 < N
        if ends: frames += [f1 - 1, f1]
        dec = decode(frames)
        row = []
        for n in frames:
            bg = film.frame(n, text=False)
            h = np.clip(halo[core], 0, 1)[:, None]
            a_meas = fit_alpha(dec[n][core], bg[core], h)
            a_exp = min(1.0, (n - f0 + 1) / R.FADE) if f0 <= n < f1 else 0.0
            if abs(a_meas - a_exp) > .04: ok_fade = False
            row.append(f'{n}:{a_meas:.2f}')
        name = 'firma' if k == 'firma' else f'parte {k + 1}'
        tail = f' · sale en el cuadro {f1} ({f1 / FPS:.3f} s)' if ends else ''
        out.append(f'  {name} (entra en el cuadro {f0} = {f0 / FPS:.3f} s{tail}): ' + ' '.join(row))
    out.insert(4, ('✓' if ok_fade else '✗') + ' Fundido de 0,4 s medido en el MP4 (opacidad por cuadro; esperado 1/12 … 12/12 desde su '
               'cuadro; la parte que sale debe estar entera en el cuadro previo al corte y en 0 en el del corte):')
    print('\n'.join(out))
    sys.exit(0 if (ok_ts and ok_cut and ok_fade) else 1)


if __name__ == '__main__':
    main()
