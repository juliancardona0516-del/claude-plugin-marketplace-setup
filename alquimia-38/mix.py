#!/usr/bin/env python3
"""Mezcla final → build/mix.wav (con música, si config.audio.musica la pide) y build/mix_sin_musica.wav.
48 kHz estéreo, exactamente DURACION_S.

Con voz (config.audio.voz existe): la voz entra a voz_inicio_s (0,4 s) y debe terminar ≥ 1,5 s antes del final;
efectos efectos_bajo_voz_db (12 dB) y música musica_bajo_voz_db (10 dB) por debajo de la voz (sonoridad integrada);
cada mezcla se normaliza a −14 LUFS (pico real ≤ −1 dBTP). Nunca se genera TTS.
Sin voz: efectos (+ música) a −14 LUFS si hay música; solo efectos, a pico efectos_pico_dbtp (−6 dBTP), si no.
"""
import json, os, re, subprocess, sys, tempfile
import numpy as np
from scipy.io import wavfile

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
SR = 48000; T = float(CFG['DURACION_S']); N = int(round(T * SR)); A = CFG['audio']


def measure(x):
    """Sonoridad integrada (LUFS) y pico real (dBTP) con ffmpeg ebur128."""
    with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as f: p = f.name
    wavfile.write(p, SR, x.astype(np.float32))
    r = subprocess.run(['ffmpeg', '-nostats', '-i', p, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr
    os.unlink(p)
    s = r[r.rfind('Summary:'):]
    I = float(re.search(r'I:\s+(-?[\d.]+|-inf) LUFS', s).group(1))
    pk = float(re.search(r'Peak:\s+(-?[\d.]+|-inf) dBFS', s).group(1))
    return I, pk


def load(path):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-'], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).astype(np.float64)


def limit_circular(x, ceil):
    """Limitador con anticipación sobre la señal envuelta (el final ve el comienzo): no rompe el loop."""
    from scipy.ndimage import maximum_filter1d, uniform_filter1d
    n = int(.005 * SR); pad = 4 * n
    xx = np.concatenate([x[-pad:], x, x[:pad]])
    pk = np.abs(xx).max(1); m = maximum_filter1d(pk, 2 * n + 1)
    g = uniform_filter1d(np.minimum(1, ceil / np.maximum(m, 1e-9)), n)
    return (xx * g[:, None])[pad:-pad]


def to_target(mix):
    target = float(CFG.get('LUFS', -14))
    for _ in range(6):                                  # −14 LUFS con pico real ≤ −1 dBTP
        I, pk = measure(mix); mix = mix * 10 ** ((target - I) / 20)
        I, pk = measure(mix)
        if pk <= -1.6 and abs(I - target) <= .2: break       # margen: el AAC sube el pico ~0,3 dB
        mix = limit_circular(mix, 10 ** (-2.0 / 20))
    return mix


def stem(name):
    p = os.path.join(HERE, 'build', name)
    if not os.path.exists(p): return None
    sr, x = wavfile.read(p); x = x.astype(np.float64)
    assert sr == SR and len(x) == N, f'{name} no tiene la duración del vídeo'
    return x


def main():
    fx = stem('efectos.wav')
    mus = stem('musica.wav') if A.get('musica') and 'ninguna' not in str(A.get('musica')) else None
    vpath = os.path.normpath(os.path.join(HERE, A['voz'])) if A.get('voz') else None
    info = {}
    if vpath and os.path.exists(vpath):
        v = load(vpath)
        e = np.abs(v).max(1); on = np.where(e > 10 ** (-50 / 20))[0]           # recorta el silencio del archivo
        v = v[max(on[0] - int(.02 * SR), 0): on[-1] + int(.05 * SR)]
        start = float(A.get('voz_inicio_s', .4)); end = start + len(v) / SR
        if end > T - 1.5:
            sys.exit(f'✗ la voz dura {len(v) / SR:.2f} s: terminaría a los {end:.2f} s; debe acabar ≤ {T - 1.5:.2f} s '
                     f'(ALQUIMIA.md §5). Sube DURACION_S a ≥ {np.ceil((len(v) / SR + start + 1.5) * 30) / 30:.2f} s.')
        Iv, _ = measure(v)
        voice = np.zeros((N, 2)); s0 = int(round(start * SR)); voice[s0:s0 + len(v)] = v
        if fx is not None: fx *= 10 ** ((Iv - float(A.get('efectos_bajo_voz_db', 12)) - measure(fx)[0]) / 20)
        if mus is not None: mus *= 10 ** ((Iv - float(A.get('musica_bajo_voz_db', 10)) - measure(mus)[0]) / 20)
        base = voice + (fx if fx is not None else 0)
        info.update(voz=os.path.relpath(vpath, HERE), voz_inicio_s=start, voz_fin_s=round(end, 3), voz_lufs=round(Iv, 2))
        sin = to_target(base)
        con = to_target(base + mus) if mus is not None else None
    else:
        info['voz'] = None
        print(f'! no hay voz en {A.get("voz")}: sin narración (no se genera TTS)')
        sin = fx.copy(); goal = float(A.get('efectos_pico_dbtp', -6))
        for _ in range(3): sin *= 10 ** ((goal - measure(sin)[1]) / 20)
        con = to_target(fx + mus * 10 ** ((measure(fx)[0] + 2 - measure(mus)[0]) / 20)) if mus is not None else None
    out = os.path.join(HERE, 'build')
    wavfile.write(os.path.join(out, 'mix_sin_musica.wav'), SR, sin.astype(np.float32))
    I, pk = measure(sin); info['sin_musica'] = dict(lufs=round(I, 2), pico_dbtp=round(pk, 2))
    final = con if con is not None else sin
    wavfile.write(os.path.join(out, 'mix.wav'), SR, final.astype(np.float32))
    I, pk = measure(final)
    info.update(musica=('sí, %s dB bajo la voz' % A.get('musica_bajo_voz_db', 10)) if con is not None else 'no (la añade el autor)',
                lufs=round(I, 2), pico_dbtp=round(pk, 2), duracion_s=len(final) / SR)
    json.dump(info, open(os.path.join(out, 'mix.json'), 'w'), indent=2, ensure_ascii=False)
    print('✓ build/mix.wav', json.dumps(info, ensure_ascii=False))


if __name__ == '__main__':
    main()
