#!/usr/bin/env python3
"""v14 - like the reference videos: the gaps of all rings form ONE big black spiral arm that rotates.
The ball (gravity physics) is steered onto the arm root on a beat, then flies OUT through the arm - sometimes
long (100+ rings), sometimes short - until its path leaves the arm and it hits a ring wall.
Rings flow into the core (counter) while the ball rides the arm. Sound is muffled while trapped, clear while
breaking out."""
import sys, math, json, colorsys, os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 60
CX, CY = 540, 1000
RS = 350.0                                   # screen radius of the core (= current wall)
EPS = 0.021; Q = 1 + EPS; LQ = math.log(Q)
CFG = json.load(open('cfg.json'))
BN = 13 / RS; GN = CFG['gn']; DT = 1 / 1200
HALF = 0.40                                  # half width of every gap (rad) -> wide arm
D_END = HALF + 0.05 + BN
CFG = json.load(open('cfg.json'))
RS = float(CFG.get('RS', RS))                # slight layout variety (core size) per video
IMP = float(CFG.get('impact', 0.0)); BPULSE = float(CFG.get('beatpulse', 0.0))   # 'perfect timing' emphasis (justliftballs)
T_END = CFG['T_END']
PHASES = [tuple(x) for x in CFG['PHASES']]
E_T = CFG['E_T']; BEST = CFG['BEST']; START_COUNT = CFG['START_COUNT']; HOOK = CFG['HOOK']
COUNTDOWN = [tuple(x) for x in CFG['COUNTDOWN']]
THEMES = [tuple(x) for x in CFG['THEMES']]
CUR_T = [0.0]
HAZE = {'p_sunset': (50, 18, 26), 'p_ocean': (8, 32, 46), 'p_lavender': (34, 20, 52), 'p_mint': (8, 38, 34), 'p_candy': (46, 16, 48), 'p_peach': (50, 30, 18),
        'purple': (34, 12, 50), 'iceblue': (10, 30, 50), 'silver': (30, 34, 44), 'glass': (8, 40, 46), 'gold': (52, 36, 8), 'synth': (40, 14, 52), 'autumn': (54, 26, 8), 'autumn2': (58, 14, 6), 'winter': (18, 32, 58)}
A = json.load(open('analysis.json'))
BEATS = np.array(A['beats']) - 0.02
ACC = np.array(sorted(set(list(A['accents']) + list(CFG.get('EXTRA_ACC', [])))))
ACCW = np.array(sorted(set(list(A['accents']) + list(CFG.get('ACC_ONLY', [])) + list(CFG.get('SECTION_WAVES', [])) + list(CFG.get('FLASH_AT', [])))))
if CFG.get('ACC_ONLY'): ACC = np.array(sorted(CFG['ACC_ONLY']))
RT_ = np.array(A['rms_t']); RMS_ = np.array(A['rms']); LMAX = RMS_.max()
CRK = [(a, b) for k, a, b in PHASES if k == 'crk']          # crack phases: small muffled wall breaks
OUTS = sorted([(a, b) for k, a, b in PHASES if k in ('out', 'crk')])
OUT_STARTS = [a for k, a, b in PHASES if k == 'out']          # real drops only
PHASES = [('in' if k == 'crk' else k, a, b) for k, a, b in PHASES]
ZD_ = [a for a in OUT_STARTS if a > 1.0]
def is_crk(t0): return any(abs(t0 - a) < 0.02 for a, b in CRK)
def WOB(t):
    w_ = 1.0
    for t_, f_ in CFG.get('WOBBLE_T', []):
        if t >= t_ - 1e-6: w_ = f_
    return w_
GV = np.array([0.0, GN])
rng = np.random.default_rng(8)

def theme_at(t):
    th = THEMES[0][1]
    for a_, n_ in THEMES:
        if t >= a_ - 1e-6: th = n_
    return th
def _hsv_th(th, h, s, v):
    if th == 'white': s = s * 0.22
    elif th == 'ice': h = 0.56 + 0.12 * math.sin(2 * math.pi * h); s = 0.45 + 0.55 * s
    elif th == 'fire': h = 0.04 + 0.065 * math.sin(2 * math.pi * h); s = 0.6 + 0.4 * s
    elif th == 'autumn': h = 0.075 + 0.045 * math.sin(2 * math.pi * h); s = 0.62 + 0.38 * s
    elif th == 'autumn2': h = 0.035 + 0.04 * math.sin(2 * math.pi * h); s = 0.7 + 0.3 * s; v = v * 0.95
    elif th == 'winter': h = 0.58 + 0.06 * math.sin(2 * math.pi * h); s = 0.2 + 0.45 * s
    elif th == 'synth': h = 0.68 + 0.17 * math.sin(2 * math.pi * h); s = 0.55 + 0.45 * s
    elif th == 'pastel': s = s * 0.62
    elif th == 'p_sunset': h = 0.97 + 0.08 * math.sin(2 * math.pi * h); s = s * 0.62 + 0.08      # coral / pink / peach
    elif th == 'p_ocean': h = 0.52 + 0.07 * math.sin(2 * math.pi * h); s = s * 0.6 + 0.06        # aqua / sky blue
    elif th == 'p_lavender': h = 0.76 + 0.08 * math.sin(2 * math.pi * h); s = s * 0.55 + 0.06   # lilac / violet / pink
    elif th == 'p_mint': h = 0.40 + 0.08 * math.sin(2 * math.pi * h); s = s * 0.55 + 0.06       # mint / teal / lime
    elif th == 'p_candy': h = 0.87 + 0.13 * math.sin(2 * math.pi * h); s = s * 0.62 + 0.06      # pink / purple / blue
    elif th == 'p_peach': h = 0.08 + 0.05 * math.sin(2 * math.pi * h); s = s * 0.55 + 0.06      # cream / peach / gold
    elif th == 'purple': h = 0.78 + 0.06 * math.sin(2 * math.pi * h); s = 0.5 + 0.5 * s
    elif th == 'iceblue': h = 0.55 + 0.045 * math.sin(2 * math.pi * h); s = 0.3 + 0.5 * s
    elif th == 'silver': h = 0.6; s = 0.08 + 0.10 * s
    elif th == 'glass': h = 0.5 + 0.045 * math.sin(2 * math.pi * h); s = 0.45 + 0.4 * s
    elif th == 'gold': h = 0.115 + 0.025 * math.sin(2 * math.pi * h); s = 0.55 + 0.4 * s
    return colorsys.hsv_to_rgb(h % 1.0, min(1.0, s), v)
THEME_FADE = 0.45                    # theme switches (e.g. at the big drop) blend over this many seconds
def hsv(h, s=1.0, v=1.0):
    t = CUR_T[0]; th = prev = THEMES[0][1]; ta = 0.0
    for a_, n_ in THEMES:
        if t >= a_ - 1e-6: prev, th, ta = th, n_, a_
    c = _hsv_th(th, h, s, v)
    if prev != th and t - ta < THEME_FADE:
        f = (t - ta) / THEME_FADE; c0 = _hsv_th(prev, h, s, v); c = tuple(c0[i] + (c[i] - c0[i]) * f for i in range(3))
    return int(c[0] * 255), int(c[1] * 255), int(c[2] * 255)
def wrap(a): return (a + math.pi) % (2 * math.pi) - math.pi
def phase_at(t):
    for k, a, b in PHASES:
        if a <= t < b: return k, a, b
    return PHASES[-1]
def loud(t): return float(np.interp(t, RT_, RMS_))
def drop_beats(a, b):
    bs = [a] + [x for x in ACC if a + 0.2 < x < b - 0.05]
    if b == E_T: bs.append(E_T)
    return bs
def _L_des(t, first):
    r = np.random.default_rng(int(t * 1000) + 7)
    lv = min(1.0, loud(t) / LMAX) ** 1.2
    if first: return int(r.uniform(160, 200)) if abs(t - BEST) < 0.02 else int(r.uniform(80, 120))
    u_ = r.uniform()
    if u_ < 0.40: return int(4 + 7 * lv + r.uniform(0, 3))          # short
    if u_ < 0.75: return int(14 + 22 * lv + r.uniform(0, 6))        # medium
    return int(50 + 55 * lv + r.uniform(0, 15))                     # long flight

def L_des(t, first):
    sc_ = CFG['lscale']
    for t_, s_ in CFG.get('LSCALE_T', []):
        if t >= t_ - 1e-6: sc_ = s_
    return max(2, int(_L_des(t, first) * sc_))

# ---------------- arm: rotation theta(t) + per-ring offset S[q] ----------------
TH = [(0.0, -1.2, 0.7)]
def theta(t):
    for a_, th_, w_ in reversed(TH):
        if t >= a_: return th_ + w_ * (t - a_)
    return TH[0][1]
S = {}; SPA = {}; SPB = {}; PASS = {}
def fur(q, zero_side=None):
    r = np.random.default_rng(q * 7 + 1)
    a_ = min(0.22, r.exponential(0.06)) if r.uniform() < 0.65 else 0.0
    b_ = min(0.22, r.exponential(0.06)) if r.uniform() < 0.65 else 0.0
    if zero_side == 'A': a_ = 0.0
    if zero_side == 'B': b_ = 0.0
    SPA[q] = a_; SPB[q] = b_
def side_clear(o, q, m):
    if o >= 0: return o > HALF + SPB[q] + BN + m
    return -o > HALF + SPA[q] + BN + m

TRAJ = []; BOUNCES = []; STREAKS = []; LAST_AL = [None]
def rec(t, p, kf): TRAJ.append((t, p[0] * Q ** kf, p[1] * Q ** kf))

def natural(p, v, t0, t1, kf=None):
    """real gravity physics inside the current wall; returns end state + bounces (t, p, v_out)."""
    p = p.copy(); v = v.copy(); out = []; n = int(round((t1 - t0) / DT))
    for s in range(n):
        v = v + GV * DT; p = p + v * DT; r = math.hypot(*p)
        if r > 1 - BN:
            nn = p / r; vn = v @ nn
            if vn > 0: v = v - 2 * vn * nn
            p = nn * (1 - BN); out.append((t0 + (s + 1) * DT, p.copy(), v.copy()))
        if kf is not None and s % 4 == 0: rec(t0 + (s + 1) * DT, p, kf)
    return p, v, out

ANG = np.arange(360) * 2 * math.pi / 360
TS_IN = np.linspace(0, 1, 42)[1:-1]
TS_R = np.linspace(0, max(2.6, CFG.get('flight_max', 2.8) - 0.1), 960)
HOLD_D = [None]
def hold_D(T):
    for a_, b_ in CFG.get('HOLDS', []):
        if abs(T - a_) < 0.02: return b_ - a_
    return None
