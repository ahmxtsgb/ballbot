#!/usr/bin/env python3
"""Battle-Bot for triangletho: every night 3 "WHO IS WINNING?" battles -> TikTok via its own Zernio key.
Completely separate from the ball bot: own env (/etc/battlebot.env), own data (/srv/battlebot), own time.
Reads (never writes) the ball bot's songs folder and Telegram owner so previews land in the same Telegram chat.
   venv/bin/python shapes/bot2.py            nightly run (plans today)
   venv/bin/python shapes/bot2.py --test     render 1 video, post nothing
   venv/bin/python shapes/bot2.py --now      render 1 video and post it in ~5 minutes
   venv/bin/python shapes/bot2.py --catchup  1 video right away + the rest of today's times (after an outage)
   --cube = cubethat (CUBE_FORMAT=duel: STRENGTH vs NUMBERS duels, default; merge = the old $2 -> $4 billion videos)
   venv/bin/python shapes/bot2.py --accounts list the TikTok accounts of the Zernio key"""
import os, sys, json, glob, time, random, hashlib, fcntl, subprocess, datetime as dt, logging
from zoneinfo import ZoneInfo
import requests

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
DATA = os.environ.get('BATTLE_DATA', '/srv/battlebot'); os.makedirs(os.path.join(DATA, 'out'), exist_ok=True)
CUBE = '--cube' in sys.argv                     # cubethat account
FORMAT = os.environ.get('CUBE_FORMAT', 'duel') if CUBE else os.environ.get('BATTLE_FORMAT', 'countries')   # triangletho: country battles since 19.12.
if not CUBE and os.environ.get('ZB_TRIANGLE', '1') == '1': FORMAT = 'zeitbombe'                                  # 25.12.: triangletho = Zeitbombe
KEY = os.environ.get('BATTLE_ZERNIO_KEY', '')
ACC = os.environ.get('CUBE_ACCOUNT_ID' if CUBE else 'BATTLE_ACCOUNT_ID', '')
TIMES = os.environ.get('CUBE_TIMES' if CUBE else 'BATTLE_TIMES', '12:00 16:30 20:30' if CUBE else '13:00 17:30 21:30').split()
MIX = not CUBE and FORMAT == 'countries' and os.environ.get('BATTLE_MIX', '1') == '1'   # B5 (23.12.): 2 rivalries + 1 country battle per day
STYLE = os.environ.get('BATTLE_STYLE', 'parkour')    # triangletho since 23.12.: parkour race, no music (old looks: 'classic')
SHORT_UNTIL = os.environ.get('SHORT_UNTIL', '2099-12-31')   # B5 (27.12.): cubethat's first slot (12:00) stays a 14 s short version (test B3 ended 26.12.)
SHORT_LEN = float(os.environ.get('SHORT_LEN', '14'))
NEXT_CTA = ['which battle next? 👇', 'comment if you guessed right 👇', 'comment the next battle 👇', 'did you guess right? 👇']
NAME, ICON, PFX = ('cubethat', '🟪', 'cube_') if CUBE else ('triangletho', '🔺', '')
SONGS = os.environ.get('BATTLE_SONGS', '/srv/ballbot/songs')
TZN = 'Europe/Berlin'; TZ = ZoneInfo(TZN); BASE = 'https://zernio.com/api/v1'; DRY = os.environ.get('BATTLE_DRY') == '1'
TG = os.environ.get('TELEGRAM_TOKEN', '')
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s',
                    handlers=[logging.StreamHandler(), logging.FileHandler(os.path.join(DATA, 'battlebot.log'))])
log = logging.getLogger('battle')
TIKTOK = dict(privacy_level='PUBLIC_TO_EVERYONE', allow_comment=True, allow_duet=True, allow_stitch=True,
              content_preview_confirmed=True, express_consent_given=True)


# ---------------- helpers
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


def schedule(url, caption, when, key):
    body = {'content': caption, 'mediaItems': [{'type': 'video', 'url': url}], 'platforms': [{'platform': 'tiktok', 'accountId': ACC}],
            'scheduledFor': when.strftime('%Y-%m-%dT%H:%M:%S'), 'timezone': TZN, 'tiktokSettings': TIKTOK}
    return zr('POST', '/posts', json=body, headers={'Idempotency-Key': key})


