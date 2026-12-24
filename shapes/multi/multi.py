# letballout "LOOP": one ball in a circle multiplies on x2/x3 parts until the circle is too full -> the ring breaks, the balls
# spill out -> the ring rebuilds and one ball pops in again (the last frame is the first frame: endless loop on TikTok).
# Physics in sim.c (C), drawing here (OpenCV for the balls, cairo for ring/parts/labels), sound effects from his library.
import os, sys, json, math, random, subprocess, struct, shutil
import numpy as np, cv2
import cairocffi as cairo

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, FPS = 1080, 1920, 60
CX, CY, R = 540.0, 990.0, 450.0
TAU = 2 * math.pi
SND = os.environ.get('LOOP_SOUNDS', os.path.join(HERE, 'sounds'))
PALETTES = {
    'rainbow': ['#E53935', '#FB8C00', '#FDD835', '#7CB342', '#00A86B', '#00ACC1', '#1E88E5', '#3949AB', '#8E24AA', '#D81B60', '#FF7043', '#26C6DA'],
    'candy': ['#FF5D73', '#FFB84D', '#FFE66D', '#7BE495', '#4CC9F0', '#5E7CFF', '#B072FF', '#FF7AD9', '#FF8A5B', '#2EC4B6', '#E4FF6B', '#9EF0FF'],
    'sunset': ['#FF6B6B', '#FF9F43', '#FECA57', '#FF7EB3', '#C56CF0', '#7158E2', '#3AE374', '#17C0EB', '#FFAF40', '#FF4D4D', '#FFF200', '#67E6DC'],
    'ocean': ['#00D2FF', '#3A7BD5', '#00F5A0', '#00D9F5', '#7F7FD5', '#86A8E7', '#91EAE4', '#5EFCE8', '#736EFE', '#43E97B', '#38F9D7', '#4FACFE'],
}


def hexrgb(h): h = h.lstrip('#'); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


# ---------------------------------------------------------------- levels
def level_test(seed=7):
    """first test: a three-blade spinner (every blade x2) + two x3 zones on the ring"""
    r = random.Random(seed)
    obs = [dict(type=0, cx=CX, cy=CY, len=422, thick=13, omega=1.0, phase=-math.pi / 2, mult=2, arms=3),
           dict(type=2, cx=CX, cy=CY, len=0.55, thick=0, omega=-0.32, phase=0.35, mult=3, arms=1),
           dict(type=2, cx=CX, cy=CY, len=0.55, thick=0, omega=-0.32, phase=0.35 + math.pi, mult=3, arms=1)]
    return dict(name='spinner_x2_x3', seed=seed, palette='candy', BR=9.5, G=1700, EW=0.85, EB=0.25, EO=0.6, FRIC=0.04, SUB=8, TMAX=48,
                NMAX=1800, TF=25.0, LAMP=0.85, N0=1, COOL=0.25, start=(CX + 40, CY - 330, 210.0, 0.0), obs=obs)


def level_sweeper(seed=11):
    """like his reference: a grey bar sweeps round, balls that touch the nozzle at the bottom burst into three - no labels"""
    obs = [dict(type=0, cx=CX, cy=CY, len=R - 60, thick=11, omega=1.05, phase=-2.3, mult=1, arms=1),
           dict(type=3, cx=0, cy=0, len=30, thick=15, omega=0.0, phase=math.pi / 2, mult=6, arms=0),
           dict(type=4, cx=1.05, cy=0, len=R - 150, thick=2, omega=0.0, phase=2.05, mult=1, arms=0)]
    return dict(name='sweeper_nozzle', design='clean', seed=seed, palette='rainbow', BR=9.5, G=700, EW=0.55, EB=0.25, EO=0.5, FRIC=0.04, SUB=8,
                TMAX=48, NMAX=1750, TF=25.0, LAMP=0.62, N0=1, COOL=0.2, start=(CX + 150, CY - 24, -136.0, 0.0), obs=obs)


