#!/usr/bin/env python3
"""STRENGTH vs NUMBERS (neon-white duel).  Two tubes with the same barriers (hit points).
LEFT: one white ball whose power is multiplied every level (x3/x4).  RIGHT: a swarm of power-1 balls, +N balls per level,
in a second neon colour.  First one through the finish wins.  The race is computed (not random physics), so every video
is close: the swarm rushes ahead early, the single ball catches up exponentially - and sometimes the swarm still wins.
~62 s (over one minute).
   python duel.py OUT.mp4 [--seed N] [--song SONG] [--stills 5,20,40]"""
import os, math, random, argparse, subprocess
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
HOOKS = ['WHO REACHES THE BOTTOM FIRST?', 'STRENGTH vs NUMBERS', '1 BALL vs AN ARMY', 'GUESS THE WINNER BEFORE THE END',
         '{m} vs +{a} - WHO WINS?', 'CAN 1 BALL BEAT AN ARMY?', 'POWER vs QUANTITY', 'EXPONENTIAL vs LINEAR', 'WHICH ONE WOULD YOU PICK?']
ENDS = ['DID YOU GUESS RIGHT?', 'WHO DID YOU PICK?', 'WAS YOUR GUESS RIGHT?', 'COMMENT IF YOU CALLED IT']


def fmt(n): return f'{int(round(n)):,}'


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


# ------------------------------------------------------------------ race (exact timelines)
class Race:
    def __init__(self, L, m, a, HP, dtL, Tr, ys):
        self.L, self.m, self.a, self.HP, self.dtL, self.Tr, self.ys = L, m, a, HP, dtL, Tr, ys
        self.N = [1 + a * k for k in range(L)]
        self._left(); self._right()

    @staticmethod
    def fall(d, v0): return (-v0 + math.sqrt(v0 * v0 + 2 * G * max(d, 0.0))) / G

    def _left(self):                                  # positions = bottom point of the ball
        L, ys = self.L, self.ys; y0 = TOP + 40
        t = self.fall(ys[0] - y0, 0.0)
        self.lsegs = [('fall', 0.0, t, y0, 0.0)]; self.lhits = []; self.lbreak = []
        vb = G * self.dtL / 2
        for k in range(L):
            P = self.m ** k; rem = self.HP[k]; i = 0
            while True:
                d = min(P, rem); rem -= d; self.lhits.append((t, k, d, rem))
                if rem <= 0: break
                dt = self.dtL * (0.92 + 0.16 * ((i * 7919 + k * 104729) % 97) / 97.0); i += 1
                self.lsegs.append(('bounce', t, t + dt, ys[k], dt)); t += dt
            self.lbreak.append(t)
            tgt = ys[k + 1] if k + 1 < L else FIN
            tf = self.fall(tgt - ys[k], vb); self.lsegs.append(('fall', t, t + tf, ys[k], vb)); t += tf
        self.lfinish = t

    def _right(self):
        L, ys = self.L, self.ys
        t = self.fall(ys[0] - (TOP + 40), 0.0); self.rarr, self.rbreak, self.rrate = [], [], []
        for k in range(L):
            R = self.N[k] / self.Tr; self.rarr.append(t); self.rrate.append(R)
            t += self.HP[k] / R; self.rbreak.append(t)
            d = (ys[k + 1] if k + 1 < L else FIN) - ys[k]; t += math.sqrt(2 * d / G)
        self.rfinish = t

    def lstate(self, t):
        k = sum(1 for b in self.lbreak if t >= b)
        if k >= self.L: return self.L, 0
        rem = self.HP[k]
        for (ht, hk, d, r) in self.lhits:
            if ht > t: break
            if hk == k: rem = r
        return k, rem

    def rstate(self, t):
        k = sum(1 for b in self.rbreak if t >= b)
        if k >= self.L: return self.L, 0
        if t < self.rarr[k]: return k, self.HP[k]
        return k, max(1, int(math.ceil(self.HP[k] - self.rrate[k] * (t - self.rarr[k]))))

    def remaining(self, side, t):
        """levels still to go (fractional); negative once through the last barrier"""
        k, rem = self.lstate(t) if side == 0 else self.rstate(t)
        if k >= self.L: return -1.0 if t >= (self.lfinish if side == 0 else self.rfinish) else -0.5
        return (self.L - 1 - k) + rem / self.HP[k]

    def lball(self, t):
        if t >= self.lfinish: return FIN
        for kind, t0, t1, y0, p in self.lsegs:
            if t0 <= t < t1:
                s = t - t0
                if kind == 'fall': return y0 + p * s + 0.5 * G * s * s
                return y0 - (G * p / 2 * s - 0.5 * G * s * s)
        return FIN


