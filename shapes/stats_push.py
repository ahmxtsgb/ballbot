#!/usr/bin/env python3
"""Every evening: TikTok numbers of all 6 accounts (via each bot's own Zernio key) -> branch `stats` of the GitHub repo,
so the analysis (every 3 days) can read them. Read-only towards Zernio, touches no bot.
   /opt/ballbot/venv/bin/python /opt/ballbot/shapes/stats_push.py"""
import os, json, time, subprocess, datetime as dt
import requests

BASE = 'https://zernio.com/api/v1'; REPO = '/srv/statsrepo'; TODAY = dt.date.today()


def envfile(p):
    d = {}
    try:
        for line in open(p):
            if '=' in line and not line.strip().startswith('#'): k, v = line.strip().split('=', 1); d[k] = v
    except FileNotFoundError: pass
    return d


E1, E2, E3 = envfile('/etc/ballbot.env'), envfile('/etc/battlebot.env'), envfile('/etc/ballbot2.env')
ACCOUNTS = [  # name, key, account id, bot, format
    ('justliftballs', E1.get('ZERNIO_API_KEY'), E1.get('ZERNIO_BALLS_ID', '6b210fc12f7e36fda9ac2595'), 'ballbot', 'ball escape, pastel rings'),
    ('justliftbruv', E1.get('ZERNIO_API_KEY'), E1.get('ZERNIO_BRUV_ID', '6aff1338b7eed013b9bcff7d'), 'ballbot', 'ball escape, black hole look'),
    ('triangletho', E2.get('BATTLE_ZERNIO_KEY'), E2.get('BATTLE_ACCOUNT_ID'), 'battlebot', '1vs1 money battle marble race'),
    ('cubethat', E2.get('BATTLE_ZERNIO_KEY'), E2.get('CUBE_ACCOUNT_ID'), 'battlebot --cube', '$2 -> $4 billion merge'),
    (E3.get('B2_NEO_NAME', 'letballout'), E3.get('B2_ZERNIO_KEY'), E3.get('B2_NEO_ID'), 'ballbot2', 'ball escape, synthwave + streak'),
    (E3.get('B2_OCEAN_NAME', 'ocean'), E3.get('B2_ZERNIO_KEY'), E3.get('B2_OCEAN_ID'), 'ballbot2', 'ball escape, deep ocean + streak'),
]


def get(key, path, params):
    for i in range(3):
        try:
            r = requests.get(BASE + path, params=params, headers={'Authorization': f'Bearer {key}'}, timeout=90)
            if r.status_code == 429 or r.status_code >= 500: time.sleep(10 * (i + 1)); continue
            if r.status_code >= 400: return {'error': f'{r.status_code}: {r.text[:300]}'}
            return r.json()
        except requests.RequestException as e: err = str(e); time.sleep(5)
    return {'error': 'request failed'}


def trim(x, depth=0):
    """keep the numbers, shorten long texts, drop huge nested blobs"""
    if isinstance(x, dict): return {k: trim(v, depth + 1) for k, v in x.items() if depth < 4 and k not in ('mediaItems', 'thumbnails', 'raw')}
    if isinstance(x, list): return [trim(v, depth + 1) for v in x[:60]]
    if isinstance(x, str): return x[:300]
    return x


def bot_context():
    """what the bots posted (song / matchup history), so numbers can be tied to content"""
    out = {}
    for name, path in (('ballbot', '/srv/ballbot/state.json'), ('battlebot', '/srv/battlebot/state.json'),
                       ('cubebot', '/srv/battlebot/cube_state.json'), ('ballbot2', '/srv/ballbot2/state.json')):
        try:
            st = json.load(open(path)); h = st.get('history', [])[-15:]
            out[name] = dict(history=h, times=st.get('times'))
            if name == 'ballbot':
                out[name]['songs'] = {s['id']: (s.get('title') or s.get('orig')) for s in st.get('songs', [])}
        except Exception as e: out[name] = {'error': str(e)[:120]}
    return out


def main():
    snap = dict(date=TODAY.isoformat(), created=dt.datetime.now().isoformat(timespec='minutes'), accounts={}, bots=bot_context())
    frm, frm30 = (TODAY - dt.timedelta(days=21)).isoformat(), (TODAY - dt.timedelta(days=30)).isoformat()
    for name, key, acc, bot, fmt in ACCOUNTS:
        if not key or not acc: snap['accounts'][name] = dict(error='kein Key/Account eingerichtet', bot=bot, format=fmt); continue
        a = get(key, '/analytics', dict(platform='tiktok', accountId=acc, fromDate=frm, toDate=TODAY.isoformat()))
        f = get(key, '/accounts/follower-stats', dict(accountIds=acc, fromDate=frm30, toDate=TODAY.isoformat(), granularity='daily'))
        dm = get(key, '/analytics/daily-metrics', dict(platform='tiktok', accountId=acc, fromDate=frm30, toDate=TODAY.isoformat()))
        bt = get(key, '/analytics/best-time', dict(platform='tiktok', accountId=acc))
        snap['accounts'][name] = dict(bot=bot, format=fmt, account_id=acc, analytics=trim(a), followers=trim(f),
                                      daily_metrics=trim(dm), best_time=trim(bt))
        time.sleep(1)
    os.makedirs(os.path.join(REPO, 'snapshots'), exist_ok=True)
    js = json.dumps(snap, indent=1, ensure_ascii=False)
    open(os.path.join(REPO, 'snapshots', f'{TODAY.isoformat()}.json'), 'w').write(js)
    open(os.path.join(REPO, 'latest.json'), 'w').write(js)
    g = lambda *a: subprocess.run(['git', '-C', REPO] + list(a), capture_output=True, text=True)
    g('add', '-A'); g('-c', 'user.name=statsbot', '-c', 'user.email=statsbot@localhost', 'commit', '-qm', f'stats {TODAY}')
    r = g('push', '-q', 'origin', 'stats')
    if r.returncode != 0:
        print('PUSH FEHLGESCHLAGEN:', r.stderr.strip()[-400:]); notify('⚠️ Statistik konnte nicht zu GitHub hochgeladen werden: ' + r.stderr.strip()[-200:])
        raise SystemExit(1)
    ok = [n for n, v in snap['accounts'].items() if 'error' not in v and 'error' not in (v.get('analytics') or {})]
    print('OK ✅', TODAY, '| Accounts mit Daten:', ', '.join(ok) or '–')


def notify(text):
    tok = E1.get('TELEGRAM_TOKEN')
    try: chat = json.load(open('/srv/ballbot/state.json')).get('owner_chat')
    except Exception: chat = None
    if tok and chat:
        try: requests.post(f'https://api.telegram.org/bot{tok}/sendMessage', data=dict(chat_id=chat, text=text), timeout=30)
        except Exception: pass


if __name__ == '__main__':
    main()
