#!/usr/bin/env python3
"""GROWTH DUEL (cubethat, neon-white).  Two tubes with the same barriers (hit points). Each side grows by its own rule
every level - x2, x3, +200, squared, factorial, Fibonacci, level^3 ... - and is shown either as ONE ball whose power
grows or as an ARMY of power-1 balls whose number grows (right side in a second neon colour). First one through the
finish wins. The race is computed, never random: one side leads clearly at the start, the other grows faster later -
usually it overtakes late and wins by a hair (sometimes the early leader just holds on). 30-40 s with the strongest
part of a song underneath.
   python duel.py OUT.mp4 [--seed N] [--song SONG] [--stills 5,20,30]"""
import os, math, random, argparse, subprocess
from collections import Counter
import numpy as np, cairocffi as cairo
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, FPS, SR = 1080, 1920, 30, 44100
G = 2600.0                                   # px/s^2
TOP, BOT, BW = 528, 1610, 455
BX = (58, 567)
FIN = BOT - 30                               # finish line (checker strip)
COLORS = {'pink': (1.0, 0.18, 0.53), 'cyan': (0.10, 0.88, 1.0), 'lime': (0.68, 1.0, 0.25), 'orange': (1.0, 0.55, 0.05),
          'violet': (0.64, 0.40, 1.0), 'red': (1.0, 0.24, 0.24)}
WHITE = (1.0, 1.0, 1.0)
SFX = os.path.join(HERE, 'sfx')
LOOP_SND = [d for d in (os.environ.get('LOOP_SOUNDS'), '/srv/ballbot2/sounds', os.path.join(HERE, 'multi', 'sounds')) if d]   # 24.12.: his library sounds


def loop_snd(name):
    """a sound effect from the letballout LOOP project (his own library, copied to the server), or None if it is not there"""
    return next((os.path.join(d, name + '.wav') for d in LOOP_SND if os.path.exists(os.path.join(d, name + '.wav'))), None)
ENDS = ['DID YOU GUESS RIGHT?', 'WHO DID YOU PICK?', 'WAS YOUR GUESS RIGHT?', 'COMMENT IF YOU CALLED IT']

# growth rules: (rule, start values, parameters, weight)
RULESPACE = [('mul', (1, 2, 5, 10, 50, 100, 200, 500), (2, 3, 4, 5, 10), 4.0), ('add', (1, 10, 100, 1000), (5, 10, 50, 100, 150, 200, 500, 1000), 3.0),
             ('sq', (2, 3), (2,), 1.6), ('fact', (1, 2), (0,), 1.1), ('fib', (1, 2, 10), (0,), 1.1), ('pow', (1, 10, 100), (2, 3), 1.2)]


def fmt(n):
    n = int(round(n))
    if n >= 10 ** 7:
        for d, s in ((10 ** 12, 'T'), (10 ** 9, 'B'), (10 ** 6, 'M')):
            if n >= d:
                v = n / d; return (f'{v:.1f}'.rstrip('0').rstrip('.') if v < 100 else f'{v:.0f}') + s
    return f'{n:,}'


def nice(v):
    v = int(round(v))
    if v < 100: return max(1, v)
    d = 10 ** (len(str(v)) - 3); return int(round(v / d) * d)


def bisect(f, lo, hi, it=36):
    flo = f(lo) > 0
    for _ in range(it):
        mid = (lo + hi) / 2
        if (f(mid) > 0) == flo: lo = mid
        else: hi = mid
    return (lo + hi) / 2


def values(rl, L):
    rule, v0, p = rl; out = []
    for k in range(L):
        if rule == 'mul': v = v0 * p ** k
        elif rule == 'add': v = v0 + p * k
        elif rule == 'pow': v = v0 * (k + 1) ** p
        elif rule == 'sq': v = v0 if k == 0 else out[-1] ** 2
        elif rule == 'fact': v = v0 if k == 0 else out[-1] * (k + 1)
        else: v = v0 if k < 2 else out[-1] + out[-2]                       # fib
        out.append(int(v))
    return out


def short(rl):
    rule, v0, p = rl
    return {'mul': f'×{p}', 'add': f'+{p:,}', 'sq': 'SQUARED', 'fact': 'FACTORIAL', 'fib': 'FIBONACCI', 'pow': 'LEVEL²' if p == 2 else 'LEVEL³'}[rule]


def label(rl):
    rule, v0, p = rl
    return {'mul': f'×{p} PER LEVEL', 'add': f'+{p:,} PER LEVEL', 'sq': 'SQUARED EVERY LEVEL', 'fact': '×2, ×3, ×4 … PER LEVEL',
            'fib': 'ADD THE LAST TWO', 'pow': ('LEVEL²' if p == 2 else 'LEVEL³') + (f' × {v0:,}' if v0 > 1 else '')}[rule]