def for_tiktok(src, dst):
    """30 fps WITHOUT frame blending (keeps moving text sharp), tuned for flat graphics, under 7.5 Mbit/s (TikTok's API lane)."""
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src, '-vf', "fps=30,format=yuv420p,setsar=1",
                    '-c:v', 'libx264', '-preset', 'slow', '-tune', 'animation', '-crf', '18', '-maxrate', '7500k', '-bufsize', '7500k', '-profile:v', 'high',
                    '-level', '4.2', '-r', '30', '-g', '60', '-c:a', 'aac', '-b:a', '192k', '-ar', '44100', '-movflags', '+faststart', dst], check=True)


def preview(src):
    dst = src[:-4] + '_p.mp4'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src, '-vf', 'scale=540:-2,setsar=1', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '30',
                    '-c:a', 'aac', '-b:a', '96k', '-movflags', '+faststart', dst], check=True); return dst


def pid_of(r):
    p = r.get('post', r) if isinstance(r, dict) else {}
    return (p.get('_id') or p.get('id')) if isinstance(p, dict) else None


def errors_of(p):
    out = []
    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if 'error' in k.lower() and isinstance(v, str) and v.strip(): out.append(v.strip()[:200])
                else: walk(v)
        elif isinstance(o, list):
            for v in o: walk(v)
    walk(p); return out


def post_state(pid):
    j = zr('GET', f'/posts/{pid}'); p = j.get('post', j) if isinstance(j, dict) else {}
    url = next((x.get('platformPostUrl') or x.get('postUrl') or x.get('url') for x in p.get('platforms', []) if isinstance(x, dict)
                and (x.get('platformPostUrl') or x.get('postUrl') or x.get('url'))), None)
    return p.get('status'), errors_of(p), url


def check_failed():
    """warn in Telegram when posts of this account failed in the last 2 days (otherwise nobody notices that nothing shows up)"""
    if DRY or not ACC: return
    try: posts = zr('GET', '/posts', params={'status': 'failed', 'limit': 50}).get('posts', [])
    except Exception as e: log.warning('check_failed: %s', e); return
    since = (dt.date.today() - dt.timedelta(days=2)).isoformat()
    bad = [p for p in posts if ACC in json.dumps(p.get('platforms', '')) and str(p.get('scheduledFor') or p.get('createdAt') or '')[:10] >= since]
    if bad:
        errs = [e for p in bad for e in errors_of(p)]
        tg(f'⚠️ {NAME}: {len(bad)} Post(s) der letzten 2 Tage sind bei TikTok fehlgeschlagen.\nFehler: ' + (errs[0] if errs else 'keine Angabe von Zernio'))


def verify(checks):
    """after an immediate post: wait until it went out, then tell Telegram whether TikTok took it (with Zernio's error text if not)"""
    for when, pid, title in checks:
        if not pid or DRY: continue
        wait = (when.replace(tzinfo=TZ) - dt.datetime.now(TZ)).total_seconds() + 180
        if wait > 0: time.sleep(min(wait, 3600))
        st, errs, url = None, [], None
        for i in range(16):
            try: st, errs, url = post_state(pid)
            except Exception as e: log.warning('verify: %s', e)
            if st in ('published', 'failed', 'partial') or errs: break
            time.sleep(90)
        log.info('verify %s: %s %s %s', pid, st, errs, url)
        if st == 'published' and not errs: tg(f'{ICON} {NAME}: ✅ ist live auf TikTok – {title}' + (f'\n{url}' if url else ''))
        else: tg(f'{ICON} {NAME}: ❌ der Post ist bei TikTok nicht durchgegangen (Status bei Zernio: {st})\n' + ('\n'.join(errs[:3]) or 'Zernio nennt keinen Fehler.'))


def tag(name): return '#' + ''.join(c for c in name.lower() if c.isalnum())


def pick_hook(st, key, hooks, rnd, avoid=2):
    """B4 (23.12.): never the same caption template as one of the last posts of this account (cubethat had the same text 3x in a row)"""
    hist = st.setdefault('cap_hist', {}).setdefault(key, [])
    free = [i for i in range(len(hooks)) if i not in hist[-avoid:]] or list(range(len(hooks)))
    i = rnd.choice(free); hist.append(i); del hist[:-10]; return hooks[i]


