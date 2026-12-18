#!/usr/bin/env python3
"""Shape-merge videos (cubethat / triangle account).
$2 shapes spawn at the top of a white ring, fall with real physics, and two equal shapes merge instantly into the next one
(square -> pentagon -> ... -> circle), value squared each time ($2 -> $4 -> $16 -> $256 -> $65,536 -> $4.29 billion),
with a splash and a bigger money sound per level.   python merge.py OUT.mp4 [--theme cube|tri] [--seed N]"""
import os, sys, math, json, random, argparse, subprocess
import numpy as np, pymunk, cairocffi as cairo

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, FPS, SR = 1080, 1920, 60, 44100
CX, CY, RING = W / 2, 1095, 430          # container
SFX = os.path.join(HERE, 'sfx')

THEMES = {
    'cube': dict(bg=(0.105, 0.105, 0.115), sides=[4, 5, 6, 7, 8, 0],
                 cols=['#F2547C', '#F0569E', '#D25CE0', '#9C6BFF', '#5F8CFF', '#FFFFFF'],
                 title='can $2 become $4 billion?'),
    'tri': dict(bg=(0.07, 0.09, 0.17), sides=[3, 4, 5, 6, 8, 0],
                cols=['#5CE6BD', '#4FD8E0', '#4FB0FF', '#7B8CFF', '#B07BFF', '#FFFFFF'],
                title='can $2 become $4 billion?'),
}
# cubethat variety: every video gets its own shape set + colour world + hook (chosen from the seed)
SHAPE_SETS = [[4, 5, 6, 7, 8, 0], [3, 4, 5, 6, 8, 0], [6, 7, 8, 9, 10, 0], [3, 5, 7, 9, 11, 0], [4, 6, 8, 10, 12, 0], [3, 4, 6, 8, 12, 0]]
PALETTES = {'pink': ('#F2547C', '#F0569E', '#D25CE0', '#9C6BFF', '#5F8CFF'), 'sunset': ('#FF8A5B', '#FF6B6B', '#F2547C', '#C850C0', '#7B5CFF'),
            'ocean': ('#3DDC97', '#2EC4B6', '#3A86FF', '#5E60CE', '#9D4EDD'), 'candy': ('#FFB3C6', '#FF8FAB', '#FB6F92', '#C77DFF', '#7B2CBF'),
            'lime': ('#B8F35A', '#7ED957', '#2EC4B6', '#3A86FF', '#8338EC'), 'gold': ('#FFD166', '#FFB703', '#FB8500', '#E85D04', '#D00000')}
BGS = {'pink': (0.105, 0.105, 0.115), 'sunset': (0.12, 0.08, 0.10), 'ocean': (0.05, 0.09, 0.13), 'candy': (0.12, 0.09, 0.12),
       'lime': (0.07, 0.10, 0.09), 'gold': (0.11, 0.09, 0.06)}
TITLES = ['can $2 become $4 billion?', 'from $2 to $4,294,967,296', 'every merge = squared', 'watch $2 turn into billions',
          'how far can $2 go?', 'squaring $2 until a billion']


def varied(theme, seed):
    import random as _r
    r = _r.Random(seed * 7919 + 13); th = dict(THEMES[theme]); pal = r.choice(list(PALETTES))
    th.update(sides=r.choice(SHAPE_SETS), cols=list(PALETTES[pal]) + ['#FFFFFF'], bg=BGS[pal], title=r.choice(TITLES), pal=pal)
    return th


R0 = 52.0; GROW = 1.42                    # radius of level 0, growth per level
LEVELS = 6
VALUES = [2 ** (2 ** k) for k in range(LEVELS)]          # $2 -> $4 -> $16 -> $256 -> $65,536 -> $4,294,967,296 (each merge = squared)
def money(v): return f'${v:,}'
def money_c(v): return f'${v:,.2f}' if v < 100000 else f'${v:,.0f}'


def hexc(h): h = h.lstrip('#'); return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
def rad(lv): return R0 * GROW ** lv


def verts(n, r, rot=0.0):
    if n == 0: return None
    off = -math.pi / 2 + (math.pi / n if n % 2 == 0 else 0)
    return [(r * math.cos(off + rot + 2 * math.pi * i / n), r * math.sin(off + rot + 2 * math.pi * i / n)) for i in range(n)]


