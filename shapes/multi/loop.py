# letballout LOOP videos (since 24.12.): one ball in a circle, a machine moves the balls into launch pads on the ring, every ball
# that gets pushed in shoots out as 3-5 new balls of the next colour (a fountain). Too many balls -> the ring cracks and bursts ->
# everything rebuilds and the first ball drops in again (last frame = first frame: endless loop). No music, only sound effects.
# Always the same look (double ring with bolts, metal parts with gear hubs, glossy balls), many machines ("levels") inside the circle.
#   python loop.py test <level-name|index> out.mp4 [seed]      one finished video
#   python loop.py check                                       simulate every level, print fill times
# Physics: sim.c (C, compiled on first use). Sounds: sounds/ (from his D:\sounds library).
import os, sys, math, random, subprocess
import numpy as np, cv2
import cairocffi as cairo
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import multi as M
from multi import W, H, FPS, CX, CY, R, TAU, ease, load, pitch, read_frames, simulate, draw_balls, ball_cols, hexrgb

VIVID = ['#FF3B30', '#FF8A00', '#FFD60A', '#A7E22E', '#34C759', '#00C7BE', '#32ADE6', '#007AFF', '#5856D6', '#AF52DE', '#FF2D92', '#FF6482']
FONT = os.environ.get('LOOP_FONT', 'Poppins')
BRAND = os.environ.get('LOOP_BRAND', 'letballout')

L, Rt = 2.443, 0.70            # launch pad angles: lower left (machine turns clockwise) / lower right (anticlockwise)
SPECS = [
    dict(name='mill', kind='rotor', arms=2, omega=1.7, zones=[(L, 0.6, 5)]),
    dict(name='bar', kind='rotor', arms=1, omega=2.3, zones=[(L, 0.6, 5)]),
    dict(name='cross', kind='rotor', arms=4, omega=1.6, zones=[(L, 0.7, 5)]),
    dict(name='tri', kind='rotor', arms=3, omega=-1.4, zones=[(Rt, 0.6, 4)]),
    dict(name='twin_pads', kind='rotor', arms=2, omega=1.6, zones=[(2.28, 0.42, 3), (2.86, 0.42, 3)]),
    dict(name='drum_spinner', kind='drum', fins=4, fin_len=92, omega=1.3, zones=[(L, 0.6, 4)], spinner=(3, 175, -2.4)),
    dict(name='drum_pegs', kind='drum', fins=5, fin_len=86, omega=-1.25, zones=[(Rt, 0.6, 4)], pegs=(8, 215, 17, 0.0), disc=62),
    dict(name='drum_pinwheel', kind='drum', fins=3, fin_len=100, omega=1.5, zones=[(L, 0.6, 5)], spinner=(6, 135, 3.0)),
    dict(name='drum_orbit', kind='drum', fins=4, fin_len=90, omega=-1.4, zones=[(Rt, 0.6, 4)], pegs=(6, 235, 19, 0.9), disc=70),
    dict(name='drum_hooks', kind='drum', fins=6, fin_len=76, omega=1.15, zones=[(L, 0.6, 4)], arcs=(3, 250, 0.9, -0.7), disc=58),
]


