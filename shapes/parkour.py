#!/usr/bin/env python3
"""PARKOUR RACE (triangletho since 23.12.): two team balls race through a parkour course - spinners, plinko pegs, moving
platforms, bounce pads, swinging hammers, conveyor belts, funnels, stairs - first one across the finish wins.
No music: only sound effects (countdown beeps, impacts, pegs, springs, a quiet rolling noise, finish + crowd).
Look: bright 'toy arena' (soft sky gradient that changes with the depth, white platforms with 3D edge + soft shadow,
coloured obstacles), team balls with flag or emoji, live 1ST/2ND badges, race progress bar, photo-finish slow motion.
Teams: countries (mu has 'ca'/'cb' = flag codes) or rivalries (mu has 'ea'/'eb' = emojis).
   python parkour.py OUT.mp4 [--seed N] [--country] [--match I]"""
import os, sys, math, json, random, argparse, subprocess, colorsys
import numpy as np, pymunk, cairocffi as cairo
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
W, H, FPS, SR = 1080, 1920, 30, 44100
LEFT, RIGHT, CX = 70, 1010, 540
R = 50                                   # ball radius
SIM_HZ = 240; REC = 4                    # physics 240 Hz, recorded at 60 Hz
T_REL = 1.35                             # countdown 3-2-1-GO, then the gate opens
SFX = os.path.join(HERE, 'sfx')
EMOJI_FONT = '/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf'
NAVY = (0.08, 0.09, 0.18)
THEMES = {'sky': ((0.60, 0.83, 1.00), (1.00, 0.84, 0.72)), 'mint': ((0.66, 0.94, 0.86), (0.72, 0.78, 1.00)),
          'lilac': ((0.84, 0.78, 1.00), (1.00, 0.79, 0.84)), 'peach': ((1.00, 0.86, 0.72), (0.70, 0.80, 1.00))}
TEAM_COLS = [((1.00, 0.33, 0.45), (0.13, 0.62, 0.98)), ((1.00, 0.52, 0.10), (0.42, 0.33, 0.95)),
             ((0.10, 0.75, 0.50), (0.95, 0.27, 0.58)), ((0.98, 0.70, 0.05), (0.20, 0.45, 0.95))]
OBST = dict(plat=(1, 1, 1), plat_edge=(0.74, 0.79, 0.90), peg=(0.27, 0.30, 0.58), spin=(1.00, 0.40, 0.42), slide=(0.06, 0.68, 0.70),
            pad=(1.00, 0.78, 0.12), ham=(0.56, 0.34, 0.88), belt=(0.20, 0.22, 0.30), boost=(0.10, 0.85, 0.55))
SIGN = dict(zigzag='ZIG ZAG', plinko='PLINKO', spinners='SPINNERS', sliders='MOVING FLOORS', bounce='BOUNCE ZONE', funnel='BOTTLENECK',
            hammers='HAMMERS', stairs='STAIRS', conveyor='CONVEYOR')


# ================================================================== course
def seg_pt_dist(p, a, b):
    ax, ay = a; bx, by = b; px, py = p; dx, dy = bx - ax, by - ay; L2 = dx * dx + dy * dy or 1e-9
    u = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2)); qx, qy = ax + u * dx, ay + u * dy
    return math.hypot(px - qx, py - qy)


def m_zigzag(E, y, rnd):
    side = rnd.choice([0, 1])
    for j in range(2):
        L = rnd.uniform(620, 700); drop = rnd.uniform(170, 220)
        a, b = ((LEFT, y), (LEFT + L, y + drop)) if side == 0 else ((RIGHT, y), (RIGHT - L, y + drop))
        E['segs'].append((a, b, 'ramp'))
        if rnd.random() < 0.6:                                   # green boost strip on the ramp
            f0 = rnd.uniform(0.35, 0.55); f1 = f0 + 0.18
            pa = (a[0] + (b[0] - a[0]) * f0, a[1] + (b[1] - a[1]) * f0); pb = (a[0] + (b[0] - a[0]) * f1, a[1] + (b[1] - a[1]) * f1)
            d = (b[0] - a[0], b[1] - a[1]); n = math.hypot(*d); E['pads'].append(dict(a=pa, b=pb, kind='boost', dir=(d[0] / n, d[1] / n)))
        y = b[1] + rnd.uniform(200, 235); side = 1 - side
    return y


def m_plinko(E, y, rnd):
    rows = 5; first = rnd.choice([0, 1])            # every gap (peg-peg and peg-wall) is wider than a ball -> nobody gets wedged
    for r in range(rows):
        yy = y + 60 + r * 150
        for x in ((250, 442, 638, 830) if (r + first) % 2 == 0 else (345, 540, 735)): E['pegs'].append((x, yy, 17))
    return y + 60 + rows * 150 + 40


def m_spinners(E, y, rnd):
    d = rnd.choice([1, -1]); w = rnd.uniform(1.8, 2.6)
    E['spin'] += [dict(x=315, y=y + 240, L=160, w=-w, ph=rnd.uniform(0, 1.5)), dict(x=765, y=y + 240, L=160, w=w, ph=rnd.uniform(0, 1.5)),   # outer sides sweep DOWN
                  dict(x=540, y=y + 640, L=205, w=w * d * 0.85, ph=rnd.uniform(0, 1.5))]
    E['segs'].append(((LEFT, y + 470), (LEFT + 150, y + 560), 'deflect')); E['segs'].append(((RIGHT, y + 470), (RIGHT - 150, y + 560), 'deflect'))
    return y + 900


def m_sliders(E, y, rnd):
    for k, dy in enumerate((180, 500)):
        E['slide'].append(dict(y=y + dy, x0=CX, A=rnd.uniform(200, 250), half=210, w=rnd.uniform(2.0, 2.8) * rnd.choice([1, -1]), ph=rnd.uniform(0, 6.28)))
    return y + 720


def m_bounce(E, y, rnd):
    hx = CX + rnd.uniform(-160, 160); fy = y + 540
    E['segs'].append(((LEFT, fy - 50), (hx - 95, fy), 'floor')); E['segs'].append(((hx + 95, fy), (RIGHT, fy - 50), 'floor'))
    for xa, xb in ((LEFT + 60, hx - 200), (hx + 200, RIGHT - 60)):
        if xb - xa < 120: continue
        ya = fy - 50 + 50 * (xa - LEFT) / max(1, hx - 95 - LEFT) if xa < hx else fy - 50 * (xa - hx - 95) / max(1, RIGHT - hx - 95)
        yb = fy - 50 + 50 * (xb - LEFT) / max(1, hx - 95 - LEFT) if xb < hx else fy - 50 * (xb - hx - 95) / max(1, RIGHT - hx - 95)
        E['pads'].append(dict(a=(xa, ya - 2), b=(xb, yb - 2), kind='bounce', hole=hx))
    return fy + 220