# ------------------------------------------------------------------ simulation
def simulate(th, t_len, seed):
    rnd = random.Random(seed); sp = pymunk.Space(); sp.gravity = (0, 2300); sp.iterations = 30
    segs = 96
    for i in range(segs):
        a0, a1 = 2 * math.pi * i / segs, 2 * math.pi * (i + 1) / segs
        s = pymunk.Segment(sp.static_body, (CX + RING * math.cos(a0), CY + RING * math.sin(a0)),
                           (CX + RING * math.cos(a1), CY + RING * math.sin(a1)), 10); s.friction = 0.6; s.elasticity = 0.15; sp.add(s)
    objs = {}; nid = [0]; events = []; frames = []

    def add(lv, x, y, vx=0.0, vy=0.0, ang=0.0, born=0.0):
        r = rad(lv); n = th['sides'][lv]; rr = r * 0.16
        if n == 0: mass = r * r * 0.01; mom = pymunk.moment_for_circle(mass, 0, r); b = pymunk.Body(mass, mom); s = pymunk.Circle(b, r)
        else:
            v = verts(n, r - rr); mass = r * r * 0.01; b = pymunk.Body(mass, pymunk.moment_for_poly(mass, v, radius=rr)); s = pymunk.Poly(b, v, radius=rr)
        b.position = (x, y); b.velocity = (vx, vy); b.angle = ang; s.friction = 0.5; s.elasticity = 0.12
        sp.add(b, s); nid[0] += 1; objs[nid[0]] = dict(b=b, s=s, lv=lv, born=born); s.oid = nid[0]; return nid[0]

    dt = 1 / 240.0; t = 0.0; gi = 0; next_spawn = 0.35; spawned = 0; final_t = None; top = 0
    while t < t_len + 3.0:
        # spawn: start slow, get faster
        if final_t is None and t >= next_spawn:
            x = CX + rnd.uniform(-70, 70); add(0, x, CY - RING + rad(0) + 30, vx=rnd.uniform(-60, 60), ang=rnd.uniform(0, 6.28), born=t)
            events.append(('spawn', t, 0)); spawned += 1
            frac = min(1.0, t / (t_len * 0.8)); next_spawn = t + 1.0 - 0.38 * frac + rnd.uniform(-0.06, 0.06)
        # merge immediately when two equal shapes touch (a new shape may merge again after 0.1 s -> visible chain)
        pairs = []
        for oid, o in list(objs.items()):
            if o['lv'] >= LEVELS - 1 or t - o['born'] < 0.1: continue
            for ci in sp.shape_query(o['s']):
                s2 = ci.shape; o2 = objs.get(getattr(s2, 'oid', -1))
                if o2 and s2.oid != oid and o2['lv'] == o['lv'] and t - o2['born'] >= 0.1: pairs.append((o['lv'], min(oid, s2.oid), max(oid, s2.oid)))
        used = set()
        for lv, a_, b2 in sorted(set(pairs), key=lambda p: -p[0]):
            if a_ in used or b2 in used or a_ not in objs or b2 not in objs: continue
            A, B = objs[a_], objs[b2]; used |= {a_, b2}
            p = (A['b'].position + B['b'].position) / 2; v = (A['b'].velocity + B['b'].velocity) / 2
            for o in (A, B): sp.remove(o['b'], o['s'])
            del objs[a_], objs[b2]
            nl = lv + 1; add(nl, p.x, p.y, v.x, v.y - 260, A['b'].angle, born=t)
            events.append(('merge', t, nl, float(p.x), float(p.y))); top = max(top, nl)
            if nl == LEVELS - 1: final_t = t
        for _ in range(1): sp.step(dt)
        t += dt
        if int(round(t * 240)) % 4 == 0:
            frames.append([(oid, o['lv'], float(o['b'].position.x), float(o['b'].position.y), float(o['b'].angle), o['born']) for oid, o in objs.items()])
        if final_t is not None and t > final_t + 2.6: break
    # anything that escaped the ring = broken run
    ok = all(math.hypot(x - CX, y - CY) < RING + 5 for (_, _, x, y, _, _) in frames[-1]) if frames else False
    return dict(frames=frames, events=events, final_t=final_t, spawned=spawned, ok=ok)


# ------------------------------------------------------------------ audio
def load_wav(path):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-'], capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.float32).reshape(-1, 2)


def pitch(x, semis):
    f = 2 ** (semis / 12); idx = np.arange(0, len(x) - 1, f)
    return np.stack([np.interp(idx, np.arange(len(x)), x[:, c]) for c in (0, 1)], 1).astype(np.float32)


