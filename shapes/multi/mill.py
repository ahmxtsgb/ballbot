# letballout LOOP test "MILL": a two-armed rotor sweeps the balls along the ring into a launch zone; every ball pushed into
# it shoots out as four new balls of the next colour (a fountain). Too many balls -> the ring bursts -> it rebuilds and one ball
# drops in again (last frame = first frame: endless loop). Physics: sim.c (types 0, 8, 9). Sounds: his D:\sounds library.
import os, sys, math, random, subprocess
import numpy as np, cv2
import cairocffi as cairo
import multi as M
from multi import W, H, FPS, CX, CY, R, TAU, ease, load, pitch, read_frames, simulate, draw_balls, ball_cols, hexrgb

VIVID = ['#FF3B30', '#FF8A00', '#FFD60A', '#A7E22E', '#34C759', '#00C7BE', '#32ADE6', '#007AFF', '#5856D6', '#AF52DE', '#FF2D92', '#FF6482']
M.PALETTES['vivid'] = VIVID


def level_mill(seed=31):
    obs = [dict(type=0, cx=CX, cy=CY, len=R - 18, thick=12, omega=1.7, phase=0.3, mult=1, arms=2),          # the rotor
           dict(type=8, cx=1050.0, cy=1450.0, len=0.6, thick=-1.15, omega=0.3, phase=2.443, mult=5, arms=0),   # launch zone, x5
           dict(type=9, cx=1.1, cy=0, len=0, thick=0, omega=0, phase=0, mult=1, arms=0)]                     # full ring holds 1.1 s
    return dict(name='mill', design='mill', seed=seed, palette='vivid', BR=10.5, G=1400.0, EW=0.45, EB=0.3, EO=0.4, FRIC=0.05, SUB=8,
                TMAX=48, NMAX=1400, TF=20.0, LAMP=0.45, N0=1, COOL=0.35, start=(CX - 120, CY + 40, 0.0, 0.0), obs=obs)


def rgb(h): return tuple(v / 255 for v in hexrgb(h))


def arm(ctx, a, ln, th, text=None):
    ctx.save(); ctx.translate(CX, CY); ctx.rotate(a)
    ctx.new_path(); ctx.arc(0, 0, th, math.pi / 2, 3 * math.pi / 2); ctx.arc(ln, 0, th, -math.pi / 2, math.pi / 2); ctx.close_path()
    g = cairo.LinearGradient(0, -th, 0, th)
    for s_, c in ((0, (0.90, 0.91, 0.93)), (0.45, (0.74, 0.76, 0.80)), (1, (0.52, 0.55, 0.60))): g.add_color_stop_rgb(s_, *c)
    ctx.set_source(g); ctx.fill_preserve(); ctx.set_source_rgb(0.30, 0.32, 0.36); ctx.set_line_width(1.6); ctx.stroke()
    for r_ in (ln - 22, ln * 0.55):                                                    # two bolts
        ctx.new_path(); ctx.arc(r_, 0, 3.2, 0, TAU); ctx.set_source_rgb(0.38, 0.40, 0.45); ctx.fill()
    if text:                                                                           # engraved name, like a maker's mark
        ctx.select_font_face('DejaVu Sans', cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); ctx.set_font_size(17)
        ext = ctx.text_extents(text); x0 = ln * 0.52 - ext[2] / 2 - 30
        ctx.move_to(x0, 6); ctx.set_source_rgba(0.30, 0.32, 0.37, 0.85); ctx.show_text(text)
        ctx.move_to(x0 + 0.8, 6.8); ctx.set_source_rgba(1, 1, 1, 0.35); ctx.show_text(text)
    ctx.restore()