def in_hold(t):
    return any(a_ <= t <= b_ + 0.05 for a_, b_ in CFG.get('HOLDS', []))
def plan(p0, t0, T, Ld, vref, center, hw):
    """steered bounce: velocity from p0 so the ball meets the wall at time T (the beat) at angle al."""
    tau = T - t0
    al = ANG if hw >= math.pi else ANG[np.abs((ANG - center + math.pi) % (2 * math.pi) - math.pi) <= hw]
    if len(al) == 0: return []
    p1 = (1 - BN) * np.stack([np.cos(al), np.sin(al)], 1)
    v0 = (p1 - p0[None] - 0.5 * GV[None] * tau * tau) / tau
    ts = TS_IN * tau
    pts = p0[None, None] + v0[:, None] * ts[None, :, None] + 0.5 * GV[None, None] * (ts ** 2)[None, :, None]
    inside = (np.sqrt((pts ** 2).sum(2)) <= 1 - BN + 1e-4).all(1)
    v1 = v0 + GV[None] * tau
    vr = (v1 * p1).sum(1) / (1 - BN)
    qq = p1[:, None] + v1[:, None] * TS_R[None, :, None] + 0.5 * GV[None, None] * (TS_R ** 2)[None, :, None]
    r = np.sqrt((qq ** 2).sum(2)) / (1 - BN)
    dec = np.diff(r, axis=1) < 0
    idx = np.where(dec.any(1), dec.argmax(1), r.shape[1] - 1)
    rmax = r[np.arange(len(al)), idx]
    Lr = np.floor(np.log(np.maximum(rmax, 1.0)) / LQ).astype(int)
    if HOLD_D[0] is not None:   # sung note: the flight must last exactly as long as she holds it
        t_ap = TS_R[idx]; iD = min(len(TS_R) - 1, int(HOLD_D[0] / (TS_R[1] - TS_R[0])))
        Lr = np.floor(np.log(np.maximum(r[np.arange(len(al)), np.minimum(idx, iD)], 1.0)) / LQ).astype(int)
        ldt = 6.0 * np.maximum(0, HOLD_D[0] - t_ap) + 0.02 * np.maximum(0, 70 - Lr)
    else:
        ldt = np.abs(np.minimum(Lr, Ld + 8) - Ld) * 0.07
    sp = np.sqrt((v0 ** 2).sum(1))
    dev = np.sqrt(((v0 - vref[None]) ** 2).sum(1)) / max(math.hypot(*vref), 0.6)
    sc = ldt + np.maximum(0, sp - CFG['spmax']) * 3 + np.maximum(0, CFG['spmin'] - sp) * 3 \
        - 0.8 * np.maximum(0, -np.sin(al)) + 6.0 * dev
    if LAST_AL[0] is not None:
        sc = sc + 1.5 * (np.abs((al - LAST_AL[0] + math.pi) % (2 * math.pi) - math.pi) < 0.8)
    ok = inside & (vr >= 0.9) & (Lr >= 2)
    ids = np.nonzero(ok)[0]; ids = ids[np.argsort(sc[ids])]
    return [(float(sc[i]), float(al[i]), p1[i], v0[i], v1[i], int(Lr[i])) for i in ids]

def interval_omega(t0, th0, q, al, T, hits, w_prev, wmax=3.2):
    """arm rotation speed for [t0, T] so that ring q's gap is exactly at al on the beat and never under an earlier bounce."""
    base = al - S[q] - th0; best = None
    for n in range(-5, 6):
        w = (base + 2 * math.pi * n) / (T - t0)
        if not (0.12 <= abs(w) <= wmax): continue
        if all(side_clear(wrap(a_ - (th0 + w * (th_ - t0) + S[q])), q, 0.04) for th_, a_ in hits):
            sc = 0.5 * abs(w - w_prev) + (0.8 if w * w_prev < 0 else 0) + 0.15 * abs(w)
            if best is None or sc < best[0]: best = (sc, w)
    return None if best is None else best[1]

def do_streak(k, T, p1, v1, Ld):
    """free flight through the arm; the arm is shaped along the ball path and curls away after L rings."""
    p = p1.copy(); v = v1.copy(); t = T; cross = []; d = 1; rprev = 1 - BN
    for s in range(int(CFG.get('flight_max', 2.8) / DT)):
        v = v + GV * DT; p = p + v * DT; t += DT; r = math.hypot(*p)
        while r >= Q ** d * (1 - BN):
            cross.append((t, math.atan2(p[1], p[0]), p.copy(), v.copy())); d += 1
        if r < rprev - 1e-7 and s > 3: break
        rprev = r
        if d > 420: break
    if HOLD_D[0] is not None: L = max(1, min(len(cross), sum(1 for c_ in cross if c_[0] <= T + HOLD_D[0] + 0.008)))
    else: L = max(1, min(Ld, len(cross)))
    base = [0.0]
    for j in range(L):
        raw = cross[j][1] - theta(cross[j][0]) - S[k]
        base.append(base[-1] + wrap(raw - base[-1]))
    sgn = 1 if np.random.default_rng(k * 13 + 5).uniform() < 0.5 else -1
    R_ = min(8, L)
    for dd in range(1, L + 1):
        x = (dd - (L - R_)) / R_
        S[k + dd] = S[k] + base[dd] + sgn * D_END * max(0.0, x) ** 3
        if dd < L: fur(k + dd); PASS[k + dd] = cross[dd - 1][0]
    fur(k + L, zero_side='A' if sgn > 0 else 'B')
    PASS[k] = T
    t_stop, a_stop, p_stop, v_stop = cross[L - 1]
    p = p1.copy(); v = v1.copy()
    n = int(round((t_stop - T) / DT))
    for s in range(n):
        v = v + GV * DT; p = p + v * DT
        if s % 3 == 0: rec(T + (s + 1) * DT, p, k)
    rec(t_stop, p_stop, k)
    return L, t_stop, a_stop, p_stop / Q ** L, v_stop / Q ** L

# ---------------- solve the whole video ----------------
k = 0; S[0] = 0.0; fur(0)
t = 0.0; p = np.array([0.0, -0.12]); v = np.array([math.cos(CFG.get('a0', -1.1)), math.sin(CFG.get('a0', -1.1))]) * CFG['v0']
stop_hit = None; w_prev = 0.7; skip_until = -1.0
rec(0.0, p, 0)
if HOOK is not None:
    al0 = -0.75; p1h = (1 - BN) * np.array([math.cos(al0), math.sin(al0)])
    v1h = np.array([math.cos(al0), math.sin(al0)]) * 4.6 + np.array([0.6, 0.0])
    for s_ in range(0, 60):
        tt0 = HOOK * s_ / 60; rec(tt0, p1h - v1h * (HOOK - tt0), 0)
    S[0] = al0 - theta(HOOK)
    Lh, t_stop, a_stop, ps, vs = do_streak(0, HOOK, p1h, v1h, CFG['hookL'])
    STREAKS.append((HOOK, Lh, t_stop)); k = Lh
    nn = ps / math.hypot(*ps); vn = vs @ nn
    if vn > 0: vs = vs - 2 * vn * nn
    p, v, t = ps, vs, t_stop; stop_hit = (t_stop, a_stop)
while True:
    mode = None
    for (a_, b_) in OUTS:
        if b_ <= skip_until: continue
        bs = [x for x in drop_beats(a_, b_) if x > t + 0.14]
        if not bs: continue
        if a_ > t + 0.14: mode, targets = 'calm', [a_]
        else: mode, targets = 'drop', bs
        cur_drop = (a_, b_); break
    if mode is None: break
    cand_T = targets[:5] if mode == 'drop' else targets
    _, _, bl = natural(p, v, t, max(cand_T) - 0.12)
    opts = ([(t, p.copy(), v.copy(), [])] if stop_hit is not None else []) + [(tb, pb, vb, bl[:i]) for i, (tb, pb, vb) in enumerate(bl)]
    best = None
    for (t0, p0, vref, prev) in opts:
        for Tn in cand_T:
            tau = Tn - t0
            if tau < 0.14 or tau > (1.5 if mode == 'drop' else 2.6): continue
            first = mode == 'calm' or abs(Tn - cur_drop[0]) < 1e-6
            Ld = L_des(Tn, first)
            Ld = min(Ld, int(42 * max(0.35, cur_drop[1] - Tn - 0.3)))
            if cur_drop in CRK: Ld = int(CFG.get('crackL', 5) + np.random.default_rng(int(Tn * 1000) + 3).integers(0, 3))
            HOLD_D[0] = hold_D(Tn)
            cands = plan(p0, t0, Tn, Ld, vref, theta(t) + S[k], 3.2 * (Tn - t))
            hits = ([stop_hit] if stop_hit else []) + [(b[0], math.atan2(b[1][1], b[1][0])) for b in prev] + [(t0, math.atan2(p0[1], p0[0]))]
            for c in cands[:40]:
                w = interval_omega(t, theta(t), k, c[1], Tn, hits, w_prev)
                if w is None: continue
                tot = c[0] + (4.0 if mode == 'drop' else 0.3) * (Tn - t)
                if best is None or tot < best[0]: best = (tot, t0, p0, prev, Tn, c, w, Ld)
                break
    if best is None:
        if mode == 'drop':
            skip_until = cur_drop[1]; continue
        dbg = []
        for (t0, p0, vref, prev) in opts:
            for Tn in cand_T:
                tau = Tn - t0
                if tau < 0.14 or tau > 1.7: continue
                HOLD_D[0] = hold_D(Tn)
                cands = plan(p0, t0, Tn, 50, vref, theta(t) + S[k], 3.2 * (Tn - t))
                dbg.append((round(t0, 2), len(prev), len(cands)))
        raise SystemExit(f'no solution at t={t:.2f} opts={len(opts)} {dbg} p={p} |p|={math.hypot(*p)} v={v} streaks={STREAKS[-3:]}')
    tot, t0, p0, prev, Tn, c, w, Ld = best
    _, al, p1, v0, v1, Lr = c
    th_t = theta(t); TH.append((t, th_t, w))
    if stop_hit: BOUNCES.append(stop_hit[0])
    if t0 > t:
        _, _, bb = natural(p, v, t, t0, kf=k)
        BOUNCES.extend(b[0] for b in bb)
    for s in range(1, int(round((Tn - t0) / DT)) + 1):
        tau = s * DT
        if s % 4 == 0: rec(t0 + tau, p0 + v0 * tau + 0.5 * GV * tau * tau, k)
    LAST_AL[0] = al
    HOLD_D[0] = hold_D(Tn)
    L, t_stop, a_stop, ps, vs = do_streak(k, Tn, p1, v1, Ld)
    HOLD_D[0] = None
    STREAKS.append((Tn, L, t_stop))
    k += L
    nn = ps / math.hypot(*ps); vn = vs @ nn
    if vn > 0: vs = vs - 2 * vn * nn
    p, v, t = ps, vs, t_stop; stop_hit = (t_stop, a_stop); w_prev = w
    if abs(Tn - E_T) < 1e-6: break
