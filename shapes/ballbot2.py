#!/usr/bin/env python3
"""Ball-Bot 2: letballout (synthwave look) + ocean account (deep-ocean look), both with the STREAK counter.
Same engine as the ball bot, songs in REVERSE order (so the two bots never post the same song on the same day).
Separate from everything else: own env (/etc/ballbot2.env), own data (/srv/ballbot2), own time (01:00).
Reads (never writes) the ball bot's song library + titles and its Telegram owner.
   /opt/ballbot/venv/bin/python shapes/ballbot2.py          nightly run (plans today)
   ... --now        1 song -> both accounts, posted in ~5 min
   ... --accounts   list the TikTok accounts of the Zernio key
   ... --catchup    LOOP accounts only: today's remaining times (or one extra post tonight)
Since 24.12. evening letballout posts LOOP videos instead (shapes/multi/loop.py: balls multiply in a circle until it bursts and
rebuilds, many machines in the same look, no music). B2_LOOP = accounts that post LOOP videos, B2_LOOP_DAYS = days per machine."""
import os, sys, json, time, random, hashlib, fcntl, subprocess, datetime as dt, logging, glob
from zoneinfo import ZoneInfo
import requests

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'engine')); sys.path.insert(1, os.path.join(HERE, 'multi')); sys.path.insert(2, os.path.dirname(HERE))
from bot.captions import escape_tags, five                                   # 24.12.: same hashtags as justliftballs (escape ball), max 5
DATA = os.environ.get('B2_DATA', '/srv/ballbot2'); os.makedirs(os.path.join(DATA, 'out'), exist_ok=True)
KEY = os.environ.get('B2_ZERNIO_KEY', '')
ACC = {'neo': os.environ.get('B2_NEO_ID', ''), 'ocean': os.environ.get('B2_OCEAN_ID', '')}
NAMES = {'neo': os.environ.get('B2_NEO_NAME', 'letballout'), 'ocean': os.environ.get('B2_OCEAN_NAME', 'ocean')}
ICON = {'neo': '🔁', 'ocean': '🌊'}
TIMES = os.environ.get('B2_TIMES', '11:30 15:30 19:30').split()
KNOWN_GAP = int(os.environ.get('B2_KNOWN_GAP', '10'))     # B1 (23.12.): every 2nd post a known song justliftballs played >= 10 days ago
SHORT_UNTIL = os.environ.get('SHORT_UNTIL', '2026-12-26')  # B3 (23.12.): first slot = ~14 s short version until this day
SHORT_LEN = float(os.environ.get('SHORT_LEN', '14'))
LIB = os.environ.get('B2_LIBRARY', '/srv/ballbot/state.json')
TZN = 'Europe/Berlin'; TZ = ZoneInfo(TZN); BASE = 'https://zernio.com/api/v1'; DRY = os.environ.get('B2_DRY') == '1'
TG = os.environ.get('TELEGRAM_TOKEN', '')
LOOP = set(os.environ.get('B2_LOOP', 'neo').split()); LOOP_DAYS = max(1, int(os.environ.get('B2_LOOP_DAYS', '1')))
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s',
                    handlers=[logging.StreamHandler(), logging.FileHandler(os.path.join(DATA, 'ballbot2.log'))])
log = logging.getLogger('b2')
TIKTOK = dict(privacy_level='PUBLIC_TO_EVERYONE', allow_comment=True, allow_duet=True, allow_stitch=True,
              content_preview_confirmed=True, express_consent_given=True)


def owner():
    try: return json.load(open('/srv/ballbot/state.json')).get('owner_chat')
    except Exception: return None


def tg_video_meta(path):
    """width/height/duration + a small 9:16 thumbnail for sendVideo, so Telegram never has to guess the format
    (without them the Telegram app sometimes shows a video stretched - happened 18.12. with Another Love)"""
    try:
        r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height:format=duration',
                            '-of', 'json', path], capture_output=True, text=True, timeout=60)
        j = json.loads(r.stdout); s = j['streams'][0]
        meta = dict(width=str(s['width']), height=str(s['height']), duration=str(max(1, int(round(float(j['format']['duration']))))))
    except Exception: return {}, None
    thumb = path[:-4] + '_thumb.jpg'
    try: subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', '1', '-i', path, '-frames:v', '1', '-vf', 'scale=-2:320,setsar=1', '-q:v', '5', thumb],
                        check=True, timeout=60)
    except Exception: thumb = None
    return meta, thumb


