#!/usr/bin/env python3
"""1 vs 1 money battle: two balls race down an arena with slanted ramps and pegs.
Every "x2" coin they touch doubles their money and turns them into a more valuable item (apple -> bus ticket -> burger ...).
Richest at the finish wins.      python battle.py OUT.mp4 [--seed N]"""
import os, sys, math, json, random, argparse, subprocess
import numpy as np, pymunk, cairocffi as cairo
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, FPS, SR = 1080, 1920, 60, 44100
SFX = os.path.join(HERE, 'sfx', 'fm')
EMOJI_FONT = '/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf'
LEFT, RIGHT = 70, W - 70
TOP_Y, HUD = 0, 700                       # HUD band at the top of the screen
# value tiers: $2 * 2^k  ->  item (rough real price)
ITEMS = [('🍎', 'apple'), ('🚌', 'bus ticket'), ('🍔', 'burger'), ('🍕', 'pizza'), ('🎬', 'movie night'), ('🎮', 'video game'),
         ('👟', 'sneakers'), ('🎧', 'headphones'), ('📱', 'phone'), ('💻', 'laptop'), ('🛵', 'scooter'), ('🏍', 'motorbike'),
         ('💍', 'diamond ring'), ('🚗', 'car'), ('🛥', 'boat'), ('🏠', 'house')]
P1 = dict(name='PINK', col=(0.95, 0.33, 0.49)); P2 = dict(name='MINT', col=(0.36, 0.90, 0.74))
BG = (0.10, 0.10, 0.11)


def val(k): return 2 * 2 ** k
def money(v): return f'${v:,}'


# ------------------------------------------------------------------ course
def build_course(rnd):
    ramps, pegs, coins, spinners, bumps = [], [], [], [], []
    y = 900; side = rnd.choice([0, 1]); n = 0
    while y < 5000:
        L = rnd.uniform(640, 720); drop = rnd.uniform(220, 300)
        if side == 0: a, b = (LEFT, y), (LEFT + L, y + drop)
        else: a, b = (RIGHT, y), (RIGHT - L, y + drop)
        ramps.append((a, b))
        has_sp = False
        for f in rnd.sample([0.45, 0.65], rnd.randint(1, 2)):      # small bumps on the ramp: ball hops and slows down
            bumps.append((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f - 4))
        # coins sit just above the ramp (balls roll through them)
        for f in rnd.sample([0.3, 0.85] if has_sp else [0.35, 0.6, 0.85], 1):
            cx = a[0] + (b[0] - a[0]) * f; cy = a[1] + (b[1] - a[1]) * f - 62; coins.append([cx, cy - 10])
        # pegs in the gap under the ramp end, sometimes a coin among them
        gx = (b[0] + (RIGHT if side == 0 else LEFT)) / 2
        if rnd.random() < 0.5: pegs.append((gx + (1 if side == 0 else -1) * rnd.uniform(40, 70), b[1] + 60))   # bumper right below the drop, beside the gap
        if rnd.random() < 0.45: coins.append([gx + rnd.uniform(-40, 40), b[1] + 70])
        y = b[1] + rnd.uniform(200, 260); side = 1 - side; n += 1
    finish = y + 260
    return ramps, pegs, coins, finish, spinners, bumps