def m_funnel(E, y, rnd):
    gx = CX + rnd.uniform(-170, 170); gy = y + 430; hw = 76
    lo = rnd.choice([-1, 1]) * 80                              # one side ends lower -> two balls can't wedge each other into an arch
    E['segs'] += [((LEFT, y), (gx - hw, gy + max(0, lo)), 'funnel'), ((RIGHT, y), (gx + hw, gy + max(0, -lo)), 'funnel'),
                  ((gx - hw, gy + max(0, lo)), (gx - hw, gy + 170), 'funnel'), ((gx + hw, gy + max(0, -lo)), (gx + hw, gy + 170), 'funnel')]
    return gy + 330


def m_hammers(E, y, rnd):
    """two big pendulum hammers swing through a free-fall shaft and smash the balls sideways (gravity always wins: no ramp to roll back up)"""
    ph = rnd.uniform(0, 6.28); w = rnd.uniform(2.0, 2.6)
    for k, x in enumerate((330, 750)):
        E['ham'].append(dict(px=x, py=y + 10, L=330, amp=rnd.uniform(0.75, 0.95), w=w, ph=ph + k * math.pi))
    E['segs'].append(((LEFT, y + 470), (LEFT + 130, y + 560), 'deflect')); E['segs'].append(((RIGHT, y + 470), (RIGHT - 130, y + 560), 'deflect'))
    return y + 620


def m_stairs(E, y, rnd):
    ltr = rnd.random() < 0.5; n = 5
    for i in range(n):
        x0 = LEFT + i * 150 if ltr else RIGHT - i * 150; x1 = x0 + 205 if ltr else x0 - 205; yy = y + 60 + i * 115   # last step leaves a 140 px gap
        E['segs'].append(((x0, yy), (x1, yy + 30), 'step'))
    return y + 60 + n * 115 + 170


def m_conveyor(E, y, rnd):
    ltr = rnd.random() < 0.5; yy = y + 150
    a, b = ((LEFT, yy), (RIGHT - 175, yy)) if ltr else ((RIGHT, yy), (LEFT + 175, yy))
    E['segs'].append((a, b, 'beltbase')); E['belts'].append(dict(a=a, b=b, v=rnd.uniform(430, 560) * (1 if ltr else -1)))
    a2, b2 = ((RIGHT, yy + 260), (LEFT + 175, yy + 300)) if ltr else ((LEFT, yy + 260), (RIGHT - 175, yy + 300))
    E['segs'].append((a2, b2, 'beltbase')); E['belts'].append(dict(a=a2, b=b2, v=rnd.uniform(430, 560) * (-1 if ltr else 1)))
    return yy + 300 + 230


MODS = dict(zigzag=m_zigzag, plinko=m_plinko, spinners=m_spinners, sliders=m_sliders, bounce=m_bounce, funnel=m_funnel,
            hammers=m_hammers, stairs=m_stairs, conveyor=m_conveyor)


def build_course(rnd):
    E = dict(segs=[], pegs=[], spin=[], slide=[], ham=[], pads=[], belts=[], signs=[], cps=[])
    y = 760; E['start'] = y
    rest = ['plinko', 'spinners', 'sliders', 'bounce', 'hammers', 'stairs', 'conveyor', 'funnel', 'zigzag']; rnd.shuffle(rest)
    mods = [rnd.choice(['zigzag', 'funnel'])]; mods += [m for m in rest if m != mods[0]][:5]
    y += 230
    for m in mods:
        E['signs'].append((m, y)); y = MODS[m](E, y, rnd); E['cps'].append(y); y += 110
    E['finish'] = y + 120; E['mods'] = mods
    return E