def write_level(lv, path):
    s, o = lv['start'], lv['obs']
    hdr = [W, H, CX, CY, R, lv['BR'], lv['G'], lv['EW'], lv['EB'], lv['EO'], lv['FRIC'], FPS, lv['SUB'], lv['TMAX'], lv['NMAX'], lv['TF'],
           lv['LAMP'], lv['N0'], lv['COOL'], lv['seed'], *s, len(o)]
    lines = [' '.join(str(x) for x in hdr)] + [' '.join(str(q[k]) for k in ('type', 'cx', 'cy', 'len', 'thick', 'omega', 'phase', 'mult', 'arms')) for q in o]
    open(path, 'w').write('\n'.join(lines) + '\n')


def simulate(lv, wd):
    exe = os.path.join(HERE, 'sim')
    if not os.path.exists(exe) or os.path.getmtime(exe) < os.path.getmtime(os.path.join(HERE, 'sim.c')):
        subprocess.run(['gcc', '-O3', '-march=native', '-ffast-math', '-o', exe, os.path.join(HERE, 'sim.c'), '-lm'], check=True)
    os.makedirs(wd, exist_ok=True); write_level(lv, os.path.join(wd, 'level.txt'))
    print(subprocess.run([exe, os.path.join(wd, 'level.txt'), wd], check=True, capture_output=True, text=True).stdout.strip())
    fr, tfull, tb, tend = open(os.path.join(wd, 'meta.txt')).read().split()
    ev = np.loadtxt(os.path.join(wd, 'events.txt'), ndmin=2) if os.path.getsize(os.path.join(wd, 'events.txt')) else np.zeros((0, 7))
    return dict(frames=int(fr), tfull=float(tfull), tb=float(tb), tend=float(tend), ev=ev)


def read_frames(wd):
    raw = open(os.path.join(wd, 'frames.bin'), 'rb').read(); out, p = [], 0
    while p < len(raw):
        n = struct.unpack_from('<i', raw, p)[0]; p += 4
        xy = np.frombuffer(raw, np.float32, 2 * n, p).reshape(n, 2); p += 8 * n
        c = np.frombuffer(raw, np.uint8, n, p); p += n; out.append((xy, c))
    return out


# ---------------------------------------------------------------- drawing
def background(disc=True):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); d = np.sqrt((xx - CX) ** 2 + (yy - CY) ** 2)
    g = 5 + 9 * np.exp(-(d / 900) ** 2)                                      # deep night blue around the circle
    inside = disc * np.clip((R - d) / 3 + 0.5, 0, 1) * (5 + 6 * np.exp(-((d - R * 0.15) / (R * 0.9)) ** 2))   # a faint glass disc
    return np.clip(np.stack([g * 1.5 + inside * 1.4, g * 1.05 + inside * 1.0, g * 0.8 + inside * 0.8], 2), 0, 255).astype(np.uint8)


def ball_cols(pal):
    out = []
    for h in PALETTES[pal]:
        b = np.array(hexrgb(h)[::-1], float)
        out.append((tuple(int(v) for v in b * 0.62), tuple(int(v) for v in b), tuple(int(v) for v in b + (255 - b) * 0.75)))
    return out


def draw_balls(img, xy, c, cols, br, scale=None):
    S = 16; rr = int((br - 0.4) * S); r2 = int(br * 0.74 * S); r3 = max(1, int(br * 0.24 * S)); o2 = br * 0.17; o3 = br * 0.36
    for i in range(len(c)):
        x, y = float(xy[i, 0]), float(xy[i, 1])
        if x < -20 or y < -20 or x > W + 20 or y > H + 20: continue
        dk, base, hl = cols[c[i] % len(cols)]
        k = 1.0 if scale is None else scale
        cv2.circle(img, (int(x * S), int(y * S)), int(rr * k), dk, -1, cv2.LINE_AA, 4)
        cv2.circle(img, (int((x - o2) * S), int((y - o2) * S)), int(r2 * k), base, -1, cv2.LINE_AA, 4)
        cv2.circle(img, (int((x - o3) * S), int((y - o3) * S)), int(r3 * k), hl, -1, cv2.LINE_AA, 4)


