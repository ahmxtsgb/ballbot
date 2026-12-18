#!/usr/bin/env python3
"""COUNTRY BATTLE (triangletho): two country balls with real flags race down a neon arena (white neon on black).
Every "x2" orb doubles a country's POWER - the stronger country at the finish wins. No money.
Same physics, course and sounds as battle.py; new look: neon walls with bloom, glossy flag balls, flag-colour trails.
Rendered natively at 30 fps (what TikTok plays) with a smooth camera.
Flags: flag-icons (MIT, see flags/LICENSE-flag-icons.txt), rendered from SVG to 512 px.
   python country.py OUT.mp4 [--seed N] [--match I] [--song SONG]"""
import os, math, json, random, argparse, subprocess, colorsys
import numpy as np, cairocffi as cairo
from PIL import Image, ImageFilter
import battle as B

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, FPS = 1080, 1920, 30
DATA = json.load(open(os.path.join(HERE, 'countries.json')))
BG = (0.03, 0.03, 0.04)
GOLD = (1.0, 0.84, 0.32)
LEFT, RIGHT = B.LEFT, B.RIGHT


def power(k): return 2 ** k


def flag_surface(code, size=512):
    im = Image.open(os.path.join(HERE, 'flags', code + '.png')).convert('RGBA')
    if im.size != (size, size): im = im.resize((size, size), Image.LANCZOS)
    a = np.asarray(im).astype(np.float32); a[..., :3] *= a[..., 3:] / 255.0
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    np.ndarray((size, size, 4), np.uint8, s.get_data(), strides=(s.get_stride(), 4, 1))[:] = np.ascontiguousarray(a[..., [2, 1, 0, 3]].astype(np.uint8))
    s.mark_dirty(); return s


def neon(c):
    """flag colour -> bright neon version (dark navy etc. would vanish on black)"""
    h, s, v = colorsys.rgb_to_hsv(*c)
    return colorsys.hsv_to_rgb(h, min(s, 0.85), max(v, 0.92)) if s > 0.15 else (1.0, 1.0, 1.0)


def accents(ca, cb):
    A = [tuple(x) for x in DATA['countries'][ca]['acc']]; Bc = [tuple(x) for x in DATA['countries'][cb]['acc']]
    hue = lambda c: colorsys.rgb_to_hsv(*c)[0] * 360
    dist = lambda c1, c2: min(abs(hue(c1) - hue(c2)) % 360, 360 - abs(hue(c1) - hue(c2)) % 360)
    a = A[0]; b = next((c for c in Bc if dist(c, a) > 45), None)
    if b is None:
        a2 = next((c for c in A[1:] if dist(c, Bc[0]) > 45), None)
        a, b = (a2, Bc[0]) if a2 else (a, (1.0, 1.0, 1.0))
    return neon(a), neon(b)


def flag_ball(ctx, F, x, y, r, rot, acc, alpha=1.0):
    """real flag clipped into a circle + glossy highlight + shading + neon rim"""
    size = F.get_width()
    ctx.save(); ctx.translate(x, y); ctx.rotate(rot); ctx.new_path(); ctx.arc(0, 0, r, 0, 2 * math.pi); ctx.clip()
    sc = 2 * r / size; ctx.scale(sc, sc); ctx.set_source_surface(F, -size / 2, -size / 2); ctx.get_source().set_filter(cairo.FILTER_GOOD)
    ctx.paint_with_alpha(alpha); ctx.restore()
    g = cairo.RadialGradient(x + r * 0.25, y + r * 0.35, r * 0.2, x, y, r * 1.02)
    g.add_color_stop_rgba(0, 0, 0, 0, 0); g.add_color_stop_rgba(1, 0, 0, 0, 0.42 * alpha)
    ctx.new_path(); ctx.arc(x, y, r, 0, 2 * math.pi); ctx.set_source(g); ctx.fill()
    g = cairo.RadialGradient(x - r * 0.38, y - r * 0.42, r * 0.04, x - r * 0.25, y - r * 0.3, r * 0.9)
    g.add_color_stop_rgba(0, 1, 1, 1, 0.62 * alpha); g.add_color_stop_rgba(0.3, 1, 1, 1, 0.16 * alpha); g.add_color_stop_rgba(1, 1, 1, 1, 0)
    ctx.new_path(); ctx.arc(x, y, r, 0, 2 * math.pi); ctx.set_source(g); ctx.fill()
    lw = max(3.0, r * 0.09)
    ctx.new_path(); ctx.arc(x, y, r, 0, 2 * math.pi); ctx.set_line_width(lw); ctx.set_source_rgba(*acc, alpha); ctx.stroke()
    ctx.new_path(); ctx.arc(x, y, r - lw * 0.5 - 1, 0, 2 * math.pi); ctx.set_line_width(1.5); ctx.set_source_rgba(1, 1, 1, 0.55 * alpha); ctx.stroke()