def simulate(seed, t_max=34.0):
    rnd = random.Random(seed); sp = pymunk.Space(); sp.gravity = (0, 1700); sp.iterations = 25
    ramps, pegs, coins, finish, spinners, bumps = build_course(rnd)
    for bp in bumps:
        c = pymunk.Circle(sp.static_body, 17, bp); c.elasticity = 0.5; c.friction = 0.8; sp.add(c)
    for (sx, sy, w) in spinners:
        kb = pymunk.Body(body_type=pymunk.Body.KINEMATIC); kb.position = (sx, sy); kb.angular_velocity = w; sp.add(kb)
        for ang in (0, math.pi / 2):
            d = (64 * math.cos(ang), 64 * math.sin(ang)); sg = pymunk.Segment(kb, (-d[0], -d[1]), d, 9); sg.elasticity = 0.5; sg.friction = 0.6; sp.add(sg)
    def seg(a, b, r=11, fr=0.9, el=0.25):
        s = pymunk.Segment(sp.static_body, a, b, r); s.friction = fr; s.elasticity = el; sp.add(s)
    seg((LEFT, -400), (LEFT, finish + 600)); seg((RIGHT, -400), (RIGHT, finish + 600))
    for a, b in ramps: seg(a, b)
    for p in pegs:
        c = pymunk.Circle(sp.static_body, 20, p); c.elasticity = 0.6; c.friction = 0.4; sp.add(c)
    seg((LEFT, finish + 420), (RIGHT, finish + 420))
    balls = []
    for i, x in enumerate((W / 2 - 120, W / 2 + 120)):
        b = pymunk.Body(1, pymunk.moment_for_circle(1, 0, 54)); b.position = (x, 640); b.velocity = (rnd.uniform(-120, 120), 0)
        s = pymunk.Circle(b, 54); s.elasticity = 0.45; s.friction = 0.7; sp.add(b, s); balls.append(dict(b=b, s=s, k=0, fin=None))
    taken = [None] * len(coins); events = []; frames = []; dt = 1 / 240.0; t = 0.0; lastv = [None, None]; lasthit = [-1, -1]
    while t < t_max:
        sp.step(dt); t += dt
        for i, B in enumerate(balls):
            v = B['b'].velocity
            if lastv[i] is not None and (v - lastv[i]).length > 520 and t - lasthit[i] > 0.15:
                lasthit[i] = t; events.append(('hit', t, i, float(B['b'].position.x), float(B['b'].position.y), float(min(1.0, (v - lastv[i]).length / 1400))))
            lastv[i] = pymunk.Vec2d(v.x, v.y)
        for i, B in enumerate(balls):
            p = B['b'].position
            for ci, c in enumerate(coins):
                if taken[ci] is None and (p.x - c[0]) ** 2 + (p.y - c[1]) ** 2 < (B['s'].radius + 40) ** 2:
                    taken[ci] = (i, t); B['k'] += 1; events.append(('coin', t, i, B['k'], c[0], c[1]))
                    r = min(76, 54 + 2.0 * B['k'])                    # grows a little with value
                    if abs(r - B['s'].radius) > 0.5:
                        sp.remove(B['s']); B['s'] = pymunk.Circle(B['b'], r); B['s'].elasticity = 0.45; B['s'].friction = 0.7; sp.add(B['s'])
            if B['fin'] is None and p.y > finish: B['fin'] = t; events.append(('finish', t, i))
            v = B['b'].velocity                                      # keep it lively: no getting stuck
            if v.length < 40 and t > 1:
                B['stuck'] = B.get('stuck', 0) + dt
                if B['stuck'] > 0.4: B['b'].velocity = (rnd.choice([-1, 1]) * 380, -420); B['stuck'] = 0
        if int(round(t * 240)) % 4 == 0:
            frames.append([(float(B['b'].position.x), float(B['b'].position.y), float(B['b'].angle), B['k'], float(B['s'].radius)) for B in balls])
        if all(B['fin'] is not None for B in balls) and t > max(B['fin'] for B in balls) + 0.2: break
    ks = [B['k'] for B in balls]; fins = [B['fin'] for B in balls]
    lead = [ev[2] for ev in events if ev[0] == 'coin']
    hist = []; cur = [0, 0]
    for ev in events:
        if ev[0] == 'coin': cur[ev[2]] = ev[3]; hist.append(0 if cur[0] > cur[1] else 1 if cur[1] > cur[0] else -1)
    changes = sum(1 for a, b in zip([h for h in hist if h >= 0], [h for h in hist if h >= 0][1:]) if a != b)
    winner = 0 if ks[0] > ks[1] else 1 if ks[1] > ks[0] else (0 if (fins[0] or 99) < (fins[1] or 99) else 1)
    return dict(frames=frames, events=events, ramps=ramps, pegs=pegs, spinners=spinners, bumps=bumps, coins=coins, taken=taken, finish=finish, ks=ks, fins=fins,
                winner=winner, changes=changes, end=max(f for f in fins if f) if all(fins) else None)


