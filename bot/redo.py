# Re-post one day's videos in the TikTok-friendly 30-fps version.   python -m bot.redo 2026-12-16
# Slots whose time has passed go out in a few minutes; the rest at their normal times.
import os, sys, glob, random, hashlib, datetime as dt
from .common import P, TZ, TZNAME, ACCOUNTS, NAMES, load, song_by_id, now, send, log
from . import zernio, captions
from .daily import for_tiktok

tag = sys.argv[1]; day = dt.date.fromisoformat(tag[:10]); st = load()
rnd = random.Random(tag); soon = now() + dt.timedelta(minutes=4); n = 0
slots = sorted({int(os.path.basename(f).split('_')[0]) for f in glob.glob(P('out', tag, '*_*_s*.mp4')) if 'preview' not in f and '_tt' not in f})
for i in [s - 1 for s in slots]:
    hh, mm = map(int, st['times'][i % len(st['times'])].split(':'))
    base_t = dt.datetime.combine(day, dt.time(hh, mm), tzinfo=TZ)
    for v in ('balls', 'bruv'):
        when = base_t + (dt.timedelta(minutes=rnd.randint(*st['offset_min'])) if v == 'bruv' else dt.timedelta(0))
        src = [f for f in glob.glob(P('out', tag, f'{i + 1}_{NAMES[v]}_s*.mp4')) if 'preview' not in f and '_tt' not in f][0]
        sid = os.path.basename(src).split('_')[-1][:-4]; s = song_by_id(st, sid) or {}
        if when < soon: when = soon + dt.timedelta(minutes=3 if v == 'bruv' else 0)
        tt = src[:-4] + '_tt.mp4'; for_tiktok(src, tt, v)
        cap = captions.make(v, s.get('title'), s.get('artist'), seed=f'{tag}-{i}-{v}')
        url = zernio.upload(tt)
        zernio.schedule(ACCOUNTS[v], url, cap, when.replace(tzinfo=None), TZNAME, hashlib.sha1(f'redo|{tag}|{i}|{v}|{sid}'.encode()).hexdigest())
        print(f'✅ {NAMES[v]} {when:%H:%M}  {cap.splitlines()[0]}'); n += 1
send(f'🔁 {n} Videos in der neuen 30-fps-Version neu eingeplant.')
