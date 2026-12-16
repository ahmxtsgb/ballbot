#!/usr/bin/env python3
# Second look for the other account: "black hole".  Same physics + timeline as render30 (imported, solver runs on import),
# completely different drawing: deep-space background, dotted orbit rings (hot near the core, cool outside),
# a glowing black hole as core, a white comet as ball, counter on top in a condensed font.
import os, sys, math, subprocess
import numpy as np, cv2, cairocffi as cairo
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import render30 as R

W, H, FPS, CX, CY = R.W, R.H, R.FPS, R.CX, R.CY
TAU = 2 * math.pi
PAL = R.CFG.get('space_pal', 'ember')
PALS = {'ember': [(1.0, 0.88, 0.66), (1.0, 0.50, 0.18), (0.62, 0.36, 1.0), (0.24, 0.52, 1.0)],
        'aqua': [(0.85, 1.0, 0.98), (0.20, 0.95, 0.85), (0.20, 0.55, 1.0), (0.55, 0.30, 0.95)],
        'rose': [(1.0, 0.92, 0.95), (1.0, 0.35, 0.55), (0.75, 0.25, 0.95), (0.30, 0.30, 0.85)]}
P = PALS[PAL]
RIM = P[1]; TRAIL = (0.55, 0.92, 1.0) if PAL != 'aqua' else (1.0, 0.75, 0.45)


def lerp(a, b, x): return tuple(a[i] + (b[i] - a[i]) * x for i in range(3))
def ring_col(x):
    if x < 0.16: return lerp(P[0], P[1], x / 0.16)
    if x < 0.55: return lerp(P[1], P[2], (x - 0.16) / 0.39)
    return lerp(P[2], P[3], min(1.0, (x - 0.55) / 0.45))


# ---------------- static layers ----------------
_r = np.random.default_rng(7)
yy = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
top, bot = np.array([18, 6, 8], np.float32), np.array([40, 12, 22], np.float32)          # BGR, deep violet-navy
BG = np.broadcast_to(top + (bot - top) * yy, (H, W, 3)).copy()
for col, amp in (((110, 60, 20), 0.32), ((95, 25, 85), 0.3)):                             # nebula clouds (BGR)
    n = cv2.resize(_r.random((18, 11)).astype(np.float32), (W, H), interpolation=cv2.INTER_CUBIC)
    n = cv2.GaussianBlur(n, (0, 0), 90); n = np.clip((n - n.mean()) / (n.std() + 1e-6) * 0.5 + 0.2, 0, 1)
    BG += n[:, :, None] * np.array(col, np.float32) * amp
xx_, yy_ = np.meshgrid(np.arange(W), np.arange(H)); vig = np.clip(1.15 - 0.55 * (((xx_ - CX) / 800.0) ** 2 + ((yy_ - CY) / 1300.0) ** 2), 0.35, 1.0)
BG = np.clip(BG * vig[:, :, None], 0, 255).astype(np.uint8)
SW = int(2200); STARS = np.zeros((SW, SW), np.float32)
for n_, lo_, hi_, rad in ((4200, 0.07, 0.30, 1), (520, 0.30, 0.62, 1), (70, 0.70, 1.0, 2)):   # low-contrast star sky
    for _ in range(n_):
        x, y = _r.integers(0, SW, 2); cv2.circle(STARS, (int(x), int(y)), rad, float(255 * _r.uniform(lo_, hi_)), -1, lineType=cv2.LINE_AA)