def tg(text, video=None):
    chat = owner()
    if DRY or not TG or not chat: log.info('TG %s', text[:200]); return
    try:
        if video:
            meta, thumb = tg_video_meta(video)
            with open(video, 'rb') as f:
                files = {'video': f}
                if thumb: files['thumb'] = open(thumb, 'rb'); meta['thumbnail'] = 'attach://thumb'
                try: requests.post(f'https://api.telegram.org/bot{TG}/sendVideo', data=dict(chat_id=chat, caption=text[:1000], supports_streaming='true', **meta),
                                   files=files, timeout=300)
                finally:
                    if thumb: files['thumb'].close(); os.remove(thumb)
        else: requests.post(f'https://api.telegram.org/bot{TG}/sendMessage', data=dict(chat_id=chat, text=text), timeout=60)
    except Exception as e: log.warning('telegram: %s', e)


def zr(method, path, **kw):
    if DRY: log.info('ZERNIO %s %s', method, path); return {'publicUrl': 'https://dry/x.mp4', 'uploadUrl': None, 'accounts': []}
    h = dict(kw.pop('headers', {})); h['Authorization'] = f'Bearer {KEY}'; last = ''
    for i in range(4):
        try:
            r = requests.request(method, BASE + path, headers=h, timeout=120, **kw)
            if r.status_code == 409: return {'duplicate': True}
            if r.status_code < 500 and r.status_code != 429:
                if r.status_code >= 400: raise RuntimeError(f'Zernio {r.status_code}: {r.text[:300]}')
                return r.json()
            last = f'{r.status_code} {r.text[:200]}'
        except requests.RequestException as e: last = str(e)
        time.sleep(6 * (i + 1))
    raise RuntimeError(f'Zernio {method} {path}: {last}')


def upload(path):
    pre = zr('POST', '/media/presign', json={'filename': os.path.basename(path), 'contentType': 'video/mp4', 'size': os.path.getsize(path)})
    if DRY: return pre['publicUrl']
    for i in range(3):
        try:
            with open(path, 'rb') as f: r = requests.put(pre['uploadUrl'], data=f, headers={'Content-Type': 'video/mp4'}, timeout=1200)
            if r.status_code < 300: return pre['publicUrl']
        except requests.RequestException as e: log.warning('upload: %s', e)
        time.sleep(8)
    raise RuntimeError('Upload zu Zernio fehlgeschlagen')


def schedule(acc, url, caption, when, key):
    body = {'content': caption, 'mediaItems': [{'type': 'video', 'url': url}], 'platforms': [{'platform': 'tiktok', 'accountId': acc}],
            'scheduledFor': when.strftime('%Y-%m-%dT%H:%M:%S'), 'timezone': TZN, 'tiktokSettings': TIKTOK}
    return zr('POST', '/posts', json=body, headers={'Idempotency-Key': key})


def for_tiktok(src, dst):
    """Same export as the ball bot (30 fps with soft frame blend, under 7.5 Mbit/s)."""
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src, '-vf', "tmix=frames=2:weights='1 1',fps=30,format=yuv420p,setsar=1",
                    '-c:v', 'libx264', '-preset', 'slow', '-crf', '20', '-maxrate', '7500k', '-bufsize', '7500k', '-profile:v', 'high',
                    '-level', '4.2', '-r', '30', '-g', '60', '-c:a', 'aac', '-b:a', '192k', '-ar', '44100', '-movflags', '+faststart', dst], check=True)


def preview(src):
    dst = src[:-4] + '_p.mp4'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src, '-vf', 'scale=540:-2,setsar=1', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '30',
                    '-c:a', 'aac', '-b:a', '96k', '-movflags', '+faststart', dst], check=True); return dst


CAP = {'neo': ['{t} but it’s a spinning record 💿', 'wait for the drop… {t} 🎶', '{t} on vinyl 💿 can the ball escape?', 'now playing: {t} 🎧',
               '{t} 💿 did the drop hit?', 'can it escape before {t} ends? 💿', '{t} but every drop breaks a ring 🎶', 'put your headphones on: {t} 🎧'],
       'ocean': ['{t} but it’s a deep-sea sonar 🌊', 'escape the deep… {t} 🔊', 'can it reach the surface? {t} 🌊', '{t} × sonar 🌊',
                 '{t} 🌊 did the drop hit?', 'every drop = one ring up 🔊 {t}', 'diving with {t} 🌊 can it escape?', 'headphones on: {t} 🔊']}