# ================================================================== physics
def simulate(seed, t_max=34.0):
    rnd = random.Random(seed); E = build_course(rnd)
    sp = pymunk.Space(); sp.gravity = (0, 1700); sp.iterations = 25
    def seg(a, b, r=11, body=None, fr=0.8, el=0.3):
        s = pymunk.Segment(body or sp.static_body, a, b, r); s.friction = fr; s.elasticity = el; sp.add(s); return s
    seg((LEFT, -800), (LEFT, E['finish'] + 700)); seg((RIGHT, -800), (RIGHT, E['finish'] + 700))
    for a, b, k in E['segs']: seg(a, b, 12 if k != 'deflect' else 9, el=0.25 if k != 'step' else 0.35)
    for (x, y, r) in E['pegs']:
        c = pymunk.Circle(sp.static_body, r, (x, y)); c.elasticity = 0.6; c.friction = 0.4; sp.add(c)
    gate = seg((LEFT, E['start']), (RIGHT, E['start']), 12)
    seg((LEFT, E['finish'] + 480), (RIGHT, E['finish'] + 480))
    kin = []
    for s in E['spin']:
        b = pymunk.Body(body_type=pymunk.Body.KINEMATIC); b.position = (s['x'], s['y']); b.angle = s['ph']; b.angular_velocity = s['w']; sp.add(b)
        for ang in (0, math.pi / 2):
            d = (s['L'] * math.cos(ang), s['L'] * math.sin(ang)); g = pymunk.Segment(b, (-d[0], -d[1]), d, 10); g.elasticity = 0.5; g.friction = 0.6; sp.add(g)
        kin.append(('spin', b, s))
    for s in E['slide']:
        b = pymunk.Body(body_type=pymunk.Body.KINEMATIC); b.position = (s['x0'] + s['A'] * math.sin(s['ph']), s['y']); sp.add(b)
        g = pymunk.Segment(b, (-s['half'], 0), (s['half'], 0), 12); g.friction = 1.0; g.elasticity = 0.2; sp.add(g); kin.append(('slide', b, s))
    for s in E['ham']:
        b = pymunk.Body(body_type=pymunk.Body.KINEMATIC); b.position = (s['px'], s['py']); b.angle = s['amp'] * math.sin(s['ph']); sp.add(b)
        g = pymunk.Segment(b, (0, 0), (0, s['L'] - 40), 8); g.elasticity = 0.4; sp.add(g)
        c = pymunk.Circle(b, 44, (0, s['L'])); c.elasticity = 0.5; c.friction = 0.5; sp.add(c); kin.append(('ham', b, s))
    balls = []
    for i, x in enumerate((CX - 160, CX + 160)):
        b = pymunk.Body(1, pymunk.moment_for_circle(1, 0, R)); b.position = (x, E['start'] - R - 13)
        s = pymunk.Circle(b, R); s.elasticity = 0.45; s.friction = 0.7; sp.add(b, s)
        balls.append(dict(b=b, s=s, fin=None, bounces=0, kicks=0, padlock={}))
    dt = 1.0 / SIM_HZ; t = 0.0; step = 0; events = []; frames = []; lastv = [None, None]; lasthit = [-9, -9]
    lead = None; lead_changes = 0; released = False; pegs = E['pegs']; KP = []
    while t < t_max:
        if not released and t >= T_REL:
            sp.remove(gate); released = True; events.append(('release', t))
            for B in balls: B['b'].velocity = (rnd.uniform(-90, 90), 0)
        for kind, b, s in kin:                              # drive the moving parts (smooth, exact functions of time)
            if kind == 'slide':
                b.velocity = (s['A'] * s['w'] * math.cos(s['w'] * t + s['ph']), 0)
            elif kind == 'ham':
                b.angle = s['amp'] * math.sin(s['w'] * t + s['ph']); b.angular_velocity = s['amp'] * s['w'] * math.cos(s['w'] * t + s['ph'])
        sp.step(dt); t += dt; step += 1
        for i, B in enumerate(balls):
            bb = B['b']; p = bb.position; v = bb.velocity
            if released and B['fin'] is None:
                for pi_, pd in enumerate(E['pads']):                         # pads: boost strips + bounce pads
                    if seg_pt_dist((p.x, p.y), pd['a'], pd['b']) > R + 18: continue
                    if pd['kind'] == 'boost':
                        sp_ = v.length
                        if sp_ < 1250: bb.velocity = (v.x + pd['dir'][0] * 38, v.y + pd['dir'][1] * 38)
                        if t - B['padlock'].get(pi_, -9) > 1.0: events.append(('boost', t, i, p.x, p.y)); B['padlock'][pi_] = t
                    elif v.y > -50 and t - B['padlock'].get(pi_, -9) > 0.25:
                        B['bounces'] += 1; k = B['bounces']; B['padlock'][pi_] = t
                        to = 1 if pd['hole'] > p.x else -1
                        if k <= 3: bb.velocity = (to * rnd.uniform(220, 480), -rnd.uniform(1000, 1250) * (1 - 0.12 * (k - 1)))
                        else: bb.velocity = (to * 420, -380)
                        events.append(('bounce', t, i, p.x, p.y, pi_))
                for be in E['belts']:
                    if seg_pt_dist((p.x, p.y), be['a'], be['b']) < R + 20 and min(be['a'][0], be['b'][0]) - 10 < p.x < max(be['a'][0], be['b'][0]) + 10:
                        bb.velocity = (v.x + (be['v'] - v.x) * 0.06, v.y)
            v = bb.velocity
            if v.length > 1700: bb.velocity = v * (1700 / v.length); v = bb.velocity       # nothing flies through the scene
            if lastv[i] is not None and (v - lastv[i]).length > 420 and t - lasthit[i] > 0.09:
                mag = float(min(1.0, (v - lastv[i]).length / 1500)); lasthit[i] = t
                kind = 'plat'
                if any((p.x - x) ** 2 + (p.y - y) ** 2 < (R + r + 25) ** 2 for (x, y, r) in pegs): kind = 'peg'
                elif any(math.hypot(p.x - s['x'], p.y - s['y']) < s['L'] + R + 15 for s in E['spin']): kind = 'spin'
                elif any(math.hypot(p.x - (s['px'] - s['L'] * math.sin(b.angle)), p.y - (s['py'] + s['L'] * math.cos(b.angle))) < 44 + R + 25
                         for kd, b, s in kin if kd == 'ham'): kind = 'ham'
                elif (balls[1 - i]['b'].position - p).length < 2 * R + 12: kind = 'ball'
                events.append(('hit', t, i, float(p.x), float(p.y), mag, kind))
            lastv[i] = pymunk.Vec2d(v.x, v.y)
            if B['fin'] is None and p.y > E['finish']: B['fin'] = t; events.append(('finish', t, i))
            if released and B['fin'] is None and v.length < 35:              # never stuck for long
                B['stuck'] = B.get('stuck', 0) + dt
                if B['stuck'] > 0.5: bb.velocity = (rnd.choice([-1, 1]) * 330, -380); B['stuck'] = 0; B['kicks'] += 1; KP.append((round(t, 1), i, int(p.x), int(p.y)))
            else: B['stuck'] = 0
        if released:
            ys = [B['b'].position.y if B['fin'] is None else 1e9 - B['fin'] for B in balls]
            if lead is None: lead = 0 if ys[0] >= ys[1] else 1
            elif ys[1 - lead] > ys[lead] + 30: lead = 1 - lead; lead_changes += 1; events.append(('lead', t, lead))
        if step % REC == 0:
            frames.append(dict(b=[(float(B['b'].position.x), float(B['b'].position.y), float(B['b'].angle)) for B in balls],
                               k=[(float(b.position.x), float(b.angle)) for kd, b, s in kin], lead=lead,
                               sp=[float(B['b'].velocity.length) for B in balls]))
        if all(B['fin'] is not None for B in balls) and t > max(B['fin'] for B in balls) + 0.3: break
    fins = [B['fin'] for B in balls]
    winner = None if None in fins else (0 if fins[0] <= fins[1] else 1)
    return dict(E=E, frames=frames, events=events, fins=fins, winner=winner, changes=lead_changes, kicks=sum(B['kicks'] for B in balls),
                kin=[(kd, s) for kd, b, s in kin], kickpos=KP)


def score(sim):
    if sim['winner'] is None: return None
    race = max(sim['fins']) - T_REL
    if not (15.0 <= race <= 24.5): return None
    gap = abs(sim['fins'][0] - sim['fins'][1])
    return (2.0 * min(sim['changes'], 5) + (3.0 if gap < 0.4 else 1.5 if gap < 1.0 else 0.0) - max(0.0, gap - 2.5)
            - 1.2 * sim['kicks'] - 0.15 * abs(race - 20))


# ================================================================== time warp (photo-finish slow motion)
class Warp:
    """video time <-> sim time; slow motion (0.4x) around a close finish"""
    def __init__(self, sim):
        f = sorted(sim['fins']); self.seg = None
        if f[1] - f[0] < 0.55: self.seg = (f[0] - 0.75, f[1] + 0.2, 0.4)
    def v2s(self, tv):
        if not self.seg: return tv
        a, b, k = self.seg; la = a; lb = a + (b - a) / k
        if tv <= la: return tv
        if tv <= lb: return a + (tv - la) * k
        return b + (tv - lb)
    def s2v(self, ts):
        if not self.seg: return ts
        a, b, k = self.seg
        if ts <= a: return ts
        if ts <= b: return a + (ts - a) / k
        return a + (b - a) / k + (ts - b)


# ================================================================== audio (no music)
def load_snd(rel):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', os.path.join(SFX, rel), '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-'], capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.float32).reshape(-1, 2)


def beep(freq, dur, vol=0.5):
    t = np.arange(int(dur * SR)) / SR; env = np.minimum(1, t / 0.005) * np.exp(-t * 7)
    x = (np.sin(2 * np.pi * freq * t) + 0.25 * np.sin(4 * np.pi * freq * t)) * env * vol
    return np.stack([x, x], 1).astype(np.float32)


def pitch(x, semis):
    if not semis: return x
    f = 2 ** (semis / 12); idx = np.arange(0, len(x) - 1, f)
    return np.stack([np.interp(idx, np.arange(len(x)), x[:, c]) for c in (0, 1)], 1).astype(np.float32)