def build(spec, seed):
    """a level (sim input) from a spec: per video a bit different (speed, colours, part phases) but the same machine"""
    rn = random.Random(seed); sc = rn.uniform(0.93, 1.07); om = spec['omega'] * sc; sgn = 1 if om > 0 else -1; BR = 10.5; G = 1400.0
    za = spec['zones'][0][0]; a_s = za - sgn * 0.70; xs, ys = CX + (R - 120) * math.cos(a_s), CY + (R - 120) * math.sin(a_s)
    yl = math.sqrt((R - BR) ** 2 - (xs - CX) ** 2); a_land = math.atan2(yl, xs - CX); t_land = math.sqrt(2 * max(1.0, CY + yl - ys) / G)
    phi = a_land - sgn * 0.16 - om * t_land                                         # a sweeper arrives right behind the first ball
    obs = []
    if spec['kind'] == 'rotor':
        obs.append(dict(type=0, cx=CX, cy=CY, len=R - 18, thick=12, omega=om, phase=phi, mult=1, arms=spec['arms']))
    else:
        for j in range(spec['fins']): obs.append(dict(type=3, cx=0, cy=0, len=spec['fin_len'], thick=11, omega=om, phase=phi + TAU * j / spec['fins'], mult=1, arms=0))
    for (a, w, k) in spec['zones']:
        obs.append(dict(type=8, cx=1050.0, cy=1450.0, len=w, thick=-1.15 if a > math.pi / 2 else -(math.pi - 1.15), omega=0.3, phase=a, mult=k, arms=0))
    if 'spinner' in spec:
        n, ln, so = spec['spinner']; obs.append(dict(type=0, cx=CX, cy=CY, len=ln, thick=10, omega=so * rn.uniform(0.9, 1.1), phase=rn.uniform(0, TAU), mult=1, arms=n))
    if 'pegs' in spec:
        n, pr, ps, po = spec['pegs']; off = rn.uniform(0, TAU)
        for j in range(n): q = off + TAU * j / n; obs.append(dict(type=1, cx=CX + pr * math.cos(q), cy=CY + pr * math.sin(q), len=ps, thick=0, omega=po, phase=0, mult=1, arms=0))
    if 'disc' in spec: obs.append(dict(type=1, cx=CX, cy=CY, len=spec['disc'], thick=0, omega=0.0, phase=0, mult=1, arms=0))
    if 'arcs' in spec:
        n, ar, span, ao = spec['arcs']; off = rn.uniform(0, TAU)
        for j in range(n): obs.append(dict(type=4, cx=span, cy=0, len=ar, thick=3, omega=ao, phase=off + TAU * j / n, mult=1, arms=0))
    obs.append(dict(type=9, cx=1.1, cy=0, len=0, thick=0, omega=0, phase=0, mult=1, arms=0))
    return dict(name=spec['name'], design='loop', seed=seed, palette='vivid', pal_off=rn.randrange(len(VIVID)), BR=BR, G=G, EW=0.45, EB=0.3, EO=0.4,
                FRIC=0.05, SUB=8, TMAX=48, NMAX=1400, TF=20.0, LAMP=0.45, N0=1, COOL=0.35, start=(xs, ys, 0.0, 0.0), obs=obs)


def spec_of(x):
    if isinstance(x, dict): return x
    try: return SPECS[int(x) % len(SPECS)]
    except ValueError: return next(s for s in SPECS if s['name'] == x)


# ---------------------------------------------------------------- drawing (cairo on top of the OpenCV balls)
def rgb(h): return tuple(v / 255 for v in hexrgb(h))


def metal(ctx, th):
    g = cairo.LinearGradient(0, -th, 0, th)
    for s_, c in ((0, (0.90, 0.91, 0.93)), (0.45, (0.74, 0.76, 0.80)), (1, (0.52, 0.55, 0.60))): g.add_color_stop_rgb(s_, *c)
    return g


def capsule(ctx, x0, y0, a, ln, th, text=None, fs=17, bolts=True):
    ctx.save(); ctx.translate(x0, y0); ctx.rotate(a)
    ctx.new_path(); ctx.arc(0, 0, th, math.pi / 2, 3 * math.pi / 2); ctx.arc(ln, 0, th, -math.pi / 2, math.pi / 2); ctx.close_path()
    ctx.set_source(metal(ctx, th)); ctx.fill_preserve(); ctx.set_source_rgb(0.30, 0.32, 0.36); ctx.set_line_width(1.6); ctx.stroke()
    if bolts:
        for r_ in ((ln - th - 8, ln * 0.55) if ln > 120 else (ln - th - 4,)):
            ctx.new_path(); ctx.arc(r_, 0, min(3.2, th * 0.3), 0, TAU); ctx.set_source_rgb(0.38, 0.40, 0.45); ctx.fill()
    if text:                                                                            # engraved name, like a maker's mark
        ctx.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); ctx.set_font_size(fs)
        ext = ctx.text_extents(text); x_ = ln * 0.52 - ext[2] / 2 - 30 if ln > 250 else max(th + 30, ln * 0.55 - ext[2] / 2)
        ctx.move_to(x_, fs * 0.36); ctx.set_source_rgba(0.30, 0.32, 0.37, 0.85); ctx.show_text(text)
        ctx.move_to(x_ + 0.8, fs * 0.36 + 0.8); ctx.set_source_rgba(1, 1, 1, 0.35); ctx.show_text(text)
    ctx.restore()