CAP_NO = {'neo': ['wait for the drop… 🎶', 'now playing… can it escape? 💿', 'did this drop hit? 💿', 'which song should be next? 👇',
                  'can it escape on every beat? 🎶', 'headphones on 🎧 wait for the drop'],
          'ocean': ['escape the deep 🌊', 'can it reach the surface? 🔊', 'did this drop hit? 🌊', 'which song should be next? 👇',
                    'every drop = one ring up 🔊', 'headphones on 🎧 escape the deep']}
TAGS = {'neo': ['#vinyl', '#satisfying', '#beatdrop', '#fyp', '#musicvisualizer'],
        'ocean': ['#ocean', '#satisfying', '#oddlysatisfying', '#foryou', '#beatsync']}


CAP_LOOP = ['how many balls until the circle breaks? 🤯', 'watch till the end 💥', '1 ball… then this happened 😳', 'every pad = ×{k} 😮 wait for it',
            'the machine never stops 🔁', 'can the circle hold them all? 🤔', 'this got out of hand fast 💥', '1 → {n} balls in {s} seconds 🤯',
            'guess how many balls 👇', 'satisfying until it breaks 💥', 'which machine should be next? 👇', 'the ending gets me every time 🔁']
TAGS_LOOP = ['#satisfying', '#oddlysatisfying', '#physics', '#simulation', '#loop', '#fyp', '#foryou', '#satisfyingvideo', '#asmr', '#physicssimulation']


def pick_cap(st, key, lst, rnd, avoid=2):
    """B4 (23.12.): never the same caption template as one of the last posts of this account"""
    hist = st.setdefault('cap_hist', {}).setdefault(key, [])
    free = [i for i in range(len(lst)) if i not in hist[-avoid:]] or list(range(len(lst)))
    i = rnd.choice(free); hist.append(i); del hist[:-10]; return lst[i]


def caption(v, s, rnd, st=None):
    t = s.get('title')
    if st is not None: txt = pick_cap(st, v + ('_t' if t else '_n'), CAP[v] if t else CAP_NO[v], rnd).format(t=t)
    else: txt = rnd.choice(CAP[v]).format(t=t) if t else rnd.choice(CAP_NO[v])
    return txt + '\n' + ' '.join(escape_tags(rnd, t))


def load():
    try: return json.load(open(os.path.join(DATA, 'state.json')))
    except FileNotFoundError: return dict(pos=0, round=1, history=[], fails={})


def save(st):
    tmp = os.path.join(DATA, 'state.tmp'); json.dump(st, open(tmp, 'w'), indent=1, ensure_ascii=False); os.replace(tmp, os.path.join(DATA, 'state.json'))


def migrate_order(st, lib):
    """21.12.: position pointer -> queue. Keeps the old order (library reversed), new songs go to the END, and nothing is repeated at
    the switch: rebuilds what this round already used from the history (pos per day) + each song's 'added' time. Returns (queue, done)."""
    def rev_at(day): lim = day[:10] + 'T01:30:00'; return [x['id'] for x in lib if (x.get('added') or '') <= lim][::-1]
    used, prev = [], 0
    try:
        for h in st.get('history', []):
            if 'pos' not in h: continue
            L = rev_at(h['day']); p = int(h['pos'])
            if p < prev: used = L[:p]                                            # a new round started in that run
            else: used += L[prev:p]
            prev = p
    except Exception as e:
        log.warning('order migration: %s', e); used = []
    now_rev = [x['id'] for x in lib][::-1]; pos = min(int(st.get('pos', 0)), len(now_rev))
    done = [x for x in dict.fromkeys(used or now_rev[:pos]) if x in now_rev]
    queue = [x for x in now_rev[pos:] if x not in done] + [x for x in now_rev[:pos][::-1] if x not in done]
    log.info('order migration: %d used this round, %d still to come', len(done), len(queue)); return queue, done


def base_order(v, ids):
    """order of a new round: letballout the old order (library reversed), justproductslift the same order but started half-way"""
    r = ids[::-1]; h = len(r) // 2
    return r if v == 'neo' else r[h:] + r[:h]


def orders(st, lib):
    """21.12.: letballout and justproductslift each get their own order -> different songs every day. Both keep what this round
    already used (it was shared until now); justproductslift starts half-way through the songs that are still to come."""
    if 'orders' not in st:
        q, d = (st.pop('queue'), st.pop('done')) if 'queue' in st else migrate_order(st, lib); h = len(q) // 2
        st['orders'] = {'neo': dict(queue=list(q), done=list(d), round=st.get('round', 1)),
                        'ocean': dict(queue=q[h:] + q[:h], done=list(d), round=st.get('round', 1))}
    return st['orders']