# ------------------------------------------------------------------ audio
def load_wav(path):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-'], capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.float32).reshape(-1, 2)


def pitch(x, semis):
    f = 2 ** (semis / 12); idx = np.arange(0, len(x) - 1, f)
    return np.stack([np.interp(idx, np.arange(len(x)), x[:, c]) for c in (0, 1)], 1).astype(np.float32)


def coin_sound(k):
    if k <= 2: return [('money-coin-drop.flac', 0.55, 2 * k)]
    if k <= 4: return [('money-coin-stack.flac', 0.6, k - 3), ('pop-small-bubble.flac', 0.3, 0)]
    if k <= 6: return [('money-notes.flac', 0.7, 0), ('money-coin-drop.flac', 0.4, 3)]
    if k <= 8: return [('money-register.flac', 0.8, k - 7), ('shimmer-short-bright.flac', 0.35, 0)]
    return [('money-register.flac', 0.95, min(5, k - 8)), ('money-coins-pour.flac', 0.6, 0), ('boom-hit-soft.flac', 0.5, 0)]


def song_bed(song, n):
    import librosa
    yy, sr = librosa.load(song, sr=22050); rms = librosa.feature.rms(y=yy, hop_length=512)[0]; tr = np.arange(len(rms)) * 512 / sr
    dur = n / SR; total = len(yy) / sr; w0 = 0.0
    if total > dur + 1:
        sc = [(rms[(tr >= w) & (tr < w + dur)].mean(), w) for w in np.arange(0, total - dur, 0.5)]; w0 = max(sc)[1]
    bed = load_wav(song)[int(w0 * SR):int(w0 * SR) + n].copy()
    if len(bed) < n: bed = np.vstack([bed, np.zeros((n - len(bed), 2), np.float32)])
    fi, fo = int(0.3 * SR), int(1.5 * SR); bed[:fi] *= np.linspace(0, 1, fi)[:, None]; bed[-fo:] *= np.linspace(1, 0, fo)[:, None]
    return bed / (np.abs(bed).max() + 1e-9)


def mix(dur, sim, out, song=None):
    n = int(dur * SR); y = np.zeros((n, 2), np.float32); cache = {}; lasthit = {}
    def put(f, t, g, st=0, pan=0.0):
        key = (f, st); cache.setdefault(key, pitch(load_wav(os.path.join(SFX, f)), st)); x = cache[key]
        i = int(t * SR); j = min(n, i + len(x))
        if 0 <= i < n: y[i:j, 0] += x[:j - i, 0] * g * (1 - pan); y[i:j, 1] += x[:j - i, 1] * g * (1 + pan)
    for ev in sim['events']:
        if ev[0] == 'coin':
            for f, g, st in coin_sound(ev[3]): put(f, ev[1], g, st, pan=-0.35 if ev[2] == 0 else 0.35)
        elif ev[0] == 'finish': put('boom-hit-medium.flac', ev[1], 0.6)
        elif ev[0] == 'hit' and ev[5] > 0.4 and ev[1] - lasthit.get(ev[2], -9) > 0.6:     # only hard hits, not every bump
            lasthit[ev[2]] = ev[1]; put('pop-small-out.flac', ev[1], 0.03 + 0.05 * ev[5], int(-3 + 6 * ev[5]), pan=-0.3 if ev[2] == 0 else 0.3)
    te = sim['end'] + 0.3
    for f, g in (('money-register.flac', 1.0), ('money-coins-pour.flac', 0.9), ('boom-drop-strong.flac', 0.9),
                 ('celebration-confetti.flac', 0.8), ('celebration-applause-big.flac', 0.6)): put(f, te, g)
    y = y / max(1.0, np.abs(y).max() / 0.9) * 0.45            # sound effects quieter
    if song:                                                  # every song at the same, low loudness
        b = song_bed(song, n); b = b / (np.sqrt((b ** 2).mean()) + 1e-9) * 0.013; y = y + np.clip(b, -0.3, 0.3)
    y = y / max(1.0, np.abs(y).max() / 0.97)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-i', '-', out], input=y.astype(np.float32).tobytes(), check=True)


