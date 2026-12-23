#!/usr/bin/env python3
# One song -> analysed, best part picked, timeline written, solver-checked, rendered (one video per variant).
import sys, os, json, subprocess, re, shutil, argparse
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from analyze import analyze
from director import Song, choose_window, choose_window_long, build
PY = sys.executable; R30 = os.path.join(HERE, 'render30.py')
VARIANTS = {'balls': dict(a0=-1.1, dgn=0.0, theme='pastel'),
            'bruv': dict(a0=-2.3, dgn=-0.15, theme=None, skin='nw', style='halo'),      # justliftbruv  (since 19.12.: neon-white HALO)
            'neo': dict(a0=-1.7, dgn=-0.07, theme=None, skin='nw', style='vinyl'),      # letballout    (since 19.12.: neon-white VINYL)
            'ocean': dict(a0=-0.6, dgn=0.06, theme=None, skin='nw', style='sonar'),     # justproductslift (since 21.12.: neon-white SONAR; 19.-21.12. DOTS)
            'bruv_space': dict(a0=-2.3, dgn=-0.15, theme=None, skin='space'), 'neo_synth': dict(a0=-1.7, dgn=-0.07, theme=None, skin='neo'),
            'ocean_deep': dict(a0=-0.6, dgn=0.06, theme=None, skin='ocean'),
            'nw_sonar': dict(a0=-0.6, dgn=0.06, theme=None, skin='nw', style='sonar'),             # old looks, kept for a quick switch back
            'nw_halo': dict(a0=-0.9, dgn=0.03, theme=None, skin='nw', style='halo'),          # neon-white looks (skin_nw.py)
            'nw_vinyl': dict(a0=-2.0, dgn=-0.10, theme=None, skin='nw', style='vinyl'),
            'nw_dots': dict(a0=-1.4, dgn=0.0, theme=None, skin='nw', style='dots')}
THEMES = ['purple', 'iceblue', 'gold', 'synth', 'glass', 'fire']


BALL_PALS = ['p_sunset', 'p_ocean', 'p_lavender', 'p_mint', 'p_candy', 'p_peach']
BG_TINT = {'p_sunset': (14, 6, 10), 'p_ocean': (4, 10, 16), 'p_lavender': (10, 6, 16), 'p_mint': (4, 12, 12), 'p_candy': (12, 5, 14), 'p_peach': (14, 9, 6)}


TIMING = {'chill': dict(impact=0.6, beatpulse=0.12, zoom=0.03, zoom_all=False, roll=0.0, chroma=0, flash=0.55),
          'mid': dict(impact=0.8, beatpulse=0.2, zoom=0.045, zoom_all=True, roll=0.35, chroma=2, flash=0.65),
          'hype': dict(impact=1.0, beatpulse=0.28, zoom=0.06, zoom_all=True, roll=0.6, chroma=4, flash=0.7)}


def ball_timing(cfg, tempo):
    """justliftballs (23.12.): no text, the perfect timing shows more – lean-in before every drop, snap + white wave through the tunnel
    + lens ring exactly on the beat, the tunnel breathes on every beat. Calm songs calm, fast songs more (his rule since 8.12.)"""
    bpm = tempo / 2 if tempo > 165 else tempo; m = 'chill' if bpm < 100 else 'hype' if bpm > 125 else 'mid'
    cfg.update(TIMING[m]); cfg['timing'] = m; return cfg


def ball_look(cfg, song, theme_idx):
    """justliftballs variety: mostly the classic pastel rainbow, sometimes a new pastel palette, sometimes a palette that
    blends into the rainbow exactly at the big drop; plus a slight background tint and beat-flashing stars (per song, repeatable)"""
    import random, datetime
    r = random.Random(f'{os.path.basename(song)}|{theme_idx}|{datetime.date.today()}'); u = r.random(); pal = r.choice(BALL_PALS)   # same song later -> new look
    if u < 0.35: look = 'classic'
    elif u < 0.6: look = pal; cfg['THEMES'] = [[0.0, pal]]
    else: look = pal + '>drop'; cfg['THEMES'] = [[0.0, pal], [round(float(cfg['BEST']), 3), 'pastel']]    # colour switch exactly on the drop
    cfg['lw'] = round(r.uniform(1.6, 2.1), 2); cfg['RS'] = round(r.uniform(330, 368), 1)      # slight layout variety: line width, core size
    if look != 'classic' and r.random() < 0.7: cfg['bg'] = list(BG_TINT[pal])
    if r.random() < 0.4: cfg['stars'] = r.choice([45, 60, 80])
    cfg['look'] = look + (' +stars' if cfg.get('stars') else '')
    return cfg