_yy, _xx = np.mgrid[0:SW, 0:SW].astype(np.float32); _d = ((_xx - SW / 2) * math.sin(0.55) - (_yy - SW / 2) * math.cos(0.55))
_band = np.exp(-_d ** 2 / (2 * 300.0 ** 2)) * np.clip(cv2.resize(_r.random((40, 40)).astype(np.float32), (SW, SW), interpolation=cv2.INTER_CUBIC), 0, 1)
STARS = np.clip(cv2.GaussianBlur(STARS, (0, 0), 0.6) + 26 * cv2.GaussianBlur(_band, (0, 0), 25), 0, 255).astype(np.uint8)
del _yy, _xx, _d, _band
# faint sky inside the black hole + shooting stars (independent of the music)
CT = 840; _core = np.zeros((CT, CT), np.float32)
for n_, lo_, hi_, rad in ((560, 0.08, 0.28, 1), (70, 0.30, 0.55, 1), (12, 0.55, 0.8, 2)):
    for _ in range(n_):
        x, y = _r.integers(0, CT, 2); cv2.circle(_core, (int(x), int(y)), rad, float(255 * _r.uniform(lo_, hi_)), -1, lineType=cv2.LINE_AA)
_core = cv2.GaussianBlur(_core, (0, 0), 0.6).astype(np.uint8)
CORE_SURF = cairo.ImageSurface(cairo.FORMAT_ARGB32, CT, CT)
_cb = np.ndarray((CT, CT, 4), np.uint8, CORE_SURF.get_data()); _cb[:, :, 0] = _core; _cb[:, :, 1] = _core; _cb[:, :, 2] = (_core * 0.93).astype(np.uint8); _cb[:, :, 3] = _core
CORE_SURF.mark_dirty()
_rs = np.random.default_rng(int(R.T_END * 1000) % 9973 + 17); SHOOT = []; _t = _rs.uniform(0.5, 1.6)
while _t < R.T_END:
    an = _rs.uniform(0.3, 1.25) * (1 if _rs.uniform() < 0.5 else -1) + (math.pi if _rs.uniform() < 0.3 else 0.0)
    r0 = _rs.uniform(0.0, 0.75); a0_ = _rs.uniform(0, TAU)
    SHOOT.append((_t, _rs.uniform(0.45, 0.85), r0 * math.cos(a0_) - 0.45 * math.cos(an), r0 * math.sin(a0_) - 0.45 * math.sin(an), an, _rs.uniform(0.7, 1.25)))
    _t += _rs.uniform(1.3, 3.4)


def star_layer(t):
    M = cv2.getRotationMatrix2D((SW / 2, SW / 2), math.degrees(0.022 * t), 1.0)
    M[0, 2] += CX - SW / 2; M[1, 2] += CY - SW / 2
    s = cv2.warpAffine(STARS, M, (W, H), flags=cv2.INTER_LINEAR, borderValue=0)
    return cv2.merge([s, s, (s * 0.92).astype(np.uint8)])


def font_face(ctx, fam, size, bold=False):
    ctx.select_font_face(fam, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL); ctx.set_font_size(size)


def text_c(ctx, s, x, y, fam, size, rgba, spacing=0.0, bold=False):
    font_face(ctx, fam, size, bold)
    if spacing:
        ws = [ctx.text_extents(ch)[4] for ch in s]; tot = sum(ws) + spacing * (len(s) - 1); cx_ = x - tot / 2
        ctx.set_source_rgba(*rgba)
        for ch, w_ in zip(s, ws): ctx.move_to(cx_, y); ctx.show_text(ch); cx_ += w_ + spacing
        return
    e = ctx.text_extents(s); ctx.move_to(x - e[2] / 2 - e[0], y); ctx.set_source_rgba(*rgba); ctx.show_text(s)


STREAK_T = [s[0] for s in R.STREAKS]; DROP_T = list(R.OUT_STARTS)