def pill(ctx, x, y, txt, fs, col=(1, 1, 1)):
    ctx.select_font_face('Inter Display', cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); ctx.set_font_size(fs)
    xb, yb, tw, th, xa, _ = ctx.text_extents(txt); pw, ph = tw + fs * 0.7, fs * 1.25
    ctx.new_path(); r_ = ph / 2
    ctx.arc(x - pw / 2 + r_, y, r_, math.pi / 2, 3 * math.pi / 2); ctx.arc(x + pw / 2 - r_, y, r_, -math.pi / 2, math.pi / 2); ctx.close_path()
    ctx.set_source_rgba(0.03, 0.04, 0.08, 0.92); ctx.fill_preserve(); ctx.set_source_rgba(*col, 0.9); ctx.set_line_width(2); ctx.stroke()
    ctx.move_to(x - tw / 2 - xb, y - th / 2 - yb); ctx.set_source_rgba(*col, 1); ctx.show_text(txt)


def blade(ctx, x0, y0, x1, y1, th):
    """a rounded graphite blade with a bright rim"""
    ang = math.atan2(y1 - y0, x1 - x0); L = math.hypot(x1 - x0, y1 - y0)
    ctx.save(); ctx.translate(x0, y0); ctx.rotate(ang)
    ctx.new_path(); ctx.arc(0, 0, th, math.pi / 2, 3 * math.pi / 2); ctx.arc(L, 0, th, -math.pi / 2, math.pi / 2); ctx.close_path()
    g = cairo.LinearGradient(0, -th, 0, th); g.add_color_stop_rgb(0, 0.36, 0.38, 0.45); g.add_color_stop_rgb(0.5, 0.16, 0.17, 0.22); g.add_color_stop_rgb(1, 0.30, 0.32, 0.38)
    ctx.set_source(g); ctx.fill_preserve(); ctx.set_source_rgba(0.92, 0.95, 1, 0.95); ctx.set_line_width(2.6); ctx.stroke()
    ctx.restore()


ZONE = (1.0, 0.78, 0.25)