# hand-picked classics (early leader, surger, levels) - used in about a third of the videos
CURATED = [(('mul', 10, 2), ('sq', 2, 2), 4), (('mul', 20, 2), ('sq', 3, 2), 4), (('mul', 200, 2), ('sq', 15, 2), 3), (('add', 10, 10), ('sq', 2, 2), 4),
           (('mul', 50, 3), ('sq', 3, 2), 4),
           (('add', 1, 100), ('mul', 1, 3), 8), (('add', 1, 200), ('mul', 1, 3), 8), (('add', 1, 150), ('mul', 1, 4), 7),
           (('add', 1000, 1000), ('mul', 1, 3), 10), (('mul', 1000, 2), ('fact', 1, 0), 10), (('mul', 10, 3), ('fact', 1, 0), 8),
           (('pow', 100, 2), ('mul', 1, 3), 10), (('mul', 50, 2), ('mul', 1, 4), 8)]


def pick(r):
    rule, v0s, ps, _ = r.choices(RULESPACE, weights=[x[3] for x in RULESPACE])[0]
    return (rule, r.choice(v0s), r.choice(ps))


def matchup(r, L, forced=None):
    """early leader E (clearly stronger at the start) vs surger S (clearly stronger at the end, from the 2nd half on)"""
    for _ in range(1 if forced else 400):
        E, S = forced or (pick(r), pick(r))
        if E == S or any(rl[0] == 'add' and rl[2] < rl[1] / 10 for rl in (E, S)): continue      # no "1000 +5" non-growth
        VE, VS = values(E, L), values(S, L)
        if max(VE + VS) > 10 ** 13: continue
        if any(b < a for a, b in zip(VE, VE[1:])) or any(b < a for a, b in zip(VS, VS[1:])): continue
        ratio = [s / e for s, e in zip(VS, VE)]
        if not 1.5 <= ratio[-1] <= (80 if 'sq' in (E[0], S[0]) else 40): continue
        cross = next(k for k in range(L) if ratio[k] > 1)
        if not L // 2 <= cross <= L - 1 or min(ratio[:cross]) > 0.25: continue
        if any(ratio[k] <= 1 for k in range(cross, L)): continue
        return E, S, VE, VS
    return None


def modes_for(vis, rules, V):
    """vis: 'ba' ball vs army, 'bb' ball vs ball, 'aa' army vs army -> modes per side or None if the values don't fit
    (an army has at most 1200 balls, and only rules that read naturally as a growing number of balls)"""
    can = [max(v) <= 1200 and rl[0] in ('add', 'mul', 'fib', 'pow') for rl, v in zip(rules, V)]
    if vis == 'bb': return ('ball', 'ball')
    if vis == 'aa': return ('swarm', 'swarm') if all(can) else None
    if not any(can): return None
    army = 0 if can[0] and (not can[1] or max(V[0]) >= max(V[1])) else 1
    return tuple('swarm' if i == army else 'ball' for i in (0, 1))


# ------------------------------------------------------------------ race (exact timelines for both sides)
class Race:
    def __init__(self, L, HP, ys, modes, V, sp):
        self.L, self.HP, self.ys, self.modes, self.V, self.sp = L, HP, ys, modes, V, sp
        self.segs, self.hits, self.brk, self.arr, self.rate, self.fin = [None, None], [None, None], [None, None], [None, None], [None, None], [0.0, 0.0]
        for i in (0, 1): (self._ball if modes[i] == 'ball' else self._swarm)(i)

    @staticmethod
    def fall(d, v0): return (-v0 + math.sqrt(v0 * v0 + 2 * G * max(d, 0.0))) / G

    def _ball(self, i):                                       # positions = bottom point of the ball
        L, ys, dtb = self.L, self.ys, self.sp[i]; y0 = TOP + 40
        t = self.fall(ys[0] - y0, 0.0); segs = [('fall', 0.0, t, y0, 0.0)]; hits = []; brk = []; vb = G * dtb / 2
        for k in range(L):
            P = self.V[i][k]; rem = self.HP[k]; j = 0
            while True:
                d = min(P, rem); rem -= d; hits.append((t, k, d, rem))
                if rem <= 0: break
                dt = dtb * (0.92 + 0.16 * ((j * 7919 + k * 104729 + i * 31) % 97) / 97.0); j += 1
                segs.append(('bounce', t, t + dt, ys[k], dt)); t += dt
            brk.append(t); tgt = ys[k + 1] if k + 1 < L else FIN
            tf = self.fall(tgt - ys[k], vb); segs.append(('fall', t, t + tf, ys[k], vb)); t += tf
        self.segs[i], self.hits[i], self.brk[i], self.fin[i] = segs, hits, brk, t

    def _swarm(self, i):
        L, ys = self.L, self.ys; t = self.fall(ys[0] - (TOP + 40), 0.0); arr, brk, rate = [], [], []
        for k in range(L):
            R = self.V[i][k] / self.sp[i]; arr.append(t); rate.append(R); t += self.HP[k] / R; brk.append(t)
            t += math.sqrt(2 * ((ys[k + 1] if k + 1 < L else FIN) - ys[k]) / G)
        self.arr[i], self.brk[i], self.rate[i], self.fin[i] = arr, brk, rate, t

    def state(self, i, t):
        k = sum(1 for b in self.brk[i] if t >= b)
        if k >= self.L: return self.L, 0
        if self.modes[i] == 'ball':
            rem = self.HP[k]
            for (ht, hk, d, r) in self.hits[i]:
                if ht > t: break
                if hk == k: rem = r
            return k, rem
        if t < self.arr[i][k]: return k, self.HP[k]
        return k, max(1, int(math.ceil(self.HP[k] - self.rate[i][k] * (t - self.arr[i][k]))))

    def remaining(self, i, t):
        """levels still to go (fractional); negative once through the last barrier"""
        k, rem = self.state(i, t)
        if k >= self.L: return -1.0 if t >= self.fin[i] else -0.5
        return (self.L - 1 - k) + rem / self.HP[k]

    def ball_y(self, i, t):
        if t >= self.fin[i]: return FIN
        for kind, t0, t1, y0, p in self.segs[i]:
            if t0 <= t < t1:
                s = t - t0
                return y0 + p * s + 0.5 * G * s * s if kind == 'fall' else y0 - (G * p / 2 * s - 0.5 * G * s * s)
        return FIN


