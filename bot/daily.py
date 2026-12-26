# Nightly job: English songs -> justliftballs look, German songs -> black-hole look on justliftbruv -> scheduled on TikTok via Zernio
# for tomorrow -> previews + summary in Telegram -> reach check.   python -m bot.daily [--test]
import os, sys, shutil, random, hashlib, subprocess, fcntl, time, datetime as dt
from .common import P, ROOT, DRY, TZNAME, ACCOUNTS, ACCOUNTS_OFF, NAMES, LIBS, LIB_OF, LIBNAME, lib_songs, log, now, load, state, song_by_id, label, send, send_video, esc
sys.path.insert(0, os.path.join(ROOT, 'engine'))
import run_song
from . import zernio, captions, songid, monitor

LONG = {'bruv': 61.0}          # /minute an: justliftbruv makes 1-minute videos (60 s music + 1 s silence) from its own 1-minute library
WD = ['Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So']
NO_TEXT = {'balls'}   # 23.12.: justliftballs shows no text at all (no PART/hook/end card) – design and timing only
PART0 = {'balls': 35, 'bruv': 15}   # B4: series number of the next video (≈ number of ball videos each account already has)
HOOKS = {'balls': ['WAIT FOR THE DROP', 'EVERY DROP HITS', 'WATCH THE TIMING'], 'bruv': ['CAN IT ESCAPE?', 'WAIT FOR THE DROP', 'WATCH THE TIMING']}
END = ['COMMENT THE', 'NEXT SONG']
OV_Y = {'balls': 0, 'bruv': 135}    # justliftbruv's HALO look has its 'ESCAPE / rings left' header up there -> texts a bit lower
HIT_VIEWS, HIT_GAP = 25000, 5       # B3 (27.12., was 50k/10 days): a song whose justliftballs video got >= 25k views comes back after >= 5 days (new palette)
HIT_WEEK = 7                        # B3: at most one hit comeback per 7 days
LOOKAHEAD = 15                      # B2: find out the titles of the next 15 songs before picking (Shazam), so named songs can go first


def prefetch_titles(k=LOOKAHEAD):
    """B2: identify the next songs in the queue that were never identified (outside the state lock: Shazam can take a while)"""
    with state() as st:
        cand = [dict(song_by_id(st, sid)) for sid in (st['priority'] + st['queue'])[:60] if song_by_id(st, sid)]
    cand = [s for s in cand if not s.get('idtried') and s.get('lib', 'en') == 'en'][:k]
    found = {}
    for s in cand:
        try: found[s['id']] = songid.identify(s['file'], s.get('orig'))
        except Exception as e: log.warning('prefetch %s: %s', s['id'], e)
    if found:
        with state() as st:
            for sid, (t, a) in found.items():
                x = song_by_id(st, sid)
                if x: x.update(title=t, artist=a, idtried=True)
        log.info('prefetch titles: %s', {k: v[0] for k, v in found.items()})


def find_hits(songs):
    """B2: songs whose justliftballs video reached HIT_VIEWS (title found in the caption), from Zernio's analytics of the last 60 days"""
    if DRY: return {}
    try: posts = zernio.analytics(ACCOUNTS['balls'], (now() - dt.timedelta(days=60)).date().isoformat(), now().date().isoformat())
    except Exception as e: log.warning('hits: %s', e); return {}
    out = {}
    for s in songs:
        t = (s.get('title') or '').lower().strip()
        if len(t) < 4: continue
        v = max([int((p.get('analytics') or {}).get('views') or 0) for p in posts if t in (p.get('content') or '').lower()] or [0])
        if v >= HIT_VIEWS: out[s['id']] = v
    return out