def gear(ctx, a, r=36, teeth=12, al=1.0):
    ctx.save(); ctx.translate(CX, CY); ctx.rotate(a); ctx.new_path()
    for i in range(teeth * 4 + 1):
        q = i / (teeth * 4) * TAU; rr = r + (7 if (i // 2) % 2 == 0 else 0); (ctx.move_to if i == 0 else ctx.line_to)(rr * math.cos(q), rr * math.sin(q))
    ctx.close_path(); ctx.set_source_rgba(0.13, 0.14, 0.16, al); ctx.fill_preserve(); ctx.set_source_rgba(0.93, 0.94, 0.96, al); ctx.set_line_width(2.2); ctx.stroke()
    ctx.new_path(); ctx.arc(0, 0, r * 0.45, 0, TAU); ctx.set_source_rgba(0.80, 0.82, 0.86, al); ctx.fill()
    ctx.new_path(); ctx.arc(0, 0, r * 0.18, 0, TAU); ctx.set_source_rgba(0.25, 0.26, 0.30, al); ctx.fill()
    ctx.restore()


def overlay_mill(lv, t, rot, ring, frags, parts_al, zone_glow, flashes, cracks, wob):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); ctx = cairo.Context(s); ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    zone = next(q for q in lv['obs'] if q['type'] == 8); za, zw = zone['phase'], zone['len']
    def rings(a0=0.0, a1=TAU, al=1.0):
        for rr, w, a_ in ((R + 2, 3.6, 1.0), (R + 17, 1.6, 0.75)):
            ctx.new_path(); ctx.arc(CX, CY, rr + wob, a0, a1); ctx.set_source_rgba(1, 1, 1, a_ * al); ctx.set_line_width(w); ctx.stroke()
    if ring:
        rings()
        for i in range(24):                                                              # bolts between the two rings
            q = (i + 0.5) / 24 * TAU; ctx.new_path(); ctx.arc(CX + (R + 9.5) * math.cos(q), CY + (R + 9.5) * math.sin(q), 2.1, 0, TAU)
            ctx.set_source_rgba(1, 1, 1, 0.55); ctx.fill()
        for (a, seg) in cracks:
            ctx.new_path(); ctx.move_to(CX + (R + 2) * math.cos(a), CY + (R + 2) * math.sin(a))
            for (da, dr) in seg: ctx.line_to(CX + (R + 9 + dr) * math.cos(a + da), CY + (R + 9 + dr) * math.sin(a + da))
            ctx.set_source_rgba(1, 1, 1, 0.95); ctx.set_line_width(1.5); ctx.stroke()
    if frags:
        for (mx, my, a0, h, px, py, phi) in frags:
            ctx.save(); ctx.translate(px, py); ctx.rotate(phi); ctx.translate(-mx, -my); rings(a0 - h, a0 + h); ctx.restore()
    if parts_al > 0.01:                                                                  # launch zone: a bright segment with chevrons
        zc = zone_glow[1]; k = zone_glow[0]
        ctx.new_path(); ctx.arc(CX, CY, R + 2, za - zw / 2, za + zw / 2); ctx.set_source_rgba(*zc, (0.25 + 0.5 * k) * parts_al); ctx.set_line_width(16 + 10 * k); ctx.stroke()
        ctx.new_path(); ctx.arc(CX, CY, R + 2, za - zw / 2, za + zw / 2); ctx.set_source_rgba(1, 1, 1, parts_al); ctx.set_line_width(7); ctx.stroke()
        ux, uy = math.cos(zone['thick']), math.sin(zone['thick'])
        for j in range(3):                                                               # little arrows: this is where they shoot out
            d = R - 34 - 17 * j; bx, by = CX + d * math.cos(za), CY + d * math.sin(za); px_, py_ = -uy, ux
            ctx.new_path(); ctx.move_to(bx - px_ * 8 - ux * 4, by - py_ * 8 - uy * 4); ctx.line_to(bx + ux * 5, by + uy * 5); ctx.line_to(bx + px_ * 8 - ux * 4, by + py_ * 8 - uy * 4)
            ctx.set_source_rgba(1, 1, 1, (0.35 + 0.2 * j + 0.4 * k) * parts_al); ctx.set_line_width(2.4); ctx.stroke()
    for (x, y, f, c) in flashes:                                                         # burst: a ring in the new colour
        ctx.new_path(); ctx.arc(x, y, 14 + 46 * ease(f), 0, TAU); ctx.set_source_rgba(*c, 0.9 * (1 - f)); ctx.set_line_width(3.2 * (1 - f) + 0.8); ctx.stroke()
    if parts_al > 0.01:
        rotor = next(q for q in lv['obs'] if q['type'] == 0)
        ctx.push_group()
        for j in range(rotor['arms']): arm(ctx, rot + j * TAU / rotor['arms'], rotor['len'], rotor['thick'], 'letballout' if j == 0 else None)
        gear(ctx, rot * 1.0)
        ctx.pop_group_to_source(); ctx.paint_with_alpha(parts_al)
    s.flush(); return np.ndarray((H, W, 4), np.uint8, buffer=s.get_data()).copy()


def comp(img, ov, glow=0.16):
    inv = 255 - ov[:, :, 3]; out = cv2.add(cv2.multiply(img, cv2.merge([inv, inv, inv]), scale=1 / 255), ov[:, :, :3])
    sm = cv2.resize(out, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
    bl = cv2.GaussianBlur(sm, (0, 0), 6)
    return cv2.add(out, cv2.convertScaleAbs(cv2.resize(bl, (W, H), interpolation=cv2.INTER_LINEAR), alpha=glow))


def render_part(args):
    lv, wd, k, n, plan = args
    frames = read_frames(wd); meta = plan['meta']; cols = ball_cols(lv['palette']); pal = [rgb(h) for h in VIVID]
    nf = plan['nf']; f0, f1 = nf * k // n, nf * (k + 1) // n
    ev = meta['ev']; sp = ev[ev[:, 1] == 0] if len(ev) else np.zeros((0, 7))
    tb, trb, tend, tfull = meta['tb'], plan['trb'], plan['tend'], meta['tfull']
    rotor = next(q for q in lv['obs'] if q['type'] == 0)
    rng = random.Random(lv['seed'] + 5)
    cracks = [(rng.uniform(0, TAU), [(rng.uniform(-0.03, 0.03) * j, rng.uniform(-12, 12)) for j in range(1, 5)]) for _ in range(10)]
    NS = 16; sp_par = [(rng.uniform(320, 620), rng.uniform(-2.4, 2.4), rng.uniform(60, 240)) for _ in range(NS)]
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                          '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '12', '-pix_fmt', 'yuv420p', os.path.join(wd, f'part{k}.mp4')], stdin=subprocess.PIPE)
    st = lv['start']; img = np.zeros((H, W, 3), np.uint8)
    per = TAU; a_end = rotor['phase'] + rotor['omega'] * trb                           # whole turns: the engraved arm comes back to its place
    a_tgt = rotor['phase'] + per * math.ceil((a_end - rotor['phase']) / per)
    for fi in range(f0, f1):
        t = fi / FPS; img[:] = 0
        if fi < len(frames): xy, c = frames[fi]; draw_balls(img, xy, c, cols, lv['BR'])
        if t >= tend - 0.25:                                                              # the first ball drops in again
            draw_balls(img, np.array([[st[0], st[1]]], np.float32), np.array([0], np.uint8), cols, lv['BR'], scale=max(0.05, ease((t - (tend - 0.25)) / 0.25)))
        rot = rotor['phase'] + rotor['omega'] * t
        if t > trb: rot = a_end + (a_tgt - a_end) * ease((t - trb) / (tend - trb - 0.2))
        parts_al = 1.0 if t < tb else max(0.0, 1 - (t - tb) / 0.25) if t < trb else ease((t - (tend - 0.8)) / 0.65)
        rec = sp[(sp[:, 0] <= t) & (sp[:, 0] > t - 0.35)][-40:] if len(sp) and t < tb else np.zeros((0, 7))
        flashes = [(float(e[2]), float(e[3]), (t - e[0]) / 0.35, pal[int(e[5]) % len(pal)]) for e in rec]
        zk = max([0.0] + [1 - (t - e[0]) / 0.3 for e in rec if t - e[0] < 0.3])
        zc = pal[int(rec[-1][5]) % len(pal)] if len(rec) else (1, 1, 1)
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
        ov = overlay_mill(lv, t, rot, ring, frags, parts_al, (zk, zc), flashes, crk, wob)
        p.stdin.write(comp(img, ov).tobytes())
    p.stdin.close(); p.wait()


def mix(meta, plan, out_wav, lv):
    sr = 48000; L = int((plan['tend'] + 0.5) * sr); mixL = np.zeros(L, np.float32); mixR = np.zeros(L, np.float32); rng = random.Random(lv['seed'])
    def put(a, t, g, pan=0.0):
        i = int(t * sr)
        if i < 0: a = a[-i:]; i = 0
        if i >= L or len(a) == 0: return
        n = min(len(a), L - i); mixL[i:i + n] += a[:n] * g * (1 - max(0, pan)); mixR[i:i + n] += a[:n] * g * (1 + min(0, pan))
    pop, snap, conf, click, stone, bub = (load(f + '.wav') for f in ('pop_kurz_06', 'snap_05', 'party_konfetti_05', 'klick_tief_10', 'stein_kurz_07', 'blasen_02'))
    tfull, tb, trb, tend = meta['tfull'], meta['tb'], plan['trb'], plan['tend']; last_c = -1.0; last_h = -1.0; nb = 1
    for e in meta['ev']:
        t, ty, x = float(e[0]), int(e[1]), float(e[2]); pan = (x - CX) / R * 0.6
        if ty == 0:                                                                       # a ball shoots out as four: pops climbing with the colour
            g = int(e[5]); nb += int(e[4]) - 1; k = 0.9 + 0.05 * min(g, 12) + rng.uniform(-0.03, 0.03)
            gain = 0.55 if nb < 40 else 0.34 if nb < 300 else 0.2
            if t - last_c > (0.0 if nb < 40 else 0.03):
                last_c = t
                for j in range(4 if nb < 40 else 2): put(pitch(pop, k * (1 + 0.07 * j)), t + 0.022 * j, gain * (1 - 0.1 * j), pan)
                if nb < 60: put(pitch(snap, k), t, 0.3, pan)
            if nb < 120 and t - last_h > 0.25: put(pitch(conf, rng.uniform(0.95, 1.08)), t, 0.22, pan); last_h = t      # the fountain
        elif ty in (1, 2) and t < (tfull if tfull > 0 else 99) and float(e[4]) > 450 and nb < 300:
            put(pitch(click if ty == 1 else stone, rng.uniform(0.92, 1.12)), t, min(0.2, 0.05 + float(e[4]) / 6000), pan)
    if tfull > 0:
        put(load('eis_03.wav'), tfull - 0.1, 0.4); put(load('eis_01.wav'), tfull + 0.5, 0.3)                       # the ring cracks
    put(load('explosion_klein_13.wav'), tb, 0.55); put(load('glas_21.wav'), tb + 0.01, 0.5); put(load('bass_drop_04.wav'), tb, 0.45)
    put(load('schwer_truemmer_04.wav'), tb - 0.1, 0.32); put(load('pops_mehrere_03.wav'), tb + 0.3, 0.25)
    put(load('magie_bauen_01.wav'), trb + 0.15, 0.3)                                                               # it builds itself again
    w = load('luft_lang_02.wav')[::-1].copy(); put(w, tend - 0.25 - len(w) / sr, 0.28)
    put(load('kalimba_hoch_02.wav'), tend - 0.25, 0.42)                                                            # ... and the first ball
    st = np.stack([mixL, mixR], 1); st = np.tanh(st * 1.4) / np.tanh(1.4); st *= 0.92 / (np.abs(st).max() + 1e-9)
    import wave
    with wave.open(out_wav, 'wb') as w_: w_.setnchannels(2); w_.setsampwidth(2); w_.setframerate(sr); w_.writeframes((st * 32767).astype(np.int16).tobytes())


def make(lv, wd, out, parts=2):
    from multiprocessing import Pool
    meta = simulate(lv, wd)
    tend_sim = meta['frames'] / FPS; trb = meta['tb'] + 1.0; tend = max(meta['tb'] + 2.5, tend_sim + 0.3)     # rebuild while the last balls fall
    plan = dict(meta=meta, trb=trb, tend=tend, nf=int(round(tend * FPS)))
    with Pool(parts) as pool: pool.map(render_part, [(lv, wd, k, parts, plan) for k in range(parts)])
    open(os.path.join(wd, 'parts.txt'), 'w').write(''.join(f"file 'part{k}.mp4'\n" for k in range(parts)))
    mix(meta, plan, os.path.join(wd, 'sfx.wav'), lv)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', os.path.join(wd, 'parts.txt'), '-i', os.path.join(wd, 'sfx.wav'),
                    '-vf', "tmix=frames=2:weights='1 1',fps=30,format=yuv420p,setsar=1", '-c:v', 'libx264', '-preset', 'slow', '-crf', '17',
                    '-maxrate', '8M', '-bufsize', '16M', '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart', out], check=True)
    return dict(tfull=meta['tfull'], tb=meta['tb'], tend=tend, nmax=lv['NMAX'])


if __name__ == '__main__':
    wd = sys.argv[1] if len(sys.argv) > 1 else '/tmp/mill'; out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(wd, 'mill.mp4')
    print(make(level_mill(), wd, out))
