# One-off: plan justliftbruv for tomorrow with the songs justliftballs got in tonight's run.   python -m bot.bruvfill
import os, sys, fcntl, random, hashlib, datetime as dt
from .common import P, TZNAME, ACCOUNTS, NAMES, load, song_by_id, now, label, send, esc
from . import zernio, captions
from .daily import run_song, for_tiktok, preview
from .common import send_video

lk = open(P('daily.lock'), 'w'); print('Warte, bis der 19:00-Lauf fertig ist …', flush=True); fcntl.flock(lk, fcntl.LOCK_EX)
st = load(); day = (now() + dt.timedelta(days=1)).date(); tag = day.isoformat()
h = next((x for x in reversed(st['history']) if x['day'] == tag), None)
ids = (h['songs'].get('balls') if isinstance(h and h['songs'], dict) else (h or {}).get('songs')) or []
if not ids: sys.exit('Kein Lauf für morgen gefunden.')
rnd = random.Random(tag + 'fill'); out_dir = P('out', tag); os.makedirs(out_dir, exist_ok=True); lines = []
for i, sid in enumerate(ids):
    s = song_by_id(st, sid); print('Rendere', label(s), '…', flush=True)
    try:
        res = run_song.run(s['file'], P('work', tag, 'fill', sid), ('bruv',), theme_idx=st['pal_i'] + i, do_render=True)
        hh, mm = map(int, st['times'][i % len(st['times'])].split(':'))
        when = dt.datetime.combine(day, dt.time(hh, mm)) + dt.timedelta(minutes=rnd.randint(*st['offset_min']))
        cap = captions.make('bruv', s.get('title'), s.get('artist'), seed=f'{tag}-{i}-bruv')
        final = os.path.join(out_dir, f'{i + 1}_{NAMES["bruv"]}_{sid}.mp4'); for_tiktok(res['variants']['bruv']['video'], final, 'bruv')
        zernio.schedule(ACCOUNTS['bruv'], zernio.upload(final), cap, when, TZNAME, hashlib.sha1(f'{tag}|{i}|bruv|{sid}'.encode()).hexdigest())
        send_video(preview(final), f'justliftbruv · {when:%H:%M}\n{cap}'); lines.append(f'✅ {when:%H:%M} {esc(label(s))}')
        print(f'✅ {when:%H:%M} {label(s)}', flush=True)
    except Exception as e:
        lines.append(f'❌ {esc(label(s))}: {esc(str(e)[:120])}'); print('❌', label(s), e, flush=True)
send('<b>justliftbruv</b> für morgen nachgeplant:\n' + '\n'.join(lines))
