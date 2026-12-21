#!/usr/bin/env python3
# Neon-WHITE looks (one skin, three completely different styles, picked by cfg 'nw_style'):
#   halo   - calm & elegant: thin white neon rings, glowing halo core, floating dust, long soft comet, soft light waves
#   glitch - stress: dashed vibrating rings, scanlines, hard shake on kicks, RGB split + torn slices on drops, strobe, dial core
#   dots   - techy: rings made of glowing dots, dot-grid floor, rotating hexagon around the core, laser spokes on drops
#   sonar  - calm deep-sea sonar: a sweep beam turns once per bar and lights the rings up (afterglow), pings from the ball on accents,
#            sonar scope in the core with the depth in metres, bubbles instead of sparks, rising bubbles at the end. No shake, no strobe.
# Same physics + timeline as render30 (imported, the solver runs on import).
import os, sys, math, subprocess
import numpy as np, cv2, cairocffi as cairo
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import render30 as R

W, H, FPS, CX, CY = R.W, R.H, R.FPS, R.CX, R.CY
TAU = 2 * math.pi
STYLE = R.CFG.get('nw_style', 'halo')
WHITE = (1.0, 1.0, 1.0)
ACC = {'halo': (0.78, 0.90, 1.0), 'glitch': (1.0, 0.22, 0.30), 'dots': (0.55, 0.88, 1.0), 'vinyl': (0.92, 0.92, 1.0), 'sonar': (0.55, 1.0, 0.92)}[STYLE]      # the only (tiny) accent
def lerp(a, b, x): return tuple(a[i] + (b[i] - a[i]) * x for i in range(3))
NWV = R.CFG.get('nw_var', {}); ACC = tuple(NWV.get('acc', ACC))                       # per-song variant
BPM = max(80.0, min(160.0, float(NWV.get('bpm', 110.0)))); SWEEP_W = TAU * BPM / 60.0 / 4.0     # sonar: one turn per bar
def SW(t): return SWEEP_W * t - math.pi / 2
GLOW = lerp(WHITE, ACC, 0.55); POLY = int(NWV.get('poly', 6)); LASERS = int(NWV.get('lasers', 16)); LABEL = tuple(NWV.get('label', (0.09, 0.09, 0.10)))


# ---------------- static layers ----------------
_r = np.random.default_rng(11)
xx_, yy_ = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
d2 = ((xx_ - CX) / 800.0) ** 2 + ((yy_ - CY) / 1300.0) ** 2; vig = np.clip(1.15 - 0.55 * d2, 0.35, 1.0)
if STYLE == 'halo':                                      # black with a very faint cold glow in the middle
    g = 3 + 16 * np.exp(-(((xx_ - CX) / 520.0) ** 2 + ((yy_ - CY) / 700.0) ** 2))
    BG = np.stack([g * 1.15, g * 1.05, g * 0.95], 2)
elif STYLE == 'vinyl':                                   # dark record shine in the middle
    g = 4 + 22 * np.exp(-(((xx_ - CX) / 650.0) ** 2 + ((yy_ - CY) / 650.0) ** 2)); BG = np.stack([g, g, g * 1.02], 2)
elif STYLE == 'sonar':                                   # deep black with a faint aqua glow + very faint radial scope lines
    g = 3 + 15 * np.exp(-(((xx_ - CX) / 620.0) ** 2 + ((yy_ - CY) / 820.0) ** 2)); BG = np.stack([g * 1.10, g * 1.04, g * 0.78], 2)
    for j in range(8):
        an = j * math.pi / 8; cv2.line(BG, (int(CX - 2200 * math.cos(an)), int(CY - 2200 * math.sin(an))), (int(CX + 2200 * math.cos(an)), int(CY + 2200 * math.sin(an))), (9, 8, 6), 1, cv2.LINE_AA)
elif STYLE == 'glitch':                                  # black + scanlines
    BG = np.full((H, W, 3), 4.0, np.float32); BG[::4] += 9
else:                                                    # black + dot grid
    BG = np.full((H, W, 3), 3.0, np.float32)
    for y in range(30, H, 60):
        for x in range(30, W, 60): cv2.circle(BG, (x, y), 2, (34, 32, 30), -1, lineType=cv2.LINE_AA)
BG = np.clip(BG * vig[:, :, None], 0, 255).astype(np.uint8)
del xx_, yy_, d2
DUST = [(_r.uniform(0, TAU), _r.uniform(0, 1), _r.uniform(0.04, 0.12), _r.uniform(1.2, 3.0), _r.uniform(0.25, 0.7)) for _ in range(170)]
STREAK_T = [s[0] for s in R.STREAKS]; DROP_T = list(R.OUT_STARTS)
ACC_T = np.array(sorted(R.ACC)) if len(R.ACC) else np.array([-9.0])


def font_face(ctx, fam, size, bold=False):
    ctx.select_font_face(fam, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL); ctx.set_font_size(size)


def text_c(ctx, s, x, y, fam, size, rgba, spacing=0.0, bold=False, outline=0):
    font_face(ctx, fam, size, bold)
    if spacing:
        ws = [ctx.text_extents(ch)[4] for ch in s]; tot = sum(ws) + spacing * (len(s) - 1); cx_ = x - tot / 2
        ctx.set_source_rgba(*rgba)
        for ch, w_ in zip(s, ws): ctx.move_to(cx_, y); ctx.show_text(ch); cx_ += w_ + spacing
        return
    e = ctx.text_extents(s); ctx.move_to(x - e[2] / 2 - e[0], y)
    if outline:
        ctx.text_path(s); ctx.set_line_join(cairo.LINE_JOIN_ROUND); ctx.set_line_width(outline); ctx.set_source_rgba(0, 0, 0, rgba[3] * 0.9)
        ctx.stroke_preserve(); ctx.set_source_rgba(*rgba); ctx.fill(); return
    ctx.set_source_rgba(*rgba); ctx.show_text(s)