def splash(dur=0.35, seed=0, bright=1.0):
    """Short wet splash: band-passed noise burst with a fast drop in pitch."""
    rng = np.random.default_rng(seed); n = int(SR * dur); t = np.arange(n) / SR
    noise = rng.standard_normal(n).astype(np.float32)
    from scipy.signal import butter, sosfilt
    sos = butter(2, [700 * bright, 5200 * bright], 'band', fs=SR, output='sos'); y = sosfilt(sos, noise)
    env = (1 - np.exp(-t / 0.004)) * np.exp(-t / 0.07); y = y * env
    y /= (np.abs(y).max() + 1e-9); return np.stack([y, y], 1).astype(np.float32) * 0.5


FM = 'fm/'
# per level: list of (file, gain, semitones). Level 0 = a new $2 square appears.
SOUNDS = {0: [(FM + 'money-coin-drop.flac', 0.30, 3)],
          1: [(FM + 'money-coin-stack.flac', 0.55, 0), (FM + 'pop-small-bubble.flac', 0.35, 0)],
          2: [(FM + 'money-notes.flac', 0.65, 0), (FM + 'money-coin-drop.flac', 0.45, 0), (FM + 'pop-medium-bubble.flac', 0.4, 0)],
          3: [(FM + 'money-register.flac', 0.85, 0), (FM + 'shimmer-short-bright.flac', 0.4, 0), (FM + 'boom-hit-soft.flac', 0.5, 0)],
          4: [(FM + 'money-register.flac', 1.0, 2), (FM + 'money-coins-pour.flac', 0.8, 0), (FM + 'boom-hit-medium.flac', 0.7, 0), (FM + 'shimmer-medium-sparkle.flac', 0.5, 0)],
          5: [(FM + 'money-register.flac', 1.1, 4), (FM + 'money-coins-pour.flac', 1.0, 0), (FM + 'boom-drop-strong.flac', 1.0, 0),
              (FM + 'celebration-confetti.flac', 0.8, 0), (FM + 'celebration-applause-small.flac', 0.55, 0), (FM + 'shimmer-long-sparkle.flac', 0.6, 0)]}


def song_layer(song, n, events=(), final_t=None):
    """Song 'from the next room' (low-pass) that opens up clear on big merges, on the strongest bass drops and from the
    final circle on. Also returns the bass envelope per video frame (ring pulse) and the clear-mask per frame."""
    from battle import song_bed
    from scipy.signal import butter, sosfiltfilt
    bed = song_bed(song, n)
    muff = sosfiltfilt(butter(4, 650, 'low', fs=SR, output='sos'), bed, axis=0).astype(np.float32)
    bass = sosfiltfilt(butter(4, 130, 'low', fs=SR, output='sos'), bed.mean(1)).astype(np.float32)
    hop = SR // FPS; nf = len(bass) // hop
    env = np.sqrt((bass[:nf * hop].reshape(nf, hop) ** 2).mean(1))
    env = np.clip((env - np.percentile(env, 30)) / (np.percentile(env, 97) - np.percentile(env, 30) + 1e-9), 0, 1)
    sm = np.zeros_like(env)                                   # fast attack, slow release
    for i in range(len(env)): sm[i] = max(env[i], (sm[i - 1] if i else 0) * 0.86)
    # where the song plays clear
    m = np.zeros(nf, np.float32); fr = lambda t: int(t * FPS)
    def open_(t0, hold):
        a, b = fr(t0), fr(t0 + hold)
        for i in range(max(0, a - 3), min(nf, b + 24)):
            m[i] = max(m[i], 1.0 if a <= i <= b else (i - a + 3) / 3 if i < a else max(0.0, 1 - (i - b) / 24))
    for e in events:
        if e[0] == 'merge' and e[2] >= 3: open_(e[1], 1.6 + 0.3 * (e[2] - 3))
    rise = np.diff(sm, prepend=0); cand = sorted(range(nf), key=lambda i: -rise[i]); picked = []
    for i in cand:                                           # the 3 hardest bass hits, far apart, before the finale
        if len(picked) >= 3 or rise[i] < 0.25: break
        t = i / FPS
        if t > 2 and (final_t is None or t < final_t - 3) and all(abs(t - q) > 5 for q in picked): picked.append(t)
    for t in picked: open_(t, 1.2)
    if final_t is not None: m[fr(final_t):] = 1.0
    mm = np.repeat(m, hop)[:n]; mm = np.concatenate([mm, np.full(n - len(mm), mm[-1] if len(mm) else 0)])[:, None]
    clear = bed / (np.abs(bed).max() + 1e-9); muff = muff / (np.abs(muff).max() + 1e-9)
    return muff * (1 - mm) * 0.3 + clear * mm * 0.42, sm, m


