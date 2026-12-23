# One-off: (re)plan the missing videos of a day for justliftbruv (default) or justliftballs ('balls'), with the songs of that day's run.
#   python -m bot.bruvfill [YYYY-MM-DD] [balls]   (default: tomorrow, justliftbruv)
import os, sys, fcntl, random, hashlib, datetime as dt
from .common import P, TZNAME, ACCOUNTS, ACCOUNTS_OFF, NAMES, load, song_by_id, now, label, send, esc
from . import zernio, captions
from .daily import run_song, for_tiktok, preview
from .common import send_video

V = 'balls' if 'balls' in sys.argv[1:] else 'bruv'
if V in ACCOUNTS_OFF: send(f'⏸ {NAMES[V]} ist pausiert – ich plane dort nichts.'); raise SystemExit(0)
lk = open(P('daily.lock'), 'w'); print('Warte, bis der 19:00-Lauf fertig ist …', flush=True); fcntl.flock(lk, fcntl.LOCK_EX)
st = load(); arg = [a for a in sys.argv[1:] if len(a) == 10 and a[4] == '-']
day = dt.date.fromisoformat(arg[0]) if arg else (now() + dt.timedelta(days=1)).date(); tag = day.isoformat()
try:                                                                     # skip songs justliftbruv already has for that day
    have = [p for p in zernio._req('GET', '/posts', params={'status': 'scheduled', 'limit': 100}).get('posts', [])
            if ACCOUNTS[V] in str(p.get('platforms')) and str(p.get('scheduledFor', '')).startswith(tag[:8])]
except Exception: have = []
h = next((x for x in reversed(st['history']) if x['day'] == tag), None)
ids = ((h['songs'].get(V) or h['songs'].get('balls')) if isinstance(h and h['songs'], dict) else (h or {}).get('songs')) or []   # own songs since B3
if not ids: sys.exit('Kein Lauf für morgen gefunden.')
rnd = random.Random(tag + 'fill'); out_dir = P('out', tag); os.makedirs(out_dir, exist_ok=True); lines = []
for i, sid in enumerate(ids):
    s = song_by_id(st, sid)
    if s.get('title') and any(s['title'] in str(p.get('content', '')) for p in have):
        print('schon geplant:', label(s), flush=True); lines.append(f'✅ schon geplant: {esc(label(s))}'); continue
    hh, mm = map(int, st['times'][i % len(st['times'])].split(':'))
    when = dt.datetime.combine(day, dt.time(hh, mm)) + (dt.timedelta(minutes=rnd.randint(*st['offset_min'])) if V == 'bruv' else dt.timedelta(0))
    if when < now().replace(tzinfo=None) + dt.timedelta(minutes=12):            # never post an old slot right away
        print('⏭ schon vorbei:', label(s), flush=True); lines.append(f'⏭ {when:%H:%M} schon vorbei: {esc(label(s))}'); continue
    print('Rendere', label(s), '…', flush=True)
    try:
        res = None
        for k in range(3):                                               # other start angle if the timing check fails
            res = run_song.run(s['file'], P('work', tag, 'fill', V, sid, str(k)), (V,), theme_idx=st['pal_i'] + i, do_render=True, a0_shift=0.41 * k)
            if res['variants'][V].get('ok') and res['variants'][V].get('video'): break
        if not res['variants'][V].get('video'): raise RuntimeError('Timing-Prüfung nicht bestanden')
        cap = captions.make(V, s.get('title'), s.get('artist'), seed=f'{tag}-{i}-{V}')
        final = os.path.join(out_dir, f'{i + 1}_{NAMES[V]}_{sid}_neu.mp4'); for_tiktok(res['variants'][V]['video'], final, V)
        zernio.schedule(ACCOUNTS[V], zernio.upload(final), cap, when, TZNAME, hashlib.sha1(f'{tag}|{i}|{V}|{sid}|fill2'.encode()).hexdigest())
        send_video(preview(final), f'{NAMES[V]} · {when:%H:%M}\n{cap}'); lines.append(f'✅ {when:%H:%M} {esc(label(s))}')
        print(f'✅ {when:%H:%M} {label(s)}', flush=True)
    except Exception as e:
        lines.append(f'❌ {esc(label(s))}: {esc(str(e)[:120])}'); print('❌', label(s), e, flush=True)
send(f'<b>{NAMES[V]}</b> für {day:%d.%m.} (neu) geplant:\n' + '\n'.join(lines))