def plan(seed, target=36.0):
    r = random.Random(seed * 7919 + 3); surger_wins = r.random() < 0.75; best = None
    vis = r.choices(['ba', 'bb', 'aa'], weights=[0.4, 0.3, 0.3])[0]                 # look fixed per video for variety
    cur = r.choice(CURATED) if r.random() < 0.35 else None
    for attempt in range(220):
        if best is not None and attempt >= (125 if cur else 70): break
        if cur and attempt < 120: E0, S0, L = cur; m = matchup(r, L, (E0, S0))
        else: L = r.choice([5, 6, 6, 7, 7, 8, 8, 9, 10]); m = matchup(r, L)
        if not m: continue
        E, S, VE, VS = m; eL = r.random() < 0.5                              # early leader on the left?
        rules, V = ((E, S), (VE, VS)) if eL else ((S, E), (VS, VE))
        modes = modes_for(vis if attempt < 150 else r.choice(['ba', 'bb', 'aa']), rules, V)
        if not modes and cur: modes = modes_for('ba', rules, V) or modes_for('bb', rules, V)   # a classic keeps its look possible
        if not modes: continue
        iE, iS = (0, 1) if eL else (1, 0); w, l = (iS, iE) if surger_wins else (iE, iS)
        h0 = r.uniform(1.6, 3.4); h1 = h0 * r.uniform(2.0, 4.5); pw = r.uniform(0.8, 1.4); al = r.uniform(0.25, 0.75); HP = []
        for k in range(L):                                    # barrier = hits x a mix of both sides' values (al: weight of the early leader)
            v = max(2, nice((h0 + (h1 - h0) * (k / (L - 1)) ** pw) * math.exp(al * math.log(V[iE][k]) + (1 - al) * math.log(V[iS][k]))))
            if HP and v <= HP[-1]: v = nice(HP[-1] * 1.3)
            HP.append(v)
        first = TOP + 0.15 * (BOT - TOP); Sp = (FIN - 90 - first) / (L - 1); ys = [first + k * Sp for k in range(L)]
        ft = r.uniform(0.08, 0.3)
        rng_sp = lambda i: (0.1, 3.0) if modes[i] == 'ball' else (0.002, 80.0)
        def mk(spw, spl):
            sp = [0.0, 0.0]; sp[w], sp[l] = spw, spl; return Race(L, HP, ys, modes, V, sp)
        spw = bisect(lambda x: mk(x, 1.0).fin[w] - target, *rng_sp(w))
        def gap(x): rc = mk(spw, x); return rc.remaining(l, rc.fin[w]) - ft
        rc = mk(spw, bisect(gap, *rng_sp(l)))
        if rc.fin[w] >= rc.fin[l] or abs(rc.fin[w] - target) > 0.6: continue
        lo = rc.remaining(l, rc.fin[w])
        if not 0.03 <= lo <= 0.6: continue
        ok = True
        for i in (0, 1):
            if modes[i] == 'ball': ok &= 0.34 <= rc.sp[i] <= 1.1 and max(Counter(h[1] for h in rc.hits[i]).values()) <= 45
            else: ok &= 0.02 <= rc.sp[i] <= 4.0
        if not ok: continue
        win_t = rc.fin[w]; ts = np.arange(0.8, win_t, 0.25)
        leadE = [rc.remaining(iE, t) < rc.remaining(iS, t) for t in ts]
        if not leadE[int(len(ts) * 0.3)]: continue                            # the early leader really leads early
        ch = [ts[i] for i in range(1, len(leadE)) if leadE[i] != leadE[i - 1]]
        if surger_wins:
            if not ch or ch[-1] / win_t < 0.5: continue
            sc = 3 - 6 * abs(ch[-1] / win_t - 0.8)                            # overtaking late = more suspense
        else: sc = 1.0
        sc -= 2 * abs(lo - 0.18) + sum(2 * abs(rc.sp[i] - 0.55) for i in (0, 1) if modes[i] == 'ball')
        if best is None or sc > best[0]:
            best = (sc, dict(race=rc, L=L, rules=rules, V=V, modes=modes, HP=HP, w=w, early=iE))
    if best is None: raise RuntimeError('kein gutes Rennen gefunden')
    P = best[1]; P['color'] = r.choice(list(COLORS)); a, b = short(P['rules'][0]), short(P['rules'][1])
    hooks = [f'{a} vs {b} - WHO WINS?', f'{a} vs {b} - WHO WINS?', 'WHO REACHES THE BOTTOM FIRST?', 'GUESS THE WINNER BEFORE THE END',
             'WHICH ONE GROWS FASTER?', 'WHICH ONE WOULD YOU PICK?']
    if P['w'] != P['early']: hooks.append('THE START LIES - WATCH TILL THE END')
    P['hook'] = r.choice(hooks); P['end'] = r.choice(ENDS)
    return P