def mix(dur, events, out, song=None, final_t=None):
    n = int(dur * SR); y = np.zeros((n, 2), np.float32); cache = {}; cnt = {}
    def put(x, t, g):
        i = int(t * SR); j = min(n, i + len(x))
        if 0 <= i < n: y[i:j] += x[:j - i] * g
    for ev in events:
        if ev[1] >= dur: continue
        lv = 0 if ev[0] == 'spawn' else ev[2]; c = cnt.get(lv, 0); cnt[lv] = c + 1
        for f, g, st in SOUNDS[lv]:
            vary = [0, 1, -1][c % 3] if lv < 5 else 0
            key = (f, st + vary); cache.setdefault(key, pitch(load_wav(os.path.join(SFX, f)), st + vary)); put(cache[key], ev[1], g)
        if lv >= 1: put(splash(0.25 + 0.05 * lv, seed=lv * 10 + c, bright=1.2 - 0.08 * lv), ev[1], 0.12 + 0.04 * lv)
    peak = np.abs(y).max(); y = y / max(1.0, peak / 0.9); env = None
    if song:
        bed, env, cm = song_layer(song, n, events, final_t); y = y + bed; env = (env, cm)
        y = y / max(1.0, np.abs(y).max() / 0.97)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-i', '-', out], input=y.astype(np.float32).tobytes(), check=True)
    return env


# ------------------------------------------------------------------ drawing
def rpath(ctx, n, r, x, y, ang):
    if n == 0: ctx.new_path(); ctx.arc(x, y, r, 0, 2 * math.pi); return
    rr = r * 0.16; v = verts(n, r - rr, ang)
    ctx.new_path(); ctx.move_to(x + v[0][0], y + v[0][1])
    for px, py in v[1:]: ctx.line_to(x + px, y + py)
    ctx.close_path(); ctx._rr = rr