def gear(ctx, x, y, a, r=36, teeth=12, text=None):
    ctx.save(); ctx.translate(x, y); ctx.rotate(a); ctx.new_path(); tl = max(5, r * 0.19)
    for i in range(teeth * 4 + 1):
        q = i / (teeth * 4) * TAU; rr = r + (tl if (i // 2) % 2 == 0 else 0); (ctx.move_to if i == 0 else ctx.line_to)(rr * math.cos(q), rr * math.sin(q))
    ctx.close_path(); ctx.set_source_rgb(0.13, 0.14, 0.16); ctx.fill_preserve(); ctx.set_source_rgb(0.93, 0.94, 0.96); ctx.set_line_width(2.2); ctx.stroke()
    if text:
        ctx.new_path(); ctx.arc(0, 0, r * 0.82, 0, TAU); ctx.set_source_rgb(0.80, 0.82, 0.86); ctx.fill()
        ctx.rotate(-a); ctx.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); fs = r * 0.27; ctx.set_font_size(fs)
        ext = ctx.text_extents(text); ctx.move_to(-ext[2] / 2 - ext[0], fs * 0.36); ctx.set_source_rgba(0.30, 0.32, 0.37, 0.9); ctx.show_text(text)
    else:
        ctx.new_path(); ctx.arc(0, 0, r * 0.45, 0, TAU); ctx.set_source_rgb(0.80, 0.82, 0.86); ctx.fill()
        ctx.new_path(); ctx.arc(0, 0, r * 0.18, 0, TAU); ctx.set_source_rgb(0.25, 0.26, 0.30); ctx.fill()
    ctx.restore()


def peg(ctx, x, y, r):
    g = cairo.RadialGradient(x - r * 0.35, y - r * 0.35, r * 0.1, x, y, r)
    g.add_color_stop_rgb(0, 0.95, 0.96, 0.97); g.add_color_stop_rgb(1, 0.50, 0.53, 0.58)
    ctx.new_path(); ctx.arc(x, y, r, 0, TAU); ctx.set_source(g); ctx.fill_preserve(); ctx.set_source_rgb(0.28, 0.30, 0.34); ctx.set_line_width(1.6); ctx.stroke()
    ctx.new_path(); ctx.arc(x, y, r * 0.28, 0, TAU); ctx.set_source_rgb(0.36, 0.38, 0.43); ctx.fill()


def overlay(lv, t, ang, ring, frags, parts_al, zone_fx, flashes, cracks, wob):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); ctx = cairo.Context(s); ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    def rings(a0=0.0, a1=TAU, al=1.0):
        for rr, w, a_ in ((R + 2, 3.6, 1.0), (R + 17, 1.6, 0.75)):
            ctx.new_path(); ctx.arc(CX, CY, rr + wob, a0, a1); ctx.set_source_rgba(1, 1, 1, a_ * al); ctx.set_line_width(w); ctx.stroke()
    if ring:
        rings()
        for i in range(24):                                                               # bolts between the two rings
            q = (i + 0.5) / 24 * TAU; ctx.new_path(); ctx.arc(CX + (R + 9.5) * math.cos(q), CY + (R + 9.5) * math.sin(q), 2.1, 0, TAU)
            ctx.set_source_rgba(1, 1, 1, 0.55); ctx.fill()
        for (a, seg) in cracks:
            ctx.new_path(); ctx.move_to(CX + (R + 2) * math.cos(a), CY + (R + 2) * math.sin(a))
            for (da, dr) in seg: ctx.line_to(CX + (R + 9 + dr) * math.cos(a + da), CY + (R + 9 + dr) * math.sin(a + da))
            ctx.set_source_rgba(1, 1, 1, 0.95); ctx.set_line_width(1.5); ctx.stroke()
    if frags:
        for (mx, my, a0, h, px, py, phi) in frags:
            ctx.save(); ctx.translate(px, py); ctx.rotate(phi); ctx.translate(-mx, -my); rings(a0 - h, a0 + h); ctx.restore()
    if parts_al > 0.01:                                                                   # launch pads: bright segment + arrows
        for zi, q in enumerate(x for x in lv['obs'] if x['type'] == 8):
            za, zw = q['phase'], q['len']; k, zc = zone_fx.get(zi, (0.0, (1, 1, 1)))
            ctx.new_path(); ctx.arc(CX, CY, R + 2, za - zw / 2, za + zw / 2); ctx.set_source_rgba(*zc, (0.25 + 0.5 * k) * parts_al); ctx.set_line_width(16 + 10 * k); ctx.stroke()
            ctx.new_path(); ctx.arc(CX, CY, R + 2, za - zw / 2, za + zw / 2); ctx.set_source_rgba(1, 1, 1, parts_al); ctx.set_line_width(7); ctx.stroke()
            ux, uy = math.cos(q['thick']), math.sin(q['thick'])
            for j in range(3):
                d = R - 34 - 17 * j; bx, by = CX + d * math.cos(za), CY + d * math.sin(za); px_, py_ = -uy, ux
                ctx.new_path(); ctx.move_to(bx - px_ * 8 - ux * 4, by - py_ * 8 - uy * 4); ctx.line_to(bx + ux * 5, by + uy * 5); ctx.line_to(bx + px_ * 8 - ux * 4, by + py_ * 8 - uy * 4)
                ctx.set_source_rgba(1, 1, 1, (0.35 + 0.2 * j + 0.4 * k) * parts_al); ctx.set_line_width(2.4); ctx.stroke()
    for (x, y, f, c) in flashes:                                                          # a ball shoots out: a ring in the new colour
        ctx.new_path(); ctx.arc(x, y, 14 + 46 * ease(f), 0, TAU); ctx.set_source_rgba(*c, 0.9 * (1 - f)); ctx.set_line_width(3.2 * (1 - f) + 0.8); ctx.stroke()
    if parts_al > 0.01:
        ctx.push_group(); branded = False; obs = lv['obs']
        for i, q in enumerate(obs):
            a = ang[i]
            if q['type'] == 4:                                                            # hooks: metal arcs
                ctx.new_path(); ctx.arc(CX, CY, q['len'], a, a + q['cx']); ctx.set_source_rgb(0.30, 0.32, 0.36); ctx.set_line_width(q['thick'] * 2 + 5); ctx.stroke()
                ctx.new_path(); ctx.arc(CX, CY, q['len'], a, a + q['cx']); ctx.set_source_rgb(0.82, 0.84, 0.88); ctx.set_line_width(q['thick'] * 2 + 1.5); ctx.stroke()
            elif q['type'] == 3:                                                          # fins on the drum
                capsule(ctx, CX + (R + 3) * math.cos(a), CY + (R + 3) * math.sin(a), a + math.pi, q['len'] + 3, q['thick'])
                ctx.new_path(); ctx.arc(CX + (R - 6) * math.cos(a), CY + (R - 6) * math.sin(a), 3.4, 0, TAU); ctx.set_source_rgb(0.25, 0.27, 0.30); ctx.fill()
            elif q['type'] == 1 and not (abs(q['cx'] - CX) < 1 and abs(q['cy'] - CY) < 1):
                c_, s_ = math.cos(a), math.sin(a); dx, dy = q['cx'] - CX, q['cy'] - CY; peg(ctx, CX + dx * c_ - dy * s_, CY + dx * s_ + dy * c_, q['len'])
        for i, q in enumerate(obs):
            if q['type'] == 0:
                big = q['len'] > 300; text = BRAND if (not branded and (big or q['len'] >= 165)) else None; branded |= bool(text)
                for j in range(q['arms']): capsule(ctx, q['cx'], q['cy'], ang[i] + j * TAU / q['arms'], q['len'], q['thick'], text if j == 0 else None, 17 if big else 14)
                gear(ctx, q['cx'], q['cy'], ang[i], 36 if big else 26)
        for i, q in enumerate(obs):
            if q['type'] == 1 and abs(q['cx'] - CX) < 1 and abs(q['cy'] - CY) < 1:          # centre disc: a big gear with the name
                gear(ctx, CX, CY, 0.15 * t, q['len'] * 0.88, 16, None if branded else BRAND); branded = True
        ctx.pop_group_to_source(); ctx.paint_with_alpha(parts_al)
    s.flush(); return np.ndarray((H, W, 4), np.uint8, buffer=s.get_data()).copy()