KF = k
if t < T_END:
    TH.append((t, theta(t), w_prev * 0.8))
    if stop_hit: BOUNCES.append(stop_hit[0])
    _, _, bb = natural(p, v, t, T_END + 0.1, kf=k); BOUNCES.extend(b[0] for b in bb)
PASS[KF] = E_T
Llast = STREAKS[-1][1]
slope = (S[KF] - S[max(0, KF - Llast)]) / max(1, Llast)
NDECO = 140
for q in range(KF + 1, KF + 1 + NDECO):
    S[q] = S[q - 1] + slope + np.random.default_rng(q).normal(0, 0.01); fur(q)
    PASS[q] = E_T + 0.0003 * (q - KF)
NR = KF + 1 + NDECO
TRAJ.sort(key=lambda x: x[0])
TR = np.array(TRAJ); TT = TR[:, 0]; TX = TR[:, 1]; TY = TR[:, 2]
BOUNCE_T = np.array(sorted(BOUNCES))
PASS_ARR = np.array([PASS[q] for q in range(NR)])
PASS_SORTED = np.sort(PASS_ARR)
def k_ball(t): return int(np.searchsorted(PASS_SORTED, t, side='right'))
GT = np.arange(0, T_END + 0.6, 1 / 600)
KT = np.array([k_ball(x) for x in GT], float)
U = KT.copy(); U[0] = 0
for i in range(1, len(U)):
    tau_ = 0.10 if KT[i] > U[i - 1] + 0.5 else 0.06
    U[i] = U[i - 1] + (KT[i] - U[i - 1]) * (1 - math.exp(-(1 / 600) / tau_))
def cam_u(t): return float(np.interp(t, GT, U))
def absorb_rate(t): return max(0.0, (cam_u(t) - cam_u(t - 0.05)) / 0.05)
def gpos(t): return float(np.interp(t, TT, TX)), float(np.interp(t, TT, TY))

# ---------------- sound features ----------------
import librosa
if not os.path.exists('feat.npz'):
    y_, sr_ = librosa.load('song.wav', sr=22050, duration=T_END); hop_ = 256
    Sm = np.abs(librosa.stft(y_, n_fft=2048, hop_length=hop_)); fq = librosa.fft_frequencies(sr=sr_, n_fft=2048)
    bass = Sm[fq < 150].sum(0); bass /= np.percentile(bass, 98)
    full = librosa.feature.rms(y=y_, hop_length=hop_)[0]; full /= np.percentile(full, 98)
    oenv = librosa.onset.onset_strength(S=librosa.amplitude_to_db(Sm[fq < 160]), sr=sr_, hop_length=hop_)
    kicks = librosa.onset.onset_detect(onset_envelope=oenv, sr=sr_, hop_length=hop_, units='time', delta=0.25)
    ft = librosa.frames_to_time(np.arange(len(full)), sr=sr_, hop_length=hop_)
    np.savez('feat.npz', ft=ft, bass=bass[:len(ft)], full=full, hi=full, kicks=kicks)
F_ = np.load('feat.npz'); FT = F_['ft']; KICKS = F_['kicks'] - 0.01
def bass_env(t): return float(np.clip(max(np.interp(t, FT, F_['bass']), 0.8 * np.interp(t - 0.05, FT, F_['bass'])), 0, 1.3))
def loud_env(t): return float(np.clip(np.interp(t, FT, F_['full']), 0, 1.3))
def kick_env(t):
    i = np.searchsorted(KICKS, t) - 1
    return math.exp(-(t - KICKS[i]) / 0.12) if i >= 0 else 0.0
HG = np.arange(0, T_END + 0.6, 1 / FPS)
HUEACC = np.cumsum(0.25 + 1.4 * np.interp(HG, FT, F_['full']) ** 2) / FPS
def ball_hue(t): return float(np.interp(t, HG, HUEACC)) % 1.0
def out_amount(t):
    k_, a, b = phase_at(t)
    if k_ == 'end': return 1.0
    v_ = 0.0
    for aa, bb in OUTS: v_ = max(v_, min(1, max(0, (t - aa) / 0.1)) * min(1, max(0, (bb + 0.3 - t) / 0.3)))
    return v_
def shake(t):
    dx = dy = 0.0
    evs = [(a, CFG['shake'] * (20.0 if abs(a - BEST) < 0.02 else 13.0)) for a in OUT_STARTS] + [(E_T, CFG['shake'] * 20.0)] + [(s_[0], 3.0 + 0.08 * s_[1]) for s_ in STREAKS]
    for t0, amp in evs:
        age = t - t0
        if 0 <= age < 0.3:
            e = min(amp, 20) * math.exp(-age * 16); dx += e * math.sin(age * 95 + t0 * 7); dy += e * math.cos(age * 83 + t0 * 3)
    return int(round(dx)), int(round(dy))

FONTS = {}
_FP = [os.environ.get('BALLBOT_FONT', ''), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'fonts', 'Poppins-Bold.ttf'),
       '/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf']
FONT_PATH = next(p for p in _FP if p and os.path.exists(p))
def hsv_raw(h, s=1.0, v=1.0):
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, s, v); return int(r * 255), int(g * 255), int(b * 255)
def BH(h, s=1.0, v=1.0): return hsv_raw(h, s, v) if CFG.get('ball_rainbow') else hsv(h, s, v)
def font(sz):
    if sz not in FONTS: FONTS[sz] = ImageFont.truetype(FONT_PATH, sz)
    return FONTS[sz]
HS = 2
DUST = [(rng.uniform(0.55, 0.99), rng.uniform(0, 6.283), rng.uniform(0.3, 1), rng.uniform(0, 6.28)) for _ in range(900)]

# ---- timing emphasis: hit-stop on every drop, slow motion on the best drop ----
_GT2 = np.arange(0, T_END + 1.0, 1 / 1200)
_R = np.ones_like(_GT2)
def _ramp(a_, rate, h, W_):
    m1 = (_GT2 >= a_) & (_GT2 < a_ + h); _R[m1] = rate
    m2 = (_GT2 >= a_ + h) & (_GT2 < a_ + h + W_); x_ = (_GT2[m2] - a_ - h) / W_; aa = 4 + 12 * h / W_
    _R[m2] = 1 - (1 - rate) * (1 - x_) ** 2 * (1 - aa * x_)
for a_ in (OUT_STARTS if CFG.get('smooth') else []):
    if any(abs(a_ - x_) < 0.02 for x_ in CFG.get('SLOWMO_AT', [BEST])): _ramp(a_, CFG['slowmo'], 0.24, 0.7)
    elif a_ > 0.5: _ramp(a_, 0.3, 0.05, 0.32)
for a_ in ([] if CFG.get('smooth') else OUT_STARTS):
    if abs(a_ - BEST) < 0.02:
        sl, rate, cu = 0.38, CFG['slowmo'], 0.42
        _R[(_GT2 >= a_) & (_GT2 < a_ + sl)] = rate
        _R[(_GT2 >= a_ + sl) & (_GT2 < a_ + sl + cu)] = 1 + (1 - rate) * sl / cu
    else:
        fz, cu = CFG['freeze'], 0.22
        _R[(_GT2 >= a_) & (_GT2 < a_ + fz)] = 0.0
        _R[(_GT2 >= a_ + fz) & (_GT2 < a_ + fz + cu)] = 1 + fz / cu
_TP = np.concatenate([[0], np.cumsum(_R[:-1]) / 1200])
def tphys(t): return float(np.interp(t, _GT2, _TP))
def drop_env(t):
    e = 0.0
    for a_ in OUT_STARTS + [E_T]:
        if 0 <= t - a_ < 0.7: e = max(e, math.exp(-(t - a_) / (0.2 if abs(a_ - BEST) < 0.02 else 0.12)))
    return e
_yy = np.arange(H, dtype=np.float32)[:, None, None]; _xx = np.arange(W, dtype=np.float32)[None, :, None]
VIG = np.clip(1.12 - 0.45 * (((_xx - CX) / 760) ** 2 + ((_yy - CY) / 1250) ** 2), 0.5, 1.0).astype(np.float32)
def impact_at(t):
    """the beat drop (break-out) of the last 0.7 s as (age, strength): drives the 'perfect timing' hit"""
    best = None
    for a_ in OUT_STARTS + [E_T]:
        ag = t - a_
        if 0 <= ag < 0.7 and (best is None or ag < best[0]): best = (ag, 1.0 if abs(a_ - BEST) < 0.02 else 0.7)
    return best
_SW = {}
def shockwave(img, t):
    """on every beat drop a lens ring runs from the core to the edge, together with the bright shock ring"""
    im_ = impact_at(t)
    if not im_ or im_[0] >= 0.6: return img
    ag, s_ = im_; f = ag / 0.6; A_ = 15 * IMP * s_ * (1 - f) ** 1.4
    if A_ < 0.6: return img
    import cv2
    if not _SW:
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); dx, dy = xx - CX, yy - CY; rr = np.sqrt(dx * dx + dy * dy) + 1e-3
        _SW.update(xx=xx, yy=yy, ux=dx / rr, uy=dy / rr, rr=rr)
    R_ = 120 + 900 * f ** 0.6; z = (_SW['rr'] - R_) / (45 + 50 * f)
    off = (A_ * -2.0 * z * np.exp(-z * z)).astype(np.float32)
    out = cv2.remap(np.asarray(img), _SW['xx'] - _SW['ux'] * off, _SW['yy'] - _SW['uy'] * off, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    return Image.fromarray(out)
def post_fx(img, t, dp, ball_xy):
    # anticipation: camera slowly leans in on the ball before the best drop, snaps back on the drop
    zf = 1.0
    for a_ in (ZD_ if CFG.get('zoom_all') else [BEST]):
        zz = CFG['zoom'] * (1.0 if abs(a_ - BEST) < 0.02 else 0.6)
        if a_ - 0.9 <= t < a_: zf = max(zf, 1 + zz * ((t - (a_ - 0.9)) / 0.9) ** 2)
        elif a_ <= t < a_ + 0.5: zf = max(zf, 1 + zz * math.exp(-(t - a_) / 0.05))
    if zf > 1.002:
        cxz = CX + 0.35 * (ball_xy[0] - CX); cyz = CY + 0.35 * (ball_xy[1] - CY)
        w2, h2 = W / zf / 2, H / zf / 2
        cxz = min(max(cxz, w2), W - w2); cyz = min(max(cyz, h2), H - h2)
        img = img.crop((int(cxz - w2), int(cyz - h2), int(cxz + w2), int(cyz + h2))).resize((W, H), Image.BILINEAR)
    roll = 0.0
    for i_, a_ in enumerate(OUT_STARTS + [E_T]):
        ag = t - a_
        if 0 <= ag < 1.0:
            amp = CFG['roll'] * (7.0 if abs(a_ - BEST) < 0.02 else 4.0)
            roll += amp * (1 if i_ % 2 == 0 else -1) * math.exp(-ag / 0.22) * math.cos(ag * 9)
    if abs(roll) > 0.05: img = img.rotate(roll, resample=Image.BILINEAR, center=(CX, CY))
    if IMP > 0: img = shockwave(img, t)
    arr = np.asarray(img).astype(np.float32)
    sh = int(round(CFG['chroma'] * dp))
    if sh > 0:
        arr[:, :, 0] = np.roll(arr[:, :, 0], -sh, axis=1); arr[:, :, 2] = np.roll(arr[:, :, 2], sh, axis=1)
    arr *= VIG
    if dp > 0: arr = arr * (1 + CFG['flash'] * 0.9 * dp ** 2) + CFG['flash'] * 22 * dp ** 2
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))

