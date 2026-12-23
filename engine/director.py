# Auto director: picks the best part of a song and writes the timeline (drops, long falls, accents) for render30.
import os, math, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
W_ = np.load(os.path.join(HERE, 'drop_w.npy'))      # learned from the hand-made videos
FPS_A = 22050 / 256


def fold_tempo(t):
    t = float(t)
    if t <= 0: return 110.0
    while t < 82: t *= 2
    while t > 165: t /= 2
    return t


class Song:
    def __init__(s, A):
        s.dur = float(A['dur']); s.tempo = fold_tempo(A['tempo']); s.beat = 60.0 / s.tempo
        s.bt = np.asarray(A['beats'], float); F = np.asarray(A['feats'], float)
        s.score = F @ W_[:5] + np.asarray(A['nov']) * W_[5] + W_[6]
        s.t = np.asarray(A['t']); s.db = np.asarray(A['db']); s.env = np.asarray(A['env'])
        k = max(1, int(0.4 * FPS_A)); s.dbs = np.convolve(s.db, np.ones(k) / k, mode='same')
        s.acc = np.asarray(A['accents'], float)

    def onset(s, x):
        m = (s.t >= x - 0.035) & (s.t <= x + 0.035)
        return float(s.env[m].max()) if m.any() else 0.0

    def is_acc(s, x): return bool(len(s.acc)) and float(np.min(np.abs(s.acc - x))) < 0.03
    def lvl(s, a, b):
        m = (s.t >= a) & (s.t < b); return float(s.db[m].mean()) if m.any() else -90.0
    def beats_in(s, a, b): return [float(x) for x in s.bt[(s.bt >= a) & (s.bt <= b)]]
    def sc(s, x): return float(s.score[int(np.argmin(np.abs(s.bt - x)))])
    def snap(s, x, tol=0.16):
        j = int(np.argmin(np.abs(s.bt - x))); return float(s.bt[j]) if abs(s.bt[j] - x) <= tol else float(x)


def loud_ok(S, x, w0, ET):
    m = (S.t >= w0) & (S.t <= ET)
    ref = float(np.percentile(S.db[m], 85)) if m.any() else -20.0
    return S.lvl(x, x + 1.2) >= ref - 5.0


def pick_drops(S, w0, ET, allow_hook):
    first, hook = None, False
    if allow_hook:
        m = (S.t >= w0) & (S.t <= ET); ref = float(np.percentile(S.db[m], 85)) if m.any() else -20.0
        c0 = [x for x in S.beats_in(w0, w0 + 0.3) if S.onset(x) > 0.7]
        if c0 and S.lvl(w0, w0 + 1.2) >= ref - 4.0: first, hook = c0[0], True
    if first is None:
        c1 = [x for x in S.beats_in(w0 + 1.0, w0 + 3.2) if loud_ok(S, x, w0, ET)] or S.beats_in(w0 + 1.0, w0 + 3.2)
        if not c1: return None
        first = max(c1, key=lambda x: S.sc(x) - 0.25 * max(0.0, x - w0 - 2.2))
    gap = max(2.9, 6 * S.beat); drops = [first]; maxn = 1 + int((ET - first) / 3.7)
    for x in sorted([x for x in S.beats_in(first + gap, ET - 1.5) if S.sc(x) > -0.8 and loud_ok(S, x, w0, ET)], key=lambda x: -S.sc(x)):
        if len(drops) >= maxn: break
        if all(abs(x - d) >= gap for d in drops): drops.append(x)
    drops.sort()
    if ET - drops[-1] > 4.8:                       # run-up drop before the final escape
        c2 = [x for x in S.beats_in(ET - 4.6, ET - 1.6) if x - drops[-1] >= 2.2]
        if c2: drops.append(max(c2, key=S.sc))
    return drops, hook


def window_score(S, w0, ET, drops, target=27.0):
    L = ET + 1.3 - w0 if target < 40 else target; P90 = float(np.percentile(S.db, 90))
    g = lambda d: float(np.clip(1.0 + (S.lvl(d, d + 1.5) - P90) / 8.0, 0.15, 1.0))   # quiet "drops" count little
    q = sorted((max(0.0, S.sc(d) + 1.2) * g(d) for d in drops), reverse=True)[:4]
    v = sum(q) + S.sc(drops[0]) * g(drops[0]) + 0.8 * S.onset(ET) + 0.4 * min(len(drops), 5)
    return v - 0.15 * abs(L - target) + 0.45 * (S.lvl(w0, ET) - S.lvl(0, S.dur))