# ------------------------------------------------------------------ drawing
def emoji_surfaces(size=128, lst=None):
    f = ImageFont.truetype(EMOJI_FONT, 109); out = []
    for e in (lst or [x[0] for x in ITEMS]):
        im = Image.new('RGBA', (136, 136), (0, 0, 0, 0)); ImageDraw.Draw(im).text((0, 4), e, font=f, embedded_color=True)
        im = im.crop(im.getbbox()).resize((size, size), Image.LANCZOS)
        a = np.asarray(im).astype(np.float32); a[..., :3] *= a[..., 3:] / 255.0
        bgra = np.ascontiguousarray(a[..., [2, 1, 0, 3]].astype(np.uint8))
        s = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size); np.ndarray((size, size, 4), np.uint8, s.get_data(), strides=(s.get_stride(), 4, 1))[:] = bgra
        s.mark_dirty(); out.append(s)
    return out


def text_c(ctx, s, x, y, size, rgba, fam='Anton', outline=0):
    ctx.select_font_face(fam, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if fam != 'Anton' else cairo.FONT_WEIGHT_NORMAL); ctx.set_font_size(size)
    e = ctx.text_extents(s); ctx.move_to(x - e[4] / 2, y)
    if outline:
        ctx.text_path(s); ctx.set_line_join(cairo.LINE_JOIN_ROUND); ctx.set_line_width(outline); ctx.set_source_rgba(0.04, 0.04, 0.05, rgba[3] * 0.95)
        ctx.stroke_preserve(); ctx.set_source_rgba(*rgba); ctx.fill(); return e[4]
    ctx.set_source_rgba(*rgba); ctx.show_text(s); return e[4]


def rrect(ctx, x, y, w, h, r):
    ctx.new_path(); ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0); ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi); ctx.arc(x + r, y + r, r, math.pi, 1.5 * math.pi); ctx.close_path()