def hexagon(ctx, cx, cy, r, rot, n=None):
    n = n or POLY; ctx.new_path()
    for i in range(n + 1):
        a = rot + i * TAU / n; (ctx.move_to if i == 0 else ctx.line_to)(cx + r * math.cos(a), cy + r * math.sin(a))


SEG = {'0': 'abcdef', '1': 'bc', '2': 'abged', '3': 'abgcd', '4': 'fgbc', '5': 'afgcd', '6': 'afgedc', '7': 'abc', '8': 'abcdefg', '9': 'abcdfg'}
def seven(ctx, txt, cx, cy, h, col, alpha):
    """7-segment digits (alarm-clock display), unlit segments faintly visible"""
    w = h * 0.52; gap = h * 0.2; x = cx - (len(txt) * w + (len(txt) - 1) * gap) / 2; y0 = cy - h / 2; lw = h * 0.11; ins = lw * 0.9
    ctx.set_line_cap(cairo.LINE_CAP_ROUND); ctx.set_line_width(lw)
    for ch in txt:
        P_ = {'a': ((x + ins, y0), (x + w - ins, y0)), 'b': ((x + w, y0 + ins), (x + w, y0 + h / 2 - ins)), 'c': ((x + w, y0 + h / 2 + ins), (x + w, y0 + h - ins)),
              'd': ((x + ins, y0 + h), (x + w - ins, y0 + h)), 'e': ((x, y0 + h / 2 + ins), (x, y0 + h - ins)), 'f': ((x, y0 + ins), (x, y0 + h / 2 - ins)),
              'g': ((x + ins, y0 + h / 2), (x + w - ins, y0 + h / 2))}
        for sg, (p, q) in P_.items():
            ctx.new_path(); ctx.move_to(*p); ctx.line_to(*q); ctx.set_source_rgba(*col, alpha * (1.0 if sg in SEG.get(ch, '') else 0.07)); ctx.stroke()
        x += w + gap


DM = {'0': ['01110', '10001', '10011', '10101', '11001', '10001', '01110'], '1': ['00100', '01100', '00100', '00100', '00100', '00100', '01110'],
      '2': ['01110', '10001', '00001', '00010', '00100', '01000', '11111'], '3': ['11110', '00001', '00001', '01110', '00001', '00001', '11110'],
      '4': ['00010', '00110', '01010', '10010', '11111', '00010', '00010'], '5': ['11111', '10000', '11110', '00001', '00001', '10001', '01110'],
      '6': ['00110', '01000', '10000', '11110', '10001', '10001', '01110'], '7': ['11111', '00001', '00010', '00100', '01000', '01000', '01000'],
      '8': ['01110', '10001', '10001', '01110', '10001', '10001', '01110'], '9': ['01110', '10001', '10001', '01111', '00001', '00010', '01100']}
def dotmatrix(ctx, txt, cx, cy, h):
    """LED dot-matrix digits (5x7 dots each)"""
    c = h / 7; dw = 5 * c; gap = c * 1.2; x0 = cx - (len(txt) * dw + (len(txt) - 1) * gap) / 2; y0 = cy - h / 2
    for ch in txt:
        for ry, row in enumerate(DM.get(ch, DM['0'])):
            for rx, bit in enumerate(row):
                ctx.new_path(); ctx.arc(x0 + (rx + 0.5) * c, y0 + (ry + 0.5) * c, c * (0.36 if bit == '1' else 0.24), 0, TAU)
                ctx.set_source_rgba(*((1, 1, 1) if bit == '1' else ACC), 1.0 if bit == '1' else 0.16); ctx.fill()
        x0 += dw + gap