def mix(dur, sim, warp, out, seed):
    n = int(dur * SR); y = np.zeros((n, 2), np.float32); cache = {}; rr = random.Random(seed)
    def put(x, tv, g, pan=0.0):
        i = int(tv * SR); j = min(n, i + len(x))
        if 0 <= i < n and j > i: y[i:j, 0] += x[:j - i, 0] * g * (1 - pan); y[i:j, 1] += x[:j - i, 1] * g * (1 + pan)
    def snd(rel, st=0):
        k = (rel, st)
        if k not in cache: cache[k] = pitch(load_snd(rel), st)
        return cache[k]
    for k, tc in enumerate((0.15, 0.55, 0.95)): put(beep(880, 0.22, 0.42), tc, 1.0)          # 3-2-1 ...
    put(beep(1320, 0.45, 0.5), T_REL, 1.0); put(snd('impact/impactMetal_light_002.ogg'), T_REL, 0.35)
    last = {}
    for ev in sim['events']:
        tv = warp.s2v(ev[1])
        if ev[0] == 'hit':
            i, mag, kind = ev[2], ev[5], ev[6]; pan = (ev[3] - CX) / 1200
            if tv - last.get((i, 'hit'), -9) < 0.11: continue
            last[(i, 'hit')] = tv
            if kind == 'peg': put(snd('interface/glass_00%d.ogg' % rr.randint(1, 4), rr.choice([0, 2, 4, 7])), tv, 0.10 + 0.20 * mag, pan)
            elif kind == 'spin': put(snd('impact/impactPlate_light_00%d.ogg' % rr.randint(0, 4)), tv, 0.20 + 0.35 * mag, pan)
            elif kind == 'ham': put(snd('impact/impactPunch_medium_00%d.ogg' % rr.randint(0, 4)), tv, 0.35 + 0.4 * mag, pan)
            elif kind == 'ball': put(snd('impact/impactSoft_medium_00%d.ogg' % rr.randint(0, 4)), tv, 0.30 + 0.35 * mag, pan)
            elif mag > 0.33: put(snd('impact/impactWood_light_00%d.ogg' % rr.randint(0, 4)), tv, 0.10 + 0.25 * mag, pan)
        elif ev[0] == 'bounce': put(snd('digital/phaseJump%d.ogg' % rr.randint(1, 3)), tv, 0.16, (ev[3] - CX) / 1200)
        elif ev[0] == 'boost': put(snd('digital/phaserUp%d.ogg' % rr.randint(1, 4)), tv, 0.09, (ev[3] - CX) / 1200)
        elif ev[0] == 'lead' and tv - last.get('lead', -9) > 0.8: last['lead'] = tv; put(snd('fm/shimmer-short-soft.flac'), tv, 0.22)
        elif ev[0] == 'finish':
            first = ev[2] == sim['winner']
            put(snd('fm/boom-hit-medium.flac'), tv, 0.45 if first else 0.25)
            if first:
                for f, g in (('fm/celebration-popper.flac', 0.5), ('fm/celebration-confetti.flac', 0.45), ('fm/celebration-applause-small.flac', 0.5)): put(snd(f), tv + 0.15, g)
    if warp.seg: put(snd('digital/phaserDown2.ogg'), warp.s2v(warp.seg[0]), 0.10)
    # quiet rolling noise, following each ball's speed (texture, not music)
    fr = sim['frames']; nb = np.cumsum(np.random.default_rng(seed).standard_normal(n).astype(np.float32)); nb -= np.convolve(nb, np.ones(400) / 400, 'same')
    nb /= (np.abs(nb).max() + 1e-9)
    tv_s = np.arange(n) / SR; ts_s = np.array([warp.v2s(t) for t in tv_s[::441]])
    spd = np.array([[min(1.0, f['sp'][i] / 1400) for i in (0, 1)] for f in fr]); idx = np.clip((ts_s * 60).astype(int), 0, len(fr) - 1)
    env = np.repeat(spd[idx].mean(1), 441)[:n]; env[tv_s < T_REL] = 0
    y[:, 0] += nb * env * 0.05; y[:, 1] += nb * env * 0.05
    y = y / max(1.0, np.abs(y).max() / 0.92)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-i', '-', '-af', 'loudnorm=I=-17:TP=-1.5:LRA=14',
                    '-ar', str(SR), out], input=y.astype(np.float32).tobytes(), check=True)      # same loudness as normal TikToks


# ================================================================== drawing helpers
def emoji_surface(e, size=128):
    f = ImageFont.truetype(EMOJI_FONT, 109); im = Image.new('RGBA', (160, 160), (0, 0, 0, 0)); ImageDraw.Draw(im).text((8, 12), e, font=f, embedded_color=True)
    bb = im.getbbox() or (0, 0, 160, 160); im = im.crop(bb)
    s0 = max(im.size); sq = Image.new('RGBA', (s0, s0), (0, 0, 0, 0)); sq.paste(im, ((s0 - im.size[0]) // 2, (s0 - im.size[1]) // 2)); im = sq.resize((size, size), Image.LANCZOS)
    a = np.asarray(im).astype(np.float32); a[..., :3] *= a[..., 3:] / 255.0
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    np.ndarray((size, size, 4), np.uint8, s.get_data(), strides=(s.get_stride(), 4, 1))[:] = np.ascontiguousarray(a[..., [2, 1, 0, 3]].astype(np.uint8))
    s.mark_dirty(); return s


def paint_surface(ctx, s, x, y, size, alpha=1.0, rot=0.0):
    sc = size / s.get_width(); ctx.save(); ctx.translate(x, y); ctx.rotate(rot); ctx.scale(sc, sc)
    ctx.set_source_surface(s, -s.get_width() / 2, -s.get_height() / 2); ctx.get_source().set_filter(cairo.FILTER_GOOD); ctx.paint_with_alpha(alpha); ctx.restore()


def font(ctx, size, fam='Anton', bold=False):
    ctx.select_font_face(fam, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL); ctx.set_font_size(size)


def text_c(ctx, s, x, y, size, rgb, alpha=1.0, outline=0, fam='Anton', bold=False, maxw=None):
    font(ctx, size, fam, bold)
    if maxw:
        while ctx.text_extents(s)[4] > maxw and size > 18: size -= 2; ctx.set_font_size(size)
    e = ctx.text_extents(s); ctx.move_to(x - e[4] / 2 - e[0], y)
    if outline:
        ctx.text_path(s); ctx.set_line_join(cairo.LINE_JOIN_ROUND); ctx.set_line_width(outline); ctx.set_source_rgba(*NAVY, 0.95 * alpha)
        ctx.stroke_preserve(); ctx.set_source_rgba(*rgb, alpha); ctx.fill()
    else: ctx.set_source_rgba(*rgb, alpha); ctx.show_text(s)
    return e[4]


def rrect(ctx, x, y, w, h, r):
    r = min(r, h / 2, w / 2); ctx.new_path(); ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0); ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi); ctx.arc(x + r, y + r, r, math.pi, 1.5 * math.pi); ctx.close_path()