def text_c(ctx, s, x, y, size, rgba, fam='Anton', outline=0):
    return B.text_c(ctx, s, x, y, size, rgba, fam=fam, outline=outline)


def fit(ctx, s, maxw, fs, fam='Anton', bold=False):
    ctx.select_font_face(fam, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL); ctx.set_font_size(fs)
    while ctx.text_extents(s)[4] > maxw and fs > 20: fs -= 2; ctx.set_font_size(fs)
    return fs


def render(sim, dur, audio, out, mu):
    frames = sim['frames']; coins = sim['coins']; taken = sim['taken']
    cev = [e for e in sim['events'] if e[0] == 'coin']; hev = [e for e in sim['events'] if e[0] == 'hit']
    FL = (flag_surface(mu['ca']), flag_surface(mu['cb'])); ACC = accents(mu['ca'], mu['cb']); NAME = (mu['a'], mu['b'])
    rng = np.random.default_rng(7); sparks = []
    for e in hev:
        for j in range(int(6 + 10 * e[5])):
            a = rng.uniform(0, 2 * math.pi); v = rng.uniform(200, 700) * (0.5 + e[5])
            sparks.append((e[1], e[3], e[4], math.cos(a) * v, math.sin(a) * v - 200, e[2]))
    sparks = np.array(sparks) if sparks else np.zeros((0, 6))
    conf = [(rng.uniform(0, W), rng.uniform(-300, 0), rng.uniform(-200, 200), rng.uniform(300, 700), rng.uniform(0, 6.3), int(rng.integers(0, 3))) for _ in range(170)]
    ff = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgra', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                           '-i', audio, '-vf', 'setsar=1', '-c:v', 'libx264', '-preset', 'slow', '-crf', '16', '-tune', 'animation', '-pix_fmt', 'yuv420p',
                           '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart', out], stdin=subprocess.PIPE)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); ctx = cairo.Context(surf)
    buf = np.ndarray((H, W, 4), np.uint8, surf.get_data())
    vy, vx = np.mgrid[0:H, 0:W]; vig = np.clip(1.0 - (((vx - W / 2) / W) ** 2 + ((vy - H * 0.5) / H) ** 2) * 1.4, 0, 1)
    base = np.zeros((H, W, 4), np.uint8); base[..., :3] = (np.array([BG[2], BG[1], BG[0]]) * 255 * (0.6 + 0.4 * vig[..., None])).astype(np.uint8); base[..., 3] = 255
    cam = None; nf = len(frames)
    for fi in range(int(dur * FPS)):
        t = fi / FPS; f60 = min(nf - 1, int(round(t * 60))); st = frames[f60]
        ys = [b[1] for b in st]; target = max(sum(ys) / 2 - 1120, max(ys) - 1430)
        cam = target if cam is None else cam + (target - cam) * 0.2256         # same smoothing as 0.12 per frame at 60 fps
        cam = max(cam, -260)
        shake = sum(e[5] * 6 * math.exp(-(t - e[1]) * 14) for e in hev if 0 <= t - e[1] < 0.3)
        buf[:] = base; surf.mark_dirty()
        ctx.save(); ctx.translate(shake * math.sin(t * 93), -cam + shake * math.cos(t * 71))
        ctx.set_source_rgba(1, 1, 1, 0.04); ctx.set_line_width(2)                      # faint grid
        for gy in range(int(cam // 120) * 120, int(cam + H) + 120, 120): ctx.move_to(LEFT, gy); ctx.line_to(RIGHT, gy)
        ctx.stroke()
        ctx.set_line_cap(cairo.LINE_CAP_ROUND); ctx.set_source_rgba(1, 1, 1, 0.95); ctx.set_line_width(14)   # neon walls + ramps
        ctx.move_to(LEFT, cam - 50); ctx.line_to(LEFT, cam + H + 50); ctx.move_to(RIGHT, cam - 50); ctx.line_to(RIGHT, cam + H + 50)
        for a, b in sim['ramps']:
            if max(a[1], b[1]) < cam - 50 or min(a[1], b[1]) > cam + H + 50: continue
            ctx.move_to(*a); ctx.line_to(*b)
        ctx.stroke()
        for p in sim['pegs']:
            if not cam - 60 < p[1] < cam + H + 60: continue
            hit = [e for e in hev if 0 <= t - e[1] < 0.5 and (e[3] - p[0]) ** 2 + (e[4] - p[1]) ** 2 < 120 ** 2]
            fl = max([math.exp(-(t - e[1]) * 8) for e in hit] or [0])
            ctx.new_path(); ctx.arc(p[0], p[1], 18 + 7 * fl, 0, 2 * math.pi); ctx.set_source_rgba(1, 1, 1, 0.95); ctx.fill()
            if fl > 0.05:
                ctx.new_path(); ctx.arc(p[0], p[1], 36 + 40 * (1 - fl), 0, 2 * math.pi); ctx.set_line_width(5)
                ctx.set_source_rgba(*ACC[int(hit[-1][2])], fl); ctx.stroke()
        for bp in sim['bumps']:
            if not cam - 60 < bp[1] < cam + H + 60: continue
            ctx.new_path(); ctx.arc(bp[0], bp[1], 15, 0, 2 * math.pi); ctx.set_source_rgba(*GOLD, 0.95); ctx.fill()
        fy = sim['finish']                                                             # finish line
        for i in range(24):
            for j in range(2):
                ctx.rectangle(LEFT + i * (RIGHT - LEFT) / 24, fy + j * 22, (RIGHT - LEFT) / 24, 22)
                ctx.set_source_rgba(*((1, 1, 1, 0.92) if (i + j) % 2 == 0 else (0, 0, 0, 0.92))); ctx.fill()
        for ci, c in enumerate(coins):                                                 # x2 orbs
            tk = taken[ci]
            if tk and t >= tk[1]:
                ag = t - tk[1]
                if ag < 0.6:
                    f = ag / 0.6; col = ACC[tk[0]]
                    ctx.new_path(); ctx.arc(c[0], c[1], 34 + 90 * f ** 0.6, 0, 2 * math.pi); ctx.set_line_width(9 * (1 - f) + 1)
                    ctx.set_source_rgba(*col, 0.9 * (1 - f)); ctx.stroke()
                    text_c(ctx, 'x2', c[0], c[1] - 40 - 120 * f, 60, (*GOLD, 1 - f), outline=8)
                continue
            if not cam - 80 < c[1] < cam + H + 80: continue
            bob = 4 * math.sin(t * 5 + ci); pul = 0.5 + 0.5 * math.sin(t * 6 + ci * 1.7)
            ctx.new_path(); ctx.arc(c[0], c[1] + bob, 36, 0, 2 * math.pi); ctx.set_source_rgba(0.06, 0.05, 0.02, 0.9); ctx.fill_preserve()
            ctx.set_line_width(5 + 2 * pul); ctx.set_source_rgba(*GOLD, 1); ctx.stroke()
            text_c(ctx, 'x2', c[0], c[1] + bob + 14, 38, (*GOLD, 1))
        if len(sparks):                                                                # sparks
            m = (t >= sparks[:, 0]) & (t < sparks[:, 0] + 0.45)
            for (t0, x0, y0, svx, svy, who) in sparks[m]:
                ag = t - t0; life = 1 - ag / 0.45; x = x0 + svx * ag; y = y0 + svy * ag + 900 * ag * ag
                ctx.new_path(); ctx.move_to(x, y); ctx.line_to(x - svx * 0.03, y - (svy + 1800 * ag) * 0.03); ctx.set_line_width(4 * life + 1)
                ctx.set_source_rgba(*ACC[int(who)], life); ctx.stroke()
        for i in range(2):                                                             # trails in flag colours
            pts = [frames[max(0, f60 - j * 2)][i] for j in range(16)]
            for j in range(len(pts) - 1):
                f = 1 - j / 16; ctx.new_path(); ctx.move_to(pts[j][0], pts[j][1]); ctx.line_to(pts[j + 1][0], pts[j + 1][1])
                ctx.set_line_width(pts[j][4] * 1.5 * f); ctx.set_source_rgba(*ACC[i], 0.30 * f); ctx.stroke()
        for i, (x, y, a, k, r) in enumerate(st):                                       # flag balls
            last = [e[1] for e in cev if e[2] == i and e[1] <= t]
            pop = 1 + (0.35 * math.exp(-(t - last[-1]) * 9) if last else 0)
            g = cairo.RadialGradient(x, y, r * 0.6, x, y, r * 2.1); g.add_color_stop_rgba(0, *ACC[i], 0.5); g.add_color_stop_rgba(1, *ACC[i], 0)
            ctx.set_source(g); ctx.new_path(); ctx.arc(x, y, r * 2.1, 0, 2 * math.pi); ctx.fill()
            flag_ball(ctx, FL[i], x, y, r * pop * 1.06, a * 0.35, ACC[i])
            text_c(ctx, NAME[i], x, y - r * pop - 24, 46, (1, 1, 1, 1), outline=10)
        ctx.restore()
        # ---- HUD (TikTok safe area, no shake)
        text_c(ctx, 'WHO WINS?', W / 2, 300, 100, (1, 1, 1, 1), outline=12)
        ks = [b[3] for b in st]
        for i in range(2):
            x0 = 60 + i * 500; col = ACC[i]; k = ks[i]; leading = ks[i] > ks[1 - i]
            last = [e[1] for e in cev if e[2] == i and e[1] <= t]; pop = 1 + (0.2 * math.exp(-(t - last[-1]) * 8) if last else 0)
            B.rrect(ctx, x0, 345, 460, 300, 40); ctx.set_source_rgba(0.05, 0.05, 0.06, 0.94); ctx.fill_preserve()
            ctx.set_source_rgba(*col, 0.16 if leading else 0.07); ctx.fill_preserve()
            ctx.set_line_width(6 if leading else 3); ctx.set_source_rgba(*col, 1 if leading else 0.6); ctx.stroke()
            flag_ball(ctx, FL[i], x0 + 82, 430, 52, 0, col)
            fs = fit(ctx, NAME[i], 300, 60); ctx.move_to(x0 + 150, 452); ctx.set_source_rgb(1, 1, 1); ctx.show_text(NAME[i])
            text_c(ctx, 'POWER', x0 + 82, 535, 28, (0.75, 0.75, 0.78, 1), fam='Inter Display')
            ctx.select_font_face('Anton'); ctx.set_font_size(88 * pop); sv = f'{power(k):,}'
            ctx.move_to(x0 + 150, 600); ctx.set_source_rgb(*col); ctx.show_text(sv)
            if leading:
                B.rrect(ctx, x0 + 300, 326, 140, 44, 22); ctx.set_source_rgb(*col); ctx.fill()
                ctx.select_font_face('Inter Display', cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); ctx.set_font_size(24)
                e_ = ctx.text_extents('LEADING'); ctx.move_to(x0 + 370 - e_[4] / 2, 357); ctx.set_source_rgb(0.04, 0.04, 0.05); ctx.show_text('LEADING')
        text_c(ctx, 'VS', W / 2, 512, 56, (1, 1, 1, 0.95), outline=8)
        te = sim['end'] + 0.3                                                          # ---- result
        if t >= te:
            ag = t - te; w = sim['winner']; col = ACC[w]
            ctx.set_source_rgba(0, 0, 0, min(0.62, ag * 1.6)); ctx.rectangle(0, 0, W, H); ctx.fill()
            cc = (ACC[0], ACC[1], (1.0, 1.0, 1.0))
            for (x0, y0, cvx, cvy, ph, ci) in conf:
                x = x0 + cvx * ag + 30 * math.sin(ag * 4 + ph); y = 300 + y0 + cvy * ag
                ctx.save(); ctx.translate(x, y); ctx.rotate(ph + ag * 6); ctx.rectangle(-9, -5, 18, 10); ctx.set_source_rgb(*cc[ci]); ctx.fill(); ctx.restore()
            pop = 1 + 0.3 * math.exp(-ag * 6)
            g = cairo.RadialGradient(W / 2, 1160, 60, W / 2, 1160, 330 * pop); g.add_color_stop_rgba(0, *col, 0.55); g.add_color_stop_rgba(1, *col, 0)
            ctx.set_source(g); ctx.new_path(); ctx.arc(W / 2, 1160, 330 * pop, 0, 2 * math.pi); ctx.fill()
            flag_ball(ctx, FL[w], W / 2, 1160, 165 * pop, 0.0, col)
            fs = fit(ctx, f'{NAME[w]} WINS!', W - 80, int(150 * pop))
            text_c(ctx, f'{NAME[w]} WINS!', W / 2, 930, fs, (*col, 1), outline=14)
            text_c(ctx, f'POWER {power(ks[w]):,}', W / 2, 1440, 76, (1, 1, 1, 1), outline=10)
        surf.flush()                                                                   # neon bloom (quarter size, added on top)
        small = Image.frombuffer('RGBX', (W, H), buf, 'raw', 'BGRX', 0, 1).resize((W // 4, H // 4), Image.BOX).filter(ImageFilter.GaussianBlur(5))
        gdat = bytearray(small.tobytes('raw', 'BGRX')); gs = cairo.ImageSurface.create_for_data(gdat, cairo.FORMAT_RGB24, W // 4, H // 4, W)
        ctx.save(); ctx.scale(4, 4); ctx.set_source_surface(gs, 0, 0); ctx.get_source().set_filter(cairo.FILTER_BILINEAR)
        ctx.set_operator(cairo.OPERATOR_ADD); ctx.paint_with_alpha(0.55); ctx.restore(); surf.flush()
        ff.stdin.write(bytes(surf.get_data()))
    ff.stdin.close(); ff.wait()


def make(out, seed=0, tries=80, mu=None, song=None):
    best = None
    for k in range(tries):
        s = seed * 1000 + k; sim = B.simulate(s)
        if sim['end'] is None or not (17 <= sim['end'] <= 28): continue
        score = 2 * min(sim['changes'], 4) - abs(sim['ks'][0] - sim['ks'][1]) * 0.8 + (1 if sim['ks'][0] != sim['ks'][1] else -3) - abs(sim['end'] - 25) * 0.2
        if best is None or score > best[0]: best = (score, sim, s)
    if best is None: raise RuntimeError('kein gutes Rennen gefunden')
    sim = best[1]; L = sim['end'] + 3.6
    tmp = out[:-4] + '_a.wav'; B.mix(L, sim, tmp, song); render(sim, L, tmp, out, mu); os.remove(tmp)
    return dict(seed=best[2], end=round(sim['end'], 1), ks=sim['ks'], changes=sim['changes'], winner=(mu['a'], mu['b'])[sim['winner']])


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('out'); ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--match', type=int, default=None); ap.add_argument('--song'); a = ap.parse_args()
    M = DATA['matchups']; mu = M[a.match if a.match is not None else random.Random(a.seed).randrange(len(M))]
    if random.Random(a.seed + 7).random() < 0.5: mu = dict(a=mu['b'], ca=mu['cb'], b=mu['a'], cb=mu['ca'])   # random side
    print(mu['a'], 'vs', mu['b'], make(a.out, a.seed, mu=mu, song=a.song))
