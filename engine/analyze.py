# Song analysis for the auto director: beats, onsets, accents, energy curves and per-beat drop features.
import numpy as np, librosa, json, os, sys

SR, HOP = 22050, 256


def _mean(x, t, a, b):
    m = (t >= a) & (t < b)
    return float(x[m].mean()) if m.any() else float(x[min(len(x) - 1, max(0, np.searchsorted(t, a)))])


def analyze(path, cache=None):
    if cache and os.path.exists(cache):
        z = np.load(cache, allow_pickle=True); return {k: z[k] for k in z.files}
    y, sr = librosa.load(path, sr=SR, mono=True)
    dur = len(y) / sr
    tempo, b = librosa.beat.beat_track(y=y, sr=sr, units='time')
    tempo = float(np.atleast_1d(tempo)[0])
    env = librosa.onset.onset_strength(y=y, sr=sr, hop_length=HOP)
    on = librosa.onset.onset_detect(onset_envelope=env, sr=sr, hop_length=HOP, units='time', delta=0.03)
    rms = librosa.feature.rms(y=y, hop_length=HOP)[0]
    t = librosa.frames_to_time(np.arange(len(rms)), sr=sr, hop_length=HOP)
    S = np.abs(librosa.stft(y, n_fft=2048, hop_length=HOP)); f = librosa.fft_frequencies(sr=sr, n_fft=2048)
    bass = S[f < 150].sum(0)[:len(t)]; tot = S.sum(0)[:len(t)]; env = env[:len(t)]
    # beats snapped to onsets (same rule as the hand pipeline)
    sn = []
    for x in b:
        dd = on - x; j = int(np.argmin(abs(dd))) if len(on) else 0
        sn.append(on[j] if len(on) and abs(dd[j]) < 0.06 else x - 0.02)
    sn = np.array(sn)
    E = np.array([tot[(t >= sn[i]) & (t < sn[i] + 0.15)].mean() for i in range(len(sn))])
    acc = [float(sn[i]) for i in range(1, len(sn) - 1) if E[i] > 1.06 * max(E[i - 1], E[i + 1])]
    # self-similarity novelty per beat (section changes)
    hop2 = 512; bf = librosa.time_to_frames(b, sr=sr, hop_length=hop2)
    mf = librosa.feature.mfcc(y=y, sr=sr, hop_length=hop2, n_mfcc=20); ch = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=hop2)
    rm = librosa.feature.rms(y=y, hop_length=hop2)
    F = np.vstack([librosa.util.normalize(mf, axis=1), ch, rm / (rm.max() + 1e-9) * 3]); Fs = librosa.util.sync(F, bf, aggregate=np.median)
    Fs = (Fs - Fs.mean(1, keepdims=True)) / (Fs.std(1, keepdims=True) + 1e-6); R = np.corrcoef(Fs.T)
    K = 4; n = R.shape[0]; nov = np.zeros(n); ker = np.kron(np.array([[1, -1], [-1, 1]]), np.ones((K, K)))
    for i in range(K, n - K): nov[i] = (R[i - K:i + K, i - K:i + K] * ker).sum()
    bt = np.concatenate([[0], b])[:n]
    novb = np.interp(sn, bt, np.maximum(nov, 0)) / (nov.max() + 1e-9) if n > 1 else np.zeros(len(sn))
    db = 20 * np.log10(rms + 1e-5); lo, hi = np.percentile(db, 15), np.percentile(db, 97)
    envn = env / (np.percentile(env, 99) + 1e-9)
    feats = []
    for x in sn:
        r1 = _mean(rms, t, x, x + 0.8); r0 = _mean(rms, t, x - 0.8, x)
        b1 = _mean(bass, t, x, x + 0.8); b0 = _mean(bass, t, x - 0.8, x)
        la = (_mean(db, t, x, x + 1.5) - lo) / (hi - lo + 1e-9); lb = (_mean(db, t, x - 1.5, x) - lo) / (hi - lo + 1e-9)
        m = (t >= x - 0.035) & (t <= x + 0.035); o = float(envn[m].max()) if m.any() else 0.0
        feats.append([np.log(r1 / (r0 + 1e-9) + 1e-9), np.log(b1 / (b0 + 1e-9) + 1e-9), la, lb, o])
    out = dict(dur=np.array(dur), tempo=np.array(tempo), t=t, rms=rms, db=db, bass=bass, env=envn, beats=sn,
               onsets=np.array(on), accents=np.array(acc), nov=novb, feats=np.array(feats))
    if cache: np.savez(cache, **out)
    return out


if __name__ == '__main__':
    a = analyze(sys.argv[1]); print(float(a['dur']), float(a['tempo']), len(a['beats']))