# ------------------------------------------------------------------ drawing helpers
def text(ctx, s, x, y, size, rgba, bold=True, fam='Inter Display', outline=0, spacing=0):
    ctx.select_font_face(fam, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(size)
    if spacing:
        ws = [ctx.text_extents(ch)[4] for ch in s]; cx = x - (sum(ws) + spacing * (len(s) - 1)) / 2
        for ch, w_ in zip(s, ws):
            ctx.move_to(cx, y); ctx.set_source_rgba(*rgba); ctx.show_text(ch); cx += w_ + spacing
        return
    e = ctx.text_extents(s); ctx.move_to(x - e[4] / 2, y)
    if outline:
        ctx.text_path(s); ctx.set_line_join(cairo.LINE_JOIN_ROUND); ctx.set_line_width(outline)
        ctx.set_source_rgba(0.02, 0.02, 0.03, rgba[3]); ctx.stroke_preserve(); ctx.set_source_rgba(*rgba); ctx.fill(); return
    ctx.set_source_rgba(*rgba); ctx.show_text(s)


def fitw(ctx, s, maxw, fs, fam='Inter Display', bold=True):
    ctx.select_font_face(fam, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL); ctx.set_font_size(fs)
    while ctx.text_extents(s)[4] > maxw and fs > 14: fs -= 2; ctx.set_font_size(fs)
    return fs


def rrect(ctx, x, y, w, h, r):
    ctx.new_path(); ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0); ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi); ctx.arc(x + r, y + r, r, math.pi, 1.5 * math.pi); ctx.close_path()


def sprite(r, col):
    s = int(math.ceil(r * 2 + 4)); sf = cairo.ImageSurface(cairo.FORMAT_ARGB32, s, s); c = cairo.Context(sf); cx = s / 2
    g = cairo.RadialGradient(cx - r * 0.35, cx - r * 0.35, r * 0.1, cx, cx, r)
    g.add_color_stop_rgb(0, *[min(1, x * 0.6 + 0.45) for x in col]); g.add_color_stop_rgb(1, *[x * 0.75 for x in col])
    c.arc(cx, cx, r, 0, 2 * math.pi); c.set_source(g); c.fill_preserve()
    c.set_line_width(max(1, r * 0.18)); c.set_source_rgba(*[x * 0.4 for x in col], 0.9); c.stroke()
    return sf, s / 2


# ------------------------------------------------------------------ audio
def load_wav(path):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-'], capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.float32).reshape(-1, 2)


def pitch(x, semis):
    f = 2 ** (semis / 12); idx = np.arange(0, len(x) - 1, f)
    return np.stack([np.interp(idx, np.arange(len(x)), x[:, c]) for c in (0, 1)], 1).astype(np.float32)