_lr = np.random.default_rng(31)
LEAF_SHAPE = [(-1.0, 0.0), (-0.45, -0.42), (0.25, -0.38), (1.0, 0.0), (0.25, 0.38), (-0.45, 0.42)]
_LCOL = [(236, 120, 28), (205, 62, 26), (242, 178, 40), (150, 78, 30), (226, 92, 38), (190, 140, 40)]
LEAVES = [(_lr.uniform(-200, W), _lr.uniform(-100, H + 100), _lr.uniform(70, 160), 0, _lr.uniform(0, 6.28),
           _lr.uniform(-1.6, 1.6), _lr.uniform(14, 26), _LCOL[int(_lr.integers(0, len(_LCOL)))]) for _ in range(38)]
SNOW = [(_lr.uniform(0, W), _lr.uniform(0, H), _lr.uniform(90, 260), 0, _lr.uniform(0, 6.28), _lr.uniform(1.4, 4.2)) for _ in range(150)]

LEVELS = [tuple(x) for x in CFG.get('LEVELS', [[0.0, 'X', 'plain']])]
def level_at(t):
    i_ = 0
    for j, L in enumerate(LEVELS):
        if t >= L[0] - 1e-6: i_ = j
    return i_, LEVELS[i_][2], LEVELS[i_][0]
LV_END = []
for j, L in enumerate(LEVELS):
    te = LEVELS[j + 1][0] if j + 1 < len(LEVELS) else None
    LV_END.append(k_ball(te + 1e-4) if te is not None else NR)

NB_ = 20
if not os.path.exists('eq.npz'):
    y_, sr_ = librosa.load('audio_fx.wav' if CFG.get('eq_mix') and os.path.exists('audio_fx.wav') else 'song.wav', sr=22050, duration=T_END); hop_ = 256
    Sm = np.abs(librosa.stft(y_, n_fft=2048, hop_length=hop_)); fq = librosa.fft_frequencies(sr=sr_, n_fft=2048)
    ed_ = np.geomspace(35, 10000, NB_ + 1)
    M_ = np.stack([Sm[(fq >= ed_[i]) & (fq < ed_[i + 1])].sum(0) for i in range(NB_)])
    M_ = np.log1p(M_ / (np.percentile(M_, 50, axis=1, keepdims=True) + 1e-9)); M_ /= np.percentile(M_, 97, axis=1, keepdims=True) + 1e-9
    out_ = np.zeros_like(M_); ac_ = np.zeros(NB_)
    for j in range(M_.shape[1]):
        xx = M_[:, j]; ac_ = np.where(xx > ac_, ac_ + (xx - ac_) * 0.6, ac_ * 0.86); out_[:, j] = ac_
    np.savez('eq.npz', eq=np.clip(out_, 0, 1.4), ft=librosa.frames_to_time(np.arange(M_.shape[1]), sr=sr_, hop_length=hop_))
EQ_ = np.load('eq.npz'); EQT = EQ_['ft']; EQM = EQ_['eq']
def eq_at(t): return EQM[:, int(np.clip(np.searchsorted(EQT, t), 0, len(EQT) - 1))]
_CG = np.arange(0, T_END + 1.0, 1 / 240); _o = np.zeros_like(_CG)
for t0, n_, te in STREAKS:
    hold = te + 0.10 + 0.0015 * n_
    _o = np.maximum(_o, np.where(_CG < t0 - 0.015, 0, np.where(_CG < hold, np.clip((_CG - (t0 - 0.015)) / 0.03, 0, 1), np.exp(-(_CG - hold) / 0.22))))
for k__, a__, b__ in PHASES:
    if k__ == 'out': _o[(_CG >= a__ + 0.05) & (_CG < b__)] = np.maximum(_o[(_CG >= a__ + 0.05) & (_CG < b__)], CFG.get('flood_floor', 0.6))
_o[_CG >= E_T - 0.015] = 1.0
_ce = np.zeros_like(_o); c__ = 0.0
for i in range(len(_o)):
    c__ += (_o[i] - c__) * (0.5 if _o[i] > c__ else 1 / (0.5 * 240)); _ce[i] = c__
def CE(t): return float(np.interp(t, _CG, _ce)) if CFG.get('colorflood') else 1.0
GREY = (226, 230, 238)
def cmix(c, e): return tuple(int(GREY[i] + (c[i] - GREY[i]) * e) for i in range(3))
RIP = []
for tb in BOUNCE_T:
    gx, gy = gpos(tb); RIP.append((float(tb), k_ball(tb), math.atan2(gy, gx), 8.0, False))
for ts_, n_, te_ in STREAKS:
    gx, gy = gpos(ts_); RIP.append((float(ts_), k_ball(ts_ - 1e-4), math.atan2(gy, gx), 15.0, False))
for a_ in OUT_STARTS + [E_T]:
    RIP.append((float(a_), k_ball(a_ - 1e-4), 0.0, 38.0 if abs(a_ - BEST) < 0.02 else 26.0, True))
for a_ in CFG.get('SECTION_WAVES', []): RIP.append((float(a_), k_ball(a_), 0.0, 20.0, True))
RIP.sort(); RIP_T = np.array([r_[0] for r_ in RIP])
NV_ = 40
if CFG.get('viz') and os.path.exists('audio_fx.wav'):
    if not os.path.exists('viz.npz'):
        yv_, srv_ = librosa.load('audio_fx.wav', sr=22050, duration=T_END); hv_ = 256
        Sv = np.abs(librosa.stft(yv_, n_fft=2048, hop_length=hv_)); fv = librosa.fft_frequencies(sr=srv_, n_fft=2048)
        ev_ = np.geomspace(40, 11000, NV_ + 1)
        bi_ = np.searchsorted(fv, ev_)
        Mv = librosa.amplitude_to_db(np.stack([Sv[bi_[i]:max(bi_[i] + 1, bi_[i + 1])].mean(0) for i in range(NV_)]) + 1e-9)
        Mv = np.clip((Mv - (np.percentile(Mv, 98, axis=1, keepdims=True) - 36)) / 36, 0, 1)
        ov_ = np.zeros_like(Mv); acv = np.zeros(NV_)
        for j in range(Mv.shape[1]):
            xx = Mv[:, j]; acv = np.maximum(np.where(xx > acv, acv + (xx - acv) * 0.7, acv - 0.03), 0); ov_[:, j] = acv
        np.savez('viz.npz', v=ov_, ft=librosa.frames_to_time(np.arange(Mv.shape[1]), sr=srv_, hop_length=hv_))
    VZ_ = np.load('viz.npz'); VZT, VZM = VZ_['ft'], VZ_['v']
else: VZM = None
_rw = np.random.default_rng(77); WARP_A = _rw.uniform(0, 2 * math.pi, 80); WARP_Q = _rw.uniform(0, 62, 80)
def rip_factors(q, tp, act):
    res = []
    for (t0, qh, ang, amp, glob) in act:
        age = tp - t0; dq = (q - qh - (95.0 if glob else 65.0) * age) / (4.5 if glob else 2.8)
        a = amp * math.exp(-age / (0.6 if glob else 0.3)) * (1 - 2 * dq * dq) * math.exp(-dq * dq)
        if abs(a) > 0.35: res.append((a, glob, ang, 0.35 + 2.4 * age))
    return res

SHATTER = []
for j in range(1, len(LEVELS)):
    r_ = np.random.default_rng(700 + j); pcs = []
    for i in range(46):
        ph = r_.uniform(0, 2 * math.pi); sp = r_.uniform(420, 1500); rot = r_.uniform(-10, 10); sz = r_.uniform(12, 38); a0r = r_.uniform(0, 2 * math.pi)
        pts = []
        for kk in range(3):
            aa = a0r + kk * 2.1 + r_.uniform(-0.45, 0.45); rr_ = sz * r_.uniform(0.45, 1.0); pts.append((math.cos(aa) * rr_, math.sin(aa) * rr_))
        pcs.append((ph, sp, rot, pts, r_.uniform(0, 1)))
    SHATTER.append((LEVELS[j][0], pcs))

BGC = tuple(int(x) for x in CFG.get('bg', (0, 0, 0)))          # background tint (default pure black)
_SR = np.random.default_rng(77)
STARS = [(float(_SR.uniform(0, W)), float(_SR.uniform(0, H)), float(_SR.uniform(1.8, 3.2)), float(_SR.uniform(0, 6.28)), float(_SR.uniform(0.4, 1.0)))
         for _ in range(int(CFG.get('stars', 0)))]