def five(tags):
    """24.12.: TikTok at most 5 hashtags (no doubles, the least important ones are at the end of each list)"""
    return list(dict.fromkeys(t for t in tags if t and len(t) > 2))[:5]


def caption_duel(res, rnd, st=None):
    a, b = res['left'], res['right']
    hooks = [f'{a} vs {b} – who wins? 👀', f'{a} or {b}? pick your side before the end 👇', f'{a} vs {b} … guess the winner 🏆',
             'which one grows faster? 📈 wait for the ending', 'would you bet on the left or the right? 👇',
             f'{a} or {b}: which one would you pick? 🤔', f'pick one before it starts: {a} or {b}? 👇', f'everyone picks {a}… big mistake? 😳',
             f'{a} vs {b} – comment your guess before the end 👇', 'math battle: which side wins? ⚡ comment before the end']
    if res.get('comeback'): hooks.append('the start fools everyone 😳 watch till the end')
    hook = pick_hook(st, 'duel', hooks, rnd) if st is not None else rnd.choice(hooks)
    tags = ['#whowins', '#satisfying', rnd.choice(['#oddlysatisfying', '#simulation']), rnd.choice(['#fyp', '#foryou', '#viral']),
            rnd.choice(['#math', '#exponential', '#mathtok'])]
    return hook + '\n' + ' '.join(five(tags))


def caption_cube(cmp, rnd):
    hook = rnd.choice(['can $2 become $4 billion? 💸', 'watch $2 turn into $4,294,967,296 💸', 'from an apple to $4 billion 🍎➡️💰',
                       'every merge = squared 💸 wait for the end', 'how fast can $2 become a billion? 💰'])
    tags = ['#money', '#satisfying', '#billionaire', rnd.choice(['#fyp', '#foryou', '#viral']), '#merge']
    return hook + '\n' + ' '.join(five(tags))


RACE_HOOKS = ['{A} vs {B} parkour race – who wins? 👀', 'pick one before it starts: {a} or {b}? 👇', '{a} or {b}? comment your pick before the finish 👇',
              'who wins this race: {A} or {B}? 🏁', 'team {a} or team {b}? 👇', '{A} vs {B} … guess the winner before the finish 🏁',
              '{a} vs {b}: only one makes it first 😳', 'which one are you rooting for: {a} or {b}? 👇', '{A} vs {B} – did you guess right? 👇',
              'this {a} vs {b} race got close 😳 pick one 👇']


def caption(mu, rnd, st=None):
    nice = lambda x: x.title().replace("Mcdonald'S", "McDonald's").replace('Iphone', 'iPhone').replace('Ipad', 'iPad')
    a, b = nice(mu['a']), nice(mu['b'])
    if STYLE == 'parkour':
        hook = (pick_hook(st, 'race', RACE_HOOKS, rnd) if st is not None else rnd.choice(RACE_HOOKS)).format(a=a, b=b, A=a, B=b)
        tags = [tag(mu['a']), tag(mu['b']), '#whowins', rnd.choice(['#parkour', '#marblerace']), rnd.choice(['#fyp', '#foryou', '#viral']),
                rnd.choice(['#satisfying', '#oddlysatisfying'])]
        cta = pick_hook(st, 'cta', NEXT_CTA, rnd, 1) if st is not None else rnd.choice(NEXT_CTA)
        return hook + '\n' + cta + '\n' + ' '.join(five(tags))
    hook = rnd.choice([f'{a} vs {b} – who wins? 👀', f'{a} or {b}? comment your pick 👇', f'who is winning: {a} or {b}? 🏆',
                       f'{a} vs {b} 💸 guess the winner before the end', f'team {a} or team {b}? 👇'])
    tags = [tag(mu['a']), tag(mu['b']), '#whowins', rnd.choice(['#fyp', '#foryou', '#viral']), '#marblerace', rnd.choice(['#satisfying', '#oddlysatisfying'])]
    return hook + ('\n' + rnd.choice(NEXT_CTA) if MIX else '') + '\n' + ' '.join(five(tags))


def flag_emoji(code): return ''.join(chr(0x1F1E6 + ord(ch) - 97) for ch in code) if len(code) == 2 else ''