def comp(img, ov, glow=0.16):
    inv = 255 - ov[:, :, 3]; out = cv2.add(cv2.multiply(img, cv2.merge([inv, inv, inv]), scale=1 / 255), ov[:, :, :3])
    sm = cv2.resize(out, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
    return cv2.add(out, cv2.convertScaleAbs(cv2.resize(cv2.GaussianBlur(sm, (0, 0), 6), (W, H), interpolation=cv2.INTER_LINEAR), alpha=glow))


def render_part(args):
    lv, wd, k, n, plan = args
    frames = read_frames(wd); meta = plan['meta']; off = lv.get('pal_off', 0)
    pal_hex = VIVID[off:] + VIVID[:off]; M.PALETTES['vivid_o'] = pal_hex; cols = ball_cols('vivid_o'); pal = [rgb(h) for h in pal_hex]
    nf = plan['nf']; f0, f1 = nf * k // n, nf * (k + 1) // n
    ev = meta['ev']; sp = ev[ev[:, 1] == 0] if len(ev) else np.zeros((0, 7))
    tb, trb, tend, tfull = meta['tb'], plan['trb'], plan['tend'], meta['tfull']
    zones = [i for i, q in enumerate(lv['obs']) if q['type'] == 8]
    rng = random.Random(lv['seed'] + 5)
    cracks = [(rng.uniform(0, TAU), [(rng.uniform(-0.03, 0.03) * j, rng.uniform(-12, 12)) for j in range(1, 5)]) for _ in range(10)]
    NS = 16; sp_par = [(rng.uniform(320, 620), rng.uniform(-2.4, 2.4), rng.uniform(60, 240)) for _ in range(NS)]
    a_end = [q['phase'] + q['omega'] * trb for q in lv['obs']]
    a_tgt = [q['phase'] + TAU * (math.ceil((a_end[i] - q['phase']) / TAU) if q['omega'] >= 0 else math.floor((a_end[i] - q['phase']) / TAU))
             for i, q in enumerate(lv['obs'])]                                            # whole turns: every part is back where it started
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                          '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '12', '-pix_fmt', 'yuv420p', os.path.join(wd, f'part{k}.mp4')], stdin=subprocess.PIPE)
    st = lv['start']; img = np.zeros((H, W, 3), np.uint8)
    for fi in range(f0, f1):
        t = fi / FPS; img[:] = 0
        if fi < len(frames): xy, c = frames[fi]; draw_balls(img, xy, c, cols, lv['BR'])
        if t >= tend - 0.25:                                                               # the first ball drops in again
            draw_balls(img, np.array([[st[0], st[1]]], np.float32), np.array([0], np.uint8), cols, lv['BR'], scale=max(0.05, ease((t - (tend - 0.25)) / 0.25)))
        ang = [q['phase'] + q['omega'] * t if t <= trb else a_end[i] + (a_tgt[i] - a_end[i]) * ease((t - trb) / (tend - trb - 0.2)) for i, q in enumerate(lv['obs'])]
        parts_al = 1.0 if t < tb else max(0.0, 1 - (t - tb) / 0.25) if t < trb else ease((t - (tend - 0.8)) / 0.65)
        rec = sp[(sp[:, 0] <= t) & (sp[:, 0] > t - 0.35)][-40:] if len(sp) and t < tb else np.zeros((0, 7))
        flashes = [(float(e[2]), float(e[3]), (t - e[0]) / 0.35, pal[int(e[5]) % len(pal)]) for e in rec]
        zone_fx = {}
        for zi, oi in enumerate(zones):
            mine = [e for e in rec if int(e[6]) == oi and t - e[0] < 0.3]
            if mine: zone_fx[zi] = (1 - (t - mine[-1][0]) / 0.3, pal[int(mine[-1][5]) % len(pal)])
        ring = t < tb; frags = None; crk = []; wob = 0.0
        if tfull > 0 and tfull <= t < tb:
            f = (t - tfull) / (tb - tfull); crk = cracks[:max(1, int(len(cracks) * f))]; wob = 1.6 * f * math.sin(TAU * 13 * t)
        if tb <= t < tend - 0.06:
            frags = []; dtb = min(t, trb) - tb; back = ease((t - trb) / (tend - trb - 0.3)) if t > trb else 0.0
            for j in range(NS):
                a0 = (j + 0.5) * TAU / NS; h = TAU / NS / 2 - 0.012; mx, my = CX + (R + 9) * math.cos(a0), CY + (R + 9) * math.sin(a0); v, w, up = sp_par[j]
                px = mx + math.cos(a0) * v * dtb; py = my + (math.sin(a0) * v - up) * dtb + 0.5 * 1700 * dtb * dtb
                frags.append((mx, my, a0, h, px + (mx - px) * back, py + (my - py) * back, w * dtb * (1 - back)))
        elif t >= tend - 0.06: ring = True
        ov = overlay(lv, t, ang, ring, frags, parts_al, zone_fx, flashes, crk, wob)
        p.stdin.write(comp(img, ov).tobytes())
    p.stdin.close(); p.wait()


def mix(meta, plan, out_wav, lv):
    sr = 48000; Ln = int((plan['tend'] + 0.5) * sr); mixL = np.zeros(Ln, np.float32); mixR = np.zeros(Ln, np.float32); rng = random.Random(lv['seed'])
    def put(a, t, g, pan=0.0):
        i = int(t * sr)
        if i < 0: a = a[-i:]; i = 0
        if i >= Ln or len(a) == 0: return
        n = min(len(a), Ln - i); mixL[i:i + n] += a[:n] * g * (1 - max(0, pan)); mixR[i:i + n] += a[:n] * g * (1 + min(0, pan))
    pop, snap, conf, click, stone = (load(f + '.wav') for f in ('pop_kurz_06', 'snap_05', 'party_konfetti_05', 'klick_tief_10', 'stein_kurz_07'))
    tfull, tb, trb, tend = meta['tfull'], meta['tb'], plan['trb'], plan['tend']; last_c = last_h = -1.0; nb = 1
    for e in meta['ev']:
        t, ty, x = float(e[0]), int(e[1]), float(e[2]); pan = (x - CX) / R * 0.6
        if ty == 0:                                                                        # a ball shoots out: pops climbing with the colour
            g = int(e[5]); nb += int(e[4]) - 1; k = 0.9 + 0.05 * min(g, 12) + rng.uniform(-0.03, 0.03)
            gain = 0.55 if nb < 40 else 0.34 if nb < 300 else 0.2
            if t - last_c > (0.0 if nb < 40 else 0.03):
                last_c = t
                for j in range(4 if nb < 40 else 2): put(pitch(pop, k * (1 + 0.07 * j)), t + 0.022 * j, gain * (1 - 0.1 * j), pan)
                if nb < 60: put(pitch(snap, k), t, 0.3, pan)
            if nb < 120 and t - last_h > 0.25: put(pitch(conf, rng.uniform(0.95, 1.08)), t, 0.22, pan); last_h = t
        elif ty in (1, 2) and t < (tfull if tfull > 0 else 99) and float(e[4]) > 450 and nb < 300:
            put(pitch(click if ty == 1 else stone, rng.uniform(0.92, 1.12)), t, min(0.2, 0.05 + float(e[4]) / 6000), pan)
    if tfull > 0: put(load('eis_03.wav'), tfull - 0.1, 0.4); put(load('eis_01.wav'), tfull + 0.5, 0.3)      # the ring cracks
    put(load('explosion_klein_13.wav'), tb, 0.55); put(load('glas_21.wav'), tb + 0.01, 0.5); put(load('bass_drop_04.wav'), tb, 0.45)
    put(load('schwer_truemmer_04.wav'), tb - 0.1, 0.32); put(load('pops_mehrere_03.wav'), tb + 0.3, 0.25)
    put(load('magie_bauen_01.wav'), trb + 0.15, 0.3)                                                          # it builds itself again
    w = load('luft_lang_02.wav')[::-1].copy(); put(w, tend - 0.25 - len(w) / sr, 0.28)
    put(load('kalimba_hoch_02.wav'), tend - 0.25, 0.42)                                                       # ... and the first ball
    st = np.stack([mixL, mixR], 1); st = np.tanh(st * 1.4) / np.tanh(1.4); st *= 0.92 / (np.abs(st).max() + 1e-9)
    import wave
    with wave.open(out_wav, 'wb') as w_: w_.setnchannels(2); w_.setsampwidth(2); w_.setframerate(sr); w_.writeframes((st * 32767).astype(np.int16).tobytes())


SOUNDS = ['pop_kurz_06', 'snap_05', 'party_konfetti_05', 'klick_tief_10', 'stein_kurz_07', 'eis_03', 'eis_01', 'explosion_klein_13', 'glas_21',
          'bass_drop_04', 'schwer_truemmer_04', 'pops_mehrere_03', 'magie_bauen_01', 'luft_lang_02', 'kalimba_hoch_02']


def missing_sounds():
    """the sound effects come from his own library (copied to /srv/ballbot2/sounds, never into git): which ones are not there?"""
    return [n for n in SOUNDS if not any(os.path.exists(os.path.join(d, n + '.wav')) for d in M.SND_DIRS)]


def plan_of(meta):
    tend_sim = meta['frames'] / FPS; trb = meta['tb'] + 1.0; tend = max(meta['tb'] + 2.5, tend_sim + 0.3)    # rebuild while the last balls fall
    return dict(meta=meta, trb=trb, tend=tend, nf=int(round(tend * FPS)))


def quality(lv, meta):
    """is this a good video? first burst early, ring really full, sensible length"""
    sp = meta['ev'][meta['ev'][:, 1] == 0] if len(meta['ev']) else np.zeros((0, 7))
    first = float(sp[0, 0]) if len(sp) else 99.0; tend = plan_of(meta)['tend']
    ok = first < 2.6 and meta['tfull'] > 0 and 14 <= meta['tfull'] <= 27 and 18 <= tend <= 34
    return ok, dict(first=round(first, 2), full=round(meta['tfull'], 1), length=round(tend, 1), bursts=int(len(sp)))


def make(lv, wd, out, final=True, parts=None):
    """render one video. final=True: finished TikTok file (30 fps); False: 60 fps master with sound (the bot exports it itself)"""
    from multiprocessing import Pool
    meta = simulate(lv, wd); plan = plan_of(meta); parts = parts or max(2, min(4, os.cpu_count() or 2))
    with Pool(parts) as pool: pool.map(render_part, [(lv, wd, k, parts, plan) for k in range(parts)])
    open(os.path.join(wd, 'parts.txt'), 'w').write(''.join(f"file 'part{k}.mp4'\n" for k in range(parts)))
    mix(meta, plan, os.path.join(wd, 'sfx.wav'), lv)
    vf = ['-vf', "tmix=frames=2:weights='1 1',fps=30,format=yuv420p,setsar=1", '-c:v', 'libx264', '-preset', 'slow', '-crf', '17', '-maxrate', '8M', '-bufsize', '16M'] \
        if final else ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '14', '-pix_fmt', 'yuv420p']
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', os.path.join(wd, 'parts.txt'), '-i', os.path.join(wd, 'sfx.wav')] + vf +
                   ['-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart', out], check=True)
    for k in range(parts):
        try: os.remove(os.path.join(wd, f'part{k}.mp4'))
        except OSError: pass
    ok, info = quality(lv, meta); info.update(ok=ok, level=lv['name'], video=out); return info


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'check':
        for i, s in enumerate(SPECS):
            for seed in (1, 2):
                lv = build(s, seed); meta = simulate(lv, f'/tmp/loopchk_{i}'); print(i, s['name'], seed, quality(lv, meta))
    elif len(sys.argv) > 3 and sys.argv[1] == 'test':
        print(make(build(spec_of(sys.argv[2]), int(sys.argv[4]) if len(sys.argv) > 4 else 1), '/tmp/loop_' + str(sys.argv[2]), sys.argv[3]))