def known_first(st, k, hits, day):
    """B2 (23.12.): songs with a real title before unnamed sounds. At most ONE unnamed sound per day, in the first slot (17:30);
    a former hit (>= HIT_VIEWS, last played >= HIT_GAP days ago) goes into the middle slot (20:30). Only reorders the queue."""
    q = st['queue']; named = [x for x in q if (song_by_id(st, x) or {}).get('title')]; unnamed = [x for x in q if x not in named]
    lim = (day - dt.timedelta(days=HIT_GAP)).isoformat(); hit = None
    if (st.get('hit_last') or '0000') > (day - dt.timedelta(days=HIT_WEEK)).isoformat(): hits = {}     # B3: max 1 comeback per week
    # B3: the most recent hit first (its wave is still running), then by views
    for sid, v in sorted(hits.items(), key=lambda kv: ((song_by_id(st, kv[0]) or {}).get('last_used') or '', kv[1]), reverse=True):
        x = song_by_id(st, sid) or {}
        if (x.get('last_used') or '9999') <= lim and x.get('fails', 0) < 2 and sid not in q[:k + 2]: hit = sid; break
    plan = [unnamed[0]] if (unnamed and named) else []
    if hit: plan.append(hit)
    plan += [x for x in named if x not in plan]; plan = plan[:k + 2]
    if len(plan) < k + 2: plan += [x for x in unnamed if x not in plan][:k + 2 - len(plan)]
    st['queue'] = plan + [x for x in q if x not in plan]
    if hit: st['hit_last'] = day.isoformat()
    return hit


def pick(st, k, lib='en'):
    q, pr, cy = LIBS[lib]; out, refilled = [], False
    while len(out) < k:
        if st[pr]: sid = st[pr].pop(0)
        else:
            if not st[q]:
                if refilled or not lib_songs(st, lib): break
                st[q] = [s['id'] for s in lib_songs(st, lib) if s.get('fails', 0) < 2]; st[cy] += 1; refilled = True
                send(f"🔁 {LIBNAME[lib]}: alle Songs sind durch – Runde {st[cy]} startet wieder bei Song 1 (mit neuen Flugbahnen und Farben).")
                if not st[q]: break
            sid = st[q].pop(0)
        s = song_by_id(st, sid)
        if s and s.get('fails', 0) < 2 and sid not in out: out.append(sid)
    return out


def bruv_pick(st, k, exclude=()):
    """B3 (20.12.): justliftbruv gets its own order through the main library, about half a library away from justliftballs,
    and never a song justliftballs gets on the same day (same song + similar video 30-60 min later looked like a reupload)."""
    valid = [s['id'] for s in lib_songs(st, 'en') if s.get('fails', 0) < 2]
    if not valid: return []
    if 'bruv_queue' not in st:                                         # first run: start half a library away from justliftballs
        nxt = (st['priority'] + st['queue'] + [None])[0]
        k0 = ((valid.index(nxt) if nxt in valid else 0) + len(valid) // 2) % len(valid)
        st['bruv_queue'], st['bruv_done'], st['bruv_cycle'] = valid[k0:] + valid[:k0], [], 1
    q = [x for x in st['bruv_queue'] if x in valid]                    # removed songs out, new songs at the END (21.12.: old order stays)
    q += [x for x in valid if x not in q and x not in st['bruv_done']]; st['bruv_queue'] = q
    out, skipped, refilled = [], [], False
    while len(out) < k:
        if not st['bruv_queue']:
            if refilled: break
            st['bruv_queue'], st['bruv_done'], refilled = list(valid), [], True; st['bruv_cycle'] += 1
        sid = st['bruv_queue'].pop(0)
        (skipped if sid in exclude or sid in out else out).append(sid)
    st['bruv_queue'] = [x for x in dict.fromkeys(skipped + st['bruv_queue']) if x not in out]
    return out


def overlay_filter(ov, dur):
    """B4 (20.12.): series + hook. First ~2.5 s: 'PART 35' + hook at the top (inside TikTok's visible area),
    last ~2.6 s: 'COMMENT THE NEXT SONG'. Texts go through small files (no escaping trouble)."""
    font = os.path.join(ROOT, 'fonts', 'Anton-Regular.ttf'); d = ov['dir']; y0 = ov.get('y0', 0); os.makedirs(d, exist_ok=True); parts = []
    def txt(name, s, size, y, t0, t1, fin=0.0):
        f = os.path.join(d, name + '.txt'); open(f, 'w').write(s)
        a = (f"if(lt(t,{t0 + fin:.2f}),(t-{t0:.2f})/{max(fin, 0.01):.2f},if(gt(t,{t1 - 0.35:.2f}),({t1:.2f}-t)/0.35,1))")
        parts.append(f"drawtext=fontfile='{font}':textfile='{f}':fontsize={size}:fontcolor=white:borderw={max(4, size // 14)}:bordercolor=black@0.75"
                     f":shadowcolor=black@0.5:shadowx=0:shadowy=4:x=(w-text_w)/2:y={y}:enable='between(t,{t0:.2f},{t1:.2f})':alpha='{a}'")
    if ov.get('part'): txt('part', f"PART {ov['part']}", 58, 250 + y0, 0.0, 2.6)
    if ov.get('hook'): txt('hook', ov['hook'], 104, 318 + y0, 0.0, 2.6)
    if ov.get('end') and dur > 8:
        for j, line in enumerate(ov['end']): txt(f'end{j}', line, 84 if j == 0 else 110, 300 + y0 + 106 * j, dur - 2.6, dur - 0.05, fin=0.25)
    return ','.join(parts)


def duration(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path], capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def preview(src):
    dst = src[:-4] + '_preview.mp4'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src, '-vf', 'scale=540:-2,setsar=1', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '30',
                    '-c:a', 'aac', '-b:a', '96k', '-movflags', '+faststart', dst], check=True)
    return dst