def plan(seed, target=58.6):
    """rules + hit points so the race is close, the lead changes late and the video lasts just over a minute"""
    r = random.Random(seed * 7919 + 3); best = None; exp_wins = r.random() < 0.72   # ~1 in 4 videos the swarm wins
    m0 = r.choice([3, 3, 4, 4, 5])                                                  # x3 / x4 / x5 fixed per video for variety
    dt_nom = 0.56 + 0.14 * min(1.0, max(0.0, (target - 60) / 150))                 # long songs: calmer bounces
    H = max(20.0, (target - 3.0) / dt_nom)                                          # hits of the single ball in total
    extra = max(0, min(2, int((target - 60) / 50)))                                 # long songs: more levels, only for x3
    for attempt in range(80):
        if best is not None and attempt >= 40: break
        m = m0 if attempt < 40 else r.choice([3, 4, 5]); L = {3: r.choice([8, 8, 9]) + extra, 4: r.choice([7, 8]), 5: r.choice([6, 7])}[m]
        a = min(r.choice([50, 100, 100, 150, 200, 250]), max(50, int(1500 / (L - 1)) // 50 * 50))   # swarm <= ~1500 balls
        p = r.uniform(0.7, 1.35); h0 = min(8.0, max(1.5, H / L * 0.35 * r.uniform(0.8, 1.2)))
        h1 = h0 + (H * r.uniform(0.9, 1.1) / L - h0) * (p + 1)
        HP = []
        for k in range(L):                                    # hits the single ball needs per level: ~4 ... ~18
            v = nice((h0 + (h1 - h0) * (k / (L - 1)) ** p) * m ** k)
            if HP and v < HP[-1] * 1.3: v = nice(HP[-1] * 1.6)
            HP.append(v)
        first = TOP + 0.15 * (BOT - TOP); S = (FIN - 90 - first) / (L - 1); ys = [first + k * S for k in range(L)]
        ft = r.uniform(0.1, 0.32)                             # how much the loser still has left at the end
        def mk(d, T): return Race(L, m, a, HP, d, T, ys)
        def gap_r(T): rc = mk(dtL, T); return rc.remaining(1, rc.lfinish) - ft
        def gap_l(d): rc = mk(d, Tr); return rc.remaining(0, rc.rfinish) - ft
        if exp_wins:
            dtL = bisect(lambda d: mk(d, 1.0).lfinish - target, 0.1, 3.0); Tr = bisect(gap_r, 0.02, 30.0)
        else:
            Tr = bisect(lambda T: mk(0.5, T).rfinish - target, 0.02, 30.0); dtL = bisect(gap_l, 0.1, 3.0)
        rc = mk(dtL, Tr)
        if (rc.lfinish < rc.rfinish) != exp_wins or not (0.38 <= dtL <= 0.9 and 0.03 <= Tr <= 2.5): continue
        win_t = min(rc.lfinish, rc.rfinish); lo = rc.remaining(1 if exp_wins else 0, win_t)
        if not 0.04 <= lo <= 0.6: continue
        ts = np.arange(1.0, win_t, 0.25); lead = [rc.remaining(0, t) < rc.remaining(1, t) for t in ts]
        ch = [ts[i] for i in range(1, len(lead)) if lead[i] != lead[i - 1]]
        sc = -4 * abs(dtL - dt_nom) - 3 * abs(lo - 0.2)
        if exp_wins:
            if not ch or 1 - sum(lead) / len(lead) < 0.2: continue
            sc += 3 - 6 * abs(ch[-1] / win_t - 0.8)               # overtaking late = more suspense
        if best is None or sc > best[0]: best = (sc, dict(race=rc, L=L, m=m, a=a, exp_wins=exp_wins, HP=HP))
    if best is None: raise RuntimeError('kein gutes Rennen gefunden')
    P = best[1]; P['color'] = r.choice(list(COLORS)); P['hook'] = r.choice(HOOKS).format(m=f"×{P['m']}", a=P['a']); P['end'] = r.choice(ENDS)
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
        if key not in cache: cache[key] = pitch(load_wav(os.path.join(SFX, f)), st)
        x = cache[key]; i = int(t * SR); j = min(n, i + len(x))
        if 0 <= i < n: y[i:j, 0] += x[:j - i, 0] * g * (1 - pan); y[i:j, 1] += x[:j - i, 1] * g * (1 + pan)
    win_t = min(rc.lfinish, rc.rfinish)
    for (t, k, d, rem) in rc.lhits:                               # single ball: deeper, heavier thump every level
        if t > win_t + 1e-6: break
        put(f'impact/impactPunch_heavy_00{k % 5}.ogg', t, 0.28 + 0.04 * min(k, 6), -1.5 * min(k, 6), pan=-0.4)
    tt = np.arange(300) / SR                                      # swarm: soft "rain" of tiny ticks, density = hit rate
    click = ((np.sin(2 * np.pi * 1700 * tt) + 0.4 * np.sin(2 * np.pi * 3400 * tt)) * np.exp(-tt / 0.0016)).astype(np.float32)
    imp = np.zeros(n, np.float32)
    for k in range(L):
        t0, t1 = rc.rarr[k], min(rc.rbreak[k], win_t)
        if t1 <= t0: continue
        rate = rc.rrate[k]; cnt = rnd.poisson(min(rate, 400.0) * (t1 - t0))
        pos = (rnd.uniform(t0, t1, cnt) * SR).astype(int); pos = pos[pos < n]
        np.add.at(imp, pos, (rnd.uniform(0.3, 1.0, len(pos)) * 0.15 * max(rate, 1.0) ** -0.35).astype(np.float32))
    from scipy.signal import fftconvolve
    rain = fftconvolve(imp, click)[:n].astype(np.float32); y[:, 0] += rain * 0.6; y[:, 1] += rain * 1.4
    for side, brk in ((0, rc.lbreak), (1, rc.rbreak)):           # barrier breaks
        for k, t in enumerate(brk):
            if t > win_t + 1e-6: break
            pan = -0.4 if side == 0 else 0.4
            put(f'impact/impactGlass_heavy_00{k % 5}.ogg', t, 0.45, 0, pan); put('fm/boom-hit-soft.flac', t, 0.3 + 0.05 * k, 0, pan)
            put('fm/shimmer-short-bright.flac', t + 0.05, 0.22, min(k, 6), pan)
    for f, g in (('fm/boom-drop-strong.flac', 1.0), ('fm/celebration-confetti.flac', 0.8), ('fm/celebration-applause-small.flac', 0.6),
                 ('fm/shimmer-long-sparkle.flac', 0.5)): put(f, win_t, g)
    ref = np.percentile(np.abs(y[:int(win_t * SR)]), 99.7) + 1e-9
    y = np.tanh(y / ref * 0.35).astype(np.float32)
    if song:                                                      # the whole song from the start - the video is exactly as long
        b = load_wav(song)[:n].copy()
        if len(b) < n: b = np.vstack([b, np.zeros((n - len(b), 2), np.float32)])
        fo = int(0.25 * SR); b[-fo:] *= np.linspace(1, 0, fo)[:, None]
        b = b / (np.sqrt((b ** 2).mean()) + 1e-9) * 0.013; y = y + np.clip(b, -0.3, 0.3)
    y = y * (0.9 / (np.abs(y).max() + 1e-9))                     # same loudness every video (~-18 dB)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-i', '-', out], input=y.astype(np.float32).tobytes(), check=True)


# ------------------------------------------------------------------ render
def render(P, dur, audio, out, seed, stills=None):
    rc = P['race']; L = rc.L; ys = rc.ys; COL = COLORS[P['color']]; cols = (WHITE, COL)
    win = 0 if rc.lfinish < rc.rfinish else 1; win_t = min(rc.lfinish, rc.rfinish)
    rng = np.random.default_rng(seed + 11)
    # swarm: every ball bounces on the active barrier with its own height; the whole cloud falls on a break
    Nmax = rc.N[-1]; br = float(np.clip(math.sqrt((BW - 20) * 200 / (Nmax * 2.6)), 4.5, 9.0))
    bx = BX[1] + 10 + br + rng.uniform(0, 1, Nmax) * (BW - 20 - 2 * br)
    hap = 25 + 215 * rng.uniform(0, 1, Nmax) ** 1.4; Tb = 2 * np.sqrt(2 * hap / G)
    phb = rng.uniform(0, 1, Nmax); dl = rng.uniform(0, 0.1, Nmax); dr = rng.uniform(0, 6.3, Nmax)
    born = np.zeros(Nmax)
    for k in range(1, L): born[rc.N[k - 1]:rc.N[k]] = rc.rbreak[k - 1]
    spawn = TOP + 16 + rng.uniform(0, 90, Nmax)
    falls = [(0.0, rc.rarr[0])] + [(rc.rbreak[k], rc.rarr[k + 1]) for k in range(L - 1)] + [(rc.rbreak[-1], rc.rfinish)]
    SPR, so = sprite(br, COL); BALLS = [sprite(12 + 1.4 * k, WHITE) for k in range(L)]
    lxf = lambda t: BX[0] + 26 + (BW - 52) * (0.5 + 0.5 * math.sin(t * 1.3 + 0.7) * math.cos(t * 0.37))
    parts, rings, dmg, breaks = [], [], [], []
    for (t, k, d, rem) in rc.lhits:
        if t > win_t + 1e-6: break
        x = lxf(t); xd = min(max(x, BX[0] + 70), BX[0] + BW - 70)
        parts += [(t, 0, x, ys[k], rng.uniform(-240, 240), rng.uniform(-480, -120), rng.uniform(4, 7) + 0.4 * k, 0.45) for _ in range(5 + k)]
        rings.append((t, 0, x, ys[k], 0.35, 50 + 10 * k)); dmg.append((t, xd, ys[k] - 46 - 1.4 * k, f'-{fmt(d)}'))
    for side, brk in ((0, rc.lbreak), (1, rc.rbreak)):
        for k, t in enumerate(brk):
            if t > win_t + 1e-6: break
            breaks.append((t, side, k)); x0 = BX[side]
            parts += [(t, side, x0 + rng.uniform(12, BW - 12), ys[k], rng.uniform(-300, 300), rng.uniform(-650, -80), rng.uniform(5, 11), 0.9) for _ in range(46)]
            rings.append((t, side, x0 + BW / 2, ys[k], 0.5, 260))
    spark = [(rng.uniform(BX[win] + 10, BX[win] + BW - 10), rng.uniform(TOP, BOT), rng.uniform(-260, -60), rng.uniform(4, 10), rng.uniform(0, 1.2)) for _ in range(120)]
    base = np.zeros((H, W, 3), np.uint8); base[:] = (9, 7, 7)
    yy, xx = np.mgrid[0:H, 0:W]; vg = np.clip(1.0 - (((xx - W / 2) / W) ** 2 + ((yy - H * 0.55) / H) ** 2) * 1.6, 0, 1)
    base = (base * (0.55 + 0.45 * vg[..., None])).astype(np.uint8)
    ff = None
    if not stills:
        ff = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgra', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                               '-i', audio, '-c:v', 'libx264', '-preset', 'medium', '-crf', '16', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k',
                               '-shortest', '-movflags', '+faststart', out], stdin=subprocess.PIPE)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); ctx = cairo.Context(surf)
    buf = np.ndarray((H, W, 4), np.uint8, surf.get_data()); trail = []
    frames = [int(s * FPS) for s in stills] if stills else range(int(dur * FPS))
    for fi in frames:
        t = fi / FPS; tt = min(t, win_t); done = t >= win_t
        buf[:, :, :3] = base; buf[:, :, 3] = 255; surf.mark_dirty()
        shake = sum((3 + 1.6 * k) * (1 - (t - tb) / 0.25) for (tb, sd, k) in breaks if 0 <= t - tb < 0.25)
        if 0 <= t - win_t < 0.45: shake += 12 * (1 - (t - win_t) / 0.45)
        ctx.save()
        if shake: ctx.translate(shake * math.sin(t * 97) * 0.5, shake * math.cos(t * 83) * 0.5)
        ls, rs = rc.lstate(tt), rc.rstate(tt); r0_, r1_ = rc.remaining(0, tt), rc.remaining(1, tt)
        leader = None if abs(r0_ - r1_) < 1e-9 else (0 if r0_ < r1_ else 1)
        text(ctx, P['hook'], W / 2, 300, 40, (1, 1, 1, 0.92), spacing=1)
        for side in (0, 1):
            x0 = BX[side]; cx = x0 + BW / 2; col = cols[side]; k, rem = ls if side == 0 else rs; kk = min(k, L - 1)
            is_w = done and side == win; lose = done and side != win; dim = 0.45 if lose else 1.0
            # ---- header
            brk = rc.lbreak if side == 0 else rc.rbreak; tc = brk[k - 1] if k >= 1 else -9
            pop = 1 + 0.35 * math.exp(-(tt - tc) * 7) if tt >= tc else 1.0
            label = 'WINNER' if is_w else ('BALL POWER' if side == 0 else 'BALLS WITH POWER 1')
            text(ctx, label, cx, 352, 34 if is_w else 25, (*(col if is_w else (0.78, 0.78, 0.8)), dim), spacing=2)
            text(ctx, fmt(rc.m ** kk if side == 0 else rc.N[kk]), cx, 425, 70 * pop, (1, 1, 1, dim))
            text(ctx, 'FINISHED' if is_w else (f'LEVEL {kk + 1}/{L}' if k < L else 'FINAL DROP'), cx, 457, 21, (0.72, 0.72, 0.75, dim), spacing=1)
            text(ctx, f'×{rc.m} PER LEVEL' if side == 0 else f'+{rc.a} PER LEVEL', cx, 500, 36, (*col, dim))
            # ---- tube
            rrect(ctx, x0, TOP, BW, BOT - TOP, 12); ctx.set_line_width(5); ctx.set_source_rgba(*col, 0.95 * dim); ctx.stroke()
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
                lab = fmt(rc.HP[b]); ctx.select_font_face('Inter Display', cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
                ctx.set_font_size(28); gap = ctx.text_extents(lab)[4] / 2 + 14
                ctx.move_to(x0 + 8, y); ctx.line_to(cx - gap, y); ctx.move_to(cx + gap, y); ctx.line_to(x0 + BW - 8, y); ctx.stroke()
                text(ctx, lab, cx, y + 10, 28, (*(col if side else (0.85, 0.85, 0.88)), 0.75 * dim))
            # ---- inside the tube (clipped): effects + balls
            ctx.save(); rrect(ctx, x0 + 3, TOP + 3, BW - 6, BOT - TOP - 6, 10); ctx.clip()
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
            if side == 1:
                j = sum(1 for b in rc.rbreak if tt >= b); n = rc.N[min(j, L - 1)]
                if tt < rc.rarr[0]: basey = np.full(n, min(ys[0], TOP + 40 + 0.5 * G * tt * tt))
                elif j == 0: basey = np.full(n, ys[0])
                else:
                    tb = rc.rbreak[j - 1]; dst = ys[j] if j < L else FIN
                    basey = np.full(n, dst) if (j < L and tt >= rc.rarr[j]) else np.minimum(dst, ys[j - 1] + 0.5 * G * np.maximum(0, tt - tb - dl[:n]) ** 2)
                te = t - sum(max(0.0, min(tt, b_) - a_) for a_, b_ in falls)      # bounce clock pauses while falling
                s_ = np.mod(te / Tb[:n] + phb[:n], 1.0) * Tb[:n]
                off = np.minimum(0.5 * G * s_ * (Tb[:n] - s_), np.maximum(0, basey - TOP - 2 * br - 6))
                yb = basey - br - off
                nb = born[:n] > 0
                if nb.any(): yb = np.where(nb, np.minimum(spawn[:n] + 0.5 * G * np.maximum(0, t - born[:n]) ** 2, yb), yb)
                xb = bx[:n] + 3 * np.sin(0.9 * t + dr[:n])
                for x_, y_ in zip(xb.tolist(), yb.tolist()):
                    ctx.set_source_surface(SPR, x_ - so, y_ - so); ctx.paint()
                if not done and j < L and tt >= rc.rarr[j]:           # contact sparks, density = hit rate
                    rf = np.random.default_rng(seed * 100003 + fi)
                    for _ in range(rf.poisson(min(rc.rrate[j] / FPS, 14.0))):
                        sx_ = x0 + 14 + rf.uniform(0, BW - 28); sz = rf.uniform(2, 4.5)
                        ctx.rectangle(sx_ - sz / 2, ys[j] - 4 - rf.uniform(0, 10), sz, sz); ctx.set_source_rgba(1, 1, 1, 0.9); ctx.fill()
            else:
                kL = min(ls[0], L - 1); rv = 12 + 1.4 * kL
                yb = rc.lball(tt) - rv; xb = lxf(tt); trail.append((xb, yb)); del trail[:-7]
                for j_, (tx, ty) in enumerate(trail[:-1]):
                    f = (j_ + 1) / len(trail); ctx.new_path(); ctx.arc(tx, ty, rv * f, 0, 2 * math.pi); ctx.set_source_rgba(1, 1, 1, 0.22 * f); ctx.fill()
                gr = 40 + 5 * kL; g = cairo.RadialGradient(xb, yb, 4, xb, yb, gr)
                g.add_color_stop_rgba(0, 1, 1, 1, 0.5); g.add_color_stop_rgba(1, 1, 1, 1, 0); ctx.set_source(g); ctx.arc(xb, yb, gr, 0, 2 * math.pi); ctx.fill()
                S_, o_ = BALLS[kL]; ctx.set_source_surface(S_, xb - o_, yb - o_); ctx.paint()
                for (q0, x_, y_, s_) in dmg:
                    age = t - q0
                    if 0 <= age < 0.7: text(ctx, s_, x_, y_ - 70 * age, 34, (1, 1, 1, 1 - age / 0.7), outline=6)
            if is_w:
                for (px, py, vy, sz, d0) in spark:
                    age = t - win_t - d0
                    if age < 0: continue
                    ctx.rectangle(px - sz / 2, py + vy * age - sz / 2, sz, sz); ctx.set_source_rgba(1, 1, 1, max(0, 0.9 - age * 0.25)); ctx.fill()
            ctx.restore()
            if lose:
                rrect(ctx, x0 + 3, TOP + 3, BW - 6, BOT - TOP - 6, 10); ctx.set_source_rgba(0, 0, 0, 0.45 * min(1, (t - win_t) / 0.5)); ctx.fill()
            # ---- active barrier: remaining hit points on top of everything
            if k < L:
                y = ys[k]; hit = 0.0
                if side == 0:
                    last = [h[0] for h in rc.lhits if h[1] == k and h[0] <= tt]
                    if last: hit = math.exp(-(tt - last[-1]) * 10)
                fs = 42 * (1 + 0.14 * hit); lab = fmt(rem)
                ctx.select_font_face('Inter Display', cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); ctx.set_font_size(fs)
                pw, ph = ctx.text_extents(lab)[4] + 36, fs + 16
                rrect(ctx, cx - pw / 2, y - ph / 2, pw, ph, ph / 2); ctx.set_source_rgba(0.03, 0.03, 0.04, 0.94); ctx.fill_preserve()
                ctx.set_line_width(3); ctx.set_source_rgba(*col, 1.0); ctx.stroke()
                text(ctx, lab, cx, y + fs * 0.36, fs, (1, 1, 1, 1))
                if lose: text(ctx, 'STILL LEFT', cx, y + ph / 2 + 30, 22, (*col, 0.9), spacing=2)
            if leader == side and not done:
                rrect(ctx, cx - 72, TOP - 17, 144, 34, 17); ctx.set_source_rgba(*col, 1); ctx.fill()
                text(ctx, 'LEADING', cx, TOP + 7, 20, (0.03, 0.03, 0.04, 1), spacing=1)
        ctx.restore()
        if t >= win_t + 0.35:                                     # result banner (no shake)
            a_ = min(1, (t - win_t - 0.35) / 0.35)
            ctx.rectangle(0, 890, W, 210); ctx.set_source_rgba(0.02, 0.02, 0.03, 0.8 * a_); ctx.fill()
            text(ctx, 'STRENGTH WINS!' if win == 0 else 'NUMBERS WIN!', W / 2, 1002, 92, (*cols[win], a_), fam='Anton', bold=False)
            text(ctx, P['end'], W / 2, 1064, 34, (1, 1, 1, 0.9 * a_), spacing=2)
        surf.flush()                                              # neon bloom: quarter-size blur added on top (Pillow + cairo, no OpenCV)
        small = Image.frombuffer('RGBX', (W, H), buf, 'raw', 'BGRX', 0, 1).resize((W // 4, H // 4), Image.BOX).filter(ImageFilter.GaussianBlur(6))
        gdat = bytearray(small.tobytes('raw', 'BGRX')); gs = cairo.ImageSurface.create_for_data(gdat, cairo.FORMAT_RGB24, W // 4, H // 4, W)
        ctx.save(); ctx.scale(4, 4); ctx.set_source_surface(gs, 0, 0); ctx.get_source().set_filter(cairo.FILTER_BILINEAR)
        ctx.set_operator(cairo.OPERATOR_ADD); ctx.paint_with_alpha(0.8); ctx.restore(); surf.flush()
        if ff: ff.stdin.write(bytes(surf.get_data()))
        else: Image.frombuffer('RGBX', (W, H), buf, 'raw', 'BGRX', 0, 1).convert('RGB').save(f'{out[:-4]}_{t:05.1f}.png')
    if ff: ff.stdin.close(); ff.wait()


def song_len(song):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', song], capture_output=True, text=True)
    return float(r.stdout.strip())


def make(out, seed=0, song=None, stills=None):
    """with a song the video is exactly as long as the song (the winner arrives 3.3 s before it ends), otherwise ~62 s"""
    dur = None
    if song:
        try: dur = song_len(song)
        except Exception: dur = None
    if not dur or dur < 15: dur = None
    P = plan(seed, dur - 3.3 if dur else 58.6); rc = P['race']; win_t = min(rc.lfinish, rc.rfinish)
    if dur is None: dur = win_t + 3.3
    if stills: render(P, dur, None, out, seed, stills=[min(s, dur - 0.05) for s in stills])
    else:
        tmp = out[:-4] + '_a.wav'; mix(P, dur, tmp, song); render(P, dur, tmp, out, seed); os.remove(tmp)
    return dict(seed=seed, L=P['L'], m=P['m'], a=P['a'], color=P['color'], winner='ball' if rc.lfinish < rc.rfinish else 'swarm',
                finish=round(win_t, 1), length=round(dur, 1), hp=P['HP'], hook=P['hook'], dtL=round(rc.dtL, 3), Tr=round(rc.Tr, 3))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('out'); ap.add_argument('--seed', type=int, default=0); ap.add_argument('--song')
    ap.add_argument('--stills'); a = ap.parse_args()
    print(make(a.out, a.seed, a.song, [float(x) for x in a.stills.split(',')] if a.stills else None))