def mixc(a, b, f): return tuple(a[i] + (b[i] - a[i]) * f for i in range(3))
def shade(c, f): return tuple(max(0.0, min(1.0, x * f)) for x in c)


def deepen(c):
    h, s, v = colorsys.rgb_to_hsv(*c); return colorsys.hsv_to_rgb(h, max(s, 0.55) if s > 0.15 else s, min(v, 0.88))


def bar3d(ctx, a, b, w, col, edge, shadow=True):
    """platform with soft shadow + darker 3D edge underneath"""
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    if shadow:
        ctx.new_path(); ctx.move_to(a[0] + 9, a[1] + 16); ctx.line_to(b[0] + 9, b[1] + 16); ctx.set_line_width(w + 4); ctx.set_source_rgba(0.10, 0.12, 0.30, 0.13); ctx.stroke()
    ctx.new_path(); ctx.move_to(a[0], a[1] + 7); ctx.line_to(b[0], b[1] + 7); ctx.set_line_width(w); ctx.set_source_rgb(*edge); ctx.stroke()
    ctx.new_path(); ctx.move_to(*a); ctx.line_to(*b); ctx.set_line_width(w); ctx.set_source_rgb(*col); ctx.stroke()


def team_ball(ctx, x, y, r, rot, col, icon, is_flag, flag_fn=None):
    ctx.new_path(); ctx.arc(x + 8, y + 14, r, 0, 2 * math.pi); ctx.set_source_rgba(0.10, 0.12, 0.30, 0.16); ctx.fill()        # shadow
    if is_flag: flag_fn(ctx, icon, x, y, r, rot * 0.35, col)
    else:
        g = cairo.RadialGradient(x - r * 0.3, y - r * 0.35, r * 0.1, x, y, r)
        g.add_color_stop_rgb(0, *mixc(col, (1, 1, 1), 0.45)); g.add_color_stop_rgb(1, *shade(col, 0.82))
        ctx.new_path(); ctx.arc(x, y, r, 0, 2 * math.pi); ctx.set_source(g); ctx.fill()
        paint_surface(ctx, icon, x, y, r * 1.22, rot=math.sin(rot * 0.5) * 0.25)
        g = cairo.RadialGradient(x - r * 0.38, y - r * 0.45, r * 0.05, x - r * 0.25, y - r * 0.3, r * 0.85)
        g.add_color_stop_rgba(0, 1, 1, 1, 0.55); g.add_color_stop_rgba(0.35, 1, 1, 1, 0.12); g.add_color_stop_rgba(1, 1, 1, 1, 0)
        ctx.new_path(); ctx.arc(x, y, r, 0, 2 * math.pi); ctx.set_source(g); ctx.fill()
        ctx.new_path(); ctx.arc(x, y, r, 0, 2 * math.pi); ctx.set_line_width(max(4, r * 0.11)); ctx.set_source_rgb(1, 1, 1); ctx.stroke()