def take_song(o, v, ids, exclude=()):
    """next song of one account: own queue (new songs at the end, oldest first), never twice in a round (only when every song was
    used once a new round starts), and if at all possible none that another account posts the same day"""
    keep = set(ids); o['queue'] = [x for x in o['queue'] if x in keep]
    o['queue'] += [x for x in ids if x not in o['queue'] and x not in o['done']]
    if not o['queue']: o['queue'], o['done'] = base_order(v, ids), []; o['round'] += 1
    for i, x in enumerate(o['queue']):
        if x not in exclude: return o['queue'].pop(i)
    return o['queue'].pop(0) if o['queue'] else None                         # only "today elsewhere" songs left: better than a repeat


def known_song(lib, v, st, day, exclude=()):
    """B1: a song with a real title that justliftballs (or justliftbruv) played at least KNOWN_GAP days ago and this account did not
    play in the last 30 days; songs this account never had first, then the one the ball bot played longest ago"""
    lim = (day - dt.timedelta(days=KNOWN_GAP)).isoformat(); mine = st.setdefault('known_used', {}).setdefault(v, {})
    old = (day - dt.timedelta(days=30)).isoformat()
    c = [s for s in lib if s.get('title') and s.get('lib', 'en') == 'en' and s.get('last_used') and s['last_used'] <= lim and s['id'] not in exclude
         and mine.get(s['id'], '0') <= old and st['fails'].get(s['id'], 0) < 2]
    c.sort(key=lambda s: (s['id'] in mine, s.get('last_used')))
    return c[0] if c else None


def today_elsewhere(day):
    """songs justliftballs / justliftbruv post on that day (the ball bot plans them the evening before)"""
    out = set()
    try:
        for h in json.load(open(LIB)).get('history', []):
            if str(h.get('day', ''))[:10] == day: out |= {x for ss in (h.get('songs') or {}).values() for x in ss}
    except Exception as e: log.warning('ball bot history: %s', e)
    return out


def loop_level(st, day):
    """which machine today: each one for LOOP_DAYS days, then the next one of a shuffled round (never the same twice in a row)"""
    import loop
    L = st.setdefault('loop', {}); names = [s_['name'] for s_ in loop.SPECS]
    L['order'] = [x for x in L.get('order', []) if x in names]
    start = L.get('start'); cur = L.get('cur')
    if cur in names and start and (day - dt.date.fromisoformat(start)).days < LOOP_DAYS: return cur
    if not L['order']:
        o = names[:]; random.Random(day.toordinal()).shuffle(o)
        if o[0] == cur and len(o) > 1: o.append(o.pop(0))
        L['order'] = o
    L['cur'] = L['order'].pop(0); L['start'] = day.isoformat(); return L['cur']


def loop_posts(v, st, day, tagd, od, mode, lines, times=None):
    """LOOP videos for one account: today's machine, a different variation per slot, exported + scheduled like the song videos"""
    import loop
    name = loop_level(st, day); spec = loop.spec_of(name); now = dt.datetime.now(TZ).replace(tzinfo=None)
    miss = loop.missing_sounds()
    if miss:                                                                         # never post silent videos
        lines.append(f"⚠️ {NAMES[v]}: LOOP-Sounds fehlen auf dem Server ({len(miss)} Stück, z. B. {miss[0]}.wav) – nichts gepostet"); return
    if times is None: times = [None] if mode == 'now' else TIMES
    for i, tt in enumerate(times):
        if tt is None: when = (now + dt.timedelta(minutes=12)).replace(second=0, microsecond=0)
        elif isinstance(tt, dt.datetime): when = tt
        else: hh, mm = map(int, tt.split(':')); when = dt.datetime.combine(day, dt.time(hh, mm))
        info = None
        for att in range(3):                                                         # a variation that is not good enough: next seed
            seed = int(hashlib.sha1(f"{tagd}-{v}-loop-{i}-{att}".encode()).hexdigest()[:8], 16)
            wd = os.path.join(od, f'{v}_loop{i}_{att}'); os.makedirs(wd, exist_ok=True)
            try:
                info = loop.make(loop.build(spec, seed), wd, os.path.join(wd, 'master.mp4'), final=False)
                if info['ok']: break
                log.warning('loop %s seed %s not good enough: %s', name, seed, info)
            except Exception: log.exception('loop %s', name); info = None
        if not info: lines.append(f"⚠️ {NAMES[v]}: LOOP-Video {i + 1} ging nicht"); continue
        k = max(q['mult'] for q in loop.build(spec, seed)['obs'] if q['type'] == 8)
        rnd = random.Random(seed); fin = os.path.join(od, f"{i + 1}_{NAMES[v]}.mp4")
        cap = pick_cap(st, v + '_loop', CAP_LOOP, rnd).format(k=k, n=1400, s=int(round(info['full'])))
        cap += '\n' + ' '.join(five(rnd.sample(TAGS_LOOP, 5)))
        when = max(when, (dt.datetime.now(TZ).replace(tzinfo=None) + dt.timedelta(minutes=4)).replace(second=0, microsecond=0))
        try:
            for_tiktok(info['video'], fin)
            schedule(ACC[v], upload(fin), cap, when, hashlib.sha1(f"{tagd}|loop|{i}|{v}".encode()).hexdigest())
            lines.append(f"✅ {NAMES[v]} {when:%H:%M}  LOOP · Maschine '{name}' · {info['length']:.0f} s")
            tg(f"{ICON.get(v, '🔁')} {NAMES[v]} · {when:%H:%M} · LOOP '{name}'\n{cap}", preview(fin))
        except Exception as e:
            log.exception('loop post'); lines.append(f"❌ {NAMES[v]}: {str(e)[:150]}")