def caption_country(mu, rnd, st=None):
    nice = lambda s: s if s in ('USA', 'UAE') else s.title()
    a, b = nice(mu['a']), nice(mu['b']); A = f"{flag_emoji(mu['ca'])} {a}".strip(); Bn = f"{b} {flag_emoji(mu['cb'])}".strip()
    if STYLE == 'parkour':
        hook = (pick_hook(st, 'race', RACE_HOOKS, rnd) if st is not None else rnd.choice(RACE_HOOKS)).format(a=a, b=b, A=A, B=Bn)
        tags = [tag(mu['a']), tag(mu['b']), '#countryballs', '#whowins', rnd.choice(['#fyp', '#foryou', '#viral']), rnd.choice(['#parkour', '#marblerace'])]
        cta = pick_hook(st, 'cta', NEXT_CTA, rnd, 1) if st is not None else rnd.choice(NEXT_CTA)
        return hook + '\n' + cta + '\n' + ' '.join(five(tags))
    hook = rnd.choice([f'{A} vs {Bn} – who wins? 👀', f'{a} or {b}? comment your country 👇', f'country battle: {A} vs {Bn} 🏆',
                       f'{A} vs {Bn} … guess the winner before the end', f'team {a} or team {b}? 👇'])
    tags = [tag(mu['a']), tag(mu['b']), '#countryballs', '#whowins', rnd.choice(['#fyp', '#foryou', '#viral']), '#countries',
            rnd.choice(['#satisfying', '#oddlysatisfying'])]
    return hook + '\n' + rnd.choice(NEXT_CTA) + '\n' + ' '.join(five(tags))


# ---------------- state
def load():
    try: return json.load(open(os.path.join(DATA, PFX + 'state.json')))
    except FileNotFoundError: return dict(order=[], pos=0, round=0, history=[])


def save(st):
    tmp = os.path.join(DATA, 'state.tmp'); json.dump(st, open(tmp, 'w'), indent=1, ensure_ascii=False); os.replace(tmp, os.path.join(DATA, PFX + 'state.json'))


def next_matches(st, n, M):
    if st.get('mlen') != len(M): st['order'], st['pos'], st['mlen'] = [], 0, len(M)      # list changed (countries) -> new shuffle
    out = []
    while len(out) < n:
        if st['pos'] >= len(st['order']):
            st['round'] += 1; order = list(range(len(M))); random.Random(st['round']).shuffle(order); st['order'] = order; st['pos'] = 0
        out.append(st['order'][st['pos']]); st['pos'] += 1
    return out


def next_rivalries(st, n, R):
    """B5: own shuffled round through matchups.json (brands/tech/football rivalries), independent of the country order"""
    out = []
    while len(out) < n:
        if st.get('r_pos', 0) >= len(st.get('r_order', [])) or st.get('r_len') != len(R):
            st['r_round'] = st.get('r_round', 0) + 1; order = list(range(len(R))); random.Random(1000 + st['r_round']).shuffle(order)
            st['r_order'], st['r_pos'], st['r_len'] = order, 0, len(R)
        out.append(st['r_order'][st['r_pos']]); st['r_pos'] += 1
    return out


# ---------------- Zeitbombe (triangletho since 25.12.): his own project in shapes/zeitbombe (clock hands split pearls up to 10 000,
# the glass breaks, seamless loop). 15-23 s, 60 fps, 3 posts a day at random times in windows that suit US + EU viewers.
ZB = os.path.join(HERE, 'zeitbombe')
ZB_TAGS = '#oddlysatisfying #physics #hydraulicpress #fy #goviral'          # 25.12.: always exactly these 5 (his wish)
ZB_HOOKS = ['wait for the last second… 💥', '1 → 10,000… then the glass breaks 💥', 'how long can the clock hold them? ⏱️',
            'the clock hands split everything they catch 😳', 'tick… tick… BOOM 💥', 'watch till the glass breaks 💥', 'this clock is a ticking bomb ⏱️💥',
            'satisfying until it explodes 💥', 'guess when it breaks 👇', 'every time the hands meet, they double 😳']
