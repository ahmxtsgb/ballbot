#!/usr/bin/env python3
# Fourth look: "deep ocean".  Same physics + timeline as render30 (imported, solver runs on import).
# Abyss-blue water with light rays and rising bubbles, dashed bioluminescent rings, a shimmering pearl as core
# with the STREAK counter inside, a coral-orange ball.
import os, sys, math, subprocess
import numpy as np, cv2, cairocffi as cairo
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import render30 as R

W, H, FPS, CX, CY = R.W, R.H, R.FPS, R.CX, R.CY
TAU = 2 * math.pi
PAL = R.CFG.get('ocean_pal', 'deep')
PALS = {'deep': [(0.85, 1.0, 0.98), (0.20, 0.95, 0.85), (0.25, 0.55, 1.0), (0.45, 0.30, 0.90)],
        'reef': [(0.95, 1.0, 0.90), (0.30, 1.0, 0.70), (0.20, 0.80, 0.95), (0.25, 0.40, 0.95)],
        'arctic': [(1.0, 1.0, 1.0), (0.55, 0.90, 1.0), (0.35, 0.60, 1.0), (0.60, 0.45, 1.0)]}
P = PALS[PAL]
RIM = P[1]; TRAIL = (1.0, 0.55, 0.32); BALL = (1.0, 0.62, 0.40)


def lerp(a, b, x): return tuple(a[i] + (b[i] - a[i]) * x for i in range(3))
def ring_col(x):
    if x < 0.16: return lerp(P[0], P[1], x / 0.16)
    if x < 0.55: return lerp(P[1], P[2], (x - 0.16) / 0.39)
    return lerp(P[2], P[3], min(1.0, (x - 0.55) / 0.45))


# ---------------- static layers ----------------
_r = np.random.default_rng(7)
yy = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
top, bot = np.array([110, 70, 12], np.float32), np.array([28, 10, 2], np.float32)          # BGR, sunlit teal -> abyss
BG = np.broadcast_to(top + (bot - top) * yy, (H, W, 3)).copy()
for col, amp in (((120, 90, 10), 0.25), ((90, 40, 10), 0.22)):                              # water haze (BGR)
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


RAYS = np.zeros((H, W + 400), np.float32)
for _ in range(9):                                             # god rays from the surface
    x0 = _r.uniform(0, W + 400); w0 = _r.uniform(40, 130); sk = _r.uniform(-0.25, 0.25)
    pts = np.array([[x0 - w0, 0], [x0 + w0, 0], [x0 + w0 + sk * H + 120, H], [x0 - w0 + sk * H - 120, H]], np.int32)
    tmp = np.zeros_like(RAYS); cv2.fillPoly(tmp, [pts], float(_r.uniform(0.35, 1.0))); RAYS += tmp