def frame(t):
    k_, a, b = phase_at(t); oa = out_amount(t)
    ke = kick_env(t); be = bass_env(t); le = loud_env(t)
    bi_ = np.searchsorted(BEATS, t) - 1
    bp = math.exp(-(t - BEATS[bi_]) / 0.11) if bi_ >= 0 else 0.0
    CUR_T[0] = t
    tp = tphys(t); dp = drop_env(t)
    ai_ = np.searchsorted(ACCW, t) - 1
    acc_age = t - ACCW[ai_] if ai_ >= 0 else 9.0
    acc_w = math.exp(-acc_age / 0.45) * (0.4 + 0.6 * oa) if acc_age < 1.2 else 0.0
    u = cam_u(tp); ab = absorb_rate(tp); esc = min(1.0, ab / 25.0)
    punch = 1 + CFG['punch'] * ((0.035 if oa > 0.5 else 0.012) * ke + 0.07 * dp)
    def scale_at(tt_): return RS * Q ** (-cam_u(tt_)) * (1 + CFG['punch'] * ((0.035 if out_amount(tt_) > 0.5 else 0.012) * kick_env(tt_) + 0.07 * drop_env(tt_)))
    sc = RS * Q ** (-u) * punch
    def S_(gx, gy, s_=None): s_ = sc if s_ is None else s_; return CX + gx * s_, CY + gy * s_
    rc = RS * punch
    base = Image.new('RGBA', (W, H), BGC + (255,))
    if STARS:                        # twinkling background stars, flashing on the beats of the song
        bd_ = ImageDraw.Draw(base)
        for x_, y_, r_, ph_, w_ in STARS:
            lv_ = min(1.0, 0.10 + 0.12 * (0.5 + 0.5 * math.sin(t * 1.7 + ph_)) + 0.75 * bp * w_)
            bd_.ellipse([x_ - r_, y_ - r_, x_ + r_, y_ + r_], fill=tuple(int(c + (255 - c) * lv_) for c in BGC) + (255,))
    sharp = Image.new('RGBA', (W, H), (0, 0, 0, 0)); sd = ImageDraw.Draw(sharp)
    glow = Image.new('RGBA', (W // HS, H // HS), (0, 0, 0, 0)); gd = ImageDraw.Draw(glow)
    def gcirc(x, y, r, col): gd.ellipse([(x - r) / HS, (y - r) / HS, (x + r) / HS, (y + r) / HS], fill=col)
    def gring(r, col, w): gd.ellipse([(CX - r) / HS, (CY - r) / HS, (CX + r) / HS, (CY + r) / HS], outline=col, width=max(1, int(w / HS)))
    th_now = theta(tp)
    imp_ = impact_at(t) if IMP > 0 else None
    ACT_ = RIP[np.searchsorted(RIP_T, tp - 0.9):np.searchsorted(RIP_T, tp)] if CFG.get('ripples') else []
    EQV_ = eq_at(t) if CFG.get('eq') else None
    q0 = max(0, math.ceil(u - 1e-9))
    LV_I, LV_STYLE, LV_T = level_at(t)
    if LV_STYLE in ('rays', 'prism'):
        for jj in range(12):
            ang = (-0.45 if LV_STYLE == 'prism' else 0.25) * t + jj * math.pi / 6; wa = 0.07 + 0.03 * math.sin(t * 1.3 + jj)
            pts = [(CX, CY), (CX + 1400 * math.cos(ang - wa), CY + 1400 * math.sin(ang - wa)), (CX + 1400 * math.cos(ang + wa), CY + 1400 * math.sin(ang + wa))]
            gd.polygon([(x / HS, y / HS) for x, y in pts], fill=hsv(0.2 * jj, 0.6, 1) + (int(34 + 40 * bp),))
    # rings (the gaps of all rings form the rotating black arm)
    if k_ != 'end':
        for q in range(q0, NR):
            rs = RS * Q ** (q - u) * punch
            d_ = q - q0
            rs += (2 + 4 * oa) * be * WOB(t) * math.sin(d_ * 0.55 - t * 14) * (1 if d_ > 2 else 0)
            if rs > 1180: break
            g = th_now + S[q]
            a0 = math.degrees(g + HALF + SPB[q]); a1 = math.degrees(g - HALF - SPA[q] + 2 * math.pi)
            passed = PASS[q] <= tp
            bri = max(0.45, 0.95 * math.exp(-d_ / 90)) * (0.65 + 0.45 * min(1.2, le)) * (1 + 0.9 * acc_w * math.exp(-((d_ - acc_age * 150) / 5.0) ** 2))
            col = hsv(q * 0.045 + ball_hue(t) * 0.6, 0.22 + 0.25 * be * oa, 1)
            wdt = (max(2, min(4.5, 0.45 * EPS * rs)) + (1 if be > 0.7 and d_ < 20 else 0)) * CFG.get('lw', 1.0)
            if CFG.get('colorflood'):
                ce_d = CE(tp - d_ / 110.0)
                col = cmix(hsv(q * 0.045 + ball_hue(t) * 0.6, 0.6 + 0.35 * be, 1), ce_d); bri *= 0.8 + 0.28 * ce_d
            if EQV_ is not None:
                lev_ = float(EQV_[min(NB_ - 1, int(d_ * NB_ / 56))]); bri *= 0.5 + 0.8 * lev_; wdt += 1.6 * lev_
            if imp_:                     # perfect timing: on the drop a white flash rushes outward through the whole tunnel
                ag_, s_ = imp_; dl_ = d_ * 0.0045
                if ag_ >= dl_:
                    fw_ = IMP * s_ * math.exp(-(ag_ - dl_) / 0.11)
                    bri *= 1 + 1.0 * fw_; col = tuple(int(c_ + (255 - c_) * min(1.0, 0.65 * fw_)) for c_ in col)
            if BPULSE and d_ < 60: bri *= 1 + BPULSE * bp * (1.0 if d_ < 25 else 0.5)      # every beat: the tunnel breathes
            rip_drawn = False
            if LV_STYLE == 'rays': wdt *= 1.3
            if LV_STYLE == 'shards':
                nseg = 11; off = (q * 23.0) % 360; lo_ = HALF + SPB[q]; hi_ = 2 * math.pi - HALF - SPA[q]
                for jj in range(nseg):
                    s0 = math.radians(off + jj * 360 / nseg + 1.2); s1 = math.radians(off + (jj + 1) * 360 / nseg - 1.2)
                    r0_ = (s0 - g) % (2 * math.pi); c0_ = max(r0_, lo_); c1_ = min(r0_ + (s1 - s0), hi_)
                    if c1_ - c0_ < 0.01: continue
                    bj = 0.7 + 0.3 * math.sin(q * 1.7 + jj * 2.3)
                    sd.arc([CX - rs, CY - rs, CX + rs, CY + rs], math.degrees(g + c0_), math.degrees(g + c1_), fill=col + (int(255 * bri * bj),), width=max(1, int(wdt) + 1))
            else:
                rf_ = rip_factors(q, tp, ACT_) if ACT_ else None
                if rf_:
                    th_ = np.linspace(math.radians(a0), math.radians(a1), max(24, int((a1 - a0) / 2.5)))
                    dsp = np.zeros_like(th_)
                    for (ra, gl_, ang_, sg_) in rf_:
                        dsp += ra if gl_ else ra * np.exp(-((((th_ - ang_) + math.pi) % (2 * math.pi) - math.pi) / sg_) ** 2)
                    rr_ = rs + dsp
                    PL_ = list(zip((CX + rr_ * np.cos(th_)).tolist(), (CY + rr_ * np.sin(th_)).tolist()))
                    sd.line(PL_, fill=col + (min(255, int(255 * bri)),), width=max(1, int(wdt)), joint='curve')
                    if d_ < 10: gd.line([(px_ / HS, py_ / HS) for px_, py_ in PL_], fill=col + (min(255, int(120 * bri)),), width=max(1, int(7 / HS)))
                    rip_drawn = True
                else:
                    sd.arc([CX - rs, CY - rs, CX + rs, CY + rs], a0, a1, fill=col + (min(255, int(255 * bri)),), width=max(1, int(wdt)))
            if LV_STYLE == 'chrome' and d_ < 70:
                hl = t * 0.9 + d_ * 0.05 + 0.6 * math.sin(t * 0.4)
                if abs(wrap(hl - g)) > HALF + 0.35:
                    sd.arc([CX - rs, CY - rs, CX + rs, CY + rs], math.degrees(hl) - 9, math.degrees(hl) + 9, fill=(255, 255, 255, int(255 * min(1.0, bri * 1.3))), width=max(1, int(wdt) + 1))
                hl2 = hl + math.pi
                if abs(wrap(hl2 - g)) > HALF + 0.35:
                    sd.arc([CX - rs, CY - rs, CX + rs, CY + rs], math.degrees(hl2) - 5, math.degrees(hl2) + 5, fill=(220, 235, 255, int(180 * bri)), width=max(1, int(wdt)))
            if d_ < 10 and not rip_drawn:
                gd.arc([(CX - rs) / HS, (CY - rs) / HS, (CX + rs) / HS, (CY + rs) / HS], a0, a1, fill=col + (int(120 * bri),), width=max(1, int(7 / HS)))
    if CFG.get('warp'):   # speed lines while the ball falls through the layers
        du_ = max(0.0, u - cam_u(tp - 1 / 30)); wv_ = min(1.0, du_ / 1.6)
        if wv_ > 0.04:
            for i_ in range(len(WARP_A)):
                qq_ = (WARP_Q[i_] - u) % 62
                if qq_ < 1.0: continue
                r1_ = RS * Q ** qq_; r2_ = r1_ * Q ** min(30.0, 1.0 + du_ * 5)
                ca_, sa_ = math.cos(WARP_A[i_]), math.sin(WARP_A[i_]); al_ = int(210 * wv_ * min(1.0, qq_ / 6))
                sd.line([(CX + r1_ * ca_, CY + r1_ * sa_), (CX + r2_ * ca_, CY + r2_ * sa_)], fill=(255, 255, 255, al_), width=2)
                gd.line([((CX + r1_ * ca_) / HS, (CY + r1_ * sa_) / HS), ((CX + r2_ * ca_) / HS, (CY + r2_ * sa_) / HS)], fill=cmix(hsv(WARP_A[i_] / 6.283), CE(tp)) + (int(al_ * 0.6),), width=2)
    # core = current wall (fixed size), glowing while rings are being swallowed
    gd.ellipse([(CX - rc) / HS, (CY - rc) / HS, (CX + rc) / HS, (CY + rc) / HS], fill=cmix(HAZE.get(theme_at(t), (26, 30, 46)), CE(tp)) + (200,))
    sd.ellipse([CX - rc, CY - rc, CX + rc, CY + rc], fill=(8, 9, 16, 255))
    if VZM is not None:
        vv_ = VZM[:, int(np.clip(np.searchsorted(VZT, t), 0, len(VZT) - 1))]; ce_ = CE(tp)
        for i_ in range(NV_):
            r0_ = rc - 14; r1_ = r0_ - (6 + 105 * float(vv_[i_])); colv = cmix(hsv(i_ / NV_ * 0.85 + t * 0.04), ce_)
            for sg_ in (-1, 1):
                an_ = math.pi / 2 + sg_ * (i_ + 0.5) / NV_ * math.pi; ca_, sa_ = math.cos(an_), math.sin(an_)
                sd.line([(CX + r0_ * ca_, CY + r0_ * sa_), (CX + r1_ * ca_, CY + r1_ * sa_)], fill=colv + (225,), width=7)
    rim_w = 4 + 6 * esc + 3 * ke * oa + 3 * bp
    if k_ != 'end' or t < E_T + 0.02:
        g = th_now + S.get(q0, 0.0)
        a0 = math.degrees(g + HALF + SPB.get(q0, 0)); a1 = math.degrees(g - HALF - SPA.get(q0, 0) + 2 * math.pi)
        if esc < 0.15:   # trapped: the core wall shows its opening (the arm root)
            sd.arc([CX - rc, CY - rc, CX + rc, CY + rc], a0, a1, fill=(245, 245, 255, 255), width=int(rim_w))
            gd.arc([(CX - rc) / HS, (CY - rc) / HS, (CX + rc) / HS, (CY + rc) / HS], a0, a1, fill=(255, 255, 255, 170), width=int(14 / HS))
        else:            # breaking out: double glowing rim + dust like the reference
            sd.ellipse([CX - rc, CY - rc, CX + rc, CY + rc], outline=(255, 240, 255, int(255 * esc)), width=int(rim_w))
            sd.ellipse([CX - rc + 12, CY - rc + 12, CX + rc - 12, CY + rc - 12], outline=(255, 200, 255, int(150 * esc)), width=2)
            gring(rc, hsv(ball_hue(t) + 0.8, 0.45, 1) + (int(230 * esc),), 34)
            for r0, ang, br, ph in DUST:
                rr = rc * r0; gg = ang + t * (0.3 + 1.2 * (1 - r0))
                x, y = CX + rr * math.cos(gg), CY + rr * math.sin(gg)
                al_ = int(255 * esc * br * (0.5 + 0.5 * math.sin(ph + t * 11)))
                sd.point((x, y), fill=hsv(ang / 6.283 + t * 0.1, 0.3, 1) + (al_,))
    for tsw_, pcs_ in SHATTER:
        ag = tp - tsw_
        if 0 <= ag < 1.4:
            life = 1 - ag / 1.4
            for ph, sp, rot, pts, hh in pcs_:
                d = rc * (0.95 + 0.1 * hh) + sp * ag * (1 - 0.22 * ag)
                x = CX + d * math.cos(ph); y = CY + d * math.sin(ph) + 260 * ag * ag
                ca, sa = math.cos(rot * ag + ph), math.sin(rot * ag + ph)
                P_ = [(x + px * ca - py * sa, y + px * sa + py * ca) for px, py in pts]
                gl_ = 0.55 + 0.45 * abs(math.cos(rot * ag * 1.7 + hh * 6))
                sd.polygon(P_, fill=(int(225 * gl_), int(235 * gl_), 255, int(235 * life)), outline=(255, 255, 255, int(255 * life)))
                gcirc(x, y, 18, hsv(hh) + (int(120 * life),))
    if bi_ >= 0 and k_ != 'end':
        age = t - BEATS[bi_]
        if 0 <= age < 0.32:
            f = age / 0.32; rr = rc + 8 + 70 * f ** 0.6
            gring(rr, cmix(hsv(ball_hue(t) + 0.5, 0.35, 1), CE(tp)) + (int((70 + 50 * (1 - esc)) * (1 - f)),), 8)
            sd.ellipse([CX - rr, CY - rr, CX + rr, CY + rr], outline=(255, 255, 255, int(70 * (1 - f))), width=2)
    # break-out flash on every beat streak
    for ts_, n_, te_ in STREAKS:
        age = t - ts_
        if 0 <= age < 0.35:
            e = 1 - age / 0.35; x, y = S_(*gpos(ts_), scale_at(ts_))
            gcirc(x, y, 30 + min(60, 0.6 * n_) * (1 - e), BH(ball_hue(ts_)) + (int(230 * e),))
            gring(rc + 4, (255, 255, 255, int(170 * e)), 14 * e + 3)
    for ts_, n_, te_ in STREAKS:
        age = t - ts_
        if 0 <= age < 0.55 and is_crk(ts_):
            life = 1 - age / 0.55; hx, hy = S_(*gpos(ts_), scale_at(ts_))
            r2 = np.random.default_rng(int(ts_ * 1000) + 5); ba = math.atan2(hy - CY, hx - CX); grow = min(1.0, age / 0.05)
            for j in range(8):
                ang = ba + r2.uniform(-1.5, 1.5); pts = [(hx, hy)]; x_, y_ = hx, hy
                for ss_ in range(4):
                    ang += r2.uniform(-0.55, 0.55); ln = r2.uniform(16, 44) * grow
                    x_ += ln * math.cos(ang); y_ += ln * math.sin(ang); pts.append((x_, y_))
                sd.line(pts, fill=(255, 255, 255, int(235 * life)), width=3)
                gd.line([(px_ / HS, py_ / HS) for px_, py_ in pts], fill=hsv(ball_hue(ts_)) + (int(170 * life),), width=3)
    for a0_ in OUT_STARTS:
        age = tp - a0_
        if 0 <= age < 0.8:
            for j, dl in enumerate((0, 0.08, 0.16)):
                ag = age - dl
                if 0 <= ag < 0.6:
                    f = ag / 0.6; rr = 120 + 900 * f ** 0.6
                    gring(rr, hsv(ball_hue(a0_) + j * 0.33, 0.6, 1) + (int(200 * (1 - f)),), 26 - 16 * f)
                    sd.ellipse([CX - rr, CY - rr, CX + rr, CY + rr], outline=(255, 255, 255, int(220 * (1 - f))), width=3)
    ki = np.searchsorted(KICKS, t) - 1
    if ki >= 0 and k_ != 'end':
        tk = KICKS[ki]; age = t - tk
        if 0 <= age < 0.45:
            life = 1 - age / 0.45; bx, by = S_(*gpos(tk), scale_at(tk))
            for j in range(int(CFG['sparks'] * (18 if oa > 0.5 else 6))):
                r2 = np.random.default_rng(int(tk * 1013) + j); g = r2.uniform(0, 6.28); d = r2.uniform(60, 300) * age
                x, y = bx + d * math.cos(g), by + d * math.sin(g) + 200 * age * age
                gcirc(x, y, 6 * life + 2, BH(ball_hue(tk) + j * 0.05) + (int(200 * life),))
                sd.ellipse([x - 1.6, y - 1.6, x + 1.6, y + 1.6], fill=(255, 255, 255, int(230 * life)))
    nb = int(np.searchsorted(BOUNCE_T, t, side='right'))
    if nb > 0:
        tb = BOUNCE_T[nb - 1]; e = math.exp(-(t - tb) * 10)
        if e > 0.05:
            x, y = S_(*gpos(tb), scale_at(tb)); gcirc(x, y, 12 + 20 * (1 - e), BH(ball_hue(tb)) + (int(80 * e),))
    if CFG.get('liquid'):
        nbs = int(np.searchsorted(BOUNCE_T, tp, side='right'))
        for tb in BOUNCE_T[max(0, nbs - 5):nbs]:
            ag = tp - tb
            if ag >= 0.5: continue
            bx, by = S_(*gpos(tb), scale_at(tb)); ra_ = math.atan2(by - CY, bx - CX); r2 = np.random.default_rng(int(tb * 997)); life = 1 - ag / 0.5
            for j in range(7):
                da = ra_ + math.pi + r2.uniform(-1.15, 1.15); sp = r2.uniform(130, 430)
                x = bx + sp * ag * math.cos(da); y = by + sp * ag * math.sin(da) + 700 * ag * ag; rr = max(1.0, (4.6 - 6 * ag) * r2.uniform(0.6, 1.2))
                c_ = BH(ball_hue(tb) + j * 0.04)
                sd.ellipse([x - rr, y - rr, x + rr, y + rr], fill=c_ + (int(230 * life),)); gcirc(x, y, rr * 2.6, c_ + (int(110 * life),))
    if k_ == 'end':
        age = t - E_T
        for q in range(q0, min(NR, q0 + 70), 2):
            f = min(1, age / 0.7)
            if f < 1:
                rs = RS * Q ** (q - u) * (1 + 1.6 * f ** 0.7)
                sd.ellipse([CX - rs, CY - rs, CX + rs, CY + rs], outline=hsv(q * 0.045, 0.25, 1) + (int(230 * (1 - f)),), width=2)
        for j in range(280):
            r2 = np.random.default_rng(10000 + j); g = r2.uniform(0, 6.28); sp = r2.uniform(300, 1600)
            life = max(0, 1 - age / 1.1); d = sp * age
            if life > 0:
                x, y = CX + d * math.cos(g), CY + d * math.sin(g)
                gcirc(x, y, 8 * life + 2, hsv(j / 280) + (int(230 * life),)); sd.ellipse([x - 2, y - 2, x + 2, y + 2], fill=(255, 255, 255, int(240 * life)))
        fl = max(0, 1 - age / 0.3)
        if fl > 0: gcirc(CX, CY, 330, (255, 255, 255, int(120 * fl)))
    if CFG.get('leaves'):
        SW = BEST; aw = t - SW
        ai2 = np.searchsorted(ACC, t) - 1
        gust = math.exp(-(t - ACC[ai2]) / 0.25) if ai2 >= 0 and t < SW else 0.0
        for (x0, y0, fall, sw_, ph_, rot_, sz_, cl_) in LEAVES:
            if aw > 0.9: break
            x = x0 + 70 * math.sin(t * 0.6 + ph_) + 40 * gust * math.sin(ph_ * 3) + 25 * t
            y = (y0 + fall * t) % (H + 160) - 80
            ang = ph_ + t * rot_ + 1.5 * gust * math.sin(ph_)
            al_ = 210
            if aw > 0:   # the beat switch blows every leaf away from the centre
                dx, dy = x - CX, y - CY; dd = math.hypot(dx, dy) + 1
                x += dx / dd * 2200 * aw * aw + 600 * aw; y += dy / dd * 2200 * aw * aw - 300 * aw
                ang += aw * 18; al_ = int(210 * max(0.0, 1 - aw / 0.9))
            ca, sa = math.cos(ang), math.sin(ang)
            pts = [(x + (px * ca - py * sa) * sz_, y + (px * sa + py * ca) * sz_) for px, py in LEAF_SHAPE]
            sd.polygon(pts, fill=cl_ + (al_,))
            sd.line([pts[0], pts[4]], fill=(70, 30, 10, al_ // 2), width=2)
        if aw > 0:
            fin = min(1.0, aw / 0.35)
            for (x0, y0, fall, sw_, ph_, sz_) in SNOW:
                x = x0 + 35 * math.sin(t * 1.2 + ph_) - 60 * (t - SW); y = (y0 + fall * (t - SW)) % H
                rr = sz_ * (1 + 0.5 * be)
                al_ = int((150 + 100 * be) * fin)
                sd.ellipse([x - rr, y - rr, x + rr, y + rr], fill=(235, 245, 255, min(255, al_)))
                if sz_ > 3: gcirc(x, y, rr * 3, (180, 210, 255, al_ // 3))
    u_h = cam_u(tphys(min(T_END, ((int(round(t * FPS)) + 1) // 2) * 2 / FPS)))   # count changes only every 2nd frame: no ghost digits at 30 fps
    if 'LEVELS' in CFG:
        cnt_ = max(0.0, LV_END[LV_I] - max(u_h, 0.0))
        if k_ == 'end': cnt_ = max(0.0, NR - cam_u(E_T)) * max(0.0, 1 - (t - E_T) / 0.45)
    elif CFG.get('count_rings'):
        cnt_ = max(0.0, NR - max(u_h, 0.0))
        if k_ == 'end': cnt_ = max(0.0, NR - cam_u(E_T)) * max(0.0, 1 - (t - E_T) / 0.45)
    else:
        cnt_ = START_COUNT * max(0.0, NR - max(u_h, 0.0)) / NR
        if k_ == 'end': cnt_ = START_COUNT * max(0.0, NR - cam_u(E_T)) / NR * max(0.0, 1 - (t - E_T) / 0.45)
    c = int(math.floor(cnt_ + 0.5))
    fs_ = int(CFG.get('font', 104) * (1 + 0.1 * ke * oa + 0.05 * bp + 0.14 * dp)); fnt = font(fs_)
    txt = f'{c:,}'.replace(',', '.'); bb = sd.textbbox((0, 0), txt, font=fnt)
    tx, ty = CX - (bb[2] - bb[0]) / 2 - bb[0], CY - (bb[3] - bb[1]) / 2 - bb[1]
    cd_ = [c_ for c_ in COUNTDOWN if c_[0] <= t < c_[2]]
    if cd_:
        tb_, n_, un_ = cd_[-1]; age_ = t - tb_
        step_ = sum(1 for d_ in COUNTDOWN if d_[2] == un_ and d_[0] < tb_)
        fsz = int(330 * (0.74 + 0.13 * step_) * (1 + 0.45 * math.exp(-age_ / 0.07)))
        f2 = font(fsz); bb2 = sd.textbbox((0, 0), n_, font=f2)
        tx2, ty2 = CX - (bb2[2] - bb2[0]) / 2 - bb2[0], CY - (bb2[3] - bb2[1]) / 2 - bb2[1]
        sd.text((tx2, ty2), n_, font=f2, fill=(255, 255, 255, 250))
        gd.text((tx2 / HS, ty2 / HS), n_, font=font(fsz // HS), fill=hsv(ball_hue(t)) + (200,))
        gring(rc * (1 + 0.25 * min(1, age_ / 0.3)), (255, 255, 255, int(200 * math.exp(-age_ / 0.15))), 18)
    else:
        sd.text((tx, ty), txt, font=fnt, fill=(255, 255, 255, 240))
        gd.text((tx / HS, ty / HS), txt, font=font(fs_ // HS), fill=(255, 255, 255, 90))
    lage = t - LV_T
    if 'LEVELS' in CFG and (k_ != 'end' or t < E_T + 0.3):
        btxt = 'FINAL LEVEL' if (len(LEVELS) > 1 and LV_I == len(LEVELS) - 1) else f'LEVEL {LV_I + 1}'
        big = 1.0 if lage < 0.9 else math.exp(-(lage - 0.9) / 0.3)
        bsz = 2 * int((54 + 40 * big + 44 * math.exp(-lage / 0.08)) / 2); bf_ = font(bsz)
        bb3 = sd.textbbox((0, 0), btxt, font=bf_)
        bx3 = CX - (bb3[2] - bb3[0]) / 2 - bb3[0]; by3 = CY - RS - 170 - (bb3[3] - bb3[1]) / 2 - bb3[1]
        al3 = int((125 + 130 * big) * (max(0.0, 1 - (t - E_T) / 0.3) if k_ == 'end' else 1.0))
        gd.text((bx3 / HS, by3 / HS), btxt, font=font(bsz // HS), fill=hsv(ball_hue(t)) + (min(255, al3),))
        sd.text((bx3, by3), btxt, font=bf_, fill=(255, 255, 255, al3))
    if not (k_ == 'end' and t > E_T + 0.05):
        zb = BN * RS * CFG.get('ball_draw', 1.0)
        NTR_ = 80 if in_hold(tp) else 30
        for j in range(NTR_, 0, -1):
            tj = tp - j * 0.006
            if tj < 0: continue
            f = 1 - j / (NTR_ + 1); x, y = S_(*gpos(tj), scale_at(tj)); rr = zb * (0.3 + 0.7 * f)
            sd.ellipse([x - rr, y - rr, x + rr, y + rr], fill=BH(ball_hue(tj) + j * 0.03) + (int(180 * f * f),))
        x, y = S_(*gpos(tp)); col = BH(ball_hue(t))
        gcirc(x, y, zb * (2.6 + 1.6 * be), col + (240,))
        if CFG.get('liquid'):
            x2, y2 = S_(*gpos(tp - 0.006)); vx_, vy_ = (x - x2) / 0.006, (y - y2) / 0.006; spd = math.hypot(vx_, vy_)
            st_ = 1 + min(0.5, spd / 6000); an_ = math.atan2(vy_, vx_) if spd > 1 else 0.0
            nbq = int(np.searchsorted(BOUNCE_T, tp, side='right'))
            if nbq > 0 and tp - BOUNCE_T[nbq - 1] < 0.16:
                ag_ = tp - BOUNCE_T[nbq - 1]; st_ = 1 - 0.36 * math.exp(-ag_ / 0.035) * math.cos(ag_ * 55); an_ = math.atan2(y - CY, x - CX)
            ca_, sa_ = math.cos(an_), math.sin(an_); A_, B_ = zb * st_, zb / st_
            sd.polygon([(x + A_ * math.cos(p_) * ca_ - B_ * math.sin(p_) * sa_, y + A_ * math.cos(p_) * sa_ + B_ * math.sin(p_) * ca_) for p_ in np.linspace(0, 2 * math.pi, 22, endpoint=False)], fill=col + (255,))
            sd.ellipse([x - zb * .62, y - zb * .62, x - zb * .02, y - zb * .02], fill=(255, 255, 255, 235))
        else:
            sd.ellipse([x - zb, y - zb, x + zb, y + zb], fill=col + (255,))
            sd.ellipse([x - zb * .5, y - zb * .5, x + zb * .5, y + zb * .5], fill=(255, 255, 255, 240))
    MBT_ = max([x_ for x_ in CFG.get('MULTIBALL_AT', [BEST]) if x_ <= tp + 1e-9], default=BEST)
    mage = tp - MBT_
    if CFG['multiball'] and 0 <= mage < 1.8:
        bx0, by0 = S_(*gpos(MBT_), scale_at(MBT_)); g0 = math.atan2(by0 - CY, bx0 - CX)
        for j in range(12):
            gj = g0 + (j - 5.5) * 0.19; curl = (j - 5.5) * 0.05
            life = max(0.0, 1 - mage / 1.8)
            for kk in range(14, -1, -1):
                ag = max(0.0, mage - kk * 0.012)
                d = 1100 * (1 - math.exp(-ag / 0.55)); gg = gj + curl * ag * 3
                x, y = bx0 + d * math.cos(gg), by0 + d * math.sin(gg)
                rr = (9 if kk == 0 else 9 * (1 - kk / 16)) * (0.5 + 0.5 * life)
                col = BH(j / 12 + mage * 0.3)
                if kk == 0:
                    gcirc(x, y, rr * 3, col + (int(230 * life),)); sd.ellipse([x - rr, y - rr, x + rr, y + rr], fill=(255, 255, 255, int(255 * life)))
                else:
                    sd.ellipse([x - rr, y - rr, x + rr, y + rr], fill=col + (int(150 * life * (1 - kk / 15)),))
    gl = glow.filter(ImageFilter.GaussianBlur(9)).resize((W, H), Image.BILINEAR)
    base.alpha_composite(gl); base.alpha_composite(gl); base.alpha_composite(sharp)
    base = post_fx(base.convert('RGB'), t, dp, S_(*gpos(tp)))
    sx, sy = shake(t)
    if sx or sy:
        o_ = Image.new('RGB', (W, H), (0, 0, 0)); o_.paste(base, (sx, sy)); base = o_
    return base

def make_audio():
    import soundfile as sf
    from scipy.signal import butter, sosfilt, fftconvolve
    x, sr = sf.read('song.wav'); x = x[:int(T_END * sr)]
    if x.ndim == 1: x = np.stack([x, x], 1)
    lp = sosfilt(butter(2, 850, 'low', fs=sr, output='sos'), x, axis=0)
    n = int(1.4 * sr); tq = np.arange(n) / sr; r = np.random.default_rng(3); ir = np.zeros((n, 2))
    for c in range(2):
        ir[:, c] = r.normal(0, 1, n) * np.exp(-tq / 0.33)
        for d in [0.011, 0.019, 0.027, 0.041, 0.06]: ir[int((d + 0.002 * c) * sr), c] += r.uniform(2, 4)
    ir = sosfilt(butter(2, 2600, 'low', fs=sr, output='sos'), ir, axis=0); ir /= np.sqrt((ir ** 2).sum(0))
    rev = np.stack([fftconvolve(lp[:, c], ir[:, c])[:len(lp)] for c in range(2)], 1)
    wet = 0.75 * lp + 0.42 * rev
    wet *= np.sqrt((x ** 2).mean() / ((wet ** 2).mean() + 1e-12)) * 0.95
    ta = np.arange(len(x)) / sr
    openv = np.zeros(len(x))
    for t0, n_, te in STREAKS:
        hold = te + 0.10 + 0.0015 * n_
        o = np.where(ta < t0 - 0.015, 0, np.where(ta < hold, np.clip((ta - (t0 - 0.015)) / 0.03, 0, 1), np.exp(-(ta - hold) / 0.22)))
        if is_crk(t0): o = o * CFG.get('crack_open', 0.35)
        openv = np.maximum(openv, o)
    openv[ta >= E_T - 0.015] = 1.0
    if HOOK is not None: openv[ta < HOOK + 0.05] = 1.0
    m = 1 - openv
    y = x * (1 - m[:, None]) + wet * m[:, None]
    if CFG.get('duck'):
        for a_ in ZD_:
            mm = (ta >= a_ - 0.3) & (ta < a_)
            y[mm] *= (1 - CFG['duck'] * ((ta[mm] - (a_ - 0.3)) / 0.3) ** 2)[:, None]
    for a_, w_ in CFG.get('TAPESTOP', []):
        i0, i1 = int((a_ - w_) * sr), int(a_ * sr); tau_ = np.arange(i1 - i0) / sr; rate = np.clip(1 - tau_ / w_, 0, 1) ** 1.3
        pos = i0 + np.cumsum(rate); src = y.copy()
        for c in range(2): y[i0:i1, c] = np.interp(pos, np.arange(len(src)), src[:, c]) * np.clip(rate * 3, 0, 1)
    for a_, s0_, segs in CFG.get('STUTTER', []):
        src = y.copy(); i = int((a_ - sum(segs)) * sr); L0 = int(s0_ * sr)
        for L_ in segs:
            nn = int(L_ * sr); f_ = max(2, min(80, nn // 4)); env_ = np.ones(nn); env_[:f_] = np.linspace(0, 1, f_); env_[-f_:] = np.linspace(1, 0, f_)
            y[i:i + nn] = src[L0:L0 + nn] * env_[:, None] * 1.1; i += nn
    for a_, w_ in CFG.get('REVERSE', []):
        i0, nn = int((a_ - w_) * sr), int(w_ * sr); src = y.copy()
        rv = src[int(a_ * sr):int(a_ * sr) + nn][::-1].copy(); env_ = np.linspace(0, 1, nn) ** 2
        y[i0:i0 + nn] = src[i0:i0 + nn] * (1 - 0.7 * env_[:, None]) + rv * 0.9 * env_[:, None]
    rs_ = np.random.default_rng(11)
    def addp(sig, t0, g=1.0, pan=0.0):
        i0 = int(t0 * sr)
        if i0 < 0: sig = sig[-i0:]; i0 = 0
        n_ = min(len(sig), len(y) - i0)
        if n_ > 0:
            th_ = (max(-1.0, min(1.0, pan)) + 1) * math.pi / 4
            y[i0:i0 + n_, 0] += g * 1.414 * math.cos(th_) * sig[:n_]; y[i0:i0 + n_, 1] += g * 1.414 * math.sin(th_) * sig[:n_]
    def panx(t_):
        gx_, gy_ = gpos(t_); return 0.75 * gx_ / max(1e-6, math.hypot(gx_, gy_))
    def add(sig, t0, g):
        i0 = int(t0 * sr)
        if i0 < 0: sig = sig[-i0:]; i0 = 0
        n_ = min(len(sig), len(y) - i0)
        if n_ > 0: y[i0:i0 + n_] += g * sig[:n_, None]
    # impact: sub thump + short click, right on the beat of each break-out
    ti = np.arange(int(0.45 * sr)) / sr
    thump = np.sin(2 * np.pi * np.cumsum(45 + 90 * np.exp(-ti / 0.05)) / sr) * np.exp(-ti / 0.12)
    click = sosfilt(butter(2, [1800, 7000], 'band', fs=sr, output='sos'), rs_.normal(0, 1, len(ti))) * np.exp(-ti / 0.012)
    imp = thump * 0.9 + click * 0.35
    tc_ = np.arange(int(0.3 * sr)) / sr
    crs = sosfilt(butter(2, 3200, 'high', fs=sr, output='sos'), rs_.normal(0, 1, len(tc_))) * np.exp(-tc_ / 0.016)
    crs = crs / (np.abs(crs).max() + 1e-9) + 0.45 * np.sin(2 * np.pi * 2300 * tc_) * np.exp(-tc_ / 0.035) + 0.9 * np.sin(2 * np.pi * np.cumsum(55 + 160 * np.exp(-tc_ / 0.02)) / sr) * np.exp(-tc_ / 0.07)
    crs /= np.abs(crs).max()
    for t0, n_, te in STREAKS:
        big = any(abs(t0 - a_) < 0.02 for a_ in OUT_STARTS)
        if is_crk(t0): addp(crs, t0, pan=panx(t0), g=CFG['sfx'] * 0.13); continue
        addp(imp, t0, pan=panx(t0), g=CFG['sfx'] * (0.20 if big else 0.06 + 0.0006 * min(n_, 60)))
    tb_ = np.arange(int(1.2 * sr)) / sr
    sub = np.sin(2 * np.pi * np.cumsum(38 + 120 * np.exp(-tb_ / 0.05)) / sr) * np.exp(-tb_ / 0.35)
    crack = sosfilt(butter(2, 2500, 'high', fs=sr, output='sos'), rs_.normal(0, 1, len(tb_))) * np.exp(-tb_ / 0.03)
    tail = fftconvolve(crack, rs_.normal(0, 1, int(0.8 * sr)) * np.exp(-np.arange(int(0.8 * sr)) / sr / 0.25))[:len(tb_)]
    tail = tail / (np.abs(tail).max() + 1e-9)
    boom = 0.95 * sub + 0.35 * crack / (np.abs(crack).max() + 1e-9) + 0.12 * tail
    for a_ in OUT_STARTS + [E_T]:
        best_ = abs(a_ - BEST) < 0.02
        add(boom, a_, CFG['sfx'] * (0.30 if best_ else 0.20))
        dur = 1.6 if best_ else 0.8
        tr2 = np.arange(int(dur * sr)) / sr
        sw = sosfilt(butter(2, 2500, 'high', fs=sr, output='sos'), rs_.normal(0, 1, len(tr2))) * np.exp(-tr2 / (0.5 if best_ else 0.3))
        sw = sw[::-1] / (np.abs(sw).max() + 1e-9)
        add(sw, a_ - dur, CFG['sfx'] * (0.10 if best_ else 0.06))
    if CFG.get('leaves'):
        tw = np.arange(int(1.1 * sr)) / sr
        wn = sosfilt(butter(2, [250, 3500], 'band', fs=sr, output='sos'), rs_.normal(0, 1, len(tw)))
        wn *= np.sin(np.pi * np.clip(tw / 1.1, 0, 1)) ** 1.5
        add(wn / (np.abs(wn).max() + 1e-9), BEST, 0.10 * CFG['sfx'])
    tk_ = np.arange(int(0.12 * sr)) / sr
    for i_, c_ in enumerate(COUNTDOWN):
        tb_ = c_[0]; st_ = sum(1 for d_ in COUNTDOWN if d_[2] == c_[2] and d_[0] < tb_)
        tn_k = CFG.get('tick_notes'); last_k = not any(d_[2] == c_[2] and d_[0] > tb_ for d_ in COUNTDOWN)
        fq_ = (tn_k[-1] if last_k else tn_k[min(st_, len(tn_k) - 2)]) if tn_k else 1750 if not any(d_[2] == c_[2] and d_[0] > tb_ for d_ in COUNTDOWN) else 1150 + 200 * st_
        add(np.sin(2 * np.pi * fq_ * tk_) * np.exp(-tk_ / 0.03), tb_, CFG['sfx'] * 0.10)
    for j_ in range(1, len(LEVELS)):
        tn_ = np.arange(int(0.6 * sr)) / sr
        nz_ = sosfilt(butter(2, 2800, 'high', fs=sr, output='sos'), rs_.normal(0, 1, len(tn_))) * np.exp(-tn_ / 0.12)
        pg_ = np.zeros_like(tn_)
        for kk in range(14):
            i0 = int(rs_.uniform(0, 0.28) * sr); tt_ = tn_[:len(tn_) - i0]
            pg_[i0:] += np.sin(2 * np.pi * rs_.uniform(3500, 9000) * tt_) * np.exp(-tt_ / rs_.uniform(0.02, 0.07)) * rs_.uniform(0.3, 1.0)
        add(nz_ / (np.abs(nz_).max() + 1e-9) + 0.6 * pg_ / (np.abs(pg_).max() + 1e-9), LEVELS[j_][0], CFG['sfx'] * 0.09)
    # riser (filtered noise sweeping up) into each drop, ends exactly on the drop
    for a_ in OUT_STARTS:
        dur = min(1.2, a_ - 0.05)
        if dur < 0.3: continue
        tr_ = np.arange(int(dur * sr)) / sr; nz = rs_.normal(0, 1, len(tr_))
        out_ = np.zeros_like(nz); segs = 24
        for j in range(segs):
            sl = slice(j * len(nz) // segs, (j + 1) * len(nz) // segs)
            fc = 400 * (12000 / 400) ** (j / segs)
            out_[sl] = sosfilt(butter(2, min(fc, sr / 2 - 100), 'low', fs=sr, output='sos'), nz)[sl]
        out_ *= (tr_ / dur) ** 2.2
        add(out_ / (np.abs(out_).max() + 1e-9), a_ - dur, CFG['sfx'] * 0.05)
    y *= np.clip((T_END - ta) / 0.6, 0, 1)[:, None]; y /= max(1.0, np.abs(y).max() / 0.98)
    if CFG.get('notes'):   # every bounce plays a note of the song's key: high on top, low at the bottom
        NOTES = CFG['notes']; tnn = np.arange(int(0.9 * sr)) / sr
        for tb in BOUNCE_T:
            if tb > E_T: continue
            gx_, gy_ = gpos(tb); rr_ = max(1e-6, math.hypot(gx_, gy_)); fq = NOTES[int(round((1 - gy_ / rr_) / 2 * (len(NOTES) - 1)))]
            bell = (np.sin(2 * np.pi * fq * tnn) * np.exp(-tnn / 0.45) + 0.35 * np.sin(4 * np.pi * fq * tnn) * np.exp(-tnn / 0.22)
                    + 0.15 * np.sin(2 * np.pi * 3.01 * fq * tnn) * np.exp(-tnn / 0.12)) * np.clip(tnn / 0.003, 0, 1)
            addp(bell, tb, CFG['sfx'] * CFG.get('note_gain', 0.1), 0.75 * gx_ / rr_)
    for f_ in ('eq.npz', 'viz.npz'):
        if os.path.exists(f_): os.remove(f_)
    sf.write('audio_fx.wav', y, sr)

def render_part(kp, np_):
    import subprocess
    nf = int(T_END * FPS); lo, hi = nf * kp // np_, nf * (kp + 1) // np_
    p_ = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                           '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '27', '-pix_fmt', 'yuv420p', f'p21_{kp}.mp4'], stdin=subprocess.PIPE)
    for n in range(lo, hi): p_.stdin.write(frame(n / FPS).tobytes())
    p_.stdin.close(); p_.wait()

if __name__ == '__main__':
    if sys.argv[1] == 'info':
        print('rings', NR, 'passed', KF, 'streaks', len(STREAKS))
        print([(round(a_, 2), n_, round(te - a_, 2)) for a_, n_, te in STREAKS])
    elif sys.argv[1] == 'audio': make_audio()
    elif sys.argv[1] == 'preview':
        for t in [float(x) for x in sys.argv[2:]]: frame(t).resize((540, 960)).save(f'p21_{t:05.2f}.png')
    elif sys.argv[1] == 'part': render_part(int(sys.argv[2]), int(sys.argv[3]))