ZB_WINDOWS = [('12:45', '14:45'), ('18:00', '20:00'), ('23:00', '00:45')]   # Berlin time: EU lunch/US morning, EU evening/US lunch, US afternoon
ZB_PALETTES = ['{0x2FC8FF,0x3D7BFF,0x8A4DFF,0xFF2E7A,0xFF5A1F,0xFF9A2A}', '{0x2EE6A6,0x2BB3FF,0x6B5BFF,0xE23BD0,0xFF3A3A,0xFF8A1F}']


def zb_times(day):
    """3 random times a day (the same all day long), one per window"""
    rnd = random.Random(day.toordinal() * 7919); out = []
    for a, b in ZB_WINDOWS:
        t0 = dt.datetime.combine(day, dt.time(*map(int, a.split(':')))); t1 = dt.datetime.combine(day, dt.time(*map(int, b.split(':'))))
        if t1 <= t0: t1 += dt.timedelta(days=1)
        out.append(t0 + dt.timedelta(minutes=rnd.randrange(int((t1 - t0).total_seconds() // 60))))
    return out


def zb_render(seed, rnd, od, i):
    """one Zeitbombe video: same design, per video another seed, length (19-22.5 s), sound variant, sometimes other colours"""
    lang = round(rnd.uniform(0.80, 1.00), 2); flags = f'-DC_LANG={lang:.2f}f'; info = dict(seed=seed, klang=rnd.randrange(4), farben='original')
    if rnd.random() < 0.25: k = rnd.randrange(len(ZB_PALETTES)); flags += f' -DC_PALETTE={ZB_PALETTES[k]}'; info['farben'] = f'Variante {k + 1}'
    dur = 34.5 * lang / 2 + 5.2; name = f'zb_{seed}'
    env = dict(os.environ, ZB_FAST='2', ZB_CFLAGS=flags, KLANG=str(info['klang']), MB=f'{0.94 * dur:.1f}',     # ~7.2 Mbit/s at 60 fps (TikTok API lane)
               PATH=os.path.dirname(sys.executable) + ':' + os.environ.get('PATH', ''))
    r = subprocess.run(['bash', os.path.join(ZB, 'build.sh'), 'video', str(seed), name], env=env, capture_output=True, text=True, timeout=3600)
    out = (r.stdout or '') + (r.stderr or ''); src = os.path.join(ZB, 'out', name + '.mp4')
    for x in glob.glob(os.path.join(ZB, 'build', '[st]_*.mp4')): os.remove(x)                          # keep the disk clean
    subprocess.run(['rm', '-rf', os.path.join(ZB, 'build', f'run_{seed}')])
    if not os.path.exists(src): raise RuntimeError('Zeitbombe: kein Video – ' + out[-300:])
    fin = os.path.join(od, f'{i + 1}_{NAME}.mp4'); os.replace(src, fin); info.update(length=round(dur, 1), ok='alles in Ordnung' in out)
    return fin, info, out


def run_zeitbombe(mode):
    lk = open(os.path.join(DATA, PFX + 'lock'), 'w')
    try: fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError: print('läuft schon'); return
    st = load(); now = dt.datetime.now(TZ).replace(tzinfo=None); day = now.date()
    if mode in ('test', 'now'): slots = [None]
    elif mode == 'catchup': slots = [None] + [x for x in zb_times(day) if x > now + dt.timedelta(minutes=50)]
    else: slots = zb_times(day)
    if mode in ('nightly', 'catchup'): check_failed()
    tagd = day.isoformat() + ('-' + mode if mode != 'nightly' else '') + '-zb'; od = os.path.join(DATA, 'out', PFX + tagd); os.makedirs(od, exist_ok=True)
    lines, checks = [], []
    tg(f'{ICON} {NAME}: ich mache jetzt {len(slots)} Zeitbombe-Video(s) …')
    for i, when in enumerate(slots):
        try:
            t0 = time.time()
            for att in range(2):                                                    # not "alles in Ordnung": one more try with another seed
                seed = 2 + int(hashlib.sha1(f'{tagd}-{i}-{att}'.encode()).hexdigest()[:8], 16) % 99997; rnd = random.Random(seed)
                fin, info, out = zb_render(seed, rnd, od, i)
                if info['ok']: break
                log.warning('zeitbombe seed %s: %s', seed, out[-400:])
            if when is None: when = (dt.datetime.now(TZ) + dt.timedelta(minutes=5)).replace(tzinfo=None, second=0, microsecond=0)
            cap = pick_hook(st, 'zb', ZB_HOOKS, rnd) + '\n' + ZB_TAGS
            title = f"Zeitbombe · {info['length']:.0f} s · Klang {info['klang']} · Farben {info['farben']}" + ('' if info['ok'] else ' · ⚠️ Prüfung nicht ok')
            status = '🧪'
            if mode != 'test':
                r = schedule(upload(fin), cap, when, hashlib.sha1(f'{tagd}|{i}'.encode()).hexdigest()); status = '✅'
                if mode != 'nightly' and i == 0: checks.append((when, pid_of(r), title))
            lines.append(f"{status} {when:%d.%m. %H:%M}  {title}"); log.info('%s in %.0fs: %s', fin, time.time() - t0, info)
            tg(f"{ICON} {NAME} · {when:%H:%M}\n{cap}", preview(fin))
        except Exception as e:
            log.exception('zeitbombe %d', i); lines.append(f"❌ Video {i + 1}: {str(e)[:150]}")
    if mode != 'test': save(st)
    tg(f'{ICON} {NAME} ' + ('Test fertig' if mode == 'test' else f'für {day:%d.%m.} geplant (Zeitbombe)') + ':\n' + '\n'.join(lines))
    for d in glob.glob(os.path.join(DATA, 'out', PFX + '*' if PFX else '[0-9]*')):
        if os.path.getmtime(d) < time.time() - 7 * 86400: subprocess.run(['rm', '-rf', d])
    print('\n'.join(lines)); verify(checks)


def run(mode='nightly'):
    if not CUBE and FORMAT == 'zeitbombe': return run_zeitbombe(mode)
    import battle, merge, duel, country, parkour
    lk = open(os.path.join(DATA, PFX + 'lock'), 'w')
    try: fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError: print('läuft schon'); return
    M = country.DATA['matchups'] if (not CUBE and FORMAT == 'countries') else json.load(open(os.path.join(HERE, 'matchups.json'))); st = load(); POOL = json.load(open(os.path.join(HERE, 'compare.json')))
    now = dt.datetime.now(TZ); day = now.date()
    if mode in ('test', 'now'): slots = ['now']
    elif mode == 'catchup':                       # 1 video right away + every slot of today that is still far enough away
        slots = ['now'] + [x for x in TIMES if dt.datetime.combine(day, dt.time(*map(int, x.split(':'))), TZ) > now + dt.timedelta(minutes=40)]
    else: slots = list(TIMES)
    n = len(slots)
    if mode in ('nightly', 'catchup'): check_failed()
    if CUBE: idx = [st.setdefault('count', 0) + i for i in range(n)]; st['count'] += n if mode != 'test' else 0
    R = json.load(open(os.path.join(HERE, 'matchups.json'))) if MIX else []
    riv = {i for i, x in enumerate(slots) if MIX and len(TIMES) > 1 and x != TIMES[1]} if mode != 'test' else set()   # B5: 13:00 + 21:30 = rivalry, 17:30 = country
    if CUBE: pass
    elif mode == 'test': idx = [random.randrange(len(M))]
    else:
        cs = next_matches(st, n - len(riv), M) if n > len(riv) else []; rv = next_rivalries(st, len(riv), R) if riv else []
        idx = [('r', rv.pop(0)) if i in riv else cs.pop(0) for i in range(n)]
    songs = sorted(glob.glob(os.path.join(SONGS, '*.mp3')))
    tagd = day.isoformat() + ('-' + mode if mode != 'nightly' else '')
    od = os.path.join(DATA, 'out', PFX + tagd); os.makedirs(od, exist_ok=True); lines = []; checks = []
    tg(f'{ICON} {NAME}: ich mache jetzt {n} Video(s) …')
    for i, mi in enumerate(idx):
        seed = int(hashlib.sha1(f'{tagd}-{i}-{st["round"]}'.encode()).hexdigest()[:8], 16) % 100000
        rnd = random.Random(seed + (77 if CUBE else 0)); rivalry = isinstance(mi, tuple); mu = R[mi[1] % len(R)] if rivalry else M[mi % len(M)]
        if rnd.random() < 0.5: mu = {k: mu[{'a': 'b', 'b': 'a', 'ea': 'eb', 'eb': 'ea', 'ca': 'cb', 'cb': 'ca'}[k]] for k in mu}   # random side
        song = None if CUBE else (rnd.choice(songs) if songs else None)          # 24.12.: cubethat NEVER a song, only sound effects
        raw = os.path.join(od, f'{i + 1}_raw.mp4'); fin = os.path.join(od, f'{i + 1}_{NAME}.mp4')
        try:
            t0 = time.time()
            if CUBE and FORMAT == 'duel':
                short = mode == 'nightly' and i == 0 and day.isoformat() <= SHORT_UNTIL                 # B5: 12:00 slot always short
                res = duel.make(raw, seed, song=song, length=SHORT_LEN if short else None); cap = caption_duel(res, rnd, st)
                title = f"{res['left']} vs {res['right']} · {res['color']} → {res['winner']} gewinnt" + (' (Comeback)' if res.get('comeback') else '')
                if short: title += f' · ⏱ {SHORT_LEN:.0f}-s-Kurzversion '
            elif CUBE:
                cmp = [rnd.choice(POOL[str(k)]) for k in range(6)]
                res = merge.make(raw, 'cube', seed % 1000, cmp=cmp, song=song, variety=True); cap = caption_cube(cmp, rnd); title = cmp[-1][1]
            else:
                if STYLE == 'parkour':                   # 23.12.: new parkour race, no music (song is ignored)
                    res = parkour.make(raw, seed, mu=mu)
                    cap = caption_country(mu, rnd, st) if (FORMAT == 'countries' and not rivalry) else caption(mu, rnd, st)
                elif FORMAT == 'countries' and not rivalry: res = country.make(raw, seed, mu=mu, song=song); cap = caption_country(mu, rnd)
                else: res = battle.make(raw, seed, mu=mu, song=song); cap = caption(mu, rnd)
                title = f"{mu['a']} vs {mu['b']} → {res['winner']} gewinnt"
            for_tiktok(raw, fin); os.remove(raw)
            if slots[i] == 'now': when = (dt.datetime.now(TZ) + dt.timedelta(minutes=5)).replace(tzinfo=None, second=0, microsecond=0)
            else:
                hh, mm = map(int, slots[i].split(':')); when = dt.datetime.combine(day, dt.time(hh, mm))
            status = '🧪'
            if mode != 'test':
                r = schedule(upload(fin), cap, when, hashlib.sha1((f'{tagd}|{i}|r{mi[1]}' if rivalry else f'{tagd}|{i}|{mi}').encode()).hexdigest()); status = '✅'
                if slots[i] == 'now': checks.append((when, pid_of(r), title))
            lines.append(f"{status} {when:%H:%M}  {title}")
            log.info('%s in %.0fs: %s', fin, time.time() - t0, res)
            tg(f"{ICON} {NAME} · {when:%H:%M}\n{cap}", preview(fin))
        except Exception as e:
            log.exception('video %d', i); lines.append(f"❌ Video {i + 1}: {str(e)[:150]}")
    if mode != 'test':
        st['history'] = (st.get('history', []) + [dict(day=tagd, matches=[f'r{m[1]}' if isinstance(m, tuple) else m for m in idx])])[-300:]; save(st)
    left = (len(st['order']) - st['pos'] if st.get('order') else len(M)) if not CUBE else None
    tg(f'{ICON} {NAME} ' + ('Test fertig' if mode == 'test' else f'für {day:%d.%m.} geplant') + ':\n' + '\n'.join(lines)
       + (f'\n\nNoch {left} neue Battles in dieser Runde (danach mischt er neu, mit neuen Rennen).' if left is not None else ''))
    for d in glob.glob(os.path.join(DATA, 'out', PFX + '*' if PFX else '[0-9]*')):   # keep 7 days
        if os.path.getmtime(d) < time.time() - 7 * 86400: subprocess.run(['rm', '-rf', d])
    print('\n'.join(lines))
    verify(checks)


if __name__ == '__main__':
    if '--accounts' in sys.argv:
        for a in zr('GET', '/accounts').get('accounts', []):
            print(a.get('_id') or a.get('id'), a.get('platform'), a.get('username') or a.get('displayName') or a.get('name'))
    else: run('test' if '--test' in sys.argv else 'now' if '--now' in sys.argv else 'catchup' if '--catchup' in sys.argv else 'nightly')