def frame(t):
    k_, a_, b_ = R.phase_at(t); oa = R.out_amount(t); R.CUR_T[0] = t
    ke = R.kick_env(t); be = R.bass_env(t); le = R.loud_env(t)
    tp = R.tphys(t); dp = R.drop_env(t)
    u = R.cam_u(tp); esc = min(1.0, R.absorb_rate(tp) / 25.0)
    pf = lambda tt, oa_: 1 + R.CFG['punch'] * ((0.035 if oa_ > 0.5 else 0.012) * R.kick_env(tt) + 0.07 * R.drop_env(tt))
    punch = pf(t, oa); sc = R.RS * R.Q ** (-u) * punch; rc = R.RS * punch
    def scale_at(tt): return R.RS * R.Q ** (-R.cam_u(tt)) * pf(tt, R.out_amount(tt))
    sx, sy = R.shake(t); cx, cy = CX + sx, CY + sy
    def S_(gx, gy, s=None): s = sc if s is None else s; return cx + gx * s, cy + gy * s

    base = cv2.add(BG, star_layer(t))
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    buf = np.ndarray((H, W, 4), np.uint8, surf.get_data()); buf[:, :, :3] = base; buf[:, :, 3] = 255; surf.mark_dirty()
    ctx = cairo.Context(surf)
    end_age = t - R.E_T if k_ == 'end' else -1.0

    # ---- shockwaves from the core on every escape ----
    for t0 in STREAK_T:
        ag = t - t0
        if 0 <= ag < 0.7:
            big = any(abs(t0 - d) < 0.02 for d in DROP_T); f = ag / 0.7
            ctx.new_path(); ctx.arc(cx, cy, rc + (900 if big else 520) * f ** 0.7, 0, TAU)
            ctx.set_line_width((14 if big else 7) * (1 - f) + 1); ctx.set_source_rgba(*RIM, (0.75 if big else 0.45) * (1 - f) ** 1.5); ctx.stroke()

    # ---- dotted orbit rings (their gaps form the rotating arm) ----
    if k_ != 'end':
        th = R.theta(tp); q0 = max(0, math.ceil(u - 1e-9)); ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        for q in range(q0, R.NR):
            rs = R.RS * R.Q ** (q - u) * punch; d_ = q - q0
            if rs > 1260: break
            g = th + R.S[q]; a0 = g + R.HALF + R.SPB[q]; a1 = g - R.HALF - R.SPA[q] + TAU
            col = ring_col(min(1.0, d_ / 46.0))
            al = min(1.0, (0.35 + 0.65 * math.exp(-d_ / 55.0)) * (0.62 + 0.45 * min(1.2, le)) * (1 + 0.7 * ke * math.exp(-d_ / 9.0)) * (1 + 0.25 * oa))
            wd = min(8.5, max(2.4, 0.0105 * rs)) * (1 + 0.35 * be * math.exp(-d_ / 12.0)) * R.CFG.get('lw', 1.0)
            sp = max(wd * 2.4, TAU * rs / 210.0)
            ctx.set_line_width(wd); ctx.set_dash([0.0, sp], 0.0)
            ctx.new_path(); ctx.arc(cx, cy, rs, a0, a1); ctx.set_source_rgba(*col, al); ctx.stroke()
            if d_ < 30:                                                       # bright caps at the gap edges
                ctx.set_dash([], 0.0)
                for ang in (a0, a1):
                    ctx.new_path(); ctx.arc(cx + rs * math.cos(ang), cy + rs * math.sin(ang), wd * 0.9, 0, TAU)
                    ctx.set_source_rgba(*lerp(col, (1, 1, 1), 0.5), al); ctx.fill()
        ctx.set_dash([], 0.0)

    # ---- black hole core ----
    shrink = max(0.0, 1.0 - end_age / 0.45) if end_age >= 0 else 1.0
    rcore = rc * shrink
    if rcore > 2:
        fl = 0.55 + 0.6 * esc + 0.35 * be + 0.4 * dp
        ctx.new_path(); ctx.arc(cx, cy, rcore + 16, 0, TAU); ctx.set_line_width(30); ctx.set_source_rgba(*RIM, min(1, 0.32 * fl)); ctx.stroke()
        ctx.new_path(); ctx.arc(cx, cy, rcore + 5, 0, TAU); ctx.set_line_width(7); ctx.set_source_rgba(*lerp(RIM, (1, 1, 1), 0.65), min(1, 0.85 * fl)); ctx.stroke()
        for j in range(4):
            ang = t * (0.8 + 0.35 * j) * (1 if j % 2 else -1) + j * 1.7
            ctx.new_path(); ctx.arc(cx, cy, rcore + 5, ang, ang + 0.55 + 0.25 * math.sin(t + j)); ctx.set_line_width(10)
            ctx.set_source_rgba(1, 0.97, 0.9, min(1, 0.55 * fl)); ctx.stroke()
        grad = cairo.RadialGradient(cx, cy, rcore * 0.55, cx, cy, rcore)
        grad.add_color_stop_rgba(0, 0, 0, 0, 1); grad.add_color_stop_rgba(1, 0.02, 0.0, 0.03, 1)
        ctx.new_path(); ctx.arc(cx, cy, rcore, 0, TAU); ctx.set_source(grad); ctx.fill()
        ctx.save(); ctx.new_path(); ctx.arc(cx, cy, rcore - 3, 0, TAU); ctx.clip()
        pat = cairo.SurfacePattern(CORE_SURF); m = cairo.Matrix(); m.translate(CT / 2, CT / 2); m.rotate(0.03 * t); m.translate(-cx, -cy)
        pat.set_matrix(m); ctx.set_source(pat); ctx.paint_with_alpha(1.0)
        for ts_, du_, x0_, y0_, an_, L_ in SHOOT:                              # shooting stars inside the hole
            f = (t - ts_) / du_
            if not 0 <= f <= 1: continue
            e = 1 - (1 - f) ** 2; hx = cx + rcore * (x0_ + L_ * e * math.cos(an_)); hy = cy + rcore * (y0_ + L_ * e * math.sin(an_))
            tl = rcore * L_ * (0.55 - 0.25 * f); tx_ = hx - tl * math.cos(an_); ty_ = hy - tl * math.sin(an_)
            al = math.sin(math.pi * f) ** 0.7
            lg = cairo.LinearGradient(tx_, ty_, hx, hy); lg.add_color_stop_rgba(0, 1, 0.95, 0.85, 0); lg.add_color_stop_rgba(1, 1, 0.97, 0.9, 0.9 * al)
            ctx.new_path(); ctx.move_to(tx_, ty_); ctx.line_to(hx, hy); ctx.set_line_width(3.2); ctx.set_line_cap(cairo.LINE_CAP_ROUND); ctx.set_source(lg); ctx.stroke()
            ctx.new_path(); ctx.arc(hx, hy, 3.4, 0, TAU); ctx.set_source_rgba(1, 1, 1, al); ctx.fill()
        ctx.restore()

    # ---- comet ball ----
    zb = R.BN * R.RS * R.CFG.get('ball_draw', 1.0); ntr = 110 if R.in_hold(tp) else 55
    pts = [S_(*R.gpos(max(0.0, tp - j * 0.0045)), scale_at(max(0.0, tp - j * 0.0045))) for j in range(ntr)]
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    for j in range(ntr - 1, 0, -1):
        f = 1 - j / ntr
        ctx.new_path(); ctx.move_to(*pts[j]); ctx.line_to(*pts[j - 1]); ctx.set_line_width(2 * zb * (0.15 + 0.85 * f))
        ctx.set_source_rgba(*lerp(TRAIL, (1, 1, 1), f ** 2), 0.75 * f ** 1.6); ctx.stroke()
    bx, by = pts[0]
    ctx.new_path(); ctx.arc(bx, by, zb * (2.2 + 1.2 * be), 0, TAU); ctx.set_source_rgba(*TRAIL, 0.28); ctx.fill()
    ctx.new_path(); ctx.arc(bx, by, zb, 0, TAU); ctx.set_source_rgb(1, 1, 1); ctx.fill()
    fa = t * 1.3
    for k in range(2):
        an = fa + k * math.pi / 2; L_ = zb * (3.2 + 1.5 * be)
        ctx.new_path(); ctx.move_to(bx - L_ * math.cos(an), by - L_ * math.sin(an)); ctx.line_to(bx + L_ * math.cos(an), by + L_ * math.sin(an))
        ctx.set_line_width(2.2); ctx.set_source_rgba(1, 1, 1, 0.55); ctx.stroke()

    # ---- sparks from the ball on every escape ----
    for i_, t0 in enumerate(STREAK_T):
        ag = t - t0
        if 0 <= ag < 0.75:
            px, py = S_(*R.gpos(R.tphys(t0)), scale_at(t0)); rr = np.random.default_rng(1000 + i_)
            for _ in range(26):
                an = rr.uniform(0, TAU); v = rr.uniform(250, 900); dd = v * (1 - math.exp(-ag * 4)) / 4
                ctx.new_path(); ctx.arc(px + dd * math.cos(an), py + dd * math.sin(an), 2.5 + 2 * (1 - ag / 0.75), 0, TAU)
                ctx.set_source_rgba(*lerp(P[0], P[1], ag / 0.75), 1 - ag / 0.75); ctx.fill()

    # ---- the end: black hole collapses, warp streaks ----
    if end_age >= 0:
        rr = np.random.default_rng(99)
        for _ in range(110):
            an = rr.uniform(0, TAU); r0 = rr.uniform(60, 500); v = rr.uniform(900, 2600)
            r1 = r0 + v * end_age; r2 = r1 + min(420, 60 + 700 * end_age)
            ctx.new_path(); ctx.move_to(cx + r1 * math.cos(an), cy + r1 * math.sin(an)); ctx.line_to(cx + r2 * math.cos(an), cy + r2 * math.sin(an))
            ctx.set_line_width(2.5); ctx.set_source_rgba(*lerp(P[0], P[2], rr.uniform()), max(0.0, 0.9 - 0.45 * end_age)); ctx.stroke()

    surf.flush()
    img = np.ascontiguousarray(buf[:, :, :3])
    src = cv2.subtract(img, base)                                             # bloom only the drawn things
    small = cv2.resize(src, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
    gl = cv2.addWeighted(cv2.GaussianBlur(small, (0, 0), 2.4), 0.8, cv2.GaussianBlur(small, (0, 0), 8), 1.0, 0)
    img = cv2.add(img, cv2.resize(gl, (W, H), interpolation=cv2.INTER_LINEAR))
    fla = max([math.exp(-(t - d) / 0.08) for d in DROP_T + [R.E_T] if 0 <= t - d < 0.4] or [0.0])
    if fla > 0.02: img = cv2.addWeighted(img, 1.0, np.full_like(img, 255), 0.22 * fla, 0)
    # ---- counter on top, drawn crisp after the bloom ----
    s2 = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, 460)
    b2 = np.ndarray((460, W, 4), np.uint8, s2.get_data()); b2[:, :, :3] = img[:460]; b2[:, :, 3] = 255; s2.mark_dirty()
    c2 = cairo.Context(s2)
    n_ = 0 if k_ == 'end' else max(0, int(round(R.NR - u)))
    pop = 1 + 0.10 * esc + 0.06 * ke
    text_c(c2, 'RINGS LEFT', W / 2, 224, 'Inter Display', 31, (1, 1, 1, 0.72), spacing=8)
    text_c(c2, str(n_), W / 2 + 3, 363, 'Anton', int(132 * pop), (*RIM, 0.55))
    text_c(c2, str(n_), W / 2, 360, 'Anton', int(132 * pop), (1, 1, 1, 0.97))
    s2.flush(); img[:460] = b2[:, :, :3]
    return img


def render_part(k, n):
    N = int(round(R.T_END * FPS)); lo, hi = N * k // n, N * (k + 1) // n
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                          '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '19', '-pix_fmt', 'yuv420p', f'p21_{k}.mp4'], stdin=subprocess.PIPE)
    for i in range(lo, hi): p.stdin.write(frame(i / FPS).tobytes())
    p.stdin.close(); p.wait()


if __name__ == '__main__':
    if sys.argv[1] == 'preview':
        for t in [float(x) for x in sys.argv[2:]]: cv2.imwrite(f'pv_space_{t:05.2f}.png', cv2.resize(frame(t), (540, 960), interpolation=cv2.INTER_AREA))
    elif sys.argv[1] == 'part': render_part(int(sys.argv[2]), int(sys.argv[3]))
