#!/usr/bin/env python3
"""Every evening (20:40): TikTok numbers of all 6 accounts (via each bot's own Zernio key) + a short server health report
-> branch `stats` of the GitHub repo, so the analysis (every 3 days) can read them. Read-only towards Zernio and the bots.
   /opt/ballbot/venv/bin/python /opt/ballbot/shapes/stats_push.py"""
import os, sys, json, time, subprocess, datetime as dt
import requests
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import statsrepo as SR

BASE = 'https://zernio.com/api/v1'; TODAY = dt.date.today()
ETC = os.environ.get('CTRL_ETC', '/etc'); SRV = os.environ.get('CTRL_SRV', '/srv')


def envfile(p):
    d = {}
    try:
        for line in open(p):
            if '=' in line and not line.strip().startswith('#'):
                k, v = line.strip().split('=', 1); d[k] = v.strip().strip('"')
    except FileNotFoundError: pass
    return d


E1, E2, E3 = envfile(f'{ETC}/ballbot.env'), envfile(f'{ETC}/battlebot.env'), envfile(f'{ETC}/ballbot2.env')
ACCOUNTS = [  # name, key, account id, bot, format
    ('justliftballs', E1.get('ZERNIO_API_KEY'), E1.get('ZERNIO_BALLS_ID', '6b210fc12f7e36fda9ac2595'), 'ballbot', 'ball escape, pastel rings. Since 24.12. (B2): named songs before unnamed sounds (max 1 unnamed/day at 17:30), former hits (>=50k views) return after >=10 days at 20:30'),
    ('justliftbruv', E1.get('ZERNIO_API_KEY'), E1.get('ZERNIO_BRUV_ID', '6aff1338b7eed013b9bcff7d'), 'ballbot', 'PAUSED since 21.12. 18:24 by the user (something new is coming) - no new posts. Before: ball escape, NEON-WHITE HALO look since 19.12. (song-matched tints; before: black hole look)'),
    ('triangletho', E2.get('BATTLE_ZERNIO_KEY'), E2.get('BATTLE_ACCOUNT_ID'), 'triangletho', 'ZEITBOMBE since 26.12. (his own project: clock hands split pearls 1 -> 10 000, ring cracks, glass bursts, seamless loop; 19-22.5 s, 60 fps, 4 sound variants, sometimes other colours; 3 posts/day at random times 12:45-14:45, 18:00-20:00, 23:00-00:45 Berlin for US+EU; tags #oddlysatisfying #physics #hydraulicpress #fy #goviral). 23.-25.12.: parkour races; 19.-22.12.: neon country battles'),
    ('cubethat', E2.get('BATTLE_ZERNIO_KEY'), E2.get('CUBE_ACCOUNT_ID'), 'cubethat', 'STRENGTH vs NUMBERS duel (1 ball xN vs swarm +N, since 18.12.; before: $2 -> $4 billion merge). B3 test 24.-26.12.: 12:00 slot = 14 s short version'),
    (E3.get('B2_NEO_NAME', 'letballout'), E3.get('B2_ZERNIO_KEY'), E3.get('B2_NEO_ID'), 'ballbot2', 'LOOP since 24.12. evening: balls multiply in a circle (a machine pushes them into launch pads, x3-x5 per pad, every round a new colour) until the ring bursts and rebuilds (endless loop), NO music - only sound effects; a different machine every day (10 machines, same look). Before 24.12.: ball escape with songs (neon-white vinyl look)'),
    (E3.get('B2_OCEAN_NAME', 'ocean'), E3.get('B2_ZERNIO_KEY'), E3.get('B2_OCEAN_ID'), 'ballbot2', 'ball escape, NEON-WHITE SONAR look since 21.12. (sweep beam, depth in metres; 19.-21.12. DOTS, before: deep ocean + streak). Since 24.12.: every 2nd post a known song (as letballout); B3 test 24.-26.12.: first slot = ~14 s short version'),
]


def get(key, path, params):
    err = 'request failed'
    for i in range(3):
        try:
            r = requests.get(BASE + path, params=params, headers={'Authorization': f'Bearer {key}'}, timeout=90)
            if r.status_code == 429 or r.status_code >= 500: time.sleep(10 * (i + 1)); continue
            if r.status_code >= 400: return {'error': f'{r.status_code}: {r.text[:300]}'}
            return r.json()
        except requests.RequestException as e: err = str(e)[:200]; time.sleep(5)
    return {'error': err}


