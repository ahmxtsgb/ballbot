# Nightly job: English songs -> justliftballs look, German songs -> black-hole look on justliftbruv -> scheduled on TikTok via Zernio
# for tomorrow -> previews + summary in Telegram -> reach check.   python -m bot.daily [--test]
import os, sys, shutil, random, hashlib, subprocess, fcntl, time, datetime as dt
from .common import P, ROOT, DRY, TZNAME, ACCOUNTS, NAMES, LIBS, LIB_OF, LIBNAME, lib_songs, log, now, load, state, song_by_id, label, send, send_video, esc
sys.path.insert(0, os.path.join(ROOT, 'engine'))
import run_song
from . import zernio, captions, songid, monitor

LONG = {'bruv': 61.0}          # /minute an: justliftbruv makes 1-minute videos (60 s music + 1 s silence) from its own 1-minute library
WD = ['Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So']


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


def preview(src):
    dst = src[:-4] + '_preview.mp4'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src, '-vf', 'scale=540:-2,setsar=1', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '30',
                    '-c:a', 'aac', '-b:a', '96k', '-movflags', '+faststart', dst], check=True)
    return dst


def for_tiktok(src, dst, variant='balls'):
    """TikTok's API reportedly rejects/degrades videos above ~10 Mbit/s. Both versions stay under 9 Mbit/s.
    Test 17.12.: justliftballs gets 60 fps, justliftbruv 30 fps with blended frames - we measure which one TikTok plays in HD."""
    vf = "tmix=frames=2:weights='1 1',fps=30,format=yuv420p,setsar=1"    # TikTok plays API uploads at 30 fps anyway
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
    jobs = {}
    with state() as st:
        if st['paused'] and not test: send('⏸ Pausiert – für morgen wird nichts geplant. /weiter schaltet es wieder ein.'); return
        n = 1 if test else len(st['times'])
        long_on = st['bruv_long']
        for v in ('balls', 'bruv'):
            if v == 'bruv' and not long_on:                      # normal mode: same songs as justliftballs
                if 'balls' in jobs: jobs['bruv'] = dict(jobs['balls'], shared=True)
                continue
            lib = LIB_OF[v]; q, pr, cy = LIBS[lib]
            if not lib_songs(st, lib): continue
            ids = (st[pr] + st[q] + [s['id'] for s in lib_songs(st, lib)])[:1] if test else pick(st, n + 2, lib)
            jobs[v] = dict(lib=lib, picks=ids, cycle=st[cy])
        if not jobs: send('⚠️ Ich habe noch keine Songs. Schick mir welche (oder einen Google-Drive-Link).'); return
        pal0, times, offs = st['pal_i'], list(st['times']), st['offset_min']
        songs = {sid: dict(song_by_id(st, sid)) for j in jobs.values() for sid in j['picks']}
    day = (now() + dt.timedelta(days=1)).date()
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
                res = run_song.run(s['file'], os.path.join(day_dir, v, sid), (v,), theme_idx=pal0 + len(done), do_render=True, total=None if job.get('shared') else LONG.get(v),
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
            cap = captions.make(v, s.get('title'), s.get('artist'), seed=f'{tag}-{i}-{v}')
            final = os.path.join(out_dir, f'{i + 1}_{NAMES[v]}_{sid}.mp4'); for_tiktok(res['variants'][v]['video'], final, v)
            status = '🧪'
            if not test:
                try:
                    url = zernio.upload(final)
                    zernio.schedule(ACCOUNTS[v], url, cap, when, TZNAME, hashlib.sha1(f'{tag}|{i}|{v}|{sid}'.encode()).hexdigest())
                    status = '✅'
                except Exception as e:
                    status = '❌'; post_err.append(f'{NAMES[v]} {when:%H:%M}: {esc(str(e)[:160])}'); log.exception('post failed')
            lines.append(f'{status} {when:%H:%M} {esc(label(s))}')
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
                if job.get('shared'): continue
                st[LIBS[job['lib']][0]][:0] = [sid for sid in job['picks'] if sid not in gone]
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