def catchup():
    """LOOP accounts: render + schedule today's remaining times; if none are left, one extra post tonight"""
    lk = open(os.path.join(DATA, 'lock'), 'w')
    try: fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError: print('läuft schon'); return
    st = load(); day = dt.datetime.now(TZ).date(); now = dt.datetime.now(TZ).replace(tzinfo=None)
    tagd = day.isoformat() + '-catchup'; od = os.path.join(DATA, 'out', tagd); os.makedirs(od, exist_ok=True); lines = []
    slots = [dt.datetime.combine(day, dt.time(*map(int, x.split(':')))) for x in TIMES]
    left = [x for x in slots if x > now + dt.timedelta(minutes=25)]
    if not left: left = [max(now + dt.timedelta(minutes=30), max(slots) + dt.timedelta(hours=2)).replace(second=0, microsecond=0)]
    tg(f"🔁 Ball-Bot 2: LOOP-Videos für heute ({', '.join(f'{x:%H:%M}' for x in left)}) werden gerendert …")
    for v in ('neo', 'ocean'):
        if v in LOOP: loop_posts(v, st, day, tagd, od, 'catchup', lines, times=left)
    save(st); tg('🔁 Ball-Bot 2 heute nachgeholt:\n' + '\n'.join(lines or ['(nichts)'])); print('\n'.join(lines))