def frame(t):
    fi = int(round(t * FPS))
    k_, a_, b_ = R.phase_at(t); oa = R.out_amount(t); R.CUR_T[0] = t
    ke = R.kick_env(t); be = R.bass_env(t); le = R.loud_env(t)
    tp = R.tphys(t); dp = R.drop_env(t)
    u = R.cam_u(tp); esc = min(1.0, R.absorb_rate(tp) / 25.0)
    pf = lambda tt, oa_: 1 + R.CFG['punch'] * ((0.035 if oa_ > 0.5 else 0.012) * R.kick_env(tt) + 0.07 * R.drop_env(tt))
    punch = pf(t, oa); sc = R.RS * R.Q ** (-u) * punch; rc = R.RS * punch
    def scale_at(tt): return R.RS * R.Q ** (-R.cam_u(tt)) * pf(tt, R.out_amount(tt))
    sx, sy = R.shake(t); jr = np.random.default_rng(fi * 7 + 3)
    if STYLE in ('halo', 'vinyl', 'sonar'): k__ = {'halo': 0.35, 'vinyl': 0.5, 'sonar': 0.3}[STYLE]; sx, sy = sx * k__, sy * k__   # calm
    elif STYLE == 'glitch':                                                                # stress: jitter on every kick and drop
        amp = 9 * ke + 26 * dp; sx += amp * jr.uniform(-1, 1); sy += amp * jr.uniform(-1, 1)
    cx, cy = CX + sx, CY + sy
    SHEEN = t * NWV.get('sheen', 0.7) + 2.5 * dp                                                             # vinyl light reflex angle
    def S_(gx, gy, s=None): s = sc if s is None else s; return cx + gx * s, cy + gy * s
    ai = np.searchsorted(ACC_T, t) - 1; acc_age = t - ACC_T[ai] if ai >= 0 else 9.0
    SWT = SW(t); BOOST = max([0.8 * math.exp(-(t - d) / 0.6) for d in DROP_T if 0 <= t - d < 3] or [0.0])        # sonar

    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    buf = np.ndarray((H, W, 4), np.uint8, surf.get_data()); buf[:, :, :3] = BG; buf[:, :, 3] = 255; surf.mark_dirty()
    ctx = cairo.Context(surf); end_age = t - R.E_T if k_ == 'end' else -1.0

    if STYLE == 'halo' and NWV.get('dust', True):                                           # floating dust drifting outwards
        for (an, r0, v, sz, al) in DUST:
            f = (r0 + v * t) % 1.0; rr_ = 120 + 1150 * f ** 1.3
            ctx.new_path(); ctx.arc(cx + rr_ * math.cos(an + 0.05 * t), cy + rr_ * math.sin(an + 0.05 * t), sz, 0, TAU)
            ctx.set_source_rgba(*GLOW, al * min(1.0, f * 6) * (1 - f) * (0.6 + 0.6 * be)); ctx.fill()

    # ---- core ----
    shrink = max(0.0, 1.0 - end_age / 0.45) if end_age >= 0 else 1.0
    rcore = rc * shrink; cur = 0
    for (s0, L_, ts_) in R.STREAKS:
        p0 = R.tphys(s0)
        if p0 <= tp <= ts_: cur = int(max(0.0, R.cam_u(tp) - R.cam_u(p0)))
    if rcore > 2:
        fl = 0.55 + 0.6 * esc + 0.35 * be + 0.4 * dp
        ctx.new_path(); ctx.arc(cx, cy, rcore, 0, TAU); ctx.set_source_rgb(0.01, 0.01, 0.015); ctx.fill()
        if STYLE == 'halo':
            g = cairo.RadialGradient(cx, cy, rcore * 0.98, cx, cy, rcore * 1.55); g.add_color_stop_rgba(0, *GLOW, min(1, 0.32 * fl)); g.add_color_stop_rgba(1, *GLOW, 0)
            ctx.new_path(); ctx.arc(cx, cy, rcore * 1.55, 0, TAU); ctx.arc_negative(cx, cy, rcore, TAU, 0); ctx.set_source(g); ctx.fill()
            ctx.new_path(); ctx.arc(cx, cy, rcore, 0, TAU); ctx.set_line_width(5 + 4 * be); ctx.set_source_rgba(1, 1, 1, min(1, 0.7 * fl)); ctx.stroke()
        elif STYLE == 'glitch':
            for j in range(72):                                                              # warning dial
                an = j * TAU / 72 + t * 0.6; L0 = 26 if j % 6 == 0 else 12
                ctx.new_path(); ctx.move_to(cx + (rcore - 8) * math.cos(an), cy + (rcore - 8) * math.sin(an))
                ctx.line_to(cx + (rcore - 8 - L0) * math.cos(an), cy + (rcore - 8 - L0) * math.sin(an))
                ctx.set_line_width(3 if j % 6 == 0 else 2); ctx.set_source_rgba(1, 1, 1, 0.55 + 0.4 * ke); ctx.stroke()
            for off, col in ((4 + 10 * dp, ACC), (0, WHITE)):
                ctx.new_path(); ctx.arc(cx + off, cy, rcore, 0, TAU); ctx.set_line_width(6); ctx.set_source_rgba(*col, min(1, 0.85 * fl)); ctx.stroke()
        elif STYLE == 'vinyl':                                                               # white record label
            g = cairo.RadialGradient(cx - rcore * 0.3, cy - rcore * 0.3, rcore * 0.1, cx, cy, rcore)              # dark grey / black label
            g.add_color_stop_rgb(0, *[min(1, c + 0.08) for c in LABEL]); g.add_color_stop_rgb(1, *LABEL)
            ctx.new_path(); ctx.arc(cx, cy, rcore, 0, TAU); ctx.set_source(g); ctx.fill()
            for rr_, lw_ in ((0.93, 2.0), (0.88, 1.2)):
                ctx.new_path(); ctx.arc(cx, cy, rcore * rr_, 0, TAU); ctx.set_line_width(lw_); ctx.set_source_rgba(1, 1, 1, 0.16); ctx.stroke()
            ctx.new_path(); ctx.arc(cx, cy, rcore + 4, 0, TAU); ctx.set_line_width(5); ctx.set_source_rgba(1, 1, 1, min(1, 0.6 * fl)); ctx.stroke()
        elif STYLE == 'sonar':                                                               # sonar scope: range rings, crosshair, sweep
            for rr_ in (0.36, 0.68):
                ctx.new_path(); ctx.arc(cx, cy, rcore * rr_, 0, TAU); ctx.set_line_width(1.5); ctx.set_source_rgba(*ACC, 0.10); ctx.stroke()
            for an in (0.0, math.pi / 2):
                ctx.new_path(); ctx.move_to(cx - rcore * 0.92 * math.cos(an), cy - rcore * 0.92 * math.sin(an)); ctx.line_to(cx + rcore * 0.92 * math.cos(an), cy + rcore * 0.92 * math.sin(an))
                ctx.set_line_width(1); ctx.set_source_rgba(*ACC, 0.07); ctx.stroke()
            for i in range(14):
                a_hi = SWT - i * 0.05; ctx.new_path(); ctx.move_to(cx, cy); ctx.arc(cx, cy, rcore, a_hi - 0.05, a_hi); ctx.close_path()
                ctx.set_source_rgba(*ACC, 0.10 * (1 - i / 14) ** 2); ctx.fill()
            ctx.new_path(); ctx.arc(cx, cy, rcore, 0, TAU); ctx.set_line_width(3 + 3 * be); ctx.set_source_rgba(1, 1, 1, min(1, 0.75 * fl)); ctx.stroke()
        else:
            ctx.set_line_cap(cairo.LINE_CAP_ROUND); ctx.set_dash([0.01, 16], t * 30)
            ctx.new_path(); ctx.arc(cx, cy, rcore, 0, TAU); ctx.set_line_width(9); ctx.set_source_rgba(1, 1, 1, min(1, 0.85 * fl)); ctx.stroke(); ctx.set_dash([], 0)
            hexagon(ctx, cx, cy, rcore * 1.16, t * 0.35); ctx.set_line_width(3); ctx.set_source_rgba(*ACC, 0.55 + 0.3 * be); ctx.stroke()
            hexagon(ctx, cx, cy, rcore * 1.24, -t * 0.22 + 0.3); ctx.set_line_width(2); ctx.set_source_rgba(1, 1, 1, 0.35); ctx.stroke()
    surf.flush(); base2 = buf[:, :, :3].copy()
    if STYLE == 'sonar' and k_ != 'end':                                                      # sonar sweep: soft wedge + leading edge
        r_in = max(rcore, 1.0); scol = lerp(WHITE, ACC, 0.6)
        for i in range(30):
            a_hi = SWT - i * 0.03; ctx.new_path(); ctx.arc(cx, cy, 1500, a_hi - 0.03, a_hi); ctx.arc_negative(cx, cy, r_in, a_hi, a_hi - 0.03); ctx.close_path()
            ctx.set_source_rgba(*scol, 0.075 * (1 - i / 30) ** 2 * (1 + 0.6 * be)); ctx.fill()
        ctx.new_path(); ctx.move_to(cx + r_in * math.cos(SWT), cy + r_in * math.sin(SWT)); ctx.line_to(cx + 1500 * math.cos(SWT), cy + 1500 * math.sin(SWT))
        ctx.set_line_width(2); ctx.set_source_rgba(*scol, 0.35); ctx.stroke()

    # ---- escapes: waves / laser spokes ----
    for t0 in STREAK_T:
        ag = t - t0
        if 0 <= ag < 0.75:
            big = any(abs(t0 - d) < 0.02 for d in DROP_T); f = ag / 0.75
            if STYLE == 'halo':
                for j, dl in enumerate((0.0, 0.12)):
                    f2 = max(0.0, (ag - dl) / 0.75)
                    if f2 <= 0: continue
                    ctx.new_path(); ctx.arc(cx, cy, rc + (980 if big else 600) * f2 ** 0.6, 0, TAU)
                    ctx.set_line_width((18 if big else 9) * (1 - f2) + 1); ctx.set_source_rgba(1, 1, 1, (0.55 if big else 0.32) * (1 - f2) ** 1.6); ctx.stroke()
            elif STYLE == 'vinyl':
                ctx.new_path(); ctx.arc(cx, cy, rc + (950 if big else 560) * f ** 0.65, 0, TAU)
                ctx.set_line_width((10 if big else 5) * (1 - f) + 1); ctx.set_source_rgba(1, 1, 1, (0.6 if big else 0.35) * (1 - f) ** 1.5); ctx.stroke()
            elif STYLE == 'glitch':
                for off, col in ((-7, ACC), (7, (0.3, 0.9, 1.0)), (0, WHITE)):
                    ctx.new_path(); ctx.arc(cx + off * (1 - f), cy, rc + (900 if big else 540) * f ** 0.5, 0, TAU)
                    ctx.set_line_width((12 if big else 6) * (1 - f) + 1); ctx.set_source_rgba(*col, (0.8 if big else 0.5) * (1 - f) ** 1.3); ctx.stroke()
            elif STYLE == 'sonar':                                                           # sonar ping + echo
                for dl, k2 in ((0.0, 1.0), (0.16, 0.45)):
                    f2 = (ag - dl) / 0.75
                    if f2 <= 0: continue
                    ctx.new_path(); ctx.arc(cx, cy, rc + (950 if big else 580) * f2 ** 0.6, 0, TAU)
                    ctx.set_line_width((10 if big else 5) * (1 - f2) + 1.5); ctx.set_source_rgba(*lerp(WHITE, ACC, 0.35), k2 * (0.6 if big else 0.38) * (1 - f2) ** 1.5); ctx.stroke()
            else:
                ctx.set_line_cap(cairo.LINE_CAP_ROUND); ctx.set_dash([0.01, 22], 0)
                ctx.new_path(); ctx.arc(cx, cy, rc + (900 if big else 520) * f ** 0.6, 0, TAU)
                ctx.set_line_width((14 if big else 8) * (1 - f) + 2); ctx.set_source_rgba(1, 1, 1, (0.85 if big else 0.55) * (1 - f) ** 1.4); ctx.stroke(); ctx.set_dash([], 0)
                if big:
                    for j in range(LASERS):
                        an = j * TAU / LASERS + t0
                        ctx.new_path(); ctx.move_to(cx + rc * math.cos(an), cy + rc * math.sin(an))
                        ctx.line_to(cx + (rc + 1500 * f ** 0.5) * math.cos(an), cy + (rc + 1500 * f ** 0.5) * math.sin(an))
                        ctx.set_line_width(5 * (1 - f) + 1); ctx.set_source_rgba(*ACC, 0.8 * (1 - f)); ctx.stroke()

    # ---- rings (their gaps form the rotating arm) ----
    if k_ != 'end':
        th = R.theta(tp); q0 = max(0, math.ceil(u - 1e-9)); ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        for q in range(q0, R.NR):
            rs = R.RS * R.Q ** (q - u) * punch; d_ = q - q0
            if rs > 1260: break
            g_ = th + R.S[q]; a0 = g_ + R.HALF + R.SPB[q]; a1 = g_ - R.HALF - R.SPA[q] + TAU
            al = 0.85 * min(1.0, (0.12 + 0.88 * math.exp(-d_ / 22.0)) * (0.62 + 0.45 * min(1.2, le)) * (1 + 0.7 * ke * math.exp(-d_ / 9.0)) * (1 + 0.25 * oa))
            wd = min(8.5, max(2.4, 0.0105 * rs)) * (1 + 0.35 * be * math.exp(-d_ / 12.0)) * R.CFG.get('lw', 1.0)
            if STYLE == 'halo':
                col = lerp(WHITE, ACC, min(1.0, d_ / 60.0)); ctx.set_dash([], 0); ctx.set_line_width(wd * 0.55)
                ctx.new_path(); ctx.arc(cx, cy, rs, a0, a1); ctx.set_source_rgba(*col, al * 0.62); ctx.stroke()
                if d_ < 26:
                    for ang in (a0, a1):
                        ctx.new_path(); ctx.arc(cx + rs * math.cos(ang), cy + rs * math.sin(ang), wd * 0.7, 0, TAU); ctx.set_source_rgba(1, 1, 1, al); ctx.fill()
            elif STYLE == 'vinyl':                                               # record grooves with a travelling light reflex
                ctx.set_line_cap(cairo.LINE_CAP_BUTT); ctx.set_dash([], 0); ctx.set_line_width(wd * (0.75 if q % 3 == 0 else 0.42)); span = a1 - a0; nch = 18
                for c_ in range(nch):
                    s0_ = a0 + span * c_ / nch; s1_ = a0 + span * (c_ + 1) / nch; sh = max(0.0, math.cos(2 * ((s0_ + s1_) / 2 - SHEEN))) ** 10
                    ctx.new_path(); ctx.arc(cx, cy, rs, s0_, s1_ + 0.004); ctx.set_source_rgba(*lerp(ACC, WHITE, sh), al * (0.42 + 0.58 * sh)); ctx.stroke()
            elif STYLE == 'glitch':
                jit = 3.5 * ke * jr.uniform(-1, 1) if d_ < 40 else 0.0
                if q % 2:                                                         # every 2nd ring dashed, long dashes (TikTok-safe)
                    dash = max(30.0, TAU * rs / 26.0); ctx.set_line_width(wd * 1.05)
                    ctx.set_dash([dash * 0.7, dash * 0.3], (t * 70) % (dash * 2))
                else: ctx.set_dash([], 0); ctx.set_line_width(wd * 0.6)
                ctx.new_path(); ctx.arc(cx, cy, rs + jit, a0, a1); ctx.set_source_rgba(1, 1, 1, al * (1.0 if q % 2 else 0.7)); ctx.stroke()
            elif STYLE == 'sonar':                                               # rings light up where the sweep just passed (afterglow)
                ctx.set_line_cap(cairo.LINE_CAP_BUTT); ctx.set_dash([], 0); ctx.set_line_width(wd * 0.62); span = a1 - a0; nch = 36 if d_ < 40 else 14
                for c_ in range(nch):
                    s0_ = a0 + span * c_ / nch; s1_ = a0 + span * (c_ + 1) / nch; b = math.exp(-((SWT - (s0_ + s1_) / 2) % TAU) / 1.1)
                    ctx.new_path(); ctx.arc(cx, cy, rs, s0_, s1_ + 0.004); ctx.set_source_rgba(*lerp(ACC, WHITE, b), min(1.0, al * (0.24 + 0.76 * b) * (1 + BOOST))); ctx.stroke()
                if d_ < 26:
                    for ang in (a0, a1):
                        b = math.exp(-((SWT - ang) % TAU) / 1.1)
                        ctx.new_path(); ctx.arc(cx + rs * math.cos(ang), cy + rs * math.sin(ang), wd * 0.55, 0, TAU); ctx.set_source_rgba(1, 1, 1, min(1.0, al * (0.35 + 0.65 * b))); ctx.fill()
                ctx.set_line_cap(cairo.LINE_CAP_ROUND)
            else:
                sp = max(wd * 3.3, TAU * rs / 105.0); ctx.set_dash([0.01, sp], (q * 7.0) % sp); ctx.set_line_width(wd * 1.45)   # fewer, bigger dots: TikTok-safe
                ctx.new_path(); ctx.arc(cx, cy, rs, a0, a1); ctx.set_source_rgba(*lerp(WHITE, ACC, 0.5 if q % 3 == 0 else 0.1), al); ctx.stroke()
        ctx.set_dash([], 0.0)

    # ---- ball ----
    zb = R.BN * R.RS * R.CFG.get('ball_draw', 1.0); ntr = 110 if R.in_hold(tp) else 55
    if STYLE == 'halo': ntr = int(ntr * 1.6)
    elif STYLE == 'sonar': ntr = int(ntr * 1.3)
    if STYLE == 'sonar':                                                                    # sonar pings from the ball on every accent
        i1 = int(np.searchsorted(ACC_T, t))
        for t0 in ACC_T[max(0, i1 - 6):i1]:
            ag = t - t0
            if not (0 <= ag < 0.9): continue
            f = ag / 0.9; px, py = S_(*R.gpos(R.tphys(t0)), scale_at(t0))
            ctx.new_path(); ctx.arc(px, py, zb * 1.5 + 230 * f ** 0.6, 0, TAU); ctx.set_line_width(3 * (1 - f) + 1)
            ctx.set_source_rgba(*lerp(WHITE, ACC, 0.4), 0.45 * (1 - f) ** 1.5); ctx.stroke()
    pts = [S_(*R.gpos(max(0.0, tp - j * 0.0045)), scale_at(max(0.0, tp - j * 0.0045))) for j in range(ntr)]
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    if STYLE == 'dots':
        for j in range(0, ntr, 4):
            f = 1 - j / ntr; ctx.new_path(); ctx.arc(*pts[j], zb * (0.25 + 0.75 * f), 0, TAU); ctx.set_source_rgba(*lerp(ACC, WHITE, f), 0.85 * f); ctx.fill()
    else:
        ghosts = ((-6, ACC), (6, (0.3, 0.9, 1.0)), (0, WHITE)) if STYLE == 'glitch' else ((0, WHITE),)
        for off, col in ghosts:
            for j in range(ntr - 1, 0, -1):
                f = 1 - j / ntr
                ctx.new_path(); ctx.move_to(pts[j][0] + off, pts[j][1]); ctx.line_to(pts[j - 1][0] + off, pts[j - 1][1])
                ctx.set_line_width(2 * zb * (0.15 + 0.85 * f)); ctx.set_source_rgba(*col, (0.8 if off == 0 else 0.35) * f ** (1.2 if STYLE in ('halo', 'sonar') else 1.8)); ctx.stroke()
    bx, by = pts[0]
    ctx.new_path(); ctx.arc(bx, by, zb * (2.6 + 1.4 * be), 0, TAU); ctx.set_source_rgba(1, 1, 1, 0.22); ctx.fill()
    ctx.new_path(); ctx.arc(bx, by, zb, 0, TAU); ctx.set_source_rgb(1, 1, 1); ctx.fill_preserve()
    if STYLE == 'vinyl': ctx.set_line_width(3); ctx.set_source_rgb(0.05, 0.05, 0.06); ctx.stroke()          # visible on the white label too
    ctx.new_path()
    if STYLE == 'dots':
        ctx.new_path(); ctx.arc(bx, by, zb * 2.0, 0, TAU); ctx.set_line_width(2.5); ctx.set_source_rgba(*ACC, 0.8); ctx.stroke()

    # ---- sparks from the ball on every escape ----
    for i_, t0 in enumerate(STREAK_T):
        ag = t - t0
        if 0 <= ag < 0.75:
            px, py = S_(*R.gpos(R.tphys(t0)), scale_at(t0)); rr = np.random.default_rng(1000 + i_)
            for _ in range(30 if STYLE != 'halo' else 18):
                an = rr.uniform(0, TAU); v = rr.uniform(250, 900); dd = v * (1 - math.exp(-ag * 4)) / 4; life = 1 - ag / 0.75
                x_, y_ = px + dd * math.cos(an), py + dd * math.sin(an)
                if STYLE == 'glitch':
                    ctx.rectangle(x_ - 3, y_ - 3, 6, 6); ctx.set_source_rgba(*(ACC if rr.uniform() < 0.3 else WHITE), life); ctx.fill()
                elif STYLE == 'sonar':                                                       # bubbles rising instead of sparks
                    xb = px + 0.55 * dd * math.cos(an) + 9 * math.sin(7 * ag + an * 3); yb = py + 0.55 * dd * math.sin(an) - 300 * ag ** 1.3
                    ctx.new_path(); ctx.arc(xb, yb, 2.5 + 5 * rr.uniform(), 0, TAU); ctx.set_line_width(2); ctx.set_source_rgba(1, 1, 1, 0.85 * life); ctx.stroke()
                else:
                    ctx.new_path(); ctx.arc(x_, y_, 2.2 + 2 * life, 0, TAU); ctx.set_source_rgba(1, 1, 1, life); ctx.fill()

    # ---- the end: warp streaks ----
    if end_age >= 0:
        rr = np.random.default_rng(99)
        for _ in range(150 if STYLE == 'sonar' else 0):                                     # sonar: the ball reaches the surface, bubbles rise
            x0 = cx + rr.uniform(-560, 560); y0 = cy + rr.uniform(-300, 900); v = rr.uniform(700, 1900); ph = rr.uniform(0, TAU); rb = rr.uniform(3, 11)
            ctx.new_path(); ctx.arc(x0 + 14 * math.sin(5 * end_age + ph), y0 - v * end_age, rb, 0, TAU); ctx.set_line_width(2.2)
            ctx.set_source_rgba(*lerp(WHITE, ACC, 0.3), max(0.0, 0.9 - 0.5 * end_age)); ctx.stroke()
        for _ in range(0 if STYLE == 'sonar' else 120):
            an = rr.uniform(0, TAU); r0 = rr.uniform(60, 500); v = rr.uniform(900, 2600)
            r1 = r0 + v * end_age; r2 = r1 + min(420, 60 + 700 * end_age)
            ctx.new_path(); ctx.move_to(cx + r1 * math.cos(an), cy + r1 * math.sin(an)); ctx.line_to(cx + r2 * math.cos(an), cy + r2 * math.sin(an))
            ctx.set_line_width(2.5); ctx.set_source_rgba(*lerp(WHITE, ACC, rr.uniform() * 0.5), max(0.0, 0.9 - 0.45 * end_age)); ctx.stroke()

    surf.flush()
    img = np.ascontiguousarray(buf[:, :, :3])
    src = cv2.subtract(img, base2)                                            # bloom only rings / ball / sparks
    small = cv2.resize(src, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
    bw = {'halo': (0.6, 0.85), 'glitch': (0.7, 0.8), 'dots': (0.8, 1.0), 'vinyl': (0.5, 0.7), 'sonar': (0.55, 0.8)}[STYLE]
    gl = cv2.addWeighted(cv2.GaussianBlur(small, (0, 0), 2.4), bw[0], cv2.GaussianBlur(small, (0, 0), 8), bw[1], 0)
    img = cv2.add(img, cv2.resize(gl, (W, H), interpolation=cv2.INTER_LINEAR))
    fla = max([math.exp(-(t - d) / 0.08) for d in DROP_T + [R.E_T] if 0 <= t - d < 0.4] or [0.0])
    fk = {'halo': 0.14, 'glitch': 0.38, 'dots': 0.22, 'vinyl': 0.12, 'sonar': 0.12}[STYLE]
    if STYLE == 'glitch' and acc_age < 0.12: fla = max(fla, 0.45 * (1 - acc_age / 0.12))     # strobe on accents
    if fla > 0.02: img = cv2.addWeighted(img, 1.0, np.full_like(img, 255), fk * fla, 0)
    if STYLE == 'glitch':                                                                   # RGB split + torn slices
        sh = int(round(2 + 12 * dp + 5 * ke))
        if sh > 0: img[:, :, 2] = np.roll(img[:, :, 2], sh, axis=1); img[:, :, 0] = np.roll(img[:, :, 0], -sh, axis=1)
        if dp > 0.25 or acc_age < 0.15:
            for _ in range(int(jr.integers(3, 7))):
                y0 = int(jr.integers(0, H - 80)); hh = int(jr.integers(8, 70)); dx = int(jr.integers(-90, 90) * max(dp, 0.5))
                img[y0:y0 + hh] = np.roll(img[y0:y0 + hh], dx, axis=1)
    # ---- centre + title: a different layout for every style (no streak counter) ----
    u_h = R.cam_u(R.tphys(min(R.T_END, ((fi + 1) // 2) * 2 / FPS)))     # numbers change only every 2nd frame: no ghost digits after the 30 fps blend
    n_ = 0 if k_ == 'end' else max(0, int(round(R.NR - u_h))); prog = min(1.0, max(0.0, u_h / max(1, R.NR))); pop = 1 + 0.10 * esc + 0.06 * ke
    s2 = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); b2 = np.ndarray((H, W, 4), np.uint8, s2.get_data())
    b2[:, :, :3] = img; b2[:, :, 3] = 255; s2.mark_dirty(); c2 = cairo.Context(s2)
    if STYLE == 'halo':                                     # empty core, thin progress ring around it, light title
        if rcore > 2:
            c2.set_line_cap(cairo.LINE_CAP_ROUND); c2.new_path(); c2.arc(cx, cy, rcore + 26, -math.pi / 2, -math.pi / 2 + TAU * max(prog, 0.002))
            if NWV.get('prog_dots'): c2.set_dash([0.01, 14], 0)
            c2.set_line_width(5 if NWV.get('prog_dots') else 3); c2.set_source_rgba(*GLOW, 0.9); c2.stroke(); c2.set_dash([], 0)
            ea = -math.pi / 2 + TAU * prog; c2.new_path(); c2.arc(cx + (rcore + 26) * math.cos(ea), cy + (rcore + 26) * math.sin(ea), 6, 0, TAU); c2.set_source_rgb(1, 1, 1); c2.fill()
        text_c(c2, 'E S C A P E', W / 2, 292, 'Inter Display', 40, (1, 1, 1, 0.9), spacing=8)
        text_c(c2, f'{n_} rings left', W / 2, 345, 'Inter Display', int(30 * pop), (1, 1, 1, 0.6))
    elif STYLE == 'glitch':                                 # warning tape on top, 7-segment alarm display in the core
        c2.save(); c2.rectangle(0, 250, W, 92); c2.clip(); c2.set_source_rgba(1, 1, 1, 0.92); c2.paint()
        for j in range(-2, 30):
            x0 = j * 70 - (t * 140) % 140; c2.new_path(); c2.move_to(x0, 250); c2.line_to(x0 + 35, 250); c2.line_to(x0 + 35 - 92, 342); c2.line_to(x0 - 92, 342)
            c2.close_path(); c2.set_source_rgb(0.02, 0.02, 0.02); c2.fill()
        c2.restore(); c2.rectangle(150, 262, W - 300, 68); c2.set_source_rgb(0.02, 0.02, 0.02); c2.fill()
        text_c(c2, 'DO NOT FALL BACK', W / 2 + jr.uniform(-4, 4) * ke, 318, 'Anton', 52, (1, 1, 1, 1), spacing=3)
        if rcore > 2:
            h7 = rcore * 0.62 * (1 + 0.06 * ke); txt = f'{n_:03d}'[-3:]
            for off, col, al in ((-6 - 10 * dp, ACC, 0.55), (6 + 10 * dp, (0.3, 0.9, 1.0), 0.45), (0, WHITE, 1.0)):
                seven(c2, txt, cx + off + jr.uniform(-3, 3) * ke, cy + rcore * 0.04, h7, col, al)
            text_c(c2, 'RINGS LEFT', cx, cy - h7 * 0.66, 'Inter Display', max(16, rcore * 0.075), (*ACC, 0.95), spacing=6, bold=True)
    elif STYLE == 'vinyl':                                  # black type on the white label + music-player bar on top
        if rcore > 2:
            lab = str(n_); font_face(c2, 'Anton', 10); w10 = c2.text_extents(lab)[4]; fs = min(rcore * 0.62, 10 * rcore * 1.25 / max(w10, 1)) * pop
            text_c(c2, lab, cx, cy + fs * 0.36, 'Anton', fs, (1, 1, 1, 0.97))
            text_c(c2, 'RINGS LEFT', cx, cy + fs * 0.36 + rcore * 0.17, 'Inter Display', max(16, rcore * 0.075), (*ACC, 0.7), spacing=5, bold=True)
            text_c(c2, 'ESCAPE', cx, cy - fs * 0.64, 'Inter Display', max(16, rcore * 0.08), (1, 1, 1, 0.75), spacing=8, bold=True)
        pr = min(1.0, t / R.T_END); x0, x1, yb = 150, W - 150, 318; fmt_ = lambda s_: f'{int(s_) // 60}:{int(s_) % 60:02d}'
        text_c(c2, 'NOW PLAYING', W / 2, 268, 'Inter Display', 26, (1, 1, 1, 0.7), spacing=6, bold=True)
        c2.set_line_cap(cairo.LINE_CAP_ROUND); c2.new_path(); c2.move_to(x0, yb); c2.line_to(x1, yb); c2.set_line_width(5); c2.set_source_rgba(1, 1, 1, 0.25); c2.stroke()
        c2.new_path(); c2.move_to(x0, yb); c2.line_to(x0 + (x1 - x0) * pr, yb); c2.set_source_rgba(1, 1, 1, 0.95); c2.stroke()
        c2.new_path(); c2.arc(x0 + (x1 - x0) * pr, yb, 10, 0, TAU); c2.set_source_rgb(1, 1, 1); c2.fill()
        text_c(c2, fmt_(t), x0 + 24, yb + 40, 'Inter Display', 24, (1, 1, 1, 0.6)); text_c(c2, fmt_(R.T_END), x1 - 24, yb + 40, 'Inter Display', 24, (1, 1, 1, 0.6))
    elif STYLE == 'sonar':                                  # title with a sonar ping icon, depth in metres inside the scope
        title = 'SURFACE REACHED' if k_ == 'end' else 'ESCAPE THE DEEP'
        font_face(c2, 'Inter Display', 34, True); tw = sum(c2.text_extents(ch)[4] for ch in title) + 5 * (len(title) - 1)
        text_c(c2, title, W / 2 + 22, 292, 'Inter Display', 34, (1, 1, 1, 0.92), spacing=5, bold=True)
        ix, iy, pa = W / 2 + 22 - tw / 2 - 34, 280, min(1.0, acc_age / 0.6)
        c2.new_path(); c2.arc(ix, iy, 7, 0, TAU); c2.set_source_rgba(*ACC, 0.95); c2.fill()
        c2.new_path(); c2.arc(ix, iy, 9 + 22 * pa, 0, TAU); c2.set_line_width(2.5); c2.set_source_rgba(*ACC, 0.8 * (1 - pa)); c2.stroke()
        if rcore > 2:
            num = str(n_); fs = rcore * 0.50 * pop; fm = fs * 0.36; gap = fs * 0.06
            font_face(c2, 'Inter Display', fs); wn = c2.text_extents(num)[4]; font_face(c2, 'Inter Display', fm, True); wm = c2.text_extents('m')[4]
            x0 = cx - (wn + gap + wm) / 2; yb = cy + fs * 0.36
            font_face(c2, 'Inter Display', fs); c2.move_to(x0, yb); c2.set_source_rgba(1, 1, 1, 0.96); c2.show_text(num)
            font_face(c2, 'Inter Display', fm, True); c2.move_to(x0 + wn + gap, yb); c2.set_source_rgba(*ACC, 0.85); c2.show_text('m')
    else:                                                   # dot-matrix LED display in the core, dot loading bar on top
        text_c(c2, 'ESCAPE THE GRID', 90 + 150, 292, 'Inter Display', 34, (*ACC, 0.95), spacing=4, bold=True)
        nd = 30
        for j in range(nd):
            on = j < int(round(prog * nd)); c2.new_path(); c2.arc(90 + j * (W - 180) / (nd - 1), 330, 7 if on else 5, 0, TAU)
            c2.set_source_rgba(*(WHITE if on else ACC), 0.95 if on else 0.25); c2.fill()
        if rcore > 2: dotmatrix(c2, str(n_), cx, cy, rcore * 0.62 * (1 + 0.05 * ke))
    s2.flush(); img = np.ascontiguousarray(b2[:, :, :3])
    return img


def render_part(k, n):
    N = int(round(R.T_END * FPS)); lo, hi = N * k // n, N * (k + 1) // n
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                          '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '19', '-pix_fmt', 'yuv420p', f'p21_{k}.mp4'], stdin=subprocess.PIPE)
    for i in range(lo, hi): p.stdin.write(frame(i / FPS).tobytes())
    p.stdin.close(); p.wait()


if __name__ == '__main__':
    if sys.argv[1] == 'preview':
        for t in [float(x) for x in sys.argv[2:]]: cv2.imwrite(f'pv_nw_{t:05.2f}.png', cv2.resize(frame(t), (540, 960), interpolation=cv2.INTER_AREA))
    elif sys.argv[1] == 'part': render_part(int(sys.argv[2]), int(sys.argv[3]))