def overlay(lv, t, ang_t, ring, frags=None, cracks=0.0, rnd_cracks=None, zone_al=1.0):
    """ring, parts and labels as a transparent cairo layer (glows afterwards)"""
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); ctx = cairo.Context(s); ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    if ring:                                                                # the circle: bright tube with a faint inner line
        wob = cracks * 3.0
        if wob > 0.05:
            pts = [(CX + (R + 3 + wob * math.sin(7 * a + t * 47)) * math.cos(a), CY + (R + 3 + wob * math.sin(7 * a + t * 47)) * math.sin(a)) for a in np.linspace(0, TAU, 240)]
            ctx.new_path(); ctx.move_to(*pts[0]); [ctx.line_to(*p) for p in pts[1:]]; ctx.close_path()
        else: ctx.new_path(); ctx.arc(CX, CY, R + 3, 0, TAU)
        ctx.set_source_rgba(1, 1, 1, 0.96); ctx.set_line_width(5); ctx.stroke()
        ctx.new_path(); ctx.arc(CX, CY, R - 6, 0, TAU); ctx.set_source_rgba(0.75, 0.85, 1, 0.18); ctx.set_line_width(1.5); ctx.stroke()
        if cracks > 0 and rnd_cracks:                                       # too full: the ring starts to crack
            for (a, seg) in rnd_cracks[:max(1, int(len(rnd_cracks) * cracks))]:
                ctx.new_path(); px, py = CX + (R + 3) * math.cos(a), CY + (R + 3) * math.sin(a); ctx.move_to(px, py)
                for (da, dr) in seg: ctx.line_to(CX + (R + 3 + dr) * math.cos(a + da), CY + (R + 3 + dr) * math.sin(a + da))
                ctx.set_source_rgba(1, 1, 1, 0.9); ctx.set_line_width(1.6); ctx.stroke()
    if frags:
        for (mx, my, a0, h, px, py, phi, al) in frags:
            ctx.save(); ctx.translate(px, py); ctx.rotate(phi); ctx.translate(-mx, -my)
            ctx.new_path(); ctx.arc(CX, CY, R + 3, a0 - h, a0 + h); ctx.set_source_rgba(1, 1, 1, 0.96 * al); ctx.set_line_width(5); ctx.stroke(); ctx.restore()
    for q in lv['obs']:
        a = ang_t[id(q)]
        if q['type'] == 2:                                                  # x3 zone: a golden part of the ring
            if zone_al > 0.01:
                ctx.push_group()
                ctx.new_path(); ctx.arc(CX, CY, R + 3, a, a + q['len']); ctx.set_source_rgba(*ZONE, 1); ctx.set_line_width(9); ctx.stroke()
                am = a + q['len'] / 2; pill(ctx, CX + (R + 54) * math.cos(am), CY + (R + 54) * math.sin(am), f"x{q['mult']}", 32, ZONE)
                ctx.pop_group_to_source(); ctx.paint_with_alpha(zone_al)
        elif q['type'] == 0:
            ends = [(q['cx'] + math.cos(a + k * TAU / q['arms']) * q['len'], q['cy'] + math.sin(a + k * TAU / q['arms']) * q['len']) for k in range(q['arms'])]
            for (ex, ey) in ends: blade(ctx, q['cx'], q['cy'], ex, ey, q['thick'])
            ctx.new_path(); ctx.arc(q['cx'], q['cy'], q['thick'] * 1.9, 0, TAU); ctx.set_source_rgb(0.12, 0.13, 0.17); ctx.fill_preserve()
            ctx.set_source_rgba(0.92, 0.95, 1, 0.95); ctx.set_line_width(2.6); ctx.stroke()
            ctx.new_path(); ctx.arc(q['cx'], q['cy'], q['thick'] * 0.7, 0, TAU); ctx.set_source_rgba(1, 1, 1, 0.9); ctx.fill()
            if q['mult'] > 1:
                for (ex, ey) in ends: pill(ctx, q['cx'] + (ex - q['cx']) * 0.7, q['cy'] + (ey - q['cy']) * 0.7, f"x{q['mult']}", 30)
    s.flush(); return np.ndarray((H, W, 4), np.uint8, buffer=s.get_data()).copy()


# ---------- design "clean": black, thin white double ring, grey sweeper with rivets, a pipe nozzle that bursts balls (no labels)
RW = 3.2


