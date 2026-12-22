#!/usr/bin/env python3
"""Verifica que el silencio empiece en el segundo 21 exacto (muestra 1 008 000 a 48 kHz).

· En build/mix.wav y en el WAV entregado: última muestra distinta de 0 y primera del silencio; todo cero hasta el final.
· En el MP4 (audio AAC decodificado): el códec reparte cada bloque de 1024 muestras con una ventana que se solapa,
  así que tras un corte seco puede quedar un residuo de pocos milisegundos. Se mide cuánto dura y a qué nivel,
  y se compara con el umbral de audibilidad práctica (−60 dBFS).
Uso: python verifica_silencio.py alquimia_38_abuela.mp4 alquimia_38_abuela_efectos.wav
"""
import json, subprocess, sys
import numpy as np
from scipy.io import wavfile

CFG = json.load(open('config.json', encoding='utf-8'))
SR = 48000; T0 = float(CFG['audio']['silencio_desde_s']); S0 = int(round(T0 * SR)); NTOT = int(round(CFG['DURACION_S'] * SR))


def db(x): return 20 * np.log10(max(float(x), 1e-12))


def wav_check(path):
    sr, x = wavfile.read(path); x = x.astype(np.float64)
    if x.ndim == 1: x = x[:, None]
    a = np.abs(x).max(1); nz = np.where(a > 0)[0]
    last = int(nz[-1]); first_zero = last + 1
    pre = db(np.sqrt((x[S0 - SR // 2:S0] ** 2).mean()))
    ok = sr == SR and len(x) == NTOT and first_zero == S0 and not a[S0:].any()
    return ok, (f'{"✓" if ok else "✗"} {path}: {len(x)} muestras ({len(x) / sr:.6f} s) · última muestra con sonido {last} '
                f'({last / sr:.6f} s) · silencio desde la muestra {first_zero} = {first_zero / sr:.6f} s · '
                f'{len(x) - first_zero} muestras en 0 exacto hasta el final · nivel RMS del medio segundo previo {pre:.1f} dBFS')


def mp4_check(path):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-map', '0:a:0', '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-'],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32).reshape(-1, 2).astype(np.float64); a = np.abs(x).max(1)
    pre = db(np.sqrt((x[S0 - SR // 2:S0] ** 2).mean()))
    post = a[S0:]
    lines = [f'MP4 {path}: audio decodificado {len(x)} muestras ({len(x) / SR:.6f} s)']
    if not post.any():
        lines.append(f'✓ silencio desde la muestra {S0} = {T0:.6f} s: 0 exacto hasta el final')
        return True, lines
    nz = np.where(post > 0)[0]; last = S0 + int(nz[-1])
    over60 = np.where(post > 10 ** (-60 / 20))[0]
    end60 = S0 + int(over60[-1]) + 1 if len(over60) else S0
    peak = db(post.max()); rms_after = db(np.sqrt((x[S0:S0 + 2048] ** 2).mean()))
    drop = pre - rms_after
    ok = end60 - S0 <= int(.030 * SR) and np.all(post[int(.1 * SR):] < 10 ** (-90 / 20))
    lines.append(f'{"✓" if ok else "✗"} corte en {T0:.3f} s: el sonido cae {drop:.0f} dB en el primer bloque del códec. '
                 f'Residuo del AAC tras el corte: pico {peak:.1f} dBFS, por encima de −60 dBFS durante {(end60 - S0) / SR * 1000:.1f} ms '
                 f'(hasta {end60 / SR:.4f} s). Última muestra distinta de 0: {last} ({last / SR:.6f} s); desde ahí, 0 exacto hasta el final.')
    lines.append(f'  (el WAV entregado no tiene residuo: es 0 exacto desde la muestra {S0})')
    return ok, lines


def main():
    mp4, wav = sys.argv[1], sys.argv[2]
    out = []; oks = []
    for p in ('build/mix.wav', wav):
        ok, s = wav_check(p); oks.append(ok); out.append(s)
    ok, s = mp4_check(mp4); oks.append(ok); out += s
    print('\n'.join(out))
    sys.exit(0 if all(oks) else 1)


if __name__ == '__main__':
    main()