NW_TINTS = {'chill': [(0.62, 0.82, 1.0), (1.0, 0.70, 0.82), (0.78, 0.70, 1.0)], 'mid': [(1.0, 1.0, 1.0), (1.0, 0.86, 0.60), (0.66, 1.0, 0.86)],
            'hype': [(0.40, 0.75, 1.0), (1.0, 0.62, 0.36), (1.0, 0.50, 0.78)]}
DOT_ACC = {'chill': [(0.60, 0.78, 1.0), (0.78, 0.66, 1.0)], 'mid': [(0.45, 0.88, 1.0), (0.50, 1.0, 0.75), (1.0, 1.0, 1.0)],
           'hype': [(1.0, 0.30, 0.75), (0.65, 1.0, 0.25), (1.0, 0.55, 0.15), (0.25, 0.85, 1.0)]}
SONAR_ACC = {'chill': [(0.55, 1.0, 0.92), (0.55, 0.78, 1.0), (0.72, 0.92, 1.0)], 'mid': [(0.55, 1.0, 0.92), (0.45, 0.95, 1.0), (0.70, 1.0, 0.82)],
             'hype': [(0.30, 0.95, 1.0), (0.30, 1.0, 0.75), (0.50, 0.72, 1.0)]}
VINYL_GROOVE = [(1.0, 1.0, 1.0), (1.0, 0.88, 0.62), (1.0, 0.78, 0.72), (0.80, 0.90, 1.0)]
VINYL_LABEL = [(0.09, 0.09, 0.10), (0.05, 0.05, 0.06), (0.07, 0.08, 0.12), (0.12, 0.11, 0.11)]


def nw_look(cfg, song, style, tempo, theme_idx):
    """neon-white looks: a few variants per account, matched to the song's tempo (calm songs soft tints, fast songs vivid + more effects)"""
    import random, datetime
    r = random.Random(f'{os.path.basename(song)}|{style}|{theme_idx}|{datetime.date.today()}')
    bpm = tempo / 2 if tempo > 165 else tempo; mood = 'chill' if bpm < 100 else 'hype' if bpm > 125 else 'mid'; v = dict(mood=mood, bpm=round(float(bpm), 1))
    if style == 'halo': v.update(acc=r.choice(NW_TINTS[mood]), dust=r.random() < 0.75, prog_dots=r.random() < 0.4)
    elif style == 'dots': v.update(acc=r.choice(DOT_ACC[mood]), poly=r.choice([6, 6, 8, 3]), lasers={'chill': 10, 'mid': 16, 'hype': 24}[mood])
    elif style == 'sonar': v.update(acc=r.choice(SONAR_ACC[mood]))
    elif style == 'vinyl': v.update(acc=r.choice(VINYL_GROOVE), label=r.choice(VINYL_LABEL), sheen={'chill': 0.45, 'mid': 0.7, 'hype': 1.1}[mood])
    cfg['nw_var'] = v; return cfg


def cut(src, out, w0, dur, music=None):
    """music: seconds of song, then silence up to dur (1-minute videos end with a silent second)."""
    af = 'afade=t=in:st=0:d=0.06' if w0 > 0.01 else 'anull'
    if music: af += f',afade=t=out:st={music - 0.5:.3f}:d=0.5,apad=whole_dur={dur:.3f}'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{w0:.3f}', '-t', f'{(music or dur):.3f}', '-i', src, '-af', af,
                    '-ar', '44100', '-ac', '2', out], check=True)


def window_analysis(A, wd, w0, w1):
    import librosa
    y, sr = librosa.load(os.path.join(wd, 'song.wav'), sr=22050); hop = 256
    rms = librosa.feature.rms(y=y, hop_length=hop)[0]; tr = librosa.frames_to_time(np.arange(len(rms)), sr=sr, hop_length=hop)
    sel = lambda a: [float(x - w0) for x in a if w0 - 0.5 <= x <= w1 + 0.6]
    json.dump(dict(onsets=sel(A['onsets']), rms_t=tr.tolist(), rms=rms.tolist(), beats=[x + 0.02 for x in sel(A['beats'])],
                   accents=sel(A['accents'])), open(os.path.join(wd, 'analysis.json'), 'w'))