def for_tiktok(src, dst, variant='balls', overlay=None):
    """TikTok's API reportedly rejects/degrades videos above ~10 Mbit/s. Both versions stay under 9 Mbit/s.
    Test 17.12.: justliftballs gets 60 fps, justliftbruv 30 fps with blended frames - we measure which one TikTok plays in HD."""
    vf = "tmix=frames=2:weights='1 1',fps=30,format=yuv420p,setsar=1"    # TikTok plays API uploads at 30 fps anyway
    if overlay: vf = vf.replace(',format=', ',' + overlay_filter(overlay, duration(src)) + ',format=')
    fps = '30'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src, '-vf', vf, '-c:v', 'libx264', '-preset', 'slow', '-crf', '20',
                    '-maxrate', '7500k', '-bufsize', '7500k', '-profile:v', 'high', '-level', '4.2', '-r', fps, '-g', str(2 * int(fps)),
                    '-c:a', 'aac', '-b:a', '192k', '-ar', '44100', '-movflags', '+faststart', dst], check=True)


def cleanup():
    lim = time.time() - 2 * 86400
    for base, days in ((P('work'), 2), (P('out'), 10)):
        for d in os.listdir(base):
            p = os.path.join(base, d)
            if os.path.getmtime(p) < time.time() - days * 86400: shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.remove(p)


