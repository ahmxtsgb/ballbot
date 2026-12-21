# One-off: plan the missing justliftbruv videos of a day (its own songs of that run, older runs: the justliftballs songs).   python -m bot.bruvfill [YYYY-MM-DD]  (default: tomorrow)
import os, sys, fcntl, random, hashlib, datetime as dt
from .common import P, TZNAME, ACCOUNTS, ACCOUNTS_OFF, NAMES, load, song_by_id, now, label, send, esc
from . import zernio, captions
from .daily import run_song, for_tiktok, preview
from .common import send_video

if 'bruv' in ACCOUNTS_OFF: send('⏸ justliftbruv ist pausiert – ich plane dort nichts.'); raise SystemExit(0)
lk = open(P('daily.lock'), 'w'); print('Warte, bis der 19:00-Lauf fertig ist …', flush=True); fcntl.flock(lk, fcntl.LOCK_EX)
st = load(); arg = [a for a in sys.argv[1:] if len(a) == 10 and a[4] == '-']
day = dt.date.fromisoformat(arg[0]) if arg else (now() + dt.timedelta(days=1)).date(); tag = day.isoformat()
try:                                                                     # skip songs justliftbruv already has for that day
    have = [p for p in zernio._req('GET', '/posts', params={'status': 'scheduled', 'limit': 100}).get('posts', [])
            if ACCOUNTS['bruv'] in str(p.get('platforms')) and str(p.get('scheduledFor', '')).startswith(tag[:8])]
except Exception: have = []
h = next((x for x in reversed(st['history']) if x['day'] == tag), None)
ids = ((h['songs'].get('bruv') or h['songs'].get('balls')) if isinstance(h and h['songs'], dict) else (h or {}).get('songs')) or []   # own songs since B3
if not ids: sys.exit('Kein Lauf für morgen gefunden.')
rnd = random.Random(tag + 'fill'); out_dir = P('out', tag); os.makedirs(out_dir, exist_ok=True); lines = []
for i, sid in enumerate(ids):
    s = song_by_id(st, sid)
    if s.get('title') and any(s['title'] in str(p.get('content', '')) for p in have):
        print('schon geplant:', label(s), flush=True); lines.append(f'✅ schon geplant: {esc(label(s))}'); continue
    hh, mm = map(int, st['times'][i % len(st['times'])].split(':'))
    when = dt.datetime.combine(day, dt.time(hh, mm)) + dt.timedelta(minutes=rnd.randint(*st['offset_min']))
    if when < now().replace(tzinfo=None) + dt.timedelta(minutes=12):            # never post an old slot right away
        print('⏭ schon vorbei:', label(s), flush=True); lines.append(f'⏭ {when:%H:%M} schon vorbei: {esc(label(s))}'); continue
    print('Rendere', label(s), '…', flush=True)
    try:
        res = None
        for k in range(3):                                               # other start angle if the timing check fails
            res = run_song.run(s['file'], P('work', tag, 'fill', sid, str(k)), ('bruv',), theme_idx=st['pal_i'] + i, do_render=True, a0_shift=0.41 * k)
            if res['variants']['bruv'].get('ok') and res['variants']['bruv'].get('video'): break
        if not res['variants']['bruv'].get('video'): raise RuntimeError('Timing-Prüfung nicht bestanden')
        cap = captions.make('bruv', s.get('title'), s.get('artist'), seed=f'{tag}-{i}-bruv')
        final = os.path.join(out_dir, f'{i + 1}_{NAMES["bruv"]}_{sid}.mp4'); for_tiktok(res['variants']['bruv']['video'], final, 'bruv')
        zernio.schedule(ACCOUNTS['bruv'], zernio.upload(final), cap, when, TZNAME, hashlib.sha1(f'{tag}|{i}|bruv|{sid}'.encode()).hexdigest())
        send_video(preview(final), f'justliftbruv · {when:%H:%M}\n{cap}'); lines.append(f'✅ {when:%H:%M} {esc(label(s))}')
        print(f'✅ {when:%H:%M} {label(s)}', flush=True)
    except Exception as e:
        lines.append(f'❌ {esc(label(s))}: {esc(str(e)[:120])}'); print('❌', label(s), e, flush=True)
send('<b>justliftbruv</b> für morgen nachgeplant:\n' + '\n'.join(lines))
