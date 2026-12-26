"""Base común de sonido: ruidos periódicos, golpes y montaje en tres ciclos (se guarda el central: loop sin costura)."""
import json, math, os, sys
import numpy as np
from scipy.io import wavfile
HERE = os.path.dirname(os.path.abspath(__file__)); LIB = os.environ.get('LIB', '/home/user/juliancardona0516-del/lemo-opuscar')
sys.path.insert(0, os.path.join(LIB, 'core', 'audio')); sys.path.insert(0, HERE)
import sampler as S                                  # noqa: E402
from sfx import SR, add, bp, lp, hp                  # noqa: E402
T = float(json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))['DURACION_S']); n1 = int(round(T * SR)); TAU = 2 * math.pi; tg = np.arange(n1) / SR
tt = lambda d: np.arange(int(round(d * SR))) / SR
norm = lambda x, p=1.: x * (p / (np.abs(x).max() + 1e-12))
ss = lambda a, b, x: (lambda u: u * u * (3 - 2 * u))(np.clip((np.asarray(x, float) - a) / (b - a), 0, 1))
def lecho(f0, ancho, seed):
    """Ruido periódico (un ciclo exacto) centrado en f0 con ancho logarítmico."""
    X = np.fft.rfft(np.random.default_rng(seed).standard_normal(n1)); f = np.fft.rfftfreq(n1, 1 / SR); return norm(np.fft.irfft(X * np.exp(-(np.log(np.maximum(f, 1) / f0) / ancho) ** 2), n1))
def estereo(f0, ancho, seed): return np.stack([lecho(f0, ancho, seed), lecho(f0, ancho, seed + 1000)], 1)
def ruido(d, lo, hi, seed, att=.005, dec=None):
    t = tt(d); x = bp(np.random.default_rng(seed).standard_normal(len(t)), lo, hi); return norm(x * np.minimum(1, t / att) * (np.exp(-t / dec) if dec else np.sin(np.pi * np.clip(t / d, 0, 1)) ** .7) * np.minimum(1, (d - t) / .008))
def papel(d, seed, chasquidos=60, lo=1400, hi=7000):
    r = np.random.default_rng(seed); t = tt(d); x = ruido(d, 800, 4600, seed, .03) * .45; e = np.sin(np.pi * t / d) ** 1.2
    for _ in range(int(chasquidos * d)):
        i = int(r.uniform(0, d) * SR); L = int(r.uniform(.0008, .004) * SR)
        if i + L < len(t): x[i:i + L] += r.uniform(-1, 1) * np.hanning(L) * e[i]
    return norm(lp(hp(x, 300), hi))
def golpe(f, d, seed, noise=.4):
    t = tt(d * 5); return norm(np.sin(TAU * f * (t + .012 * (1 - np.exp(-t / .02)))) * np.exp(-t / d) + noise * ruido(d * 5, 200, 1600, seed, .001, d * .4)[:len(t)])
def montar(ev, cama, sala=.35, k=.08, pico=.5):
    """ev: (señal, t, ganancia, pan); cama: lecho de un ciclo (n1×2)."""
    B = np.concatenate([cama] * 3)
    for c in range(3):
        for x, t, g, p in ev: add(B, x, c * T + t, gain=g, pan=p)
    s = (B + S.room(B, size=sala, mix=1.) * k)[n1:2 * n1]; s = s / np.abs(s).max() * pico; os.makedirs(os.path.join(HERE, 'build'), exist_ok=True); wavfile.write(os.path.join(HERE, 'build', 'efectos.wav'), SR, s.astype(np.float32)); m = s.mean(1)
    print(f'✓ build/efectos.wav {len(s) / SR:.3f} s · {len(ev)} efectos · costura {np.abs(s[0] - s[-1]).max():.4f} (vecinas {np.abs(np.diff(s, axis=0)).mean():.4f})'); print('  dB por medio segundo: ' + ' '.join(f'{20 * np.log10(np.sqrt((m[i * SR // 2:(i + 1) * SR // 2] ** 2).mean()) + 1e-9):.0f}' for i in range(int(T * 2))))
