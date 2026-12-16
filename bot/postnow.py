# Render one song again with the current design and post it right away on both accounts.
#   python -m bot.postnow s0003        (song id)
import os, sys, hashlib, datetime as dt
from .common import P, ROOT, TZNAME, ACCOUNTS, NAMES, load, song_by_id, now, send
from . import zernio, captions
from .daily import for_tiktok
sys.path.insert(0, os.path.join(ROOT, 'engine'))
import run_song

sid = sys.argv[1]; st = load(); s = song_by_id(st, sid)
tag = 'now-' + now().strftime('%Y%m%d-%H%M'); wd = P('work', tag)
print('Rendere', s.get('title') or s['orig'], '… (ca. 6–8 Min.)', flush=True)
res = run_song.run(s['file'], wd, ('balls', 'bruv'), theme_idx=st.get('pal_i', 0), do_render=True)
t0 = now() + dt.timedelta(minutes=4)
for v, extra in (('balls', 0), ('bruv', 4)):
    out = os.path.join(wd, f'{NAMES[v]}_tt.mp4'); for_tiktok(res['variants'][v]['video'], out, v)
    cap = captions.make(v, s.get('title'), s.get('artist'), seed=tag + v)
    when = (t0 + dt.timedelta(minutes=extra)).replace(tzinfo=None)
    zernio.schedule(ACCOUNTS[v], zernio.upload(out), cap, when, TZNAME, hashlib.sha1((tag + v).encode()).hexdigest())
    print(f'✅ {NAMES[v]} {when:%H:%M}  {cap.splitlines()[0]}', flush=True)
send(f"🧪 Test im neuen Design gepostet: {s.get('title') or s['orig']}")