def best_end(S, lo, hi):
    c = S.beats_in(lo, hi)
    return max(c, key=lambda x: S.onset(x) + 0.2 * S.is_acc(x)) if c else None


def choose_window_long(S, avoid=None, music=60.0):
    """1-minute videos: ~60 s of music, final escape 1.2-3 s before the music ends."""
    if S.dur < music - 1.0: raise ValueError(f'Song zu kurz für 1-Minuten-Video ({S.dur:.0f} s)')
    best = None
    starts = {0.0}
    for d1 in [x for x in S.bt if x >= 1.1 and S.sc(x) > -0.2]:
        if d1 < 2.6: starts.add(0.0)
        else:
            lb = S.beats_in(d1 - 2.4, d1 - 1.4)
            starts.add(max(0.0, (min(lb, key=lambda b: abs(d1 - b - 1.9)) if lb else d1 - 1.9) - 0.06))
    for w0 in sorted(starts):
        mend = min(w0 + music, S.dur)
        if mend - w0 < music - 1.0: continue
        for ET in S.beats_in(mend - 3.0, mend - 1.2):
            r = pick_drops(S, w0, ET, allow_hook=(w0 < 0.01))
            if r is None: continue
            v = window_score(S, w0, ET, r[0], target=music) + 0.6 * S.onset(ET) - (2.5 if avoid is not None and abs(w0 - avoid) < 8.0 else 0.0)
            if best is None or v > best[0]: best = (v, w0, ET, r[0], r[1])
    if best is None:
        w0 = 0.0; mend = min(music, S.dur); ET = mend - 1.6
        r = pick_drops(S, w0, ET, allow_hook=True)
        if r is None: raise ValueError('kein passender Ausschnitt')
        return w0, ET, r[0], r[1]
    return best[1], best[2], best[3], best[4]


def choose_window_short(S, short, avoid=None):
    """B3 (23.12.): short version (~short s): a strong first drop right at the start, the final escape on a strong beat ~1.3 s before the end"""
    best = None
    for d1 in [x for x in S.bt if x >= 1.1 and S.sc(x) > -0.2]:
        if d1 < 2.6: w0 = 0.0
        else:
            lb = S.beats_in(d1 - 2.4, d1 - 1.4)
            w0 = max(0.0, (min(lb, key=lambda b: abs(d1 - b - 1.9)) if lb else d1 - 1.9) - 0.06)
        for ET in S.beats_in(w0 + short - 2.7, w0 + short - 1.1):
            if ET + 1.3 > S.dur: break
            r = pick_drops(S, w0, ET, allow_hook=False)
            if r is None or abs(r[0][0] - d1) > 0.01: continue
            v = window_score(S, w0, ET, r[0], target=short) + 0.5 * S.onset(ET) - (2.5 if avoid is not None and abs(w0 - avoid) < 8.0 else 0.0)
            if best is None or v > best[0]: best = (v, w0, ET, r[0], r[1])
    return None if best is None else best[1:]


def choose_window(S, fixed=None, avoid=None, short=None):
    if short and not fixed:
        r = choose_window_short(S, short, avoid)
        if r: return r
    if fixed:
        w0, w1 = fixed; ET = best_end(S, w1 - 2.6, w1 - 1.1) or w1 - 1.3
        r = pick_drops(S, w0, ET, allow_hook=(w0 < 0.01)); return w0, ET, r[0], r[1]
    if S.dur <= 36.0:
        w0 = 0.0
        good = [x for x in S.bt if S.sc(x) > 0.0]
        if good and good[0] > 3.0 and S.dur - good[0] > 17.0:
            lb = S.beats_in(good[0] - 2.4, good[0] - 1.4)
            w0 = max(0.0, (min(lb, key=lambda b: abs(good[0] - b - 1.9)) if lb else good[0] - 1.9) - 0.06)
        ET = best_end(S, S.dur - 2.6, S.dur - 1.12) or S.dur - 1.3
        r = pick_drops(S, w0, ET, allow_hook=(w0 < 0.01))
        if r is None: r = pick_drops(S, 0.0, ET, allow_hook=True); w0 = 0.0
        return w0, ET, r[0], r[1]
    best = None
    for d1 in [x for x in S.bt if x >= 1.1 and S.sc(x) > -0.2]:
        if d1 < 2.6: w0 = 0.0
        else:
            lb = S.beats_in(d1 - 2.4, d1 - 1.4)
            w0 = (min(lb, key=lambda b: abs(d1 - b - 1.9)) if lb else d1 - 1.9) - 0.06
        for ET in S.beats_in(w0 + 19.5, w0 + 33.0):
            if ET + 1.3 > S.dur: break
            if S.onset(ET) < 0.6: continue
            r = pick_drops(S, w0, ET, allow_hook=False)
            if r is None or abs(r[0][0] - d1) > 0.01: continue
            v = window_score(S, w0, ET, r[0]) - (2.5 if avoid is not None and abs(w0 - avoid) < 8.0 else 0.0)
            if best is None or v > best[0]: best = (v, w0, ET, r[0], r[1])
    if best is None: return choose_window(S, fixed=(0.0, min(S.dur, 30.0)))
    return best[1], best[2], best[3], best[4]


