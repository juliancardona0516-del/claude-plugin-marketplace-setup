#!/usr/bin/env python3
"""Verifica en el MP4 entregado que cada parte del texto cae en el segundo exacto.

1. Marcas de tiempo: el cuadro 120·k del MP4 tiene pts = 4·k s (ffprobe).
2. Cortes: la diferencia media entre cuadros consecutivos tiene sus picos exactamente en 120, 240, 360, 480 (y 564,
   el corte interno de la escena 5 al nido vacío).
3. Fundido: en el MP4 decodificado se mide la opacidad de cada parte, píxel a píxel en el núcleo de sus letras,
   contra el mismo cuadro renderizado sin texto. Debe ser 0 antes de su cuadro, subir 1/9, 2/9 … y llegar a 1 en el
   noveno cuadro (0,3 s); la parte anterior debe desaparecer en el mismo cuadro del corte.
Uso: python verifica_texto.py alquimia_31_poema.mp4
"""
import json, subprocess, sys
import numpy as np
from scipy.ndimage import minimum_filter, maximum_filter
sys.argv += [] ; V = sys.argv[1]
import render as R

W, H, N, FPS = R.W, R.H, R.N, R.FPS


def decode(frames):
    sel = '+'.join(f'eq(n\\,{f})' for f in frames)
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', V, '-vf', f"select='{sel}'", '-vsync', '0', '-f', 'rawvideo',
                          '-pix_fmt', 'rgb24', '-'], capture_output=True, check=True).stdout
    a = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)
    assert len(a) == len(frames), (len(a), len(frames))
    return dict(zip(sorted(frames), a.astype(np.float32) / 255))


def main():
    out = []
    # 1. marcas de tiempo
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'frame=pts_time', '-of', 'csv=p=0', V],
                       capture_output=True, text=True, check=True).stdout.split()
    pts = [float(x.strip(',')) for x in r if x.strip(',')]
    out.append(f'Cuadros decodificados: {len(pts)} · primero {pts[0]:.6f} s · último {pts[-1]:.6f} s')
    ok_ts = all(abs(pts[f] - f / FPS) < 1e-6 for f in R.SEG_F)
    out.append(('✓' if ok_ts else '✗') + ' Marcas de tiempo de los cambios de texto: ' +
               ' · '.join(f'cuadro {f} = {pts[f]:.6f} s' for f in R.SEG_F))
    # 2. cortes (diferencia media entre cuadros, en baja resolución)
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', V, '-vf', 'scale=135:240', '-f', 'rawvideo', '-pix_fmt', 'gray', '-'],
                         capture_output=True, check=True).stdout
    g = np.frombuffer(raw, np.uint8).reshape(-1, 240, 135).astype(np.float32)
    d = np.abs(np.diff(g, axis=0)).mean((1, 2))                       # d[i] = cuadro i+1 vs i
    top = sorted(int(i) + 1 for i in np.argsort(d)[-5:])
    want = sorted(R.SEG_F[1:] + [R.END_SHOT])
    out.append(('✓' if top == want else '✗') + f' Cortes detectados (5 mayores saltos entre cuadros): {top} · esperados {want}')
    out.append('  salto medio en el corte: ' + ', '.join(f'{f}: {d[f - 1]:.1f}' for f in want) +
               f' · mediana del resto: {np.median(np.delete(d, [f - 1 for f in want])):.2f}')
    # 3. opacidad medida de cada parte
    film = R.Film(); tx = film.txt
    ok_fade = True
    for k, f0 in enumerate(R.SEG_F):
        m = tx.masks[k][0]; core = minimum_filter(m, 3) > .97
        if k > 0:
            prev = tx.masks[k - 1][0]; core_prev = (minimum_filter(prev, 3) > .97) & (maximum_filter(m, 9) < .01)
        core &= True
        frames = list(range(max(f0 - 2, 0), f0 + R.FADE + 2))
        dec = decode(frames)
        row = []
        for n in frames:
            bg, _, _ = film.frame(n, text=False)
            Cn = dec[n][core]; B = bg[core]
            # modelo del compositor en el núcleo de la letra: C = mezcla(B con halo, texto, a)
            best = (1e9, 0)
            for a in np.linspace(0, 1, 181):
                h = np.clip(tx.masks[k][1][core], 0, 1)[:, None]
                Bh = B * (1 - a * h * .5) + R.hx('#1a1028') * (a * h * .5)
                e = np.mean(((Bh * (1 - a) + R.TXT * a) - Cn) ** 2)
                if e < best[0]: best = (e, a)
            a_meas = best[1] if n >= f0 else None
            a_exp = min(1.0, (n - f0 + 1) / R.FADE) if n >= f0 else 0.0
            if a_meas is not None and abs(a_meas - a_exp) > .03: ok_fade = False
            prev_s = ''
            if k > 0 and n in (f0 - 1, f0):
                Cp = dec[n][core_prev]; Bp = bg[core_prev]
                pv = float(np.clip(np.mean((Cp - Bp) / (R.TXT - Bp + 1e-6)), 0, 1))
                prev_s = f' [parte {k} {pv:.2f}]'
                if (n == f0 - 1 and pv < .9) or (n == f0 and pv > .05): ok_fade = False
            row.append(f'{n}:{"—" if a_meas is None else f"{a_meas:.2f}"}{prev_s}')
        out.append(f'  parte {k + 1} (desde el cuadro {f0} = {f0 / FPS:.3f} s): ' + ' '.join(row))
    out.insert(3, ('✓' if ok_fade else '✗') + ' Fundido de 0,3 s medido en el MP4 (opacidad por cuadro; esperado 1/9 … 9/9 desde el cuadro del corte;'
               ' entre corchetes, la parte anterior, que debe estar entera en el cuadro previo y desaparecer en el del corte):')
    print('\n'.join(out))
    sys.exit(0 if (ok_ts and top == want and ok_fade) else 1)


if __name__ == '__main__':
    main()