def run(mode='nightly'):
    import run_song
    lk = open(os.path.join(DATA, 'lock'), 'w')
    try: fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError: print('läuft schon'); return
    lib = [s for s in json.load(open(LIB)).get('songs', []) if os.path.exists(s.get('file', ''))]
    if not lib: tg('🌅🌊 Ball-Bot 2: keine Songs gefunden.'); return
    byid = {s['id']: s for s in lib}; ids = [s['id'] for s in lib]
    st = load(); n = 1 if mode == 'now' else len(TIMES); day = dt.datetime.now(TZ).date(); O = orders(st, lib)
    excl = today_elsewhere(day.isoformat()); used = {'neo': [], 'ocean': []}
    tagd = day.isoformat() + ('-now' if mode == 'now' else ''); od = os.path.join(DATA, 'out', tagd); os.makedirs(od, exist_ok=True)
    tg(f"🌅🌊 Ball-Bot 2: ich mache jetzt {n} Video(s) für {NAMES['neo']}" + (' (LOOP)' if 'neo' in LOOP else '') + f" und {n} für {NAMES['ocean']}"
       + (' (LOOP)' if 'ocean' in LOOP else '') + f" (dauert ca. {10 * n} Min.) …")
    lines = []
    for v in ('neo', 'ocean'):
        if v in LOOP: loop_posts(v, st, day, tagd, od, mode, lines); continue
        o = O[v]; done = tries = 0
        while done < n and tries < n + 4:
            kn = st.setdefault('kn_ctr', {}).get(v, 0) % 2 == 1 and mode != 'now'                 # B1: every 2nd post a known song
            ks = known_song(lib, v, st, day, excl) if kn else None
            if ks: sid = ks['id']; o['queue'] = [x for x in o['queue'] if x != sid]
            else: sid = take_song(o, v, ids, excl)
            tries += 1
            if sid is None: break
            s = byid[sid]; want_short = mode != 'now' and done == 0 and day.isoformat() <= SHORT_UNTIL   # B3: first slot short (3 days)
            if st['fails'].get(sid, 0) >= 2: o['done'].append(sid); continue
            seed = int(hashlib.sha1(f"{tagd}-{v}-{sid}".encode()).hexdigest()[:8], 16); rnd = random.Random(seed)
            try:
                res = run_song.run(s['file'], os.path.join(od, f'{v}_{sid}'), (v,), theme_idx=seed % 3, do_render=True,
                                   a0_shift=0.37 * ((o['round'] - 1) % 5), short=SHORT_LEN if want_short else None)
                if want_short and not (res['variants'][v].get('ok') and res['variants'][v].get('video')):     # short didn't work -> normal length
                    log.warning('short version failed for %s, normal length instead', sid); want_short = False
                    res = run_song.run(s['file'], os.path.join(od, f'{v}_{sid}_n'), (v,), theme_idx=seed % 3, do_render=True,
                                       a0_shift=0.37 * ((o['round'] - 1) % 5))
                if not (res['variants'][v].get('ok') and res['variants'][v].get('video')): raise RuntimeError('Timing-Prüfung nicht bestanden')
            except Exception:
                log.exception('song %s', sid); st['fails'][sid] = st['fails'].get(sid, 0) + 1
                (o['queue'] if st['fails'][sid] < 2 else o['done']).append(sid)        # 1st failure: try again at the end
                lines.append(f"⚠️ {NAMES[v]} übersprungen: {s.get('title') or s.get('orig')}"); continue
            if mode == 'now': when = (dt.datetime.now(TZ) + dt.timedelta(minutes=5 if v == 'neo' else 7)).replace(tzinfo=None, second=0, microsecond=0)
            else:
                hh, mm = map(int, TIMES[done % len(TIMES)].split(':'))
                when = dt.datetime.combine(day, dt.time(hh, mm)) + (dt.timedelta(minutes=rnd.randint(30, 60)) if v == 'ocean' else dt.timedelta(0))
            fin = os.path.join(od, f"{done + 1}_{NAMES[v]}.mp4"); cap = caption(v, s, rnd, st)
            try:
                for_tiktok(res['variants'][v]['video'], fin)
                schedule(ACC[v], upload(fin), cap, when, hashlib.sha1(f"{tagd}|{done}|{v}|{sid}".encode()).hexdigest())
                lines.append(f"✅ {NAMES[v]} {when:%H:%M}  {s.get('title') or s.get('orig')}" + (' ⭐ bekannter Song' if ks else '')
                             + (f' ⏱ ~{res.get("length", 0):.0f} s Kurzversion' if want_short else ''))
                tg(f"{ICON[v]} {NAMES[v]} · {when:%H:%M}\n{cap}", preview(fin))
            except Exception as e:
                log.exception('post'); lines.append(f"❌ {NAMES[v]}: {str(e)[:150]}")
                o['queue'].insert(0, sid); break                                      # not posted: stays first in line
            done += 1; o['done'].append(sid); used[v].append(sid); excl.add(sid)     # the other account takes a different song
            st['kn_ctr'][v] = st['kn_ctr'].get(v, 0) + 1
            if ks: st['known_used'][v][sid] = day.isoformat()
    st['round'] = max(O['neo']['round'], O['ocean']['round'])
    st['history'] = (st['history'] + [dict(day=tagd, songs=used)])[-300:]; save(st)
    tg('🌅🌊 Ball-Bot 2 ' + (f'für {day:%d.%m.} geplant' if mode != 'now' else 'Test') + ':\n' + '\n'.join(lines))
    for d in glob.glob(os.path.join(DATA, 'out', '*')):
        if os.path.getmtime(d) < time.time() - 4 * 86400: subprocess.run(['rm', '-rf', d])
    print('\n'.join(lines))


if __name__ == '__main__':
    if '--accounts' in sys.argv:
        for a in zr('GET', '/accounts').get('accounts', []):
            print(a.get('_id') or a.get('id'), a.get('platform'), a.get('username') or a.get('displayName') or a.get('name'))
    elif '--catchup' in sys.argv: catchup()
    else: run('now' if '--now' in sys.argv else 'nightly')
