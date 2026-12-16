# Re-post videos of one day in the current TikTok export.
#   python -m bot.redo 2026-12-16 --slots 2,3 --now 2     (slot 2 right away, slot 3 at its normal time)
import os, sys, glob, random, hashlib, argparse, datetime as dt
from .common import P, TZ, TZNAME, ACCOUNTS, NAMES, load, song_by_id, now, send
from . import zernio, captions
from .daily import for_tiktok

ap = argparse.ArgumentParser(); ap.add_argument('tag'); ap.add_argument('--slots', default=''); ap.add_argument('--now', default='')
a = ap.parse_args(); tag = a.tag; day = dt.date.fromisoformat(tag[:10]); st = load()
only = {int(x) for x in a.slots.split(',') if x}; asap = {int(x) for x in a.now.split(',') if x}
rnd = random.Random(tag); soon = now() + dt.timedelta(minutes=4); n = 0
files = [f for f in glob.glob(P('out', tag, '*_*_s*.mp4')) if not any(k in f for k in ('preview', '_tt', '_60'))]
for i in sorted({int(os.path.basename(f).split('_')[0]) - 1 for f in files}):
    hh, mm = map(int, st['times'][i % len(st['times'])].split(':'))
    base_t = dt.datetime.combine(day, dt.time(hh, mm), tzinfo=TZ)
    for v in ('balls', 'bruv'):
        when = base_t + (dt.timedelta(minutes=rnd.randint(*st['offset_min'])) if v == 'bruv' else dt.timedelta(0))
        if only and i + 1 not in only: continue
        src = [f for f in files if os.path.basename(f).startswith(f'{i + 1}_{NAMES[v]}_')][0]
        sid = os.path.basename(src).split('_')[-1][:-4]; s = song_by_id(st, sid) or {}
        if i + 1 in asap or when < soon: when = soon + dt.timedelta(minutes=3 if v == 'bruv' else 0)
        tt = src[:-4] + '_tt.mp4'; for_tiktok(src, tt, v); url = zernio.upload(tt)
        for k in range(4):                                  # new caption variant if Zernio sees a duplicate
            cap = captions.make(v, s.get('title'), s.get('artist'), seed=f'{tag}-{i}-{v}-r{k + 2}')
            pid = zernio.schedule(ACCOUNTS[v], url, cap, when.replace(tzinfo=None), TZNAME,
                                  hashlib.sha1(f'redo{k + 2}|{tag}|{i}|{v}|{sid}|{when}'.encode()).hexdigest())
            if pid and pid != 'duplicate': break
        print(f'✅ {NAMES[v]} {when:%H:%M}  {cap.splitlines()[0]}', flush=True); n += 1
send(f'🔁 {n} Videos neu eingeplant (neues TikTok-Format).')