def draw_shape(ctx, th, lv, x, y, ang, scale=1.0, alpha=1.0, label='', em=None):
    n = th['sides'][lv]; r = rad(lv) * scale; col = hexc(th['cols'][lv])
    if lv == LEVELS - 1:                          # final: glowing white circle
        g = cairo.RadialGradient(x, y, r * 0.4, x, y, r * 1.9); g.add_color_stop_rgba(0, 1, 1, 1, 0.35 * alpha); g.add_color_stop_rgba(1, 1, 1, 1, 0)
        ctx.set_source(g); ctx.new_path(); ctx.arc(x, y, r * 1.9, 0, 2 * math.pi); ctx.fill()
    rpath(ctx, n, r, x, y, ang)
    g = cairo.LinearGradient(x, y - r, x, y + r)
    hi = tuple(min(1, c * 1.12 + 0.06) for c in col); lo = tuple(c * 0.78 for c in col)
    g.add_color_stop_rgba(0, *hi, alpha); g.add_color_stop_rgba(1, *lo, alpha)
    ctx.set_source(g); ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.set_line_width(2 * r * 0.16 if n else 0.1); ctx.fill_preserve(); ctx.stroke()
    # soft highlight
    ctx.save(); ctx.translate(x - r * 0.28, y - r * 0.38); ctx.scale(1.0, 0.55); ctx.new_path(); ctx.arc(0, 0, r * 0.26, 0, 2 * math.pi); ctx.restore()
    ctx.set_source_rgba(1, 1, 1, 0.22 * alpha); ctx.fill()
    if em is not None:                                      # item emoji inside the shape
        sz = r * (1.15 if n else 1.25); sc = sz / 128
        ctx.save(); ctx.translate(x, y); ctx.scale(sc, sc); ctx.set_source_surface(em, -64, -64); ctx.paint_with_alpha(alpha); ctx.restore()
        return
    lab = money(VALUES[lv]) if label == '' else label
    if not lab: return
    ctx.select_font_face('Anton', cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(100); w100 = ctx.text_extents(lab)[4]
    fs = min(r * 0.95, 100 * r * (1.05 if n == 4 else 1.25 if lv < LEVELS - 1 else 1.45) / w100); ctx.set_font_size(fs)
    e = ctx.text_extents(lab); tx, ty = x - e[4] / 2, y + e[3] * 0.0 + fs * 0.36
    ctx.move_to(tx + 2, ty + 3); ctx.set_source_rgba(0, 0, 0, 0.25 * alpha); ctx.show_text(lab)
    dark = lv == LEVELS - 1
    ctx.move_to(tx, ty); ctx.set_source_rgba(*((0.12, 0.12, 0.14) if dark else (1, 1, 1)), alpha); ctx.show_text(lab)


def text_c(ctx, s, x, y, size, rgba, fam='Inter Display', bold=True):
    ctx.select_font_face(fam, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL); ctx.set_font_size(size)
    e = ctx.text_extents(s); ctx.move_to(x - e[4] / 2, y); ctx.set_source_rgba(*rgba); ctx.show_text(s)


def render(th, sim, dur, audio, out, seed, earn=None, env=None):
    frames, events = sim['frames'], sim['events']
    merges = [e for e in events if e[0] == 'merge']; rng = np.random.default_rng(seed)
    parts = []                                    # splash droplets
    for e in merges:
        lv = e[2]; k = 10 + 4 * lv
        for j in range(k):
            a = rng.uniform(0, 2 * math.pi); sp = rng.uniform(250, 650 + 120 * lv)
            parts.append((e[1], e[3], e[4], math.cos(a) * sp, math.sin(a) * sp - 300, rng.uniform(5, 11 + lv), lv))
    parts = np.array(parts) if parts else np.zeros((0, 7))
    base = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H); bc = cairo.Context(base)
    bc.set_source_rgb(*th['bg']); bc.paint()
    acc = hexc(th['cols'][0]); g = cairo.RadialGradient(CX, CY, RING * 0.2, CX, CY, RING * 1.5)
    g.add_color_stop_rgba(0, *acc, 0.10); g.add_color_stop_rgba(1, *acc, 0); bc.set_source(g); bc.paint()
    nfr = int(dur * FPS)
    ff = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgra', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                           '-i', audio, '-c:v', 'libx264', '-preset', 'medium', '-crf', '17', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k',
                           '-shortest', '-movflags', '+faststart', out], stdin=subprocess.PIPE)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); ctx = cairo.Context(surf)
    mt = np.array([e[1] for e in merges]); ml = np.array([e[2] for e in merges])
    for fi in range(nfr):
        t = fi / FPS; st = frames[min(len(frames) - 1, int(t * 60))]
        # camera shake on big merges
        sx = sy = 0.0
        for e in merges:
            ag = t - e[1]
            if 0 <= ag < 0.35 and e[2] >= 3:
                amp = (e[2] - 2) * 7 * math.exp(-ag * 10); sx += amp * math.sin(ag * 90); sy += amp * math.cos(ag * 77)
        bz = float(env[0][min(len(env[0]) - 1, fi)]) if env is not None else 0.0
        op = float(env[1][min(len(env[1]) - 1, fi)]) if env is not None else 0.0      # song is 'open' -> bigger pulse
        bz *= 1 + 0.6 * op
        sx += 3.5 * bz * math.sin(t * 61); sy += 3.5 * bz * math.cos(t * 53)
        ctx.set_source_surface(base, 0, 0); ctx.paint()
        ctx.save(); ctx.translate(sx, sy)
        # ring pulses on merges
        pulse = sum(math.exp(-(t - e[1]) * 8) * (0.4 + 0.15 * e[2]) for e in merges if 0 <= t - e[1] < 0.6)
        rr = RING + 12 + 24 * bz
        ctx.new_path(); ctx.arc(CX, CY, rr, 0, 2 * math.pi); ctx.set_line_width(10 + 6 * pulse + 14 * bz); ctx.set_source_rgba(1, 1, 1, 0.92); ctx.stroke()
        ctx.new_path(); ctx.arc(CX, CY, rr, 0, 2 * math.pi); ctx.set_line_width(26 + 20 * pulse + 70 * bz); ctx.set_source_rgba(1, 1, 1, 0.06 + 0.1 * pulse + 0.22 * bz); ctx.stroke()
        # shockwave rings
        for e in merges:
            ag = t - e[1]
            if 0 <= ag < 0.5:
                f = ag / 0.5; col = hexc(th['cols'][e[2]])
                ctx.new_path(); ctx.arc(e[3], e[4], rad(e[2]) * (0.9 + 1.6 * f ** 0.6), 0, 2 * math.pi)
                ctx.set_line_width(14 * (1 - f) + 1); ctx.set_source_rgba(*col, 0.8 * (1 - f)); ctx.stroke()
        # shapes (new ones pop in)
        tags = []
        for (oid, lv, x, y, a, born) in st:
            ag = t - born; sc = 1.0
            if 0 <= ag < 0.22 and lv > 0: sc = 0.7 + 0.3 * (1 - math.exp(-ag * 14)) + 0.18 * math.sin(min(1, ag / 0.22) * math.pi)
            elif 0 <= ag < 0.15 and lv == 0: sc = 0.5 + 0.5 * ag / 0.15
            lab = ''
            if earn: lab = money_c(earn['per_sec'] * sim['final_t']) if lv == LEVELS - 1 else None
            draw_shape(ctx, th, lv, x, y, a, sc, label=lab, em=th['EM'][lv] if th.get('EM') else None)
            if th.get('EM'): tags.append((lv, x, y, sc))
        # droplets
        if len(parts):
            m = (t >= parts[:, 0]) & (t < parts[:, 0] + 0.7)
            for (t0, x0, y0, vx, vy, r0, lv) in parts[m]:
                ag = t - t0; x = x0 + vx * ag; y = y0 + vy * ag + 1400 * ag * ag; life = 1 - ag / 0.7
                ctx.new_path(); ctx.arc(x, y, r0 * (0.4 + 0.6 * life), 0, 2 * math.pi); ctx.set_source_rgba(*hexc(th['cols'][int(lv)]), 0.95 * life); ctx.fill()
        for (lv, x, y, sc) in tags:                           # value above every shape
            r = rad(lv) * sc; lab = money(VALUES[lv]); fs = 34 + 9 * lv if lv < LEVELS - 1 else 64
            ctx.select_font_face('Anton'); ctx.set_font_size(fs); e = ctx.text_extents(lab)
            tx, ty = x - e[4] / 2, y - r - 14
            ctx.move_to(tx + 3, ty + 3); ctx.set_source_rgba(0, 0, 0, 0.45); ctx.show_text(lab)
            ctx.move_to(tx, ty); ctx.set_source_rgba(1, 1, 1, 1); ctx.show_text(lab)
        ctx.restore()
        # flash on the final merge
        if sim['final_t'] is not None:
            ag = t - sim['final_t']
            if 0 <= ag < 0.6: ctx.set_source_rgba(1, 1, 1, 0.55 * (1 - ag / 0.6)); ctx.paint()
        if earn:                                   # HUD: who + rate + live counter (stops at the final merge)
            te = min(t, sim['final_t']); v = earn['per_sec'] * te; ft = sim['final_t']
            text_c(ctx, earn['name'].upper(), W / 2, 215, 74, (1, 1, 1, 0.97), fam='Anton', bold=False)
            text_c(ctx, earn['line'], W / 2, 280, 40, (1, 1, 1, 0.62))
            pop = 1 + 0.22 * math.exp(-(t - ft) * 5) if t >= ft else 1.0
            text_c(ctx, money_c(v), W / 2, 420, int(128 * pop), (0.42, 1.0, 0.55, 1.0), fam='Anton', bold=False)
            if t >= ft:
                a_ = min(1, (t - ft) / 0.4); text_c(ctx, earn.get('end', 'earned while you watched this'), W / 2, CY + RING + 120, 46, (1, 1, 1, 0.9 * a_))
            surf.flush(); ff.stdin.write(bytes(surf.get_data())); continue
        # HUD: hook title + current biggest value; floating "x²" over each merge
        text_c(ctx, th['title'], W / 2, 300, 58, (1, 1, 1, 0.93))
        done = [e for e in merges if e[1] <= t]; top = max([e[2] for e in done] or [0])
        lt = max([e[1] for e in done if e[2] == top] or [-9]); pop = 1 + 0.35 * math.exp(-(t - lt) * 7)
        col = (1, 1, 1) if top == 0 else hexc(th['cols'][top]) if top < LEVELS - 1 else (1, 0.86, 0.35)
        text_c(ctx, money(VALUES[top]), W / 2, 445, int(110 * pop), (*col, 1.0), fam='Anton', bold=False)
        if th.get('cmp'):                           # what that money buys
            ag = t - lt if top else t; a_ = min(1, ag / 0.25); cp = th['cmp'][top]
            text_c(ctx, cp, W / 2, 520 + 18 * (1 - a_), 44 if top < LEVELS - 1 else 48, (1, 1, 1, 0.85 * a_))
        for e in merges:
            ag = t - e[1]
            if any(e2[2] > e[2] and (0 <= e2[1] - e[1] < 0.5 or (e2[2] >= 4 and abs(e2[1] - e[1]) < 0.9)) for e2 in merges): continue   # only the biggest label
            if 0 <= ag < 0.9:
                f = ag / 0.9; a_ = min(1, (1 - f) * 2.2); yy = e[4] - rad(e[2]) - 30 - 160 * f ** 0.6
                text_c(ctx, money(VALUES[e[2] - 1]) + '²', e[3], yy, int(46 + 8 * e[2]), (1, 0.9, 0.4, a_), fam='Anton', bold=False)
        surf.flush(); ff.stdin.write(bytes(surf.get_data()))
    ff.stdin.close(); ff.wait()