def solve(wd):
    r = subprocess.run([PY, R30, 'info'], cwd=wd, capture_output=True, text=True)
    if r.returncode != 0: return None, (r.stderr + r.stdout)[-600:]
    lines = [l for l in r.stdout.splitlines() if l.startswith('[')]
    pat = r'\((?:np\.float64\()?([\d.]+)\)?,\s*(\d+),\s*(?:np\.float64\()?([\d.]+)\)?\)'
    return ([(float(a), int(b), float(c)) for a, b, c in re.findall(pat, lines[-1])] if lines else []), None


def check(cfg, st):
    times = [s[0] for s in st]; hit = lambda T: any(abs(x - T) < 0.03 for x in times)
    outs = [p[1] for p in cfg['PHASES'] if p[0] == 'out']; acc = [a for a in cfg['ACC_ONLY'] if a < 900]
    return [o for o in outs if not hit(o)], [a for a in acc if not hit(a)], not hit(cfg['E_T'])


def fit(wd, cfg, log):
    """Write cfg, run the solver, repair until every drop, accent and the final escape is hit."""
    st = None
    for it in range(8):
        json.dump(cfg, open(os.path.join(wd, 'cfg.json'), 'w'))
        st, err = solve(wd)
        if st is None:
            m = re.search(r'no solution at t=([\d.]+)', err or ''); tt = float(m.group(1)) if m else -1
            acc = [a for a in cfg['ACC_ONLY'] if a < 900]; nxt = [a for a in acc if a > tt]
            if nxt: acc.remove(min(nxt)); cfg['ACC_ONLY'] = acc or [999.0]; log.append(f'solver stuck at {tt:.2f}: dropped accent')
            else: cfg['a0'] = round(cfg.get('a0', -1.1) + 0.37, 3); log.append(f'solver stuck at {tt:.2f}: new start angle')
            continue
        md, ma, me = check(cfg, st)
        if not (md or ma or me): log.append(f'all targets hit after {it} repairs'); return cfg, st, True
        if ma: cfg['ACC_ONLY'] = [a for a in cfg['ACC_ONLY'] if a not in ma] or [999.0]; log.append(f'missed accents {ma}: removed')
        for o in md:
            prev = [h for h in cfg['HOLDS'] if h[0] < o]
            acc_b = [a for a in cfg['ACC_ONLY'] if a < 900 and o - 1.6 < a < o]
            if acc_b: cfg['ACC_ONLY'] = [a for a in cfg['ACC_ONLY'] if a not in acc_b] or [999.0]; log.append(f'missed drop {o}: removed accents before')
            elif prev and prev[-1][1] - prev[-1][0] > 0.9:
                h = prev[-1]; h[1] = round(h[0] + 0.75 * (h[1] - h[0]), 3); log.append(f'missed drop {o}: shortened hold {h}')
            else: cfg['a0'] = round(cfg.get('a0', -1.1) - 0.29, 3); log.append(f'missed drop {o}: new start angle')
        if me and not md:
            cfg['ACC_ONLY'] = [a for a in cfg['ACC_ONLY'] if not (cfg['E_T'] - 1.3 < a < cfg['E_T'])] or [999.0]
            log.append('missed final escape: cleared accents before it')
    return cfg, st, False


def render(wd, out, skin=None):
    script = os.path.join(HERE, f'skin_{skin}.py') if skin else R30
    subprocess.run([PY, R30, 'audio'], cwd=wd, check=True, capture_output=True)
    ps = [subprocess.Popen([PY, script, 'part', str(k), '2'], cwd=wd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) for k in range(2)]
    for p in ps:
        _, e = p.communicate()
        if p.returncode != 0: raise RuntimeError(e.decode()[-500:])
    open(os.path.join(wd, 'l.txt'), 'w').write('file p21_0.mp4\nfile p21_1.mp4\n')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-i', 'l.txt', '-i', 'audio_fx.wav', '-c:v', 'copy', '-c:a', 'aac',
                    '-b:a', '192k', '-shortest', '-movflags', '+faststart', out], cwd=wd, check=True)