def sweeper(ctx, x0, y0, x1, y1, th):
    ang = math.atan2(y1 - y0, x1 - x0); L = math.hypot(x1 - x0, y1 - y0)
    ctx.save(); ctx.translate(x0, y0); ctx.rotate(ang)
    ctx.new_path(); ctx.arc(0, 0, th, math.pi / 2, 3 * math.pi / 2); ctx.arc(L, 0, th, -math.pi / 2, math.pi / 2); ctx.close_path()
    g = cairo.LinearGradient(0, -th, 0, th); g.add_color_stop_rgb(0, 0.80, 0.80, 0.82); g.add_color_stop_rgb(0.45, 0.62, 0.62, 0.65); g.add_color_stop_rgb(1, 0.45, 0.45, 0.48)
    ctx.set_source(g); ctx.fill_preserve(); ctx.set_source_rgba(0.25, 0.25, 0.28, 1); ctx.set_line_width(1.4); ctx.stroke()
    for k in range(1, int(L // 46) + 1):                                  # rivets
        ctx.new_path(); ctx.arc(k * 46, 0, 2.2, 0, TAU); ctx.set_source_rgba(0.3, 0.3, 0.33, 0.9); ctx.fill()
    ctx.new_path(); ctx.arc(0, 0, th * 0.55, 0, TAU); ctx.set_source_rgb(0.22, 0.22, 0.25); ctx.fill_preserve(); ctx.set_source_rgba(1, 1, 1, 0.8); ctx.set_line_width(1.5); ctx.stroke()
    ctx.restore()


def nozzle(ctx, a, ln, th, al):
    ux, uy = math.cos(a), math.sin(a); x0, y0 = CX + ux * (R + 2), CY + uy * (R + 2); x1, y1 = CX + ux * (R - ln), CY + uy * (R - ln)
    ctx.save(); ctx.translate(x0, y0); ctx.rotate(math.atan2(y1 - y0, x1 - x0)); L = math.hypot(x1 - x0, y1 - y0)
    ctx.new_path(); ctx.move_to(-2, -th * 1.25); ctx.line_to(L, -th); ctx.arc(L, 0, th, -math.pi / 2, math.pi / 2); ctx.line_to(-2, th * 1.25); ctx.close_path()
    g = cairo.LinearGradient(0, -th, 0, th); g.add_color_stop_rgba(0, 0.78, 0.78, 0.8, al); g.add_color_stop_rgba(0.5, 0.58, 0.58, 0.61, al); g.add_color_stop_rgba(1, 0.42, 0.42, 0.45, al)
    ctx.set_source(g); ctx.fill_preserve(); ctx.set_source_rgba(1, 1, 1, 0.9 * al); ctx.set_line_width(1.8); ctx.stroke()
    ctx.new_path(); ctx.arc(L, 0, th * 0.5, 0, TAU); ctx.set_source_rgba(0.06, 0.06, 0.07, al); ctx.fill()   # the opening
    ctx.restore()


def overlay_clean(lv, t, ang_t, ring, frags=None, cracks=0.0, rnd_cracks=None, part_al=1.0, flashes=()):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); ctx = cairo.Context(s); ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    for (fx, fy, f) in flashes:                                              # a soft grey disc where a ball bursts
        ctx.new_path(); ctx.arc(fx, fy, 16 + 34 * f, 0, TAU); ctx.set_source_rgba(0.75, 0.75, 0.78, 0.38 * (1 - f) ** 1.5); ctx.fill()
    if ring:
        for rr in (R + 2, R + 19):
            wob = cracks * 2.5
            if wob > 0.05:
                pts = [(CX + (rr + wob * math.sin(7 * a + t * 47)) * math.cos(a), CY + (rr + wob * math.sin(7 * a + t * 47)) * math.sin(a)) for a in np.linspace(0, TAU, 240)]
                ctx.new_path(); ctx.move_to(*pts[0]); [ctx.line_to(*p_) for p_ in pts[1:]]; ctx.close_path()
            else: ctx.new_path(); ctx.arc(CX, CY, rr, 0, TAU)
            ctx.set_source_rgba(1, 1, 1, 0.97); ctx.set_line_width(RW); ctx.stroke()
        if cracks > 0 and rnd_cracks:
            for (a, seg) in rnd_cracks[:max(1, int(len(rnd_cracks) * cracks))]:
                ctx.new_path(); ctx.move_to(CX + (R + 2) * math.cos(a), CY + (R + 2) * math.sin(a))
                for (da, dr) in seg: ctx.line_to(CX + (R + 10 + dr) * math.cos(a + da), CY + (R + 10 + dr) * math.sin(a + da))
                ctx.set_source_rgba(1, 1, 1, 0.9); ctx.set_line_width(1.4); ctx.stroke()
    if frags:
        for (mx, my, a0, h, px, py, phi, al) in frags:
            ctx.save(); ctx.translate(px, py); ctx.rotate(phi); ctx.translate(-mx, -my)
            for rr in (R + 2, R + 19): ctx.new_path(); ctx.arc(CX, CY, rr, a0 - h, a0 + h); ctx.set_source_rgba(1, 1, 1, 0.97 * al); ctx.set_line_width(RW); ctx.stroke()
            ctx.restore()
    for q in lv['obs']:
        a = ang_t[id(q)]
        if q['type'] == 4 and part_al > 0.01:
            ctx.new_path(); ctx.arc(CX, CY, q['len'], a, a + q['cx']); ctx.set_source_rgba(1, 1, 1, 0.97 * part_al); ctx.set_line_width(RW); ctx.stroke()
        elif q['type'] == 3 and part_al > 0.01: nozzle(ctx, a, q['len'], q['thick'], part_al)
    for q in lv['obs']:
        if q['type'] == 0:
            a = ang_t[id(q)]
            for k in range(q['arms']):
                ak = a + k * TAU / q['arms']; sweeper(ctx, q['cx'], q['cy'], q['cx'] + math.cos(ak) * q['len'], q['cy'] + math.sin(ak) * q['len'], q['thick'])
    s.flush(); return np.ndarray((H, W, 4), np.uint8, buffer=s.get_data()).copy()


def comp(img, ov, glow=0.9):
    a = ov[:, :, 3:4].astype(np.float32) / 255.0
    out = (img.astype(np.float32) * (1 - a) + ov[:, :, :3].astype(np.float32)).clip(0, 255).astype(np.uint8)
    sm = cv2.resize(ov[:, :, :3], (W // 4, H // 4), interpolation=cv2.INTER_AREA)
    bl = cv2.addWeighted(cv2.GaussianBlur(sm, (0, 0), 2.5), 0.6, cv2.GaussianBlur(sm, (0, 0), 9), 0.8, 0)
    return cv2.add(out, cv2.convertScaleAbs(cv2.resize(bl, (W, H), interpolation=cv2.INTER_LINEAR), alpha=glow))


def ease(x): x = min(1.0, max(0.0, x)); return x * x * (3 - 2 * x)


def render_part(args):
    lv, wd, k, n, plan = args
    frames = read_frames(wd); meta = plan['meta']; clean = lv.get('design') == 'clean'
    bg_in, bg_out = (np.zeros((H, W, 3), np.uint8),) * 2 if clean else (background(True), background(False)); cols = ball_cols(lv['palette'])
    nf = plan['nf']; f0, f1 = nf * k // n, nf * (k + 1) // n
    ev = meta['ev']; sp = ev[ev[:, 1] == 0] if len(ev) else np.zeros((0, 7))
    rng = random.Random(lv['seed'] + 5)
    cracks = [(rng.uniform(0, TAU), [(rng.uniform(-0.03, 0.03) * j, rng.uniform(-14, 14)) for j in range(1, 5)]) for _ in range(9)]
    NF = 18; fr_par = [(rng.uniform(380, 700), rng.uniform(-2.4, 2.4), rng.uniform(80, 260)) for _ in range(NF)]
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                          '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '12', '-pix_fmt', 'yuv420p', os.path.join(wd, f'part{k}.mp4')], stdin=subprocess.PIPE)
    tb, trb, tend, tfull = meta['tb'], plan['trb'], plan['tend'], meta['tfull']
    for fi in range(f0, f1):
        t = fi / FPS
        disc = 1.0 if t < meta['tb'] else max(0.0, 1 - (t - meta['tb']) / 0.25) if t < plan['trb'] else ease((t - plan['trb']) / (plan['tend'] - plan['trb']))
        img = bg_in.copy() if disc >= 0.999 else bg_out.copy() if disc <= 0.001 else cv2.addWeighted(bg_in, disc, bg_out, 1 - disc, 0)
        ang_t = {}
        for q in lv['obs']:
            a = q['phase'] + q['omega'] * t
            if t > trb:                                                      # rebuild: parts turn back to where the video started
                per = TAU / max(1, q['arms']) if q['type'] == 0 else TAU
                a_end = q['phase'] + q['omega'] * trb; tgt = q['phase'] + per * round((a_end - q['phase']) / per + (0.5 if q['omega'] > 0 else -0.5))
                a = a_end + (tgt - a_end) * ease((t - trb) / (tend - trb - 0.25))
            ang_t[id(q)] = a
        if fi < len(frames):
            xy, c = frames[fi]; draw_balls(img, xy, c, cols, lv['BR'])
        flashes = [(float(e[2]), float(e[3]), (t - e[0]) / 0.32) for e in sp[(sp[:, 0] <= t) & (sp[:, 0] > t - 0.32)][-12:]] if clean and len(sp) else []
        if len(sp) and not clean:                                           # a small white ring where a ball splits
            rec = sp[(sp[:, 0] <= t) & (sp[:, 0] > t - 0.28)]
            for e in rec[-60:]:
                f = (t - e[0]) / 0.28; al = (1 - f) * (0.75 if e[5] < 8 else 0.3)
                cv2.circle(img, (int(e[2] * 16), int(e[3] * 16)), int((lv['BR'] + 4 + 16 * f) * 16), (255, 255, 255), 2, cv2.LINE_AA, 4) if al > 0.2 else None
        if t >= tend - 0.25:                                                 # one ball pops in: the first frame again
            s = ease((t - (tend - 0.25)) / 0.25); st = lv['start']
            draw_balls(img, np.array([[st[0], st[1]]], np.float32), np.array([0], np.uint8), cols, lv['BR'], scale=max(0.05, s))
        ring = t < tb; frags = None; crk = 0.0
        if tfull > 0 and tfull <= t < tb: crk = ease((t - tfull) / (tb - tfull))
        if t >= tb:
            frags = []; dtb = min(t, trb) - tb; back = ease((t - trb) / (tend - trb - 0.3)) if t > trb else 0.0
            for j in range(NF):
                a0 = (j + 0.5) * TAU / NF; h = TAU / NF / 2 - 0.012; mx, my = CX + (R + 3) * math.cos(a0), CY + (R + 3) * math.sin(a0)
                v, w, up = fr_par[j]
                px = mx + math.cos(a0) * v * dtb; py = my + (math.sin(a0) * v - up) * dtb + 0.5 * 1700 * dtb * dtb; phi = w * dtb
                frags.append((mx, my, a0, h, px + (mx - px) * back, py + (my - py) * back, phi * (1 - back), 1.0))
            if t >= tend - 0.06: frags, ring = None, True
        zal = 1.0 if t < tb else max(0.0, 1 - (t - tb) / 0.2) if t < trb else ease((t - (tend - 0.7)) / 0.6)     # x-zones leave with the ring, come back with it
        ov = overlay_clean(lv, t, ang_t, ring, frags, crk, cracks, zal, flashes) if clean else overlay(lv, t, ang_t, ring, frags, crk, cracks, zal)
        p.stdin.write(comp(img, ov, 0.22 if clean else 0.9).tobytes())
    p.stdin.close(); p.wait()


# ---------------------------------------------------------------- sound
def load(name):
    import wave
    f = os.path.join(SND, name)
    with wave.open(f) as w:
        sr, ch, sw, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes(); raw = w.readframes(n)
    if sw == 2: a = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
    elif sw == 3:
        b = np.frombuffer(raw, np.uint8).reshape(-1, 3); a = ((b[:, 0].astype(np.int32) << 8 | b[:, 1].astype(np.int32) << 16 | b[:, 2].astype(np.int32) << 24) >> 8).astype(np.float32) / 8388608
    elif sw == 4: a = np.frombuffer(raw, np.int32).astype(np.float32) / 2147483648
    else: a = (np.frombuffer(raw, np.uint8).astype(np.float32) - 128) / 128
    a = a.reshape(-1, ch).mean(1)
    if sr != 48000: a = np.interp(np.arange(0, len(a), sr / 48000), np.arange(len(a)), a).astype(np.float32)
    return a / (np.abs(a).max() + 1e-9)


def pitch(a, k): return np.interp(np.arange(0, len(a) - 1, k), np.arange(len(a)), a).astype(np.float32)


def mix(meta, plan, out_wav, seed=3):
    sr = 48000; L = int((plan['tend'] + 0.5) * sr); mixL = np.zeros(L, np.float32); mixR = np.zeros(L, np.float32); rng = random.Random(seed)
    def put(a, t, g, pan=0.0):
        i = int(t * sr)
        if i < 0 or i >= L: return
        n = min(len(a), L - i); mixL[i:i + n] += a[:n] * g * (1 - max(0, pan)); mixR[i:i + n] += a[:n] * g * (1 + min(0, pan))
    pop, glass, click, stone = load('pop_kurz_06.wav'), load('snap_glas_04.wav'), load('klick_tief_10.wav'), load('stein_kurz_07.wav')
    ev = meta['ev']; last = -1.0
    for e in ev:
        t, ty, x = float(e[0]), int(e[1]), float(e[2]); pan = (x - CX) / R * 0.6
        if ty == 0:                                                         # a ball splits: pop, a little higher every doubling
            wv = int(e[5]); gap = 0.012 if wv >= 7 else 0.0
            if t - last < gap: continue
            last = t; k = 0.92 + 0.035 * min(wv, 11) + rng.uniform(-0.04, 0.04); g = 0.55 if wv < 6 else 0.36 if wv < 9 else 0.22
            n_ = min(int(e[4]), 4) if wv < 8 else 1                         # early bursts: a quick little cluster of pops
            for j in range(n_): put(pitch(pop, k * (1 + 0.06 * j)), t + 0.017 * j, g * (1 - 0.12 * j), pan)
            if wv < 5: put(pitch(glass, k * 1.05), t, 0.32, pan)
        elif ty in (1, 2) and t < (meta['tfull'] if meta['tfull'] > 0 else 99) and int(e[4]) > 300:
            g = min(0.32, 0.05 + float(e[4]) / 4000); put(pitch(click if ty == 1 else stone, rng.uniform(0.9, 1.1)), t, g, pan)
    w0 = load('luft_lang_02.wav'); put(w0 * np.minimum(1, np.arange(len(w0)) / (0.25 * sr)), 0.0, 0.2, 0.3)     # the first ball flies in
    if meta['tfull'] > 0: put(load('eis_splittern_19.wav'), meta['tfull'], 0.35)
    put(load('explosion_klein_13.wav'), meta['tb'], 0.55); put(load('glas_21.wav'), meta['tb'] + 0.02, 0.45)
    put(load('pops_mehrere_03.wav'), meta['tb'] + 0.25, 0.25)
    w = load('luft_lang_02.wav')[::-1].copy(); put(w, plan['tend'] - 0.25 - len(w) / sr, 0.32)        # rebuild: reversed whoosh into ...
    put(load('kalimba_hoch_02.wav'), plan['tend'] - 0.25, 0.45)                                      # ... the new ball
    st = np.stack([mixL, mixR], 1); st = np.tanh(st * 1.4) / np.tanh(1.4); st *= 0.92 / (np.abs(st).max() + 1e-9)
    import wave
    with wave.open(out_wav, 'wb') as w_: w_.setnchannels(2); w_.setsampwidth(2); w_.setframerate(sr); w_.writeframes((st * 32767).astype(np.int16).tobytes())


# ---------------------------------------------------------------- whole video
def make(lv, wd, out, parts=2):
    from multiprocessing import Pool
    meta = simulate(lv, wd)
    tend_sim = meta['frames'] / FPS; trb = max(tend_sim - 0.6, meta['tb'] + 2.0); tend = max(trb + 1.4, tend_sim + 0.4)
    plan = dict(meta=meta, trb=trb, tend=tend, nf=int(round(tend * FPS)))
    with Pool(parts) as pool: pool.map(render_part, [(lv, wd, k, parts, plan) for k in range(parts)])
    open(os.path.join(wd, 'parts.txt'), 'w').write(''.join(f"file 'part{k}.mp4'\n" for k in range(parts)))
    mix(meta, plan, os.path.join(wd, 'sfx.wav'), lv['seed'])
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', os.path.join(wd, 'parts.txt'), '-i', os.path.join(wd, 'sfx.wav'),
                    '-vf', "tmix=frames=2:weights='1 1',fps=30,format=yuv420p,setsar=1", '-c:v', 'libx264', '-preset', 'slow', '-crf', '17',
                    '-maxrate', '8M', '-bufsize', '16M', '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart', out], check=True)
    return dict(tfull=meta['tfull'], tb=meta['tb'], tend=tend, nmax=lv['NMAX'])


if __name__ == '__main__':
    wd = sys.argv[1] if len(sys.argv) > 1 else '/tmp/loop'; out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(wd, 'loop_test.mp4')
    print(make(level_sweeper(), wd, out))