def hold_end(S, d, cap):
    hi = min(cap, d + 2.5)
    if hi - d < 0.75: return None
    c = S.beats_in(d + 1.05, hi)
    if not c: return min(hi, d + 1.2) if hi - d >= 0.9 else None
    return max(c, key=lambda x: S.onset(x) + 0.25 * S.is_acc(x) - 0.45 * abs(x - d - 1.55))


def out_end(S, d, he, nxt):
    lim = min(nxt - max(1.0, 2 * S.beat), d + 7.5); lo = he + 0.45
    if lim <= lo: return max(he + 0.25, min(lim, nxt - 0.8))
    base = S.lvl(d, d + 1.5)
    idx = np.where((S.t >= lo) & (S.t <= lim) & (S.dbs < base - 4.5))[0]
    e = float(S.t[idx[0]]) if len(idx) else min(lim, d + max(2.4, 0.6 * (nxt - d)))
    return float(min(max(S.snap(e), lo), lim))


def accents(S, a, b):
    if b - a < 0.1: return []
    c = S.beats_in(a, b); st = {x: S.onset(x) + 0.3 * S.is_acc(x) for x in c}
    gap = max(0.9, 1.9 * S.beat); out = []
    for x in sorted(c, key=lambda x: -st[x]):
        if st[x] < 0.85 or len(out) >= int((b - a) / 1.0) + 1: break
        if all(abs(x - y) >= gap for y in out): out.append(x)
    return sorted(out)


def build(S, w0, ET, drops, hook, total=None):
    T_END = (w0 + total) if total else min(S.dur - 0.03, ET + 1.3); R = lambda x: round(float(x) - w0, 3)
    ph, holds, accs = [], [], []
    for i, d in enumerate(drops):
        nxt = drops[i + 1] if i + 1 < len(drops) else None; last = nxt is None
        cap = ET - 0.35 if last else nxt - max(1.0, 2 * S.beat) - 0.3
        he = None if (hook and i == 0) else hold_end(S, d, cap)
        e = ET if last else out_end(S, d, he if he else d + 0.6, nxt)
        if i == 0: ph.append(['in', 0.0, max(0.05, R(d))])
        ph.append(['out', max(0.05, R(d)), R(e)])
        if he: holds.append([R(d), R(he)])
        accs += [R(x) for x in accents(S, (he if he else d + 0.3) + 0.45, e - 0.55 if last else e - 0.05)]
        if not last: ph.append(['in', R(e), R(nxt)])
    ph.append(['end', R(ET), R(T_END)])
    cand = [d for i, d in enumerate(drops) if not (hook and i == 0)] or drops
    best = max(cand, key=S.sc)
    gn = float(np.clip(2.0 + 0.0075 * (S.tempo - 100), 1.95, 2.35)); v0 = float(np.clip(3.6 + 0.0135 * (S.tempo - 100), 3.5, 4.25))
    return dict(T_END=R(T_END), E_T=R(ET), BEST=max(0.05, R(best)), HOOK=(max(0.05, R(drops[0])) if hook else None),
                PHASES=ph, HOLDS=holds, ACC_ONLY=accs if accs else [999.0], gn=round(gn, 3), v0=round(v0, 3)), w0
