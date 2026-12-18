#!/usr/bin/env python3
"""Battle-Bot for triangletho: every night 3 "WHO IS WINNING?" battles -> TikTok via its own Zernio key.
Completely separate from the ball bot: own env (/etc/battlebot.env), own data (/srv/battlebot), own time.
Reads (never writes) the ball bot's songs folder and Telegram owner so previews land in the same Telegram chat.
   venv/bin/python shapes/bot2.py            nightly run (plans today)
   venv/bin/python shapes/bot2.py --test     render 1 video, post nothing
   venv/bin/python shapes/bot2.py --now      render 1 video and post it in ~5 minutes
   venv/bin/python shapes/bot2.py --accounts list the TikTok accounts of the Zernio key"""
import os, sys, json, glob, time, random, hashlib, fcntl, subprocess, datetime as dt, logging
from zoneinfo import ZoneInfo
import requests

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
DATA = os.environ.get('BATTLE_DATA', '/srv/battlebot'); os.makedirs(os.path.join(DATA, 'out'), exist_ok=True)
CUBE = '--cube' in sys.argv                     # cubethat: "$2 -> $4 billion" merge videos
KEY = os.environ.get('BATTLE_ZERNIO_KEY', '')
ACC = os.environ.get('CUBE_ACCOUNT_ID' if CUBE else 'BATTLE_ACCOUNT_ID', '')
TIMES = os.environ.get('CUBE_TIMES' if CUBE else 'BATTLE_TIMES', '12:00 16:30 20:30' if CUBE else '13:00 17:30 21:30').split()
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


def tg(text, video=None):
    chat = owner()
    if DRY or not TG or not chat: log.info('TG %s', text[:200]); return
    try:
        if video:
            with open(video, 'rb') as f:
                requests.post(f'https://api.telegram.org/bot{TG}/sendVideo', data=dict(chat_id=chat, caption=text[:1000], supports_streaming='true'),
                              files={'video': f}, timeout=300)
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
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src, '-vf', "fps=30,format=yuv420p",
                    '-c:v', 'libx264', '-preset', 'slow', '-tune', 'animation', '-crf', '18', '-maxrate', '7500k', '-bufsize', '7500k', '-profile:v', 'high',
                    '-level', '4.2', '-r', '30', '-g', '60', '-c:a', 'aac', '-b:a', '192k', '-ar', '44100', '-movflags', '+faststart', dst], check=True)


def preview(src):
    dst = src[:-4] + '_p.mp4'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src, '-vf', 'scale=540:-2', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '30',
                    '-c:a', 'aac', '-b:a', '96k', '-movflags', '+faststart', dst], check=True); return dst


def tag(name): return '#' + ''.join(c for c in name.lower() if c.isalnum())


def caption_cube(cmp, rnd):
    hook = rnd.choice(['can $2 become $4 billion? 💸', 'watch $2 turn into $4,294,967,296 💸', 'from an apple to $4 billion 🍎➡️💰',
                       'every merge = squared 💸 wait for the end', 'how fast can $2 become a billion? 💰'])
    tags = ['#money', '#satisfying', rnd.choice(['#oddlysatisfying', '#asmr']), rnd.choice(['#fyp', '#foryou', '#viral']), '#billionaire', '#merge']
    return hook + '\n' + ' '.join(tags)


def caption(mu, rnd):
    a, b = mu['a'].title().replace("Mcdonald'S", "McDonald's"), mu['b'].title().replace("Mcdonald'S", "McDonald's")
    hook = rnd.choice([f'{a} vs {b} – who wins? 👀', f'{a} or {b}? comment your pick 👇', f'who is winning: {a} or {b}? 🏆',
                       f'{a} vs {b} 💸 guess the winner before the end', f'team {a} or team {b}? 👇'])
    tags = [tag(mu['a']), tag(mu['b']), '#whowins', rnd.choice(['#satisfying', '#oddlysatisfying']), rnd.choice(['#fyp', '#foryou', '#viral']), '#marblerace']
    return hook + '\n' + ' '.join(t for t in tags if len(t) > 2)


# ---------------- state
def load():
    try: return json.load(open(os.path.join(DATA, PFX + 'state.json')))
    except FileNotFoundError: return dict(order=[], pos=0, round=0, history=[])


def save(st):
    tmp = os.path.join(DATA, 'state.tmp'); json.dump(st, open(tmp, 'w'), indent=1, ensure_ascii=False); os.replace(tmp, os.path.join(DATA, PFX + 'state.json'))