def trim(x, depth=0):
    """keep the numbers, shorten long texts, drop huge nested blobs"""
    if isinstance(x, dict): return {k: trim(v, depth + 1) for k, v in x.items() if depth < 4 and k not in ('mediaItems', 'thumbnails', 'raw')}
    if isinstance(x, list): return [trim(v, depth + 1) for v in x[:60]]
    if isinstance(x, str): return x[:300]
    return x


def bot_context():
    """what the bots posted (song / matchup history) + their current post times"""
    out = {}
    for name, path in (('ballbot', f'{SRV}/ballbot/state.json'), ('triangletho', f'{SRV}/battlebot/state.json'),
                       ('cubethat', f'{SRV}/battlebot/cube_state.json'), ('ballbot2', f'{SRV}/ballbot2/state.json')):
        try:
            st = json.load(open(path)); out[name] = dict(history=st.get('history', [])[-15:])
            if name == 'ballbot':
                out[name].update(times=st.get('times'), paused=st.get('paused'), songs_total=len(st.get('songs', [])),
                                 songs={s['id']: (s.get('title') or s.get('orig')) for s in st.get('songs', [])})
        except Exception as e: out[name] = {'error': str(e)[:120]}
    out['triangletho_times'] = 'random: 12:45-14:45, 18:00-20:00, 23:00-00:45 (Zeitbombe)'; out['cubethat_times'] = E2.get('CUBE_TIMES', '12:00 16:30 20:30')
    out['ballbot2_times'] = E3.get('B2_TIMES', '11:30 15:30 19:30')
    return out


def sh(cmd):
    try: return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=60).stdout[-3000:]
    except Exception as e: return f'error: {e}'


def server_report():
    units = 'ballbot-daily ballbot2-daily battlebot-daily cubebot-daily stats-push control-agent'
    return dict(
        timers=sh('systemctl list-timers --all --no-pager | grep -E "ballbot|battlebot|cubebot|stats-push|control-agent"'),
        last_results=sh(f'for u in {units}; do echo "$u: $(systemctl show -p Result,ExecMainStatus,ExecMainExitTimestamp --value $u.service | tr "\\n" " ")"; done'),
        telegram_bot=sh('systemctl is-active ballbot-bot'),
        logs={n: sh(f'tail -n 25 {p} 2>/dev/null') for n, p in (('ballbot', f'{SRV}/ballbot/logs/ballbot.log'), ('battle_cube', f'{SRV}/battlebot/battlebot.log'),
                                                              ('ballbot2', f'{SRV}/ballbot2/ballbot2.log'))},
        disk=sh('df -h / | tail -1'), memory=sh('free -m | head -2'), uptime=sh('uptime'), code_version=sh('git -C /opt/ballbot log -1 --format="%h %s %cd"'))


def notify(text):
    tok = E1.get('TELEGRAM_TOKEN')
    try: chat = json.load(open(f'{SRV}/ballbot/state.json')).get('owner_chat')
    except Exception: chat = None
    if tok and chat:
        try: requests.post(f'https://api.telegram.org/bot{tok}/sendMessage', data=dict(chat_id=chat, text=text), timeout=30)
        except Exception: pass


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
    snap['server'] = server_report()
    js = json.dumps(snap, indent=1, ensure_ascii=False)
    with SR.lock():
        SR.sync()
        os.makedirs(os.path.join(SR.REPO, 'snapshots'), exist_ok=True)
        open(os.path.join(SR.REPO, 'snapshots', f'{TODAY.isoformat()}.json'), 'w').write(js)
        open(os.path.join(SR.REPO, 'latest.json'), 'w').write(js)
        ok, err = SR.commit_push(f'stats {TODAY}')
    if not ok:
        print('PUSH FEHLGESCHLAGEN:', err[-400:]); notify('⚠️ Statistik konnte nicht zu GitHub hochgeladen werden: ' + err[-200:])
        raise SystemExit(1)
    good = [n for n, v in snap['accounts'].items() if 'error' not in v and 'error' not in (v.get('analytics') or {})]
    print('OK ✅', TODAY, '| Accounts mit Daten:', ', '.join(good) or '–')


if __name__ == '__main__':
    main()