def mix(P, dur, out, song=None):
    rc = P['race']; L = rc.L; n = int(dur * SR); y = np.zeros((n, 2), np.float32); cache = {}; rnd = np.random.default_rng(7)
    def put(f, t, g, st=0.0, pan=0.0):
        key = (f, st)
        if not f: return
        if key not in cache: cache[key] = pitch(load_wav(f if os.path.isabs(f) else os.path.join(SFX, f)), st)
        x = cache[key]; i = int(t * SR); j = min(n, i + len(x))
        if 0 <= i < n: y[i:j, 0] += x[:j - i, 0] * g * (1 - pan); y[i:j, 1] += x[:j - i, 1] * g * (1 + pan)
    win_t = rc.fin[P['w']]; tt = np.arange(300) / SR
    click = ((np.sin(2 * np.pi * 1700 * tt) + 0.4 * np.sin(2 * np.pi * 3400 * tt)) * np.exp(-tt / 0.0016)).astype(np.float32)
    from scipy.signal import fftconvolve
    for i in (0, 1):
        pan = -0.4 if i == 0 else 0.4
        if rc.modes[i] == 'ball':                                  # one ball: deeper, heavier thump every level
            for (t, k, d, rem) in rc.hits[i]:
                if t > win_t + 1e-6: break
                put(f'impact/impactPunch_heavy_00{k % 5}.ogg', t, 0.28 + 0.04 * min(k, 6), -1.5 * min(k, 6), pan=pan)
        else:                                                      # army: soft "rain" of tiny ticks, density = hit rate
            imp = np.zeros(n, np.float32)
            for k in range(L):
                t0, t1 = rc.arr[i][k], min(rc.brk[i][k], win_t)
                if t1 <= t0: continue
                rate = rc.rate[i][k]; cnt = rnd.poisson(min(rate, 400.0) * (t1 - t0))
                pos = (rnd.uniform(t0, t1, cnt) * SR).astype(int); pos = pos[pos < n]
                np.add.at(imp, pos, (rnd.uniform(0.3, 1.0, len(pos)) * 0.15 * max(rate, 1.0) ** -0.35).astype(np.float32))
            rain = fftconvolve(imp, click)[:n].astype(np.float32); y[:, 0] += rain * (1 - pan); y[:, 1] += rain * (1 + pan)
        for k, t in enumerate(rc.brk[i]):                          # barrier breaks
            if t > win_t + 1e-6: break
            put(f'impact/impactGlass_heavy_00{k % 5}.ogg', t, 0.45, 0, pan); put('fm/boom-hit-soft.flac', t, 0.3 + 0.05 * k, 0, pan)
            put('fm/shimmer-short-bright.flac', t + 0.05, 0.22, min(k, 6), pan)
            put(loop_snd('kalimba_hoch_02'), t + 0.02, 0.22, [0, 2, 4, 7, 9, 12, 14, 16][min(k, 7)], pan)   # LOOP sounds: a climbing note + a snap per barrier
            put(loop_snd('snap_05'), t, 0.18, min(k, 6), pan)
    for f, g in (('fm/boom-drop-strong.flac', 1.0), ('fm/celebration-confetti.flac', 0.8), ('fm/celebration-applause-small.flac', 0.6),
                 ('fm/shimmer-long-sparkle.flac', 0.5), (loop_snd('party_konfetti_05'), 0.45), (loop_snd('pops_mehrere_03'), 0.35)): put(f, win_t, g)
    put(loop_snd('luft_lang_02'), 0.0, 0.25)                         # the start: a soft whoosh
    ref = np.percentile(np.abs(y[:int(win_t * SR)]), 99.7) + 1e-9
    y = np.tanh(y / ref * 0.35).astype(np.float32)
    if song:                                                       # strongest part of the song, as quiet as in the approved test
        from battle import song_bed
        b = song_bed(song, n); b = b / (np.sqrt((b ** 2).mean()) + 1e-9) * 0.013; y = y + np.clip(b, -0.3, 0.3)
    y = y * (0.9 / (np.abs(y).max() + 1e-9))
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-i', '-', out], input=y.astype(np.float32).tobytes(), check=True)