def next_matches(st, n, M):
    out = []
    while len(out) < n:
        if st['pos'] >= len(st['order']):
            st['round'] += 1; order = list(range(len(M))); random.Random(st['round']).shuffle(order); st['order'] = order; st['pos'] = 0
        out.append(st['order'][st['pos']]); st['pos'] += 1
    return out


def run(mode='nightly'):
    import battle, merge
    lk = open(os.path.join(DATA, PFX + 'lock'), 'w')
    try: fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError: print('läuft schon'); return
    M = json.load(open(os.path.join(HERE, 'matchups.json'))); st = load(); POOL = json.load(open(os.path.join(HERE, 'compare.json')))
    n = 1 if mode in ('test', 'now') else len(TIMES)
    if CUBE: idx = [st.setdefault('count', 0) + i for i in range(n)]; st['count'] += n if mode != 'test' else 0
    else: idx = next_matches(st, n, M) if mode != 'test' else [random.randrange(len(M))]
    songs = sorted(glob.glob(os.path.join(SONGS, '*.mp3')))
    day = dt.datetime.now(TZ).date(); tagd = day.isoformat() + ('-' + mode if mode != 'nightly' else '')
    od = os.path.join(DATA, 'out', PFX + tagd); os.makedirs(od, exist_ok=True); lines = []
    tg(f'{ICON} {NAME}: ich mache jetzt {n} Video(s) …')
    for i, mi in enumerate(idx):
        seed = int(hashlib.sha1(f'{tagd}-{i}-{st["round"]}'.encode()).hexdigest()[:8], 16) % 100000
        rnd = random.Random(seed + (77 if CUBE else 0)); mu = M[mi % len(M)]
        if rnd.random() < 0.5: mu = dict(a=mu['b'], ea=mu['eb'], b=mu['a'], eb=mu['ea'])
        song = rnd.choice(songs) if songs else None
        raw = os.path.join(od, f'{i + 1}_raw.mp4'); fin = os.path.join(od, f'{i + 1}_{NAME}.mp4')
        try:
            t0 = time.time()
            if CUBE:
                cmp = [rnd.choice(POOL[str(k)]) for k in range(6)]
                res = merge.make(raw, 'cube', seed % 1000, cmp=cmp, song=song, variety=True); cap = caption_cube(cmp, rnd); title = cmp[-1][1]
            else:
                res = battle.make(raw, seed, mu=mu, song=song); cap = caption(mu, rnd); title = f"{mu['a']} vs {mu['b']} → {res['winner']} gewinnt"
            for_tiktok(raw, fin); os.remove(raw)
            if mode == 'now': when = (dt.datetime.now(TZ) + dt.timedelta(minutes=5)).replace(tzinfo=None, second=0, microsecond=0)
            else:
                hh, mm = map(int, TIMES[i % len(TIMES)].split(':')); when = dt.datetime.combine(day, dt.time(hh, mm))
            status = '🧪'
            if mode != 'test':
                schedule(upload(fin), cap, when, hashlib.sha1(f'{tagd}|{i}|{mi}'.encode()).hexdigest()); status = '✅'
            lines.append(f"{status} {when:%H:%M}  {title}")
            log.info('%s in %.0fs: %s', fin, time.time() - t0, res)
            tg(f"{ICON} {NAME} · {when:%H:%M}\n{cap}", preview(fin))
        except Exception as e:
            log.exception('video %d', i); lines.append(f"❌ Video {i + 1}: {str(e)[:150]}")
    if mode != 'test':
        st['history'] = (st.get('history', []) + [dict(day=tagd, matches=idx)])[-300:]; save(st)
    left = (len(st['order']) - st['pos'] if st.get('order') else len(M)) if not CUBE else None
    tg(f'{ICON} {NAME} ' + ('Test fertig' if mode == 'test' else f'für {day:%d.%m.} geplant') + ':\n' + '\n'.join(lines)
       + (f'\n\nNoch {left} neue Battles in dieser Runde (danach mischt er neu, mit neuen Rennen).' if left is not None else ''))
    for d in glob.glob(os.path.join(DATA, 'out', PFX + '*' if PFX else '[0-9]*')):   # keep 7 days
        if os.path.getmtime(d) < time.time() - 7 * 86400: subprocess.run(['rm', '-rf', d])
    print('\n'.join(lines))


if __name__ == '__main__':
    if '--accounts' in sys.argv:
        for a in zr('GET', '/accounts').get('accounts', []):
            print(a.get('_id') or a.get('id'), a.get('platform'), a.get('username') or a.get('displayName') or a.get('name'))
    else: run('test' if '--test' in sys.argv else 'now' if '--now' in sys.argv else 'nightly')