def run(song, wd, variants=('balls', 'bruv'), theme_idx=0, do_render=False, fixed=None, a0_shift=0.0, avoid_w0=None, total=None, short=None):
    """total=61: 1-minute video (60 s music + silent end), exact length. short=14: ~14 s short version (B3 test, 23.12.)."""
    os.makedirs(wd, exist_ok=True)
    A = analyze(song, cache=os.path.join(wd, 'full_feat.npz')); S = Song(A)
    if total:
        w0, ET, drops, hook = choose_window_long(S, avoid=avoid_w0, music=total - 1.0)
        music = min(total - 1.0, S.dur - w0)
    else: w0, ET, drops, hook = choose_window(S, fixed=fixed, avoid=avoid_w0, short=short); music = None
    tl, w0 = build(S, w0, ET, drops, hook, total=total)
    base = json.load(open(os.path.join(HERE, 'base_cfg.json')))
    res = dict(song=os.path.basename(song), music=music, w0=round(w0, 3), length=tl['T_END'], tempo=round(S.tempo, 1),
               drops=[p[1] for p in tl['PHASES'] if p[0] == 'out'], variants={})
    for vn in variants:
        V = VARIANTS[vn]; vd = os.path.join(wd, vn); os.makedirs(vd, exist_ok=True)
        if vn == variants[0]:
            cut(song, os.path.join(vd, 'song.wav'), w0, tl['T_END'] + 0.6, music); window_analysis(A, vd, w0, w0 + tl['T_END'])
        else:
            for f in ('song.wav', 'analysis.json', 'feat.npz', 'eq.npz'):
                src = os.path.join(wd, variants[0], f)
                if os.path.exists(src): shutil.copy(src, vd)
        cfg = dict(base); cfg.update(json.loads(json.dumps(tl)))
        cfg['lw'] = 1.5 if V.get('skin') in ('space', 'neo', 'ocean', 'nw') else 1.8; cfg['ball_draw'] = 1.3
        if V.get('style'): cfg['nw_style'] = V['style']; nw_look(cfg, song, V['style'], S.tempo, theme_idx)
        cfg['a0'] = round(V['a0'] + a0_shift, 3); cfg['gn'] = round(tl['gn'] + V['dgn'], 3)
        cfg['THEMES'] = [[0.0, V['theme'] or THEMES[theme_idx % len(THEMES)]]]
        if vn == 'balls': ball_look(cfg, song, theme_idx); ball_timing(cfg, S.tempo)
        cfg['space_pal'] = ['ember', 'aqua', 'rose'][theme_idx % 3]; cfg['neo_pal'] = ['sunset', 'ice', 'lime'][theme_idx % 3]; cfg['ocean_pal'] = ['deep', 'reef', 'arctic'][theme_idx % 3]
        log = []; cfg, st, ok = fit(vd, cfg, log)
        info = dict(ok=ok, log=log, streaks=[(round(a, 2), b, round(c, 2)) for a, b, c in (st or [])])
        if do_render and st:
            out = os.path.abspath(os.path.join(wd, f'{vn}.mp4')); render(vd, out, V.get('skin')); info['video'] = out
            if total:                                                    # exact length, e.g. 61.000 s
                tmp = out[:-4] + '_full.mp4'; os.replace(out, tmp)
                subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', tmp, '-t', f'{total:.3f}', '-c', 'copy', '-movflags', '+faststart', out], check=True)
                os.remove(tmp)
        res['variants'][vn] = info
    json.dump(res, open(os.path.join(wd, 'result.json'), 'w'), indent=1)
    return res


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('song'); ap.add_argument('workdir')
    ap.add_argument('--variants', default='balls,bruv'); ap.add_argument('--theme', type=int, default=0)
    ap.add_argument('--render', action='store_true'); ap.add_argument('--fixed', default=None)
    a = ap.parse_args()
    fx = tuple(float(x) for x in a.fixed.split(',')) if a.fixed else None
    r = run(a.song, a.workdir, tuple(a.variants.split(',')), a.theme, a.render, fx)
    print(json.dumps(r))