# ================================================================== render
def render(sim, warp, dur, audio, out, mu, seed):
    rnd = random.Random(seed); E = sim['E']; frames = sim['frames']; nf = len(frames); kin = sim['kin']
    is_flag = 'ca' in mu
    if is_flag:
        import country
        ICON = (country.flag_surface(mu['ca']), country.flag_surface(mu['cb'])); COL = tuple(deepen(c) for c in country.accents(mu['ca'], mu['cb']))
        flag_fn = lambda ctx, F, x, y, r, rot, col: country.flag_ball(ctx, F, x, y, r, rot, (1, 1, 1))
    else:
        ICON = (emoji_surface(mu['ea']), emoji_surface(mu['eb'])); COL = rnd.choice(TEAM_COLS); flag_fn = None
    NAME = (mu['a'], mu['b']); bg0, bg1 = THEMES[rnd.choice(list(THEMES))]
    E_DOWN, E_CROWN, E_FLAG = emoji_surface('👇'), emoji_surface('👑'), emoji_surface('🏁')
    y0c, y1c = E['start'], E['finish']; prog = lambda yy: max(0.0, min(1.0, (yy - y0c) / (y1c - y0c)))
    hits = [e for e in sim['events'] if e[0] == 'hit' and e[5] > 0.35]; bnc = [e for e in sim['events'] if e[0] == 'bounce']
    leads = [e for e in sim['events'] if e[0] == 'lead']
    puffs = []; rg = np.random.default_rng(seed)
    for e in hits + bnc:
        for j in range(5 if e[0] == 'hit' else 9):
            a = rg.uniform(0, 2 * math.pi); v = rg.uniform(80, 260)
            puffs.append((e[1], e[3], e[4] + R * 0.6, math.cos(a) * v, math.sin(a) * v - 120, rg.uniform(6, 13)))
    puffs = np.array(puffs) if puffs else np.zeros((0, 6))
    bokeh = [(rg.uniform(0, W), rg.uniform(0, 6000), rg.uniform(60, 220), rg.uniform(0.05, 0.14)) for _ in range(26)]
    conf = [(rg.uniform(0, W), rg.uniform(-400, 0), rg.uniform(-220, 220), rg.uniform(320, 720), rg.uniform(0, 6.3), int(rg.integers(0, 4))) for _ in range(180)]
    ff = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgra', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-', '-i', audio,
                           '-vf', 'setsar=1', '-c:v', 'libx264', '-preset', 'slow', '-crf', '17', '-tune', 'animation', '-pix_fmt', 'yuv420p',
                           '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart', out], stdin=subprocess.PIPE)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); ctx = cairo.Context(surf)
    cam_y = cam_s = None; fin_v = [warp.s2v(f) for f in sim['fins']]; t_end_v = max(fin_v); win = sim['winner']
    for fi in range(int(dur * FPS)):
        tv = fi / FPS; ts = warp.v2s(tv); f = frames[min(nf - 1, int(round(ts * 60)))]
        bx = [b[0] for b in f['b']]; by = [b[1] for b in f['b']]
        # ---- camera: follow both balls, zoom out a bit when they are far apart
        span = abs(by[0] - by[1]) + 2 * R + 260; s_t = max(0.62, min(1.0, 1180 / span))
        cy_t = (by[0] + by[1]) / 2 if ts > T_REL else E['start'] - 120
        cam_y = cy_t if cam_y is None else cam_y + (cy_t - cam_y) * 0.18; cam_s = s_t if cam_s is None else cam_s + (s_t - cam_s) * 0.10
        depth = prog(cam_y); top = mixc(bg0, bg1, depth * 0.85); bot = mixc(bg0, bg1, min(1, depth * 0.85 + 0.3))
        g = cairo.LinearGradient(0, 0, 0, H); g.add_color_stop_rgb(0, *top); g.add_color_stop_rgb(1, *bot); ctx.set_source(g); ctx.paint()
        for (bxk, byk, br, ba) in bokeh:                                       # soft parallax bubbles
            yy = (byk - cam_y * 0.25) % 6000 - 1000
            if -br < yy < H + br: ctx.new_path(); ctx.arc(bxk, yy, br, 0, 2 * math.pi); ctx.set_source_rgba(1, 1, 1, ba); ctx.fill()
        ctx.save(); ctx.translate(W / 2, 1190); ctx.scale(cam_s, cam_s); ctx.translate(-CX, -cam_y)
        vt = cam_y - 1190 / cam_s - 100; vb = cam_y + (H - 1190) / cam_s + 100; vis = lambda a, b=None: not (max(a, b if b is not None else a) < vt or min(a, b if b is not None else a) > vb)
        # arena backdrop + walls
        ctx.rectangle(LEFT, vt, RIGHT - LEFT, vb - vt); ctx.set_source_rgba(1, 1, 1, 0.16); ctx.fill()
        for x in (LEFT, RIGHT): bar3d(ctx, (x, vt), (x, vb), 22, OBST['plat'], OBST['plat_edge'], shadow=False)
        # checkpoints + module signs
        for k, cy in enumerate(E['cps'][:-1]):
            if not vis(cy + 55): continue
            ctx.set_dash([18, 14]); ctx.new_path(); ctx.move_to(LEFT + 12, cy + 55); ctx.line_to(RIGHT - 12, cy + 55); ctx.set_line_width(4)
            ctx.set_source_rgba(*NAVY, 0.18); ctx.stroke(); ctx.set_dash([])
        for m, sy in E['signs']:
            if not vis(sy - 40): continue
            lab = SIGN[m]; font(ctx, 30, 'Inter Display', True); tw = ctx.text_extents(lab)[4]
            rrect(ctx, LEFT + 22, sy - 78, tw + 40, 50, 25); ctx.set_source_rgba(*NAVY, 0.78); ctx.fill()
            ctx.move_to(LEFT + 42, sy - 42); ctx.set_source_rgb(1, 1, 1); ctx.show_text(lab)
        # gate (until GO)
        if ts < T_REL + 0.25:
            op = max(0.0, 1 - max(0.0, ts - T_REL) / 0.25); gy = E['start']
            for i in range(20):
                ctx.rectangle(LEFT + i * (RIGHT - LEFT) / 20, gy - 9 + (ts - T_REL > 0) * 30 * (ts - T_REL) / 0.25, (RIGHT - LEFT) / 20, 18)
                ctx.set_source_rgba(*((1.0, 0.82, 0.15) if i % 2 == 0 else NAVY), op); ctx.fill()
        # static platforms
        for a, b, k in E['segs']:
            if not vis(a[1], b[1]): continue
            if k == 'beltbase': continue
            bar3d(ctx, a, b, 22 if k != 'deflect' else 16, OBST['plat'], OBST['plat_edge'])
        for be in E['belts']:                                                  # conveyor belts with moving chevrons
            a, b = be['a'], be['b']
            if not vis(a[1]): continue
            bar3d(ctx, a, b, 30, OBST['belt'], shade(OBST['belt'], 0.6))
            x0, x1 = min(a[0], b[0]), max(a[0], b[0]); d = 1 if be['v'] > 0 else -1; ph = (ts * be['v'] * 0.5) % 60
            for xx in np.arange(x0 + 20 + ph, x1 - 20, 60):
                ctx.new_path(); ctx.move_to(xx - 7 * d, a[1] - 8); ctx.line_to(xx + 7 * d, a[1]); ctx.line_to(xx - 7 * d, a[1] + 8)
                ctx.set_line_width(4); ctx.set_source_rgb(1.0, 0.82, 0.15); ctx.stroke()
        for pd in E['pads']:
            a, b = pd['a'], pd['b']
            if not vis(a[1], b[1]): continue
            if pd['kind'] == 'boost':
                ctx.set_line_cap(cairo.LINE_CAP_ROUND); ctx.new_path(); ctx.move_to(a[0], a[1] - 12); ctx.line_to(b[0], b[1] - 12)
                ctx.set_line_width(12); ctx.set_source_rgb(*OBST['boost']); ctx.stroke()
                dx, dy = pd['dir']; ph = (ts * 3) % 1
                for q in (0.15, 0.5, 0.85):
                    q = (q + ph * 0.35) % 1; cx_ = a[0] + (b[0] - a[0]) * q; cy_ = a[1] + (b[1] - a[1]) * q - 34
                    ctx.new_path(); ctx.move_to(cx_ - dx * 12 - dy * 12, cy_ - dy * 12 + dx * 12); ctx.line_to(cx_ + dx * 10, cy_ + dy * 10)
                    ctx.line_to(cx_ - dx * 12 + dy * 12, cy_ - dy * 12 - dx * 12); ctx.set_line_width(6); ctx.set_source_rgba(*OBST['boost'], 0.85); ctx.stroke()
            else:
                sq = max([math.exp(-(ts - e[1]) * 10) for e in bnc if e[5] == E['pads'].index(pd) and 0 <= ts - e[1] < 0.4] or [0])
                mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2 - 14 + 10 * sq; L = math.hypot(b[0] - a[0], b[1] - a[1])
                ctx.new_path()                                                 # spring under the pad
                for z in range(9): ctx.line_to(mx - L * 0.32 + z * L * 0.08, my + 6 + (8 if z % 2 else 0) + 4 * sq)
                ctx.set_line_width(4); ctx.set_source_rgba(*NAVY, 0.5); ctx.stroke()
                rrect(ctx, mx - L / 2, my - 14, L, 20, 10); ctx.set_source_rgb(*OBST['pad']); ctx.fill()
                rrect(ctx, mx - L / 2, my - 14, L, 8, 4); ctx.set_source_rgba(1, 1, 1, 0.45); ctx.fill()
        for (x, y, r) in E['pegs']:
            if not vis(y): continue
            fl = max([math.exp(-(ts - e[1]) * 9) for e in hits if e[6] == 'peg' and 0 <= ts - e[1] < 0.5 and (e[3] - x) ** 2 + (e[4] - y) ** 2 < (R + 60) ** 2] or [0])
            ctx.new_path(); ctx.arc(x + 5, y + 9, r + 2, 0, 2 * math.pi); ctx.set_source_rgba(0.10, 0.12, 0.30, 0.15); ctx.fill()
            ctx.new_path(); ctx.arc(x, y, r + 5 * fl, 0, 2 * math.pi); ctx.set_source_rgb(*mixc(OBST['peg'], (1.0, 0.82, 0.15), fl)); ctx.fill()
            ctx.new_path(); ctx.arc(x - r * 0.3, y - r * 0.3, r * 0.35, 0, 2 * math.pi); ctx.set_source_rgba(1, 1, 1, 0.35); ctx.fill()
        for (kd, s), (kx, ka) in zip(kin, f['k']):
            if kd == 'spin':
                if not vis(s['y'] - s['L'], s['y'] + s['L']): continue
                ctx.save(); ctx.translate(s['x'], s['y']); ctx.rotate(ka)
                for ang in (0, math.pi / 2):
                    d = (s['L'] * math.cos(ang), s['L'] * math.sin(ang)); bar3d(ctx, (-d[0], -d[1]), d, 20, OBST['spin'], shade(OBST['spin'], 0.72))
                ctx.restore(); ctx.new_path(); ctx.arc(s['x'], s['y'], 18, 0, 2 * math.pi); ctx.set_source_rgb(1, 1, 1); ctx.fill()
            elif kd == 'slide':
                if not vis(s['y']): continue
                bar3d(ctx, (kx - s['half'], s['y']), (kx + s['half'], s['y']), 24, OBST['slide'], shade(OBST['slide'], 0.65))
                d = 1 if math.cos(s['w'] * ts + s['ph']) * s['w'] > 0 else -1
                for o in (-60, 0, 60):
                    ctx.new_path(); ctx.move_to(kx + o - 8 * d, s['y'] - 7); ctx.line_to(kx + o + 8 * d, s['y']); ctx.line_to(kx + o - 8 * d, s['y'] + 7)
                    ctx.set_line_width(4); ctx.set_source_rgba(1, 1, 1, 0.9); ctx.stroke()
            elif kd == 'ham':
                hx, hy = s['px'] - s['L'] * math.sin(ka), s['py'] + s['L'] * math.cos(ka)
                if not vis(s['py'], hy): continue
                bar3d(ctx, (s['px'], s['py']), (hx, hy), 14, shade(OBST['ham'], 0.9), shade(OBST['ham'], 0.6))
                ctx.new_path(); ctx.arc(hx + 7, hy + 12, 46, 0, 2 * math.pi); ctx.set_source_rgba(0.10, 0.12, 0.30, 0.15); ctx.fill()
                g = cairo.RadialGradient(hx - 15, hy - 15, 5, hx, hy, 46); g.add_color_stop_rgb(0, *mixc(OBST['ham'], (1, 1, 1), 0.4)); g.add_color_stop_rgb(1, *shade(OBST['ham'], 0.8))
                ctx.new_path(); ctx.arc(hx, hy, 44, 0, 2 * math.pi); ctx.set_source(g); ctx.fill()
                ctx.new_path(); ctx.arc(s['px'], s['py'], 14, 0, 2 * math.pi); ctx.set_source_rgb(1, 1, 1); ctx.fill()
        fy = E['finish']                                                       # finish line
        if vis(fy):
            for i in range(24):
                for j in range(2):
                    ctx.rectangle(LEFT + i * (RIGHT - LEFT) / 24, fy + j * 22, (RIGHT - LEFT) / 24, 22)
                    ctx.set_source_rgb(*((1, 1, 1) if (i + j) % 2 == 0 else NAVY)); ctx.fill()
            text_c(ctx, 'FINISH', CX, fy - 30, 70, (1, 1, 1), outline=10)
        # dust puffs
        if len(puffs):
            m = (ts >= puffs[:, 0]) & (ts < puffs[:, 0] + 0.5)
            for (t0, x0, yy0, vx, vy, rr) in puffs[m]:
                ag = ts - t0; life = 1 - ag / 0.5
                ctx.new_path(); ctx.arc(x0 + vx * ag, yy0 + vy * ag + 300 * ag * ag, rr * (0.6 + ag * 1.6), 0, 2 * math.pi); ctx.set_source_rgba(1, 1, 1, 0.75 * life); ctx.fill()
        # trails + balls
        f60 = min(nf - 1, int(round(ts * 60)))
        for i in range(2):
            pts = [frames[max(0, f60 - j * 2)]['b'][i] for j in range(12)]
            for j in range(len(pts) - 1):
                q = 1 - j / 12; ctx.new_path(); ctx.move_to(pts[j][0], pts[j][1]); ctx.line_to(pts[j + 1][0], pts[j + 1][1])
                ctx.set_line_cap(cairo.LINE_CAP_ROUND); ctx.set_line_width(R * 1.5 * q); ctx.set_source_rgba(*COL[i], 0.20 * q); ctx.stroke()
        order = sorted((0, 1), key=lambda i: by[i])
        for i in order:
            x, y, a = f['b'][i]; team_ball(ctx, x, y, R, a, COL[i], ICON[i], is_flag, flag_fn)
        for i in order:                                                        # name tags (+ crown for the leader)
            x, y, a = f['b'][i]; font(ctx, 34, 'Inter Display', True); tw = ctx.text_extents(NAME[i])[4]
            w_ = min(tw, 300) + 34; rrect(ctx, x - w_ / 2, y - R - 70, w_, 48, 24); ctx.set_source_rgb(*COL[i]); ctx.fill()
            text_c(ctx, NAME[i], x, y - R - 35, 34, (1, 1, 1), fam='Inter Display', bold=True, maxw=300)
            if ts > T_REL and f['lead'] == i: paint_surface(ctx, E_CROWN, x, y - R - 104, 56)
        ctx.restore()
        # ---- HUD (TikTok safe area, never moves)
        pre = tv < T_REL + 0.6
        if pre:
            al = min(1.0, (T_REL + 0.6 - tv) / 0.3)
            text_c(ctx, 'PICK ONE', W / 2, 300, 126, (1.0, 0.86, 0.20), al, outline=14)
            wd_ = text_c(ctx, 'BEFORE IT STARTS', W / 2 - 30, 378, 60, (1, 1, 1), al, outline=10)
            paint_surface(ctx, E_DOWN, W / 2 + wd_ / 2 + 12, 356, 64, al)
        else: text_c(ctx, 'WHO WINS?', W / 2, 300, 112, (1, 1, 1), min(1.0, (tv - T_REL - 0.6) / 0.25), outline=14)
        for i in range(2):                                                    # team cards
            x0 = 60 + i * 520; col = COL[i]; lead_i = ts > T_REL and f['lead'] == i
            done = [k for k in range(2) if sim['fins'][k] is not None and sim['fins'][k] <= ts]
            pos = (1 if (done and done == [i]) or (len(done) == 2 and win == i) or (not done and lead_i) else 2) if ts > T_REL else 0
            ch = [e[1] for e in leads if e[2] == i and e[1] <= ts]; pop = 1 + (0.10 * math.exp(-(ts - ch[-1]) * 6) if ch else 0)
            rrect(ctx, x0, 410, 440, 150, 34); ctx.set_source_rgba(1, 1, 1, 0.92); ctx.fill_preserve()
            ctx.set_line_width(8 if lead_i else 4); ctx.set_source_rgb(*col); ctx.stroke()
            if is_flag: country.flag_ball(ctx, ICON[i], x0 + 80, 485, 50, 0, (1, 1, 1))
            else:
                ctx.new_path(); ctx.arc(x0 + 80, 485, 52, 0, 2 * math.pi); ctx.set_source_rgb(*col); ctx.fill(); paint_surface(ctx, ICON[i], x0 + 80, 485, 66)
            font(ctx, 56); nm = NAME[i]; fs = 56
            while ctx.text_extents(nm)[4] > 210 and fs > 26: fs -= 2; ctx.set_font_size(fs)
            ctx.move_to(x0 + 148, 485 + fs * 0.36); ctx.set_source_rgb(*NAVY); ctx.show_text(nm)
            if pos:
                lab = '1ST' if pos == 1 else '2ND'; bc = (1.0, 0.78, 0.10) if pos == 1 else (0.78, 0.80, 0.86)
                ctx.save(); ctx.translate(x0 + 392, 410); ctx.scale(pop, pop)
                ctx.new_path(); ctx.arc(0, 0, 40, 0, 2 * math.pi); ctx.set_source_rgb(*bc); ctx.fill_preserve(); ctx.set_line_width(4); ctx.set_source_rgb(1, 1, 1); ctx.stroke()
                text_c(ctx, lab, 0, 12, 34, NAVY); ctx.restore()
        text_c(ctx, 'VS', W / 2, 505, 52, (1, 1, 1), outline=9)
        # progress track
        rrect(ctx, 110, 600, 820, 16, 8); ctx.set_source_rgba(1, 1, 1, 0.65); ctx.fill()
        paint_surface(ctx, E_FLAG, 955, 600, 56)
        for i in order:
            px = 110 + 820 * prog(by[i]) if ts > T_REL else 110
            ctx.new_path(); ctx.arc(px, 608, 26, 0, 2 * math.pi); ctx.set_source_rgb(*COL[i]); ctx.fill_preserve(); ctx.set_line_width(4); ctx.set_source_rgb(1, 1, 1); ctx.stroke()
            if is_flag: country.flag_ball(ctx, ICON[i], px, 608, 20, 0, (1, 1, 1))
            else: paint_surface(ctx, ICON[i], px, 608, 32)
        # countdown
        if tv < T_REL + 0.55:
            k = 0 if tv < 0.15 else 1 if tv < 0.55 else 2 if tv < 0.95 else 3 if tv < T_REL else 4
            if k:
                t0 = (0.15, 0.55, 0.95, T_REL)[k - 1]; ag = tv - t0; s_ = 1 + 0.5 * math.exp(-ag * 9); al = 1.0 if k < 4 else max(0.0, 1 - ag / 0.55)
                lab = ('3', '2', '1', 'GO!')[k - 1]; text_c(ctx, lab, W / 2, 990, int(240 * s_), (1, 1, 1) if k < 4 else (0.15, 0.85, 0.45), al, outline=18)
        if warp.seg and warp.s2v(warp.seg[0]) <= tv <= warp.s2v(warp.seg[1]):
            text_c(ctx, 'PHOTO FINISH', W / 2, 760, 64, (1.0, 0.86, 0.20), outline=10)
        # result
        te = t_end_v + 0.3
        if tv >= te:
            ag = tv - te; col = COL[win]
            ctx.set_source_rgba(*NAVY, min(0.62, ag * 1.6)); ctx.rectangle(0, 0, W, H); ctx.fill()
            cc = (COL[0], COL[1], (1.0, 0.86, 0.2), (1, 1, 1))
            for (cx0, cy0, cvx, cvy, ph, ci) in conf:
                x = cx0 + cvx * ag + 30 * math.sin(ag * 4 + ph); y = 300 + cy0 + cvy * ag
                ctx.save(); ctx.translate(x, y); ctx.rotate(ph + ag * 6); ctx.rectangle(-9, -5, 18, 10); ctx.set_source_rgb(*cc[ci]); ctx.fill(); ctx.restore()
            pop = 1 + 0.3 * math.exp(-ag * 6)
            g = cairo.RadialGradient(W / 2, 1120, 60, W / 2, 1120, 330 * pop); g.add_color_stop_rgba(0, *col, 0.6); g.add_color_stop_rgba(1, *col, 0)
            ctx.set_source(g); ctx.new_path(); ctx.arc(W / 2, 1120, 330 * pop, 0, 2 * math.pi); ctx.fill()
            team_ball(ctx, W / 2, 1120, 165 * pop, 0.0, col, ICON[win], is_flag, flag_fn)
            paint_surface(ctx, E_CROWN, W / 2, 1120 - 165 * pop - 60, 120)
            text_c(ctx, f'{NAME[win]} WINS!', W / 2, 880, int(140 * pop), col if not is_flag else (1, 1, 1), outline=14, maxw=W - 80)
            if ag > 0.5:
                al = min(1.0, (ag - 0.5) / 0.3)
                wd_ = text_c(ctx, 'DID YOU GUESS RIGHT?', W / 2 - 34, 1410, 72, (1, 1, 1), al, outline=10)
                paint_surface(ctx, E_DOWN, W / 2 + wd_ / 2 + 4, 1386, 70, al)
                text_c(ctx, 'COMMENT THE NEXT BATTLE', W / 2, 1490, 46, (1.0, 0.86, 0.20), al, outline=8)
        surf.flush(); ff.stdin.write(bytes(surf.get_data()))
    ff.stdin.close(); ff.wait()
    if ff.returncode: raise RuntimeError('ffmpeg render failed')