def run(test=False):
    """justliftballs gets the English library, justliftbruv the German one. Each account renders its own songs."""
    lk = open(P('daily.lock'), 'w')
    try: fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError: send('⏳ Es läuft gerade schon ein Durchgang.'); return
    jobs = {}; hit = None; day = (now() + dt.timedelta(days=1)).date()
    if not test:
        try: prefetch_titles()
        except Exception: log.exception('prefetch failed')
    hits = find_hits(load()['songs']) if not test else {}
    with state() as st:
        if st['paused'] and not test: send('⏸ Pausiert – für morgen wird nichts geplant. /weiter schaltet es wieder ein.'); return
        n = 1 if test else len(st['times'])
        long_on = st['bruv_long']
        for v in ('balls', 'bruv'):
            if v in ACCOUNTS_OFF: continue                      # paused account: no render, no post
            if v == 'bruv' and not long_on:                      # normal mode: main library, but its own order (B3)
                if not lib_songs(st, 'en'): continue
                ids = (st['priority'] + st['queue'] + [s['id'] for s in lib_songs(st, 'en')])[1:2] if test else \
                    bruv_pick(st, n + 2, exclude=set(jobs.get('balls', {}).get('picks', [])))
                if ids: jobs['bruv'] = dict(lib='en', picks=ids, cycle=st.get('bruv_cycle', 1), qkey='bruv_queue')
                continue
            lib = LIB_OF[v]; q, pr, cy = LIBS[lib]
            if not lib_songs(st, lib): continue
            if v == 'balls' and lib == 'en' and not test: hit = known_first(st, n, hits, day)        # B2
            ids = (st[pr] + st[q] + [s['id'] for s in lib_songs(st, lib)])[:1] if test else pick(st, n + 2, lib)
            jobs[v] = dict(lib=lib, picks=ids, cycle=st[cy])
        if not jobs: send('⚠️ Ich habe noch keine Songs. Schick mir welche (oder einen Google-Drive-Link).'); return
        pal0, times, offs = st['pal_i'], list(st['times']), st['offset_min']
        part0 = dict(PART0, **st.get('part', {}))
        songs = {sid: dict(song_by_id(st, sid)) for j in jobs.values() for sid in j['picks']}
    tag = day.isoformat() + ('-test' if test else '')
    day_dir = P('work', tag); out_dir = P('out', tag); os.makedirs(out_dir, exist_ok=True)
    send(f"🎬 {'Test: ' if test else ''}Ich mache jetzt {n * len(jobs)} Video(s) für {WD[day.weekday()]} {day:%d.%m.} – dauert ca. {4 * n * len(jobs) + (5 * n if long_on and 'bruv' in jobs else 0)} Min."
         + ('' if 'bruv' in jobs else '\n⏸ justliftbruv: 1-Minuten-Modus ist an, aber noch keine 1-Minuten-Sounds – pausiert. Schick mir /min und einen Drive-Link.'))
    rnd = random.Random(tag); blocks, failed, post_err, used = [], [], [], {}
    for v, job in jobs.items():
        done = []
        for sid in job['picks']:
            if len(done) >= n: break
            s = songs[sid]; t0 = time.time()
            try:
                res = run_song.run(s['file'], os.path.join(day_dir, v, sid), (v,), theme_idx=pal0 + len(done), do_render=True, total=LONG.get(v) if job['lib'] == 'de' else None,
                                   a0_shift=0.37 * ((job['cycle'] - 1) % 5), avoid_w0=s.get('last_w0') if job['cycle'] > 1 else None)
                if not (res['variants'][v].get('ok') and res['variants'][v].get('video')): raise RuntimeError('Timing-Prüfung nicht bestanden')
                if not s.get('idtried'):
                    s['title'], s['artist'] = songid.identify(s['file'], s.get('orig')); s['idtried'] = True
                done.append((sid, res)); log.info('%s song %s ok in %.0fs', v, sid, time.time() - t0)
            except Exception as e:
                log.exception('song %s failed', sid); failed.append((sid, str(e)[:160]))
        used[v] = done; lines = []
        for i, (sid, res) in enumerate(done):
            s = songs[sid]; hh, mm = map(int, times[i % len(times)].split(':'))
            when = dt.datetime.combine(day, dt.time(hh, mm)) + (dt.timedelta(minutes=rnd.randint(*offs)) if v == 'bruv' else dt.timedelta(0))
            part = part0[v] + i; hook = random.Random(f'{tag}-{i}-{v}-hook').choice(HOOKS[v])
            cap = captions.make(v, s.get('title'), s.get('artist'), seed=f'{tag}-{i}-{v}', part=part,
                                hit_n=(s.get('uses', 0) + 1) if (sid == hit and v == 'balls') else None)          # B3: 'part 2 – you asked'
            final = os.path.join(out_dir, f'{i + 1}_{NAMES[v]}_{sid}.mp4')
            for_tiktok(res['variants'][v]['video'], final, v, overlay=None if v in NO_TEXT else dict(part=part, hook=hook, end=END, y0=OV_Y.get(v, 0), dir=os.path.join(day_dir, v, sid, 'ov')))
            status = '🧪'
            if not test:
                try:
                    url = zernio.upload(final)
                    zernio.schedule(ACCOUNTS[v], url, cap, when, TZNAME, hashlib.sha1(f'{tag}|{i}|{v}|{sid}'.encode()).hexdigest())
                    status = '✅'
                except Exception as e:
                    status = '❌'; post_err.append(f'{NAMES[v]} {when:%H:%M}: {esc(str(e)[:160])}'); log.exception('post failed')
            lines.append(f'{status} {when:%H:%M} {esc(label(s))}' + (' 🔁 Hit kommt wieder' if sid == hit else '') + ('' if s.get('title') else ' (ohne Songnamen)'))
            try: send_video(preview(final), f"{'🧪 TEST · ' if test else ''}{NAMES[v]} · {WD[day.weekday()]} {when:%H:%M}\n{cap}")
            except Exception: log.exception('preview failed')
        blocks.append(f'<b>{NAMES[v]}</b>\n' + ('\n'.join(lines) or '– nichts –') + (f'\n⚠️ Nur {len(done)} von {n} geschafft.' if len(done) < n else ''))
    if 'bruv' not in jobs: blocks.append('<b>justliftbruv</b>\n⏸ pausiert – noch keine 1-Minuten-Sounds')
    if not test:
        with state() as st:
            for v, done in used.items():
                for sid, res in done:
                    s = song_by_id(st, sid)
                    if s: s.update(uses=s.get('uses', 0) + 1, last_w0=res['w0'], last_used=day.isoformat(), title=songs[sid].get('title'),
                                   artist=songs[sid].get('artist'), idtried=True)
            for sid, _ in failed:
                s = song_by_id(st, sid)
                if s: s['fails'] = 2 if 'zu kurz' in _ else s.get('fails', 0) + 1
            gone = {d[0] for dn in used.values() for d in dn} | {f[0] for f in failed}
            for v, job in jobs.items():
                st[job.get('qkey') or LIBS[job['lib']][0]][:0] = [sid for sid in job['picks'] if sid not in gone and sid not in [d[0] for d in used.get(v, [])]]
                qk_ = job.get('qkey') or LIBS[job['lib']][0]; st[qk_] = list(dict.fromkeys(st[qk_]))    # never twice in the queue (round change while picking)
                if job.get('qkey') == 'bruv_queue': st['bruv_done'] += [d[0] for d in used.get(v, [])]
            st['part'] = {v: part0[v] + len(used.get(v, [])) for v in part0}
            st['pal_i'] = pal0 + max([len(d) for d in used.values()] or [0])
            st['last_run'] = now().isoformat(timespec='minutes')
            st['history'] = (st['history'] + [dict(day=day.isoformat(), songs={v: [d[0] for d in dn] for v, dn in used.items()},
                                                   failed=[f[0] for f in failed])])[-200:]
            stats = [f"{LIBNAME[lib]}: {len(lib_songs(st, lib))} Songs · Runde {st[LIBS[lib][2]]} · noch {len(st[LIBS[lib][0]])} offen"
                     for lib in (('en', 'de') if st['bruv_long'] else ('en',))]
    msg = f"{'🧪 Testlauf fertig (nichts gepostet)' if test else '📅 Geplant für ' + WD[day.weekday()] + f' {day:%d.%m.}'}:\n\n" + '\n\n'.join(blocks)
    if failed: msg += '\n\n⚠️ Übersprungen: ' + ', '.join(esc(label(songs[sid])) + f' ({esc(e)})' for sid, e in failed)
    if post_err: msg += '\n\n❌ Posten fehlgeschlagen:\n' + '\n'.join(post_err)
    if not test: msg += '\n\n🎵 ' + '\n🎵 '.join(stats)
    send(msg)
    if not test:
        try: monitor.check()
        except Exception: log.exception('monitor failed')
    try: cleanup()
    except Exception: log.exception('cleanup failed')


if __name__ == '__main__':
    run(test='--test' in sys.argv)