def render(sim, dur, audio, out, mu):
    EM = emoji_surfaces(); frames = sim['frames']; coins = sim['coins']; taken = sim['taken']
    EMB = emoji_surfaces(lst=[mu['ea'], mu['eb']])
    cev = [e for e in sim['events'] if e[0] == 'coin']; hev = [e for e in sim['events'] if e[0] == 'hit']
    P = (dict(P1, name=mu['a']), dict(P2, name=mu['b']))
    rng2 = np.random.default_rng(7); sparks = []
    for e in hev:
        for j in range(int(6 + 10 * e[5])):
            a = rng2.uniform(0, 2 * math.pi); v = rng2.uniform(200, 700) * (0.5 + e[5])
            sparks.append((e[1], e[3], e[4], math.cos(a) * v, math.sin(a) * v - 200, e[2]))
    sparks = np.array(sparks) if sparks else np.zeros((0, 6))
    ff = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgra', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                           '-i', audio, '-c:v', 'libx264', '-preset', 'medium', '-crf', '17', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k',
                           '-shortest', '-movflags', '+faststart', out], stdin=subprocess.PIPE)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); ctx = cairo.Context(surf)
    cam = None; rng = np.random.default_rng(1)
    conf = [(rng.uniform(0, W), rng.uniform(-300, 0), rng.uniform(-200, 200), rng.uniform(300, 700), rng.uniform(0, 6.3), rng.integers(0, 5)) for _ in range(160)]
    CONF_C = [(0.95, 0.33, 0.49), (0.36, 0.9, 0.74), (1, 0.85, 0.3), (1, 1, 1), (0.5, 0.6, 1)]
    for fi in range(int(dur * FPS)):
        t = fi / FPS; st = frames[min(len(frames) - 1, int(t * 60))]
        ys = [b[1] for b in st]; lead = max(ys); target = max(sum(ys) / 2 - 1120, lead - 1430)
        cam = target if cam is None else cam + (target - cam) * 0.12
        cam = max(cam, -260)
        shake = sum(e[5] * 10 * math.exp(-(t - e[1]) * 14) for e in hev if 0 <= t - e[1] < 0.3)
        ctx.set_source_rgb(*BG); ctx.paint()
        ctx.save(); ctx.translate(shake * math.sin(t * 93), -cam + shake * math.cos(t * 71))
        # faint grid
        ctx.set_source_rgba(1, 1, 1, 0.035); ctx.set_line_width(2)
        for gy in range(int(cam // 120) * 120, int(cam + H) + 120, 120): ctx.move_to(LEFT, gy); ctx.line_to(RIGHT, gy)
        ctx.stroke()
        # walls, ramps, pegs
        ctx.set_line_cap(cairo.LINE_CAP_ROUND); ctx.set_source_rgba(1, 1, 1, 0.92); ctx.set_line_width(22)
        ctx.move_to(LEFT, cam - 50); ctx.line_to(LEFT, cam + H + 50); ctx.move_to(RIGHT, cam - 50); ctx.line_to(RIGHT, cam + H + 50); ctx.stroke()
        for a, b in sim['ramps']:
            if max(a[1], b[1]) < cam - 50 or min(a[1], b[1]) > cam + H + 50: continue
            ctx.move_to(*a); ctx.line_to(*b); ctx.set_line_width(22); ctx.set_source_rgba(1, 1, 1, 0.92); ctx.stroke()
        for p in sim['pegs']:
            fl = max([math.exp(-(t - e[1]) * 8) for e in hev if 0 <= t - e[1] < 0.5 and (e[3] - p[0]) ** 2 + (e[4] - p[1]) ** 2 < 120 ** 2] or [0])
            ctx.new_path(); ctx.arc(p[0], p[1], 22 + 8 * fl, 0, 2 * math.pi); ctx.set_source_rgba(1, 1, 1, 0.9); ctx.fill()
            if fl > 0.05: ctx.new_path(); ctx.arc(p[0], p[1], 40 + 40 * (1 - fl), 0, 2 * math.pi); ctx.set_line_width(6); ctx.set_source_rgba(1, 0.86, 0.3, fl); ctx.stroke()
        for bp in sim['bumps']:
            ctx.new_path(); ctx.arc(bp[0], bp[1], 19, 0, 2 * math.pi); ctx.set_source_rgba(1, 0.86, 0.3, 0.95); ctx.fill()
        # finish line
        fy = sim['finish']
        for i in range(24):
            for j in range(2):
                ctx.rectangle(LEFT + i * (RIGHT - LEFT) / 24, fy + j * 22, (RIGHT - LEFT) / 24, 22)
                ctx.set_source_rgba(*((1, 1, 1, 0.9) if (i + j) % 2 == 0 else (0, 0, 0, 0.9))); ctx.fill()
        # coins
        for ci, c in enumerate(coins):
            tk = taken[ci]
            if tk and t >= tk[1]:
                ag = t - tk[1]
                if ag < 0.6:
                    f = ag / 0.6; col = P[tk[0]]['col']
                    ctx.new_path(); ctx.arc(c[0], c[1], 34 + 90 * f ** 0.6, 0, 2 * math.pi); ctx.set_line_width(10 * (1 - f) + 1); ctx.set_source_rgba(*col, 0.9 * (1 - f)); ctx.stroke()
                    text_c(ctx, 'x2', c[0], c[1] - 40 - 120 * f, 60, (1, 0.86, 0.3, 1 - f), outline=8)
                continue
            bob = 4 * math.sin(t * 5 + ci)
            g = cairo.RadialGradient(c[0], c[1] + bob, 4, c[0], c[1] + bob, 42); g.add_color_stop_rgb(0, 1, 0.9, 0.45); g.add_color_stop_rgb(1, 0.95, 0.68, 0.12)
            ctx.new_path(); ctx.arc(c[0], c[1] + bob, 40, 0, 2 * math.pi); ctx.set_source(g); ctx.fill_preserve(); ctx.set_line_width(4); ctx.set_source_rgba(1, 0.97, 0.75, 0.9); ctx.stroke()
            text_c(ctx, 'x2', c[0], c[1] + bob + 16, 42, (0.45, 0.25, 0.02, 1))
        # sparks
        if len(sparks):
            m = (t >= sparks[:, 0]) & (t < sparks[:, 0] + 0.45)
            for (t0, x0, y0, vx, vy, who) in sparks[m]:
                ag = t - t0; life = 1 - ag / 0.45; x = x0 + vx * ag; y = y0 + vy * ag + 900 * ag * ag
                ctx.new_path(); ctx.move_to(x, y); ctx.line_to(x - vx * 0.03, y - (vy + 1800 * ag) * 0.03); ctx.set_line_width(5 * life + 1)
                ctx.set_source_rgba(*P[int(who)]['col'], life); ctx.stroke()
        # trails
        fi60 = min(len(frames) - 1, int(t * 60))
        for i in range(2):
            pts = [frames[max(0, fi60 - j * 2)][i] for j in range(14)]
            for j in range(len(pts) - 1):
                f = 1 - j / 14; ctx.new_path(); ctx.move_to(pts[j][0], pts[j][1]); ctx.line_to(pts[j + 1][0], pts[j + 1][1])
                ctx.set_line_width(pts[j][4] * 1.3 * f); ctx.set_source_rgba(*P[i]['col'], 0.22 * f); ctx.stroke()
        # balls
        for i, (x, y, a, k, r) in enumerate(st):
            col = P[i]['col']; last = [e[1] for e in cev if e[2] == i and e[1] <= t]
            pop = 1 + (0.35 * math.exp(-(t - last[-1]) * 9) if last else 0)
            g = cairo.RadialGradient(x, y, r * 0.5, x, y, r * 2.0); g.add_color_stop_rgba(0, *col, 0.45); g.add_color_stop_rgba(1, *col, 0)
            ctx.set_source(g); ctx.new_path(); ctx.arc(x, y, r * 2.0, 0, 2 * math.pi); ctx.fill()
            ctx.new_path(); ctx.arc(x, y, r * pop, 0, 2 * math.pi); ctx.set_source_rgb(*[c * 0.35 for c in col]); ctx.fill_preserve()
            ctx.set_line_width(7); ctx.set_source_rgb(*col); ctx.stroke()
            es = EM[min(k, len(ITEMS) - 1)]; sc = (r * pop * 1.45) / 128
            ctx.save(); ctx.translate(x, y); ctx.rotate(a * 0.25); ctx.scale(sc, sc); ctx.set_source_surface(es, -64, -64); ctx.paint(); ctx.restore()
            text_c(ctx, P[i]['name'], x, y - r * pop - 22, 50, (*col, 1.0), outline=10)
        ctx.restore()
        # ---- HUD
        # (no solid band any more: the arena fills the whole frame, only the text floats in TikTok's safe area)
        text_c(ctx, 'WHO IS WINNING?', W / 2, 300, 96, (1, 1, 1, 1), outline=12)
        ks = [b[3] for b in st]
        for i in range(2):
            x0 = 60 + i * 500; col = P[i]['col']; k = ks[i]; leading = ks[i] > ks[1 - i]
            last = [e[1] for e in cev if e[2] == i and e[1] <= t]; pop = 1 + (0.18 * math.exp(-(t - last[-1]) * 8) if last else 0)
            rrect(ctx, x0, 345, 460, 300, 40); ctx.set_source_rgba(0.07, 0.07, 0.08, 0.82); ctx.fill_preserve()
            ctx.set_source_rgba(*col, 0.32 if leading else 0.16); ctx.fill_preserve()
            ctx.set_line_width(7 if leading else 3); ctx.set_source_rgba(*col, 1 if leading else 0.55); ctx.stroke()
            sc = 92 / 128; ctx.save(); ctx.translate(x0 + 80, 425); ctx.scale(sc, sc); ctx.set_source_surface(EMB[i], -64, -64); ctx.paint(); ctx.restore()
            nm = P[i]['name']; ctx.select_font_face('Anton'); fs = 64
            ctx.set_font_size(fs)
            while ctx.text_extents(nm)[4] > 320 and fs > 30: fs -= 2; ctx.set_font_size(fs)
            ctx.move_to(x0 + 138, 448); ctx.set_source_rgb(*col); ctx.show_text(nm)
            es = EM[min(k, len(ITEMS) - 1)]; sc = 96 * pop / 128
            ctx.save(); ctx.translate(x0 + 80, 560); ctx.scale(sc, sc); ctx.set_source_surface(es, -64, -64); ctx.paint(); ctx.restore()
            ctx.set_font_size(86 * pop); ctx.move_to(x0 + 138, 592); ctx.set_source_rgb(1, 1, 1); ctx.show_text(money(val(k)))
            if leading:
                rrect(ctx, x0 + 300, 326, 140, 44, 22); ctx.set_source_rgb(*col); ctx.fill()
                ctx.set_font_size(30); e_ = ctx.text_extents('LEADING'); ctx.move_to(x0 + 370 - e_[4] / 2, 359); ctx.set_source_rgb(0.08, 0.08, 0.1); ctx.show_text('LEADING')
        text_c(ctx, 'VS', W / 2, 510, 56, (1, 1, 1, 0.9))
        # ---- result
        te = sim['end'] + 0.3
        if t >= te:
            ag = t - te; w = sim['winner']; col = P[w]['col']
            ctx.set_source_rgba(0, 0, 0, min(0.55, ag * 1.5)); ctx.rectangle(0, 0, W, H); ctx.fill()
            for (x0, y0, vx, vy, ph, ci) in conf:
                x = x0 + vx * ag + 30 * math.sin(ag * 4 + ph); y = 300 + y0 + vy * ag
                ctx.save(); ctx.translate(x, y); ctx.rotate(ph + ag * 6); ctx.rectangle(-9, -5, 18, 10); ctx.set_source_rgb(*CONF_C[ci]); ctx.fill(); ctx.restore()
            pop = 1 + 0.3 * math.exp(-ag * 6); k = ks[w]
            es = EM[min(k, len(ITEMS) - 1)]; sc = 300 * pop / 128
            ctx.save(); ctx.translate(W / 2, 1150); ctx.scale(sc, sc); ctx.set_source_surface(es, -64, -64); ctx.paint(); ctx.restore()
            ctx.select_font_face('Anton'); fsz = int(150 * pop); ctx.set_font_size(fsz)
            while ctx.text_extents(f"{P[w]['name']} WINS!")[4] > W - 80: fsz -= 4; ctx.set_font_size(fsz)
            text_c(ctx, f"{P[w]['name']} WINS!", W / 2, 920, fsz, (*col, 1), outline=14)
            text_c(ctx, money(val(k)) + ' · ' + ITEMS[min(k, len(ITEMS) - 1)][1], W / 2, 1400, 70, (1, 1, 1, 1), outline=10)
        surf.flush(); ff.stdin.write(bytes(surf.get_data()))
    ff.stdin.close(); ff.wait()


def make(out, seed=0, tries=80, mu=None, song=None):
    best = None
    for k in range(tries):
        s = seed * 1000 + k; sim = simulate(s)
        if sim['end'] is None or not (17 <= sim["end"] <= 28): continue
        score = 2 * min(sim['changes'], 4) - abs(sim['ks'][0] - sim['ks'][1]) * 0.8 + (1 if sim['ks'][0] != sim['ks'][1] else -3) - abs(sim['end'] - 25) * 0.2
        if best is None or score > best[0]: best = (score, sim, s)
    if best is None: raise RuntimeError('kein gutes Rennen gefunden')
    sim = best[1]; L = sim['end'] + 3.6
    tmp = out[:-4] + '_a.wav'; mix(L, sim, tmp, song); render(sim, L, tmp, out, mu); os.remove(tmp)
    return dict(seed=best[2], end=round(sim['end'], 1), ks=sim['ks'], changes=sim['changes'], winner=(mu['a'], mu['b'])[sim['winner']])


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('out'); ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--match', type=int, default=None); ap.add_argument('--song')
    a = ap.parse_args(); M = json.load(open(os.path.join(HERE, 'matchups.json')))
    mu = M[a.match if a.match is not None else random.Random(a.seed).randrange(len(M))]
    if random.Random(a.seed + 7).random() < 0.5: mu = dict(a=mu['b'], ea=mu['eb'], b=mu['a'], eb=mu['ea'])   # random side
    print(make(a.out, a.seed, mu=mu, song=a.song))