def make(out, seed=0, tries=60, mu=None, song=None):
    """song is ignored on purpose (no music since 23.12.) - kept so bot2 can call it like the other formats"""
    best = None
    for k in range(tries):
        s = seed * 1000 + k; sim = simulate(s); sc = score(sim)
        if sc is None: continue
        if best is None or sc > best[0]: best = (sc, sim, s)
        if k >= 25 and best and best[0] >= 9: break
    if best is None: raise RuntimeError('kein gutes Rennen gefunden')
    sim = best[1]; warp = Warp(sim); L = warp.s2v(max(sim['fins'])) + 3.4
    tmp = out[:-4] + '_a.wav'; mix(L, sim, warp, tmp, best[2]); render(sim, warp, L, tmp, out, mu, best[2]); os.remove(tmp)
    return dict(seed=best[2], race=round(max(sim['fins']) - T_REL, 1), length=round(L, 1), changes=sim['changes'], kicks=sim['kicks'],
                gap=round(abs(sim['fins'][0] - sim['fins'][1]), 2), mods=sim['E']['mods'], photo=bool(warp.seg), winner=(mu['a'], mu['b'])[sim['winner']])


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('out'); ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--match', type=int, default=None); ap.add_argument('--country', action='store_true'); a = ap.parse_args()
    if a.country:
        import country; M = country.DATA['matchups']
    else: M = json.load(open(os.path.join(HERE, 'matchups.json')))
    mu = M[a.match if a.match is not None else random.Random(a.seed).randrange(len(M))]
    print(mu['a'], 'vs', mu['b'], make(a.out, a.seed, mu=mu))
