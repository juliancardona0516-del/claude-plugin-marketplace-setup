#!/usr/bin/env python3
"""Contraste del texto medido sobre el MP4 decodificado (cada cuadro con alguna parte a opacidad 1) → build/render.json."""
import json, os, subprocess, sys, hashlib
import numpy as np
import render as R
from multiprocessing import Pool
V = sys.argv[1]; W, H, N = R.W, R.H, R.N
TX = R.Texto()

def work(args):
    n, b = args
    img = np.frombuffer(b, np.uint8).reshape(H, W, 3).astype(np.float32) / 255
    st = TX.state(n)
    cc = TX.contrast(img, n) if any(a >= 1 for _, a in st) else None
    return n, (float(cc[0]), cc[1]) if cc else None, [[str(k), round(a, 4)] for k, a in st]

def frames():
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', V, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
    for n in range(N):
        yield n, p.stdout.read(W * H * 3)

if __name__ == '__main__':
    cmin = (99., ''); alog = {}; worst = {}
    with Pool(4) as pool:
        for n, cc, st in pool.imap(work, frames(), chunksize=4):
            alog[n] = st
            if cc:
                cmin = min(cmin, cc); k = st[0][0]; worst[k] = min(worst.get(k, (99., '')), cc)
    F = R.FADE
    keep = sorted(set(sum([[f - 1, f, f + F - 1, f + F] for f in R.SEG_F + [R.FIRMA_F]], []) + [x - 1 for x in R.SEG_END] + R.SEG_END))
    rep = {'cuadros': N, 'contraste_min': round(cmin[0], 2), 'contraste_min_en': cmin[1], 'medido_en': 'MP4 decodificado, 840 cuadros',
           'contraste_por_parte': {k: [round(v[0], 2), v[1]] for k, v in worst.items()},
           'texto_por_cuadro': {str(n): alog[n] for n in keep if 0 <= n < N}}
    json.dump(rep, open(os.path.join(R.BUILD, 'render.json'), 'w'), indent=1, ensure_ascii=False)
    print(json.dumps({k: v for k, v in rep.items() if k != 'texto_por_cuadro'}, ensure_ascii=False))