# ------------------------------------------------------------------ render
def render(P, dur, audio, out, seed, stills=None):
    rc = P['race']; L = rc.L; ys = rc.ys; COL = COLORS[P['color']]; cols = (WHITE, COL)
    win = P['w']; win_t = rc.fin[win]; rng = np.random.default_rng(seed + 11)
    SW, BL = [None, None], [None, None]
    for i in (0, 1):
        if rc.modes[i] == 'swarm':           # army: every ball bounces on the active barrier with its own height; the cloud falls on a break
            V = rc.V[i]; Nmax = V[-1]; br = float(np.clip(math.sqrt((BW - 20) * 200 / (Nmax * 2.6)), 4.5, 9.0))
            hap = 25 + 215 * rng.uniform(0, 1, Nmax) ** 1.4; born = np.zeros(Nmax)
            for k in range(1, L): born[V[k - 1]:V[k]] = rc.brk[i][k - 1]
            SW[i] = dict(br=br, bx=BX[i] + 10 + br + rng.uniform(0, 1, Nmax) * (BW - 20 - 2 * br), Tb=2 * np.sqrt(2 * hap / G),
                         ph=rng.uniform(0, 1, Nmax), dl=rng.uniform(0, 0.1, Nmax), dr=rng.uniform(0, 6.3, Nmax), born=born,
                         spawn=TOP + 16 + rng.uniform(0, 90, Nmax), spr=sprite(br, cols[i]),
                         falls=[(0.0, rc.arr[i][0])] + [(rc.brk[i][k], rc.arr[i][k + 1]) for k in range(L - 1)] + [(rc.brk[i][-1], rc.fin[i])])
        else:
            BL[i] = dict(spr=[sprite(12 + 1.4 * min(k, 9), cols[i]) for k in range(L)], trail=[],
                         xf=(lambda t, x0=BX[i], ph=0.7 + 1.9 * i, q=0.37 + 0.11 * i: x0 + 26 + (BW - 52) * (0.5 + 0.5 * math.sin(t * 1.3 + ph) * math.cos(t * q))))
    parts, rings, dmg, breaks = [], [], [], []
    for i in (0, 1):
        if BL[i]:
            for (t, k, d, rem) in rc.hits[i]:
                if t > win_t + 1e-6: break
                x = BL[i]['xf'](t); xd = min(max(x, BX[i] + 70), BX[i] + BW - 70)
                parts += [(t, i, x, ys[k], rng.uniform(-240, 240), rng.uniform(-480, -120), rng.uniform(4, 7) + 0.4 * min(k, 8), 0.45) for _ in range(5 + min(k, 8))]
                rings.append((t, i, x, ys[k], 0.35, 50 + 10 * min(k, 8))); dmg.append((t, i, xd, ys[k] - 46 - 1.4 * k, f'-{fmt(d)}'))
        for k, t in enumerate(rc.brk[i]):
            if t > win_t + 1e-6: break
            breaks.append((t, i, k)); x0 = BX[i]
            parts += [(t, i, x0 + rng.uniform(12, BW - 12), ys[k], rng.uniform(-300, 300), rng.uniform(-650, -80), rng.uniform(5, 11), 0.9) for _ in range(46)]
            rings.append((t, i, x0 + BW / 2, ys[k], 0.5, 260))
    spark = [(rng.uniform(BX[win] + 10, BX[win] + BW - 10), rng.uniform(TOP, BOT), rng.uniform(-260, -60), rng.uniform(4, 10), rng.uniform(0, 1.2)) for _ in range(120)]
    base = np.zeros((H, W, 3), np.uint8); base[:] = (9, 7, 7)
    yy, xx = np.mgrid[0:H, 0:W]; vg = np.clip(1.0 - (((xx - W / 2) / W) ** 2 + ((yy - H * 0.55) / H) ** 2) * 1.6, 0, 1)
    base = (base * (0.55 + 0.45 * vg[..., None])).astype(np.uint8)
    ff = None
    if not stills:
        ff = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgra', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                               '-i', audio, '-vf', 'setsar=1', '-c:v', 'libx264', '-preset', 'medium', '-crf', '16', '-pix_fmt', 'yuv420p', '-c:a', 'aac',
                               '-b:a', '192k', '-shortest', '-movflags', '+faststart', out], stdin=subprocess.PIPE)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); ctx = cairo.Context(surf)
    buf = np.ndarray((H, W, 4), np.uint8, surf.get_data())
    frames = [int(s * FPS) for s in stills] if stills else range(int(dur * FPS))
    for fi in frames:
        t = fi / FPS; tt = min(t, win_t); done = t >= win_t
        buf[:, :, :3] = base; buf[:, :, 3] = 255; surf.mark_dirty()
        shake = sum((3 + 1.6 * min(k, 8)) * (1 - (t - tb) / 0.25) for (tb, sd, k) in breaks if 0 <= t - tb < 0.25)
        if 0 <= t - win_t < 0.45: shake += 12 * (1 - (t - win_t) / 0.45)
        ctx.save()
        if shake: ctx.translate(shake * math.sin(t * 97) * 0.5, shake * math.cos(t * 83) * 0.5)
        r0_, r1_ = rc.remaining(0, tt), rc.remaining(1, tt); leader = None if abs(r0_ - r1_) < 1e-9 else (0 if r0_ < r1_ else 1)
        text(ctx, P['hook'], W / 2, 300, fitw(ctx, P['hook'], W - 90, 40), (1, 1, 1, 0.92), spacing=1)
        for side in (0, 1):
            x0 = BX[side]; cx = x0 + BW / 2; col = cols[side]; k, rem = rc.state(side, tt); kk = min(k, L - 1)
            is_w = done and side == win; lose = done and side != win; dim = 0.45 if lose else 1.0
            brk = rc.brk[side]; tc = brk[k - 1] if k >= 1 else -9                                 # ---- header
            pop = 1 + 0.35 * math.exp(-(tt - tc) * 7) if tt >= tc else 1.0
            lab = 'WINNER' if is_w else ('BALL POWER' if rc.modes[side] == 'ball' else 'NUMBER OF BALLS')
            text(ctx, lab, cx, 352, 34 if is_w else 25, (*(col if is_w else (0.78, 0.78, 0.8)), dim), spacing=2)
            big = fmt(rc.V[side][kk]); text(ctx, big, cx, 425, fitw(ctx, big, BW - 30, 70 * pop), (1, 1, 1, dim))
            text(ctx, 'FINISHED' if is_w else (f'LEVEL {kk + 1}/{L}' if k < L else 'FINAL DROP'), cx, 457, 21, (0.72, 0.72, 0.75, dim), spacing=1)
            rl = label(P['rules'][side]); text(ctx, rl, cx, 500, fitw(ctx, rl, BW - 20, 36), (*col, dim))
            rrect(ctx, x0, TOP, BW, BOT - TOP, 12); ctx.set_line_width(5); ctx.set_source_rgba(*col, 0.95 * dim); ctx.stroke()   # ---- tube
            if is_w:
                a_ = min(1, (t - win_t) / 0.6)
                g = cairo.LinearGradient(0, BOT, 0, TOP); g.add_color_stop_rgba(0, *col, 0.30 * a_)
                g.add_color_stop_rgba(0.5, *col, 0.08 * a_); g.add_color_stop_rgba(1, *col, 0.02 * a_)
                rrect(ctx, x0 + 3, TOP + 3, BW - 6, BOT - TOP - 6, 10); ctx.set_source(g); ctx.fill()
            sq = 15
            for i in range(int((BW - 10) // sq)):
                for j in range(2):
                    on = (i + j) % 2 == 0; ctx.rectangle(x0 + 5 + i * sq, FIN - 2 + j * sq, sq, sq)
                    ctx.set_source_rgba(*(col if on else (0.05, 0.05, 0.06)), (0.9 if on else 1) * dim); ctx.fill()
            for b in range(k, L):                                  # barriers still to break
                y = ys[b]; ctx.set_line_width(7 if b == k else 3); ctx.set_source_rgba(*col, (1.0 if b == k else 0.5) * dim)
                if b == k:
                    ctx.move_to(x0 + 8, y); ctx.line_to(x0 + BW - 8, y); ctx.stroke(); continue
                lb = fmt(rc.HP[b]); ctx.select_font_face('Inter Display', cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
                ctx.set_font_size(28); gap = ctx.text_extents(lb)[4] / 2 + 14
                ctx.move_to(x0 + 8, y); ctx.line_to(cx - gap, y); ctx.move_to(cx + gap, y); ctx.line_to(x0 + BW - 8, y); ctx.stroke()
                text(ctx, lb, cx, y + 10, 28, (*(col if side else (0.85, 0.85, 0.88)), 0.75 * dim))
            ctx.save(); rrect(ctx, x0 + 3, TOP + 3, BW - 6, BOT - TOP - 6, 10); ctx.clip()        # ---- inside the tube
            for (q0, sd, rx, ry, life, rad) in rings:
                age = t - q0
                if sd != side or not 0 <= age < life: continue
                f = age / life; ctx.new_path(); ctx.arc(rx, ry, 12 + rad * f ** 0.6, 0, 2 * math.pi)
                ctx.set_line_width(6 * (1 - f) + 1); ctx.set_source_rgba(*col, 0.85 * (1 - f)); ctx.stroke()
            for (q0, sd, px0, py0, vx, vy, sz, life) in parts:
                age = t - q0
                if sd != side or not 0 <= age < life: continue
                px = px0 + vx * age; py = py0 + vy * age + 900 * age * age
                ctx.rectangle(px - sz / 2, py - sz / 2, sz, sz); ctx.set_source_rgba(*col, 1 - age / life); ctx.fill()
            if SW[side]:
                S_ = SW[side]; V = rc.V[side]; arr = rc.arr[side]; br = S_['br']
                j = sum(1 for b in brk if tt >= b); n = V[min(j, L - 1)]
                if tt < arr[0]: basey = np.full(n, min(ys[0], TOP + 40 + 0.5 * G * tt * tt))
                elif j == 0: basey = np.full(n, ys[0])
                else:
                    tb = brk[j - 1]; dst = ys[j] if j < L else FIN
                    basey = np.full(n, dst) if (j < L and tt >= arr[j]) else np.minimum(dst, ys[j - 1] + 0.5 * G * np.maximum(0, tt - tb - S_['dl'][:n]) ** 2)
                te = t - sum(max(0.0, min(tt, b_) - a_) for a_, b_ in S_['falls'])        # bounce clock pauses while falling
                s_ = np.mod(te / S_['Tb'][:n] + S_['ph'][:n], 1.0) * S_['Tb'][:n]
                off = np.minimum(0.5 * G * s_ * (S_['Tb'][:n] - s_), np.maximum(0, basey - TOP - 2 * br - 6))
                yb = basey - br - off; nb = S_['born'][:n] > 0
                if nb.any(): yb = np.where(nb, np.minimum(S_['spawn'][:n] + 0.5 * G * np.maximum(0, t - S_['born'][:n]) ** 2, yb), yb)
                xb = S_['bx'][:n] + 3 * np.sin(0.9 * t + S_['dr'][:n]); spr, so = S_['spr']
                for x_, y_ in zip(xb.tolist(), yb.tolist()):
                    ctx.set_source_surface(spr, x_ - so, y_ - so); ctx.paint()
                if not done and j < L and tt >= arr[j]:                                     # contact sparks, density = hit rate
                    rf = np.random.default_rng(seed * 100003 + fi * 2 + side)
                    for _ in range(rf.poisson(min(rc.rate[side][j] / FPS, 14.0))):
                        sx_ = x0 + 14 + rf.uniform(0, BW - 28); sz = rf.uniform(2, 4.5)
                        ctx.rectangle(sx_ - sz / 2, ys[j] - 4 - rf.uniform(0, 10), sz, sz); ctx.set_source_rgba(1, 1, 1, 0.9); ctx.fill()
            else:
                B_ = BL[side]; kb = min(k, L - 1); rv = 12 + 1.4 * min(kb, 9)
                yb = rc.ball_y(side, tt) - rv; xb = B_['xf'](tt); tr = B_['trail']; tr.append((xb, yb)); del tr[:-7]
                for j_, (tx, ty) in enumerate(tr[:-1]):
                    f = (j_ + 1) / len(tr); ctx.new_path(); ctx.arc(tx, ty, rv * f, 0, 2 * math.pi); ctx.set_source_rgba(*col, 0.22 * f); ctx.fill()
                gr = 40 + 5 * min(kb, 9); g = cairo.RadialGradient(xb, yb, 4, xb, yb, gr)
                g.add_color_stop_rgba(0, *col, 0.5); g.add_color_stop_rgba(1, *col, 0); ctx.set_source(g); ctx.arc(xb, yb, gr, 0, 2 * math.pi); ctx.fill()
                spr, so = B_['spr'][kb]; ctx.set_source_surface(spr, xb - so, yb - so); ctx.paint()
                for (q0, sd, x_, y_, s_t) in dmg:
                    age = t - q0
                    if sd == side and 0 <= age < 0.7: text(ctx, s_t, x_, y_ - 70 * age, 34, (1, 1, 1, 1 - age / 0.7), outline=6)
            if is_w:
                for (px, py, vy, sz, d0) in spark:
                    age = t - win_t - d0
                    if age < 0: continue
                    ctx.rectangle(px - sz / 2, py + vy * age - sz / 2, sz, sz); ctx.set_source_rgba(1, 1, 1, max(0, 0.9 - age * 0.25)); ctx.fill()
            ctx.restore()
            if lose:
                rrect(ctx, x0 + 3, TOP + 3, BW - 6, BOT - TOP - 6, 10); ctx.set_source_rgba(0, 0, 0, 0.45 * min(1, (t - win_t) / 0.5)); ctx.fill()
            if k < L:                                              # ---- active barrier: remaining hit points on top of everything
                y = ys[k]; hit = 0.0
                if BL[side]:
                    last = [h[0] for h in rc.hits[side] if h[1] == k and h[0] <= tt]
                    if last: hit = math.exp(-(tt - last[-1]) * 10)
                lb = fmt(rem); fs = fitw(ctx, lb, BW - 80, 42 * (1 + 0.14 * hit))
                pw, ph = ctx.text_extents(lb)[4] + 36, fs + 16
                rrect(ctx, cx - pw / 2, y - ph / 2, pw, ph, ph / 2); ctx.set_source_rgba(0.03, 0.03, 0.04, 0.94); ctx.fill_preserve()
                ctx.set_line_width(3); ctx.set_source_rgba(*col, 1.0); ctx.stroke()
                text(ctx, lb, cx, y + fs * 0.36, fs, (1, 1, 1, 1))
                if lose: text(ctx, 'STILL LEFT', cx, y + ph / 2 + 30, 22, (*col, 0.9), spacing=2)
            if leader == side and not done:
                rrect(ctx, cx - 72, TOP - 17, 144, 34, 17); ctx.set_source_rgba(*col, 1); ctx.fill()
                text(ctx, 'LEADING', cx, TOP + 7, 20, (0.03, 0.03, 0.04, 1), spacing=1)
        ctx.restore()
        if t >= win_t + 0.35:                                     # result banner (no shake)
            a_ = min(1, (t - win_t - 0.35) / 0.35); ttl = f"{short(P['rules'][win])} WINS!"
            ctx.rectangle(0, 890, W, 210); ctx.set_source_rgba(0.02, 0.02, 0.03, 0.8 * a_); ctx.fill()
            text(ctx, ttl, W / 2, 1002, fitw(ctx, ttl, W - 80, 92, fam='Anton', bold=False), (*cols[win], a_), fam='Anton', bold=False)
            text(ctx, P['end'], W / 2, 1064, 34, (1, 1, 1, 0.9 * a_), spacing=2)
        surf.flush()                                              # neon bloom: quarter-size blur added on top (Pillow + cairo, no OpenCV)
        small = Image.frombuffer('RGBX', (W, H), buf, 'raw', 'BGRX', 0, 1).resize((W // 4, H // 4), Image.BOX).filter(ImageFilter.GaussianBlur(6))
        gdat = bytearray(small.tobytes('raw', 'BGRX')); gs = cairo.ImageSurface.create_for_data(gdat, cairo.FORMAT_RGB24, W // 4, H // 4, W)
        ctx.save(); ctx.scale(4, 4); ctx.set_source_surface(gs, 0, 0); ctx.get_source().set_filter(cairo.FILTER_BILINEAR)
        ctx.set_operator(cairo.OPERATOR_ADD); ctx.paint_with_alpha(0.8); ctx.restore(); surf.flush()
        if ff: ff.stdin.write(bytes(surf.get_data()))
        else: Image.frombuffer('RGBX', (W, H), buf, 'raw', 'BGRX', 0, 1).convert('RGB').save(f'{out[:-4]}_{t:05.1f}.png')
    if ff: ff.stdin.close(); ff.wait()


def make(out, seed=0, song=None, stills=None, length=None):
    """30-40 s like the other accounts (length: fixed seconds instead); the winner arrives 3.3 s before the end"""
    dur = float(length) if length else random.Random(seed * 31 + 7).uniform(30.0, 40.0)
    P = plan(seed, dur - 3.3); rc = P['race']; win_t = rc.fin[P['w']]
    if stills: render(P, dur, None, out, seed, stills=[min(s, dur - 0.05) for s in stills])
    else:
        tmp = out[:-4] + '_a.wav'; mix(P, dur, tmp, song); render(P, dur, tmp, out, seed); os.remove(tmp)
    a, b = short(P['rules'][0]), short(P['rules'][1])
    return dict(seed=seed, L=P['L'], left=a, right=b, modes=list(P['modes']), color=P['color'], winner=(a, b)[P['w']],
                comeback=P['w'] != P['early'], finish=round(win_t, 1), length=round(dur, 1), hp=P['HP'], hook=P['hook'],
                values=[P['V'][0], P['V'][1]])


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('out'); ap.add_argument('--seed', type=int, default=0); ap.add_argument('--song')
    ap.add_argument('--stills'); a = ap.parse_args()
    print(make(a.out, a.seed, a.song, [float(x) for x in a.stills.split(',')] if a.stills else None))
