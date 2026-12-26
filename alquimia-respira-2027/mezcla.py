#!/usr/bin/env python3
"""Mezcla → build/mix.wav (48 kHz estéreo, exactamente DURACION_S). Voz grabada + efectos entregados; sin música ni TTS.

· Cada voz arranca al inicio de su fase y nunca se corta: si no cabe, el script se detiene.
· El ambiente (22 s) cubre los 34 s con dos tramos cruzados a potencia constante, también en la unión final → inicio.
· Inhalación y exhalación arrancan con su fase, van por debajo de la voz y se agachan mientras ella habla.
· Todo se escribe sobre un círculo de T segundos, así que el final continúa en el comienzo.
"""
import json, os, re, subprocess, sys, tempfile
import numpy as np
from scipy.io import wavfile
from scipy.ndimage import maximum_filter1d, uniform_filter1d
from scipy.signal import butter, sosfiltfilt
import linea as LN

HERE = LN.HERE; CFG = LN.CFG; A = CFG['audio']; SR = 48000; T = LN.T; N = int(round(T * SR)); DIR = os.path.normpath(os.path.join(HERE, A['carpeta'])); db = lambda x: 10 ** (x / 20)


def measure(x):
    with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as f: p = f.name
    wavfile.write(p, SR, x.astype(np.float32)); r = subprocess.run(['ffmpeg', '-nostats', '-i', p, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr; os.unlink(p); s = r[r.rfind('Summary:'):]
    return float(re.search(r'I:\s+(-?[\d.]+|-inf) LUFS', s)[1]), float(re.search(r'Peak:\s+(-?[\d.]+|-inf) dBFS', s)[1])


def load(name):
    p = os.path.join(DIR, name)
    if not os.path.exists(p): sys.exit(f'✗ falta {p}')
    return np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', p, '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-'], capture_output=True, check=True).stdout, np.float32).reshape(-1, 2).astype(np.float64)


def poner(dst, x, t): np.add.at(dst, (int(round(t * SR)) + np.arange(len(x))) % N, x)
def bordes(x, a=.01, b=.05): n, m = int(a * SR), int(b * SR); x = x.copy(); x[:n] *= np.linspace(0, 1, n)[:, None]; x[-m:] *= np.linspace(1, 0, m)[:, None]; return x
def rms(x, n): return np.sqrt(uniform_filter1d((x ** 2).mean(1), n, mode='wrap') + 1e-14)


def nivelar(x, dur, sube, baja, tope=24):
    """Compensa la caída natural de la grabación para que el aire acompañe la fase: sube hasta `sube` s y se apaga entre `baja` y `dur`."""
    x = x[:int(dur * SR)]; t = np.arange(len(x)) / SR; e = np.sqrt(uniform_filter1d((x ** 2).mean(1), int(.35 * SR), mode='nearest') + 1e-14); e = np.maximum(e, e.max() * db(-tope))
    c = np.sin(np.pi / 2 * np.clip(t / sube, 0, 1)) ** 1.5 * np.cos(np.pi / 2 * np.clip((t - baja) / (min(dur, t[-1]) - baja), 0, 1)) ** 1.5; return x / e[:, None] * c[:, None]


def ambiente():
    a = load(A['ambiente']); a = a[int(.10 * SR):len(a) - int(.10 * SR)]; X = int(2. * SR); out = np.zeros((N, 2)); la = len(a); lb = N - la + 2 * X      # dos tramos: la + lb − 2X = N
    w = np.sin(np.linspace(0, np.pi / 2, X))[:, None]; assert X * 2 < lb <= la
    for x, i in ((a, -X // 2), (a[int(2.6 * SR):][:lb], la - X - X // 2)):
        x = x.copy(); x[:X] *= w; x[-X:] *= w[::-1]; np.add.at(out, (i + np.arange(len(x))) % N, x)
    return out


def limit(x, ceil):
    n = int(.005 * SR); pad = 4 * n; xx = np.concatenate([x[-pad:], x, x[:pad]]); g = uniform_filter1d(np.minimum(1, ceil / np.maximum(maximum_filter1d(np.abs(xx).max(1), 2 * n + 1), 1e-9)), n); return (xx * g[:, None])[pad:-pad]


def main():
    info = dict(voces=[]); V = np.zeros((N, 2)); vs = []
    for f in CFG['FASES']:
        if f.get('voz'):
            v = load(f['voz']); on = np.where(np.abs(v).max(1) > db(-45))[0]; fin = f['ini'] + on[-1] / SR
            if fin > f['fin']: sys.exit(f"✗ {f['voz']} termina a los {fin:.2f} s y su fase acaba en {f['fin']} s: alarga la fase en config.json")
            vs.append((f, bordes(v, .004, .03), measure(v)[0], fin))
    ref = float(np.median([q[2] for q in vs]))
    for f, v, I, fin in vs:                                                          # iguala el volumen entre frases, ±3 dB como mucho
        g = float(np.clip(ref - I, -3, 3)); poner(V, v * db(g), f['ini']); info['voces'].append(dict(archivo=f['voz'], inicio_s=f['ini'], fin_s=round(fin, 2), fin_fase_s=f['fin'], ajuste_db=round(g, 1)))
    act = maximum_filter1d((rms(V, int(.03 * SR)) > db(ref - 22)).astype(float), int(.30 * SR), mode='wrap'); hab = uniform_filter1d(act, int(.22 * SR), mode='wrap')        # 1 = la voz habla
    amb = ambiente(); amb *= db(ref - A['ambiente_bajo_voz_db'] - measure(amb)[0])
    RR = np.zeros((N, 2)); sua = butter(2, 5200, 'low', fs=SR, output='sos'); gr = butter(2, 130, 'high', fs=SR, output='sos')
    for tipo in ('inhala', 'exhala'):
        R = np.zeros((N, 2))
        x = sosfiltfilt(gr, load(A[tipo]), axis=0)
        if tipo == 'exhala': x = sosfiltfilt(sua, x, axis=0)                          # grabada muy baja y toda en agudos: se sube y se suaviza el siseo
        on = np.where(rms(x, int(.05 * SR)) > rms(x, int(.05 * SR)).max() * .05)[0]; x = x[max(on[0] - int(.02 * SR), 0):]                                               # sin el silencio inicial
        for f in CFG['FASES']:
            if f['tipo'] != tipo: continue
            y = nivelar(x, f['fin'] - f['ini'], *((2.3, 2.6, 38) if tipo == 'inhala' else (.9, 3.9))); poner(R, y * db(ref - A['respiracion_bajo_voz_db']), f['ini'])
        RR += R * db(-A['atenuacion_con_voz_db'][tipo] * hab)[:, None]                     # se agacha mientras habla la voz
    fx = RR + amb * db(-3 * hab)[:, None]
    mix = V + fx; g = 1.
    for _ in range(6):
        I, pk = measure(mix); mix *= db(CFG['LUFS'] - I); g *= db(CFG['LUFS'] - I); I, pk = measure(mix)
        if pk <= -1.6 and abs(I - CFG['LUFS']) <= .2: break
        mix = limit(mix, db(-2.0))
    # la voz siempre por encima: se compara tramo a tramo mientras habla
    w = int(.10 * SR); m = 20 * np.log10(rms(V, w) / rms(fx, w)); hv = rms(V, int(.05 * SR)) > db(ref - 12); info['voz_sobre_efectos_db'] = dict(minimo=round(float(np.percentile(m[hv], 1)), 1), mediana=round(float(np.median(m[hv])), 1))
    e = rms(mix, int(.02 * SR)); salto = np.abs(mix[0] - mix[-1]).max(); tip = np.percentile(np.abs(np.diff(mix[-SR // 5:], axis=0)), 99.9)
    info['union'] = dict(salto_muestra=round(float(salto), 5), paso_normal=round(float(tip), 5), nivel_final_db=round(float(20 * np.log10(e[-1200])), 1), nivel_inicio_db=round(float(20 * np.log10(e[400])), 1))
    z = lambda x, p, q: float(np.sqrt((x[int(p * SR):int(q * SR)] ** 2).mean())); info['respiracion_sobre_ambiente_db'] = {f"{f['tipo']}_{f['ini']}s": round(20 * np.log10(z(RR, f['ini'] + f_, f['ini'] + f_ + .8) / z(amb, f['ini'] + f_, f['ini'] + f_ + .8)), 1) for f in CFG['FASES'] for f_ in [2.0 if f['tipo'] == 'inhala' else 3.7] if f['tipo'] in ('inhala', 'exhala')}
    I, pk = measure(mix); info.update(musica='no', lufs=round(I, 2), pico_dbtp=round(pk, 2), duracion_s=len(mix) / SR); os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
    for n, x in (('mix', mix), ('pista_voz', V * g), ('pista_efectos', fx * g)): wavfile.write(os.path.join(HERE, 'build', n + '.wav'), SR, x.astype(np.float32))
    json.dump(info, open(os.path.join(HERE, 'build', 'mix.json'), 'w'), indent=1, ensure_ascii=False); print(json.dumps(info, ensure_ascii=False, indent=1))
    if info['voz_sobre_efectos_db']['minimo'] < 6: sys.exit('✗ la voz no queda claramente por encima de los efectos')


if __name__ == '__main__': main()