def beat_grid(song, w0, dur):
    import librosa
    y, sr = librosa.load(song, sr=22050, offset=w0, duration=dur + 1)
    tempo, bt = librosa.beat.beat_track(y=y, sr=sr, units='time')
    bt = list(bt)
    if len(bt) < 4: return list(np.arange(0.25, dur, 0.25))
    step = float(np.median(np.diff(bt)))
    half = sorted(set([round(b, 3) for b in bt] + [round(b + step / 2, 3) for b in bt]))
    return [b for b in half if b < dur + 2]


def pick_window(song, dur):
    import librosa
    y, sr = librosa.load(song, sr=22050); rms = librosa.feature.rms(y=y, hop_length=512)[0]; tr = np.arange(len(rms)) * 512 / sr
    total = len(y) / sr
    if total <= dur + 1: return 0.0
    best, bw = -1, 0.0
    for w0 in np.arange(0, total - dur, 0.5):
        m = (tr >= w0) & (tr < w0 + dur); v = rms[m].mean() + 0.5 * rms[(tr >= w0) & (tr < w0 + 2)].mean()
        if v > best: best, bw = v, w0
    return float(bw)


def make(out, theme='cube', seed=0, target=27.0, tries=60, earn=None, cmp=None, song=None, variety=False):
    th = varied(theme, seed) if variety else dict(THEMES[theme]); best = None
    if cmp:
        from battle import emoji_surfaces
        th['EM'] = emoji_surfaces(lst=[c[0] for c in cmp]); th['cmp'] = [c[1] for c in cmp]
    for k in range(tries):
        sim = simulate(th, target + 4.0, seed * 1000 + k)
        if not sim['ok'] or sim['final_t'] is None: continue
        score = -abs(sim['final_t'] - target)
        if best is None or score > best[0]: best = (score, sim, seed * 1000 + k)
        if abs(sim['final_t'] - target) < 1.0: break
    if best is None: raise RuntimeError('keine gute Simulation gefunden')
    sim = best[1]; L = sim['final_t'] + 2.8
    tmp = out[:-4] + '_a.wav'; env = mix(L, sim['events'], tmp, song, sim['final_t'])
    render(th, sim, L, tmp, out, best[2], earn, env); os.remove(tmp)
    return dict(final_t=round(sim['final_t'], 2), length=round(L, 2), spawned=sim['spawned'], seed=best[2], sides=th['sides'], pal=th.get('pal'), title=th['title'])


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('out'); ap.add_argument('--theme', default='cube')
    ap.add_argument('--seed', type=int, default=0); ap.add_argument('--final', type=float, default=27.0)
    ap.add_argument('--earn', help='key from facts.json: live-earnings version'); ap.add_argument('--song')
    a = ap.parse_args(); earn = None
    if a.earn:
        f = next(x for x in json.load(open(os.path.join(HERE, 'facts.json'))) if x['key'] == a.earn)
        earn = dict(name=f['name'], per_sec=f['per_year'] / 31536000, line=f['line'], end=f.get('end', 'earned while you watched this'))
    cmp = None
    if not earn:                                       # random but true comparisons, one per level
        pool = json.load(open(os.path.join(HERE, 'compare.json'))); r = random.Random(a.seed)
        cmp = [r.choice(pool[str(k)]) for k in range(LEVELS)]
    print(make(a.out, a.theme, a.seed, a.final, earn=earn, cmp=cmp, song=a.song))