RAYS = cv2.GaussianBlur(RAYS, (0, 0), 35) * np.linspace(1.0, 0.05, H, dtype=np.float32)[:, None]
RAYS = (np.clip(RAYS, 0, 1) * 70).astype(np.uint8)
BUB = [(_r.uniform(0, W), _r.uniform(0, H), _r.uniform(7, 15), _r.uniform(50, 120), _r.uniform(0, 6.3)) for _ in range(22)]
def star_layer(t):
    """light rays swaying + bubbles rising"""
    off = int(200 + 60 * math.sin(t * 0.15)); r_ = RAYS[:, off:off + W]
    img = cv2.merge([r_, (r_ * 0.9).astype(np.uint8), (r_ * 0.55).astype(np.uint8)])
    for (x, y0, rr, v, ph) in BUB:
        y = (y0 - v * t) % (H + 40) - 20; xx = x + 14 * math.sin(t * 1.5 + ph)
        cv2.circle(img, (int(xx), int(y)), int(rr), (150, 120, 60), 2, cv2.LINE_AA)
        cv2.circle(img, (int(xx - rr * 0.35), int(y - rr * 0.35)), max(1, int(rr * 0.25)), (200, 180, 120), -1, cv2.LINE_AA)
    return img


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

    # ---- retro sun core (drawn first: it is not part of the bloom) ----
    shrink = max(0.0, 1.0 - end_age / 0.45) if end_age >= 0 else 1.0
    rcore = rc * shrink
    cur = 0
    for (s0, L_, ts_) in R.STREAKS:                                  # rings broken in the current escape
        p0 = R.tphys(s0)
        if p0 <= tp <= ts_: cur = int(max(0.0, R.cam_u(tp) - R.cam_u(p0)))
    if rcore > 2:
        fl = 0.55 + 0.6 * esc + 0.35 * be + 0.4 * dp
        g = cairo.RadialGradient(cx, cy, rcore * 0.9, cx, cy, rcore * 1.9); g.add_color_stop_rgba(0, *RIM, min(1, 0.45 * fl)); g.add_color_stop_rgba(1, *RIM, 0)
        ctx.new_path(); ctx.arc(cx, cy, rcore * 1.9, 0, TAU); ctx.set_source(g); ctx.fill()
        pg = cairo.RadialGradient(cx - rcore * 0.35, cy - rcore * 0.4, rcore * 0.05, cx, cy, rcore)
        pg.add_color_stop_rgb(0, 1, 1, 1); pg.add_color_stop_rgb(0.45, *lerp(P[0], (0.80, 0.88, 1.0), 0.5)); pg.add_color_stop_rgb(1, *lerp(P[2], (0.6, 0.75, 0.95), 0.4))
        ctx.new_path(); ctx.arc(cx, cy, rcore, 0, TAU); ctx.set_source(pg); ctx.fill()
        for j in range(2):                                             # iridescent sheen
            an = t * 0.6 + j * 2.1; ctx.new_path(); ctx.arc(cx, cy, rcore * (0.82 - 0.08 * j), an, an + 1.3)
            ctx.set_line_width(rcore * 0.07); ctx.set_source_rgba(*[(1, 0.7, 0.9), (0.7, 1, 0.9), (0.75, 0.8, 1)][j], 0.35); ctx.stroke()
        ctx.new_path(); ctx.arc(cx, cy, rcore + 4, 0, TAU); ctx.set_line_width(6); ctx.set_source_rgba(1, 1, 1, min(1, 0.55 * fl)); ctx.stroke()
    surf.flush(); base2 = buf[:, :, :3].copy()

    # ---- shockwaves from the core on every escape ----
    for t0 in STREAK_T:
        ag = t - t0
        if 0 <= ag < 0.7:
            big = any(abs(t0 - d) < 0.02 for d in DROP_T); f = ag / 0.7
            ctx.new_path(); ctx.arc(cx, cy, rc + (900 if big else 520) * f ** 0.7, 0, TAU)
            ctx.set_line_width((14 if big else 7) * (1 - f) + 1); ctx.set_source_rgba(*RIM, (0.75 if big else 0.45) * (1 - f) ** 1.5); ctx.stroke()

    # ---- glowing rings (their gaps form the rotating arm) ----
    if k_ != 'end':
        th = R.theta(tp); q0 = max(0, math.ceil(u - 1e-9)); ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        for q in range(q0, R.NR):
            rs = R.RS * R.Q ** (q - u) * punch; d_ = q - q0
            if rs > 1260: break
            g = th + R.S[q]; a0 = g + R.HALF + R.SPB[q]; a1 = g - R.HALF - R.SPA[q] + TAU
            col = lerp(lerp(P[0], P[1], min(1.0, d_ / 6.0)), P[3], min(1.0, d_ / 46.0))
            al = 0.8 * min(1.0, (0.06 + 0.94 * math.exp(-d_ / 16.0)) * (0.62 + 0.45 * min(1.2, le)) * (1 + 0.7 * ke * math.exp(-d_ / 9.0)) * (1 + 0.25 * oa))
            wd = min(8.5, max(2.4, 0.0105 * rs)) * (1 + 0.35 * be * math.exp(-d_ / 12.0)) * R.CFG.get('lw', 1.0)
            sp = max(wd * 2.4, TAU * rs / 210.0)
            ctx.set_line_width(wd * 0.9); ctx.set_dash([], 0.0)              # solid: fewer fine details -> sharper on TikTok
            ctx.new_path(); ctx.arc(cx, cy, rs, a0, a1); ctx.set_source_rgba(*col, al); ctx.stroke()
            if d_ < 30:                                                       # bright caps at the gap edges
                ctx.set_dash([], 0.0)
                for ang in (a0, a1):
                    ctx.new_path(); ctx.arc(cx + rs * math.cos(ang), cy + rs * math.sin(ang), wd * 0.9, 0, TAU)
                    ctx.set_source_rgba(*lerp(col, (1, 1, 1), 0.5), al); ctx.fill()
        ctx.set_dash([], 0.0)

    # ---- comet ball ----
    zb = R.BN * R.RS * R.CFG.get('ball_draw', 1.0); ntr = 110 if R.in_hold(tp) else 55
    pts = [S_(*R.gpos(max(0.0, tp - j * 0.0045)), scale_at(max(0.0, tp - j * 0.0045))) for j in range(ntr)]
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    for j in range(ntr - 1, 0, -1):
        f = 1 - j / ntr
        ctx.new_path(); ctx.move_to(*pts[j]); ctx.line_to(*pts[j - 1]); ctx.set_line_width(2 * zb * (0.15 + 0.85 * f))
        ctx.set_source_rgba(*lerp(TRAIL, (1, 1, 1), f ** 2), 0.75 * f ** 1.6); ctx.stroke()
    bx, by = pts[0]
    ctx.new_path(); ctx.arc(bx, by, zb * (2.4 + 1.2 * be), 0, TAU); ctx.set_source_rgba(*TRAIL, 0.30); ctx.fill()
    ctx.new_path(); ctx.arc(bx, by, zb, 0, TAU); ctx.set_source_rgb(*BALL); ctx.fill_preserve(); ctx.set_line_width(max(3, zb * 0.35)); ctx.set_source_rgb(0.03, 0.10, 0.22); ctx.stroke()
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
    src = cv2.subtract(img, base2)                                            # bloom only rings / ball / sparks
    small = cv2.resize(src, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
    gl = cv2.addWeighted(cv2.GaussianBlur(small, (0, 0), 2.4), 0.8, cv2.GaussianBlur(small, (0, 0), 8), 1.0, 0)
    img = cv2.add(img, cv2.resize(gl, (W, H), interpolation=cv2.INTER_LINEAR))
    fla = max([math.exp(-(t - d) / 0.08) for d in DROP_T + [R.E_T] if 0 <= t - d < 0.4] or [0.0])
    if fla > 0.02: img = cv2.addWeighted(img, 1.0, np.full_like(img, 255), 0.22 * fla, 0)
    # ---- STREAK counter in the sun, crisp after the bloom ----
    if rcore > 2:
        s3 = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); b3 = np.ndarray((H, W, 4), np.uint8, s3.get_data())
        y0_, y1_ = max(0, int(cy - rcore)), min(H, int(cy + rcore)); b3[y0_:y1_, :, :3] = img[y0_:y1_]; b3[y0_:y1_, :, 3] = 255; s3.mark_dirty()
        c3 = cairo.Context(s3); bg_ = (0.03, 0.10, 0.22)
        # STREAK counter inside the sun
        lab = f'{cur:,}x'; popc = 1 + 0.18 * ke + (0.12 if cur else 0) * esc
        font_face(c3, 'Anton', 10); c3.set_font_size(10); w10 = c3.text_extents(lab)[4]
        fs = min(rcore * 0.62, 10 * rcore * 1.35 / max(w10, 1)) * popc
        font_face(c3, 'Anton', fs); e = c3.text_extents(lab); tx_, ty_ = cx - e[4] / 2, cy + fs * 0.36
        c3.move_to(tx_, ty_); c3.text_path(lab); c3.set_line_join(cairo.LINE_JOIN_ROUND); c3.set_line_width(max(4, fs * 0.09))
        c3.set_source_rgba(*bg_, 0.95); c3.stroke_preserve(); c3.set_source_rgba(1, 1, 1, 1 if cur else 0.75); c3.fill()
        text_c(c3, 'STREAK', cx, cy - fs * 0.62, 'Inter Display', max(18, fs * 0.2), (*bg_, 0.95), spacing=4, bold=True)

        s3.flush(); img[y0_:y1_] = b3[y0_:y1_, :, :3]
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
        for t in [float(x) for x in sys.argv[2:]]: cv2.imwrite(f'pv_ocean_{t:05.2f}.png', cv2.resize(frame(t), (540, 960), interpolation=cv2.INTER_AREA))
    elif sys.argv[1] == 'part': render_part(int(sys.argv[2]), int(sys.argv[3]))
