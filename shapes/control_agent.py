#!/usr/bin/env python3
"""Remote control for Claude (runs every 15 min on the server, see CONTROL.md).
Reads control/queue.json from branch `stats` and runs ONLY whitelisted, validated actions - never arbitrary commands.
Every job must carry the user's approval text. Results -> control/log.json (+ control/status.json) and a Telegram message.
   /opt/ballbot/venv/bin/python /opt/ballbot/shapes/control_agent.py"""
import os, sys, json, re, fcntl, subprocess, datetime as dt
import requests
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import statsrepo as SR

ETC = os.environ.get('CTRL_ETC', '/etc'); SRV = os.environ.get('CTRL_SRV', '/srv'); DRY = os.environ.get('CTRL_DRY') == '1'
DONE = os.path.join(SRV, 'control', 'done.json')
ALIAS = {'ballbot': 'ballbot', 'justliftballs': 'ballbot', 'justliftbruv': 'ballbot',
         'triangletho': 'triangletho', 'battle': 'triangletho', 'cubethat': 'cubethat', 'cube': 'cubethat',
         'ballbot2': 'ballbot2', 'letballout': 'ballbot2', 'justproductslift': 'ballbot2', 'ocean': 'ballbot2', 'synthwave': 'ballbot2'}
TIMER = {'ballbot': 'ballbot-daily.timer', 'triangletho': 'battlebot-daily.timer', 'cubethat': 'cubebot-daily.timer', 'ballbot2': 'ballbot2-daily.timer'}
ENVKEY = {'triangletho': ('battlebot.env', 'BATTLE_TIMES'), 'cubethat': ('battlebot.env', 'CUBE_TIMES'), 'ballbot2': ('ballbot2.env', 'B2_TIMES')}
TEST = {'triangletho': ('battlebot.env', ['/opt/battlebot-venv/bin/python', '/opt/ballbot/shapes/bot2.py', '--now']),
        'cubethat': ('battlebot.env', ['/opt/battlebot-venv/bin/python', '/opt/ballbot/shapes/bot2.py', '--cube', '--now']),
        'ballbot2': ('ballbot2.env', ['/opt/ballbot/venv/bin/python', '/opt/ballbot/shapes/ballbot2.py', '--now'])}
ZACC = {'triangletho': ('battlebot.env', 'BATTLE_ZERNIO_KEY', 'BATTLE_ACCOUNT_ID'), 'cubethat': ('battlebot.env', 'BATTLE_ZERNIO_KEY', 'CUBE_ACCOUNT_ID'),
        'justliftballs': ('ballbot.env', 'ZERNIO_API_KEY', 'ZERNIO_BALLS_ID', '6b210fc12f7e36fda9ac2595'),
        'justliftbruv': ('ballbot.env', 'ZERNIO_API_KEY', 'ZERNIO_BRUV_ID', '6aff1338b7eed013b9bcff7d'),
        'letballout': ('ballbot2.env', 'B2_ZERNIO_KEY', 'B2_NEO_ID', '6b2455da3b352e8cb34868e3'),
        'justproductslift': ('ballbot2.env', 'B2_ZERNIO_KEY', 'B2_OCEAN_ID', '6b2454e4f7d9d941e59bc7eb')}
CATCHUP = {'triangletho': ('battlebot.env', ['/opt/battlebot-venv/bin/python', '/opt/ballbot/shapes/bot2.py', '--catchup']),
           'cubethat': ('battlebot.env', ['/opt/battlebot-venv/bin/python', '/opt/ballbot/shapes/bot2.py', '--cube', '--catchup']),
           'ballbot2': ('ballbot2.env', ['/opt/ballbot/venv/bin/python', '/opt/ballbot/shapes/ballbot2.py', '--catchup'])}   # LOOP accounts only
LOCKS = ['ballbot/daily.lock', 'battlebot/lock', 'battlebot/cube_lock', 'ballbot2/lock']
HHMM = re.compile(r'^([01]\d|2[0-3]):[0-5]\d$')


class Retry(Exception): pass          # try again at the next tick (e.g. a bot is rendering right now)


def run(cmd):
    if DRY: return f'(dry) {" ".join(cmd)}'
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if r.returncode != 0: raise RuntimeError((r.stderr or r.stdout).strip()[-300:])
    return (r.stdout or 'ok').strip()[-300:]


def bot_of(args):
    b = ALIAS.get(str(args.get('bot', '')).lower())
    if not b: raise ValueError(f"unbekannter Bot '{args.get('bot')}' (erlaubt: {', '.join(sorted(set(ALIAS)))})")
    return b


def acct_of(args):
    """one TikTok account (for posts / clear_scheduled): its own name, else the bot's single account"""
    n = str(args.get('account') or args.get('bot') or '').lower()
    if n in ZACC: return n
    b = bot_of(args)
    if b in ZACC: return b
    raise ValueError(f"bitte genau einen Account nennen ({', '.join(ZACC)})")


def times_of(args):
    t = args.get('times')
    if isinstance(t, str): t = t.split()
    if not isinstance(t, list) or not 1 <= len(t) <= 6 or not all(isinstance(x, str) and HHMM.match(x) for x in t):
        raise ValueError('times: 1-6 Uhrzeiten im Format HH:MM')
    return sorted(set(t))


def edit_ballbot_state(fn):
    lk = open(os.path.join(SRV, 'ballbot', 'state.lock'), 'w'); fcntl.flock(lk, fcntl.LOCK_EX)
    try:
        p = os.path.join(SRV, 'ballbot', 'state.json'); st = json.load(open(p)); res = fn(st)
        tmp = p + '.ctrl'; json.dump(st, open(tmp, 'w'), indent=1, ensure_ascii=False); os.replace(tmp, p); return res
    finally: fcntl.flock(lk, fcntl.LOCK_UN); lk.close()


def set_env(fname, key, value):
    p = os.path.join(ETC, fname); lines = open(p).read().splitlines(); new = f'{key}="{value}"'; hit = False
    for i, l in enumerate(lines):
        if l.split('=', 1)[0].strip() == key: lines[i] = new; hit = True
    if not hit: lines.append(new)
    tmp = p + '.ctrl'
    with open(tmp, 'w') as f: f.write('\n'.join(lines) + '\n')
    os.chmod(tmp, 0o600); os.replace(tmp, p)


def env_of(fname):
    out = {}
    for l in open(os.path.join(ETC, fname)):
        if '=' in l and not l.lstrip().startswith('#'):
            k, v = l.split('=', 1); out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def zernio(b):
    """(request function, account id) for a bot's Zernio key - the key never leaves the server"""
    if b not in ZACC: raise ValueError(f"gibt es nur für {', '.join(ZACC)}")
    f, kk, ka, *dflt = ZACC[b]; e = env_of(f); key, acc = e.get(kk, ''), e.get(ka, '') or (dflt[0] if dflt else '')
    if not key or not acc: raise ValueError(f'{b}: Zernio-Key oder Account-ID fehlt in {f}')
    def req(method, path, **kw):
        if DRY and method != 'GET': return {'dry': True}
        r = requests.request(method, 'https://zernio.com/api/v1' + path, headers={'Authorization': f'Bearer {key}'}, timeout=60, **kw)
        if r.status_code >= 400: raise RuntimeError(f'Zernio {method} {path.split("?")[0]}: {r.status_code} {r.text[:200]}')
        try: return r.json()
        except ValueError: return {}
    return req, acc


def mine(p, acc): return acc in json.dumps(p.get('platforms', ''))


def busy():
    out = []
    for rel in LOCKS:
        p = os.path.join(SRV, rel)
        if not os.path.exists(p): continue
        f = open(p, 'a')
        try: fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB); fcntl.flock(f, fcntl.LOCK_UN)
        except BlockingIOError: out.append(rel.split('/')[0])
        finally: f.close()
    return out


def status():
    sh = lambda c: subprocess.run(c, shell=True, capture_output=True, text=True, timeout=60).stdout[-3000:] if not DRY else f'(dry) {c}'
    units = 'ballbot-daily ballbot2-daily battlebot-daily cubebot-daily stats-push control-agent'
    st = dict(at=dt.datetime.now().isoformat(timespec='minutes'),
              timers=sh('systemctl list-timers --all --no-pager | grep -E "ballbot|battlebot|cubebot|stats-push|control-agent"'),
              last_results=sh(f'for u in {units}; do echo "$u: $(systemctl show -p Result,ExecMainStatus,ExecMainExitTimestamp --value $u.service | tr "\\n" " ")"; done'),
              telegram_bot=sh('systemctl is-active ballbot-bot'),
              logs={n: sh(f'tail -n 40 {SRV}/{p} 2>/dev/null') for n, p in (('ballbot', 'ballbot/logs/ballbot.log'), ('battle_cube', 'battlebot/battlebot.log'),
                                                                          ('ballbot2', 'ballbot2/ballbot2.log'))},
              journal={u: sh(f'journalctl -u {u}.service -n 15 --no-pager 2>/dev/null') for u in units.split()},
              busy=busy(), disk=sh('df -h / | tail -1'), memory=sh('free -m | head -2'), uptime=sh('uptime'),
              code_version=sh('git -C /opt/ballbot log -1 --format="%h %s %cd"'))
    os.makedirs(os.path.join(SR.REPO, 'control'), exist_ok=True)
    json.dump(st, open(os.path.join(SR.REPO, 'control', 'status.json'), 'w'), indent=1, ensure_ascii=False)
    return 'Server-Status in control/status.json'


def do(job):
    a, args = job.get('action'), job.get('args') or {}
    if a == 'set_times':
        b, t = bot_of(args), times_of(args)
        if b == 'ballbot':
            edit_ballbot_state(lambda st: st.__setitem__('times', t))
        else: set_env(*ENVKEY[b], ' '.join(t))
        return f"{b}: Post-Zeiten jetzt {', '.join(t)} (gilt ab dem nächsten Lauf)"
    if a in ('pause', 'resume'):
        b = bot_of(args)
        if b == 'ballbot':
            edit_ballbot_state(lambda st: st.__setitem__('paused', a == 'pause'))
            return f"ballbot {'pausiert' if a == 'pause' else 'läuft wieder'} (wie /pause bzw. /weiter)"
        run(['systemctl', 'disable' if a == 'pause' else 'enable', '--now', TIMER[b]])
        return f"{b} {'pausiert (Zeitplan aus)' if a == 'pause' else 'läuft wieder (Zeitplan an)'}"
    if a == 'test_post':
        b = bot_of(args)
        if b not in TEST: raise ValueError('test_post gibt es für triangletho, cubethat, ballbot2')
        env, cmd = TEST[b]; unit = 'claude-test-' + re.sub(r'[^a-zA-Z0-9-]', '-', str(job.get('id')))[:40]
        run(['systemd-run', '--unit', unit, '--collect', f'--property=EnvironmentFile={os.path.join(ETC, env)}'] + cmd)
        return f'{b}: Testvideo wird gerendert und ~5 Min. danach gepostet (läuft als {unit})'
    if a == 'fill_bruv':                                                 # ball bot: plan the missing justliftbruv videos of a day
        d = str(args.get('date', ''))
        try: day = dt.date.fromisoformat(d)
        except ValueError: raise ValueError('date: YYYY-MM-DD')
        if not dt.date.today() <= day <= dt.date.today() + dt.timedelta(days=1): raise ValueError('date: nur heute oder morgen')
        unit = 'claude-fill-' + re.sub(r'[^a-zA-Z0-9-]', '-', str(job.get('id')))[:40]
        run(['systemd-run', '--unit', unit, '--collect', f"--property=EnvironmentFile={os.path.join(ETC, 'ballbot.env')}",
             '--property=WorkingDirectory=/opt/ballbot', '/opt/ballbot/venv/bin/python', '-m', 'bot.bruvfill', day.isoformat()])
        return f'justliftbruv für {day:%d.%m.}: fehlende Videos werden gerendert und eingeplant (~15–20 Min., Übersicht kommt in Telegram)'
    if a == 'fill_balls':                                                # ball bot: (re)render + plan justliftballs for a day with that day's songs
        d = str(args.get('date', ''))
        try: day = dt.date.fromisoformat(d)
        except ValueError: raise ValueError('date: YYYY-MM-DD')
        if not dt.date.today() <= day <= dt.date.today() + dt.timedelta(days=1): raise ValueError('date: nur heute oder morgen')
        unit = 'claude-fillb-' + re.sub(r'[^a-zA-Z0-9-]', '-', str(job.get('id')))[:40]
        run(['systemd-run', '--unit', unit, '--collect', f"--property=EnvironmentFile={os.path.join(ETC, 'ballbot.env')}",
             '--property=WorkingDirectory=/opt/ballbot', '/opt/ballbot/venv/bin/python', '-m', 'bot.bruvfill', day.isoformat(), 'balls'])
        return f'justliftballs für {day:%d.%m.}: Videos werden neu gerendert und eingeplant (~15 Min., Übersicht kommt in Telegram)'
    if a == 'restart_telegram':
        run(['systemctl', 'restart', 'ballbot-bot.service']); return 'Telegram-Bot neu gestartet'
    if a == 'git_pull':
        b = busy()
        if b: raise Retry(f"gerade rendern: {', '.join(b)}")
        out = run(['git', '-C', '/opt/ballbot', 'pull', '--ff-only']); run(['systemctl', 'restart', 'ballbot-bot.service'])
        return 'Code aktualisiert: ' + out.splitlines()[-1] if out else 'Code aktualisiert'
    if a == 'status': return status()
    if a == 'test_link':                                                 # read only: try a sound link exactly like the Telegram bot, report every step
        url = str(args.get('url', ''))
        if not re.match(r'^https?://', url): raise ValueError('url: https://…')
        if DRY: return f'(dry) test_link {url}'
        e = dict(os.environ); e.update(env_of('ballbot.env'))
        r = subprocess.run(['/opt/ballbot/venv/bin/python', '-m', 'bot.linkdl', url], cwd='/opt/ballbot', env=e, capture_output=True, text=True, timeout=900)
        return ((r.stdout or '').strip().splitlines() or [''])[-1][:2500] or (r.stderr or '')[-1200:]
    if a == 'posts':                                                     # read only: the account's posts incl. Zernio/TikTok error texts
        b = acct_of(args); req, acc = zernio(b); seen = {}; errs = []
        for params in ({'limit': 100}, {'status': 'failed', 'limit': 50}, {'status': 'scheduled', 'limit': 100}):
            try:
                for p in req('GET', '/posts', params=params).get('posts', []):
                    if mine(p, acc): seen[p.get('_id') or p.get('id') or json.dumps(p)[:80]] = {k: v for k, v in p.items() if k not in ('mediaItems',)}
            except Exception as e: errs.append(str(e)[:150])
        out = sorted(seen.values(), key=lambda p: str(p.get('scheduledFor') or p.get('createdAt') or ''))
        os.makedirs(os.path.join(SR.REPO, 'control'), exist_ok=True)
        json.dump(dict(at=dt.datetime.now().isoformat(timespec='minutes'), errors=errs, posts=out),
                  open(os.path.join(SR.REPO, 'control', f'posts_{b}.json'), 'w'), indent=1, ensure_ascii=False)
        cnt = {}
        for p in out: cnt[str(p.get('status'))] = cnt.get(str(p.get('status')), 0) + 1
        return f"{b}: {len(out)} Posts bei Zernio ({', '.join(f'{k} {v}' for k, v in cnt.items()) or 'keine'}) → control/posts_{b}.json"
    if a == 'clear_scheduled':                                           # delete ONLY not-yet-published posts of exactly this account
        b = acct_of(args); req, acc = zernio(b); gone = skip = 0
        for p in req('GET', '/posts', params={'status': 'scheduled', 'limit': 100}).get('posts', []):
            if not mine(p, acc) or p.get('status') not in (None, 'scheduled'): continue
            if len([x for x in p.get('platforms', []) if isinstance(x, dict)]) > 1: skip += 1; continue
            req('DELETE', f"/posts/{p.get('_id') or p.get('id')}"); gone += 1
        return f'{b}: {gone} geplante Posts gelöscht' + (f' ({skip} mit anderen Accounts geteilt, nicht angefasst)' if skip else '')
    if a == 'catchup':                                                   # 1 video right away + the rest of today's times
        b = bot_of(args)
        if b not in CATCHUP: raise ValueError(f"catchup gibt es für {', '.join(CATCHUP)}")
        if b == 'ballbot2':                                              # LOOP videos need his sound effects in /srv/ballbot2/sounds (not in git)
            need = ['pop_kurz_06', 'snap_05', 'party_konfetti_05', 'explosion_klein_13', 'kalimba_hoch_02']
            miss = [n for n in need if not os.path.exists(os.path.join(SRV, 'ballbot2', 'sounds', n + '.wav'))]
            if miss and dt.datetime.now().isoformat(timespec='minutes') < str(job.get('until', '9999')): raise Retry(f'LOOP-Sounds fehlen noch ({miss[0]}.wav …)')
            if miss: raise ValueError(f'LOOP-Sounds fehlen in /srv/ballbot2/sounds ({len(miss)} von {len(need)} geprüft) – erst kopieren')
        env, cmd = CATCHUP[b]; unit = 'claude-catchup-' + re.sub(r'[^a-zA-Z0-9-]', '-', str(job.get('id')))[:40]
        run(['systemd-run', '--unit', unit, '--collect', f'--property=EnvironmentFile={os.path.join(ETC, env)}'] + cmd)
        return f'{b}: 1 Video sofort + die restlichen Zeiten von heute werden gerendert und eingeplant (Telegram meldet, ob TikTok es angenommen hat)'
    raise ValueError(f"unbekannte Aktion '{a}' (erlaubt: set_times, pause, resume, test_post, fill_bruv, fill_balls, restart_telegram, git_pull, status, test_link, "
                     f"posts, clear_scheduled, catchup)")


def notify(text):
    try:
        tok = next((l.split('=', 1)[1].strip().strip('"') for l in open(os.path.join(ETC, 'ballbot.env')) if l.startswith('TELEGRAM_TOKEN=')), '')
        chat = json.load(open(os.path.join(SRV, 'ballbot', 'state.json'))).get('owner_chat')
    except Exception: return
    if DRY: print('TG', text); return
    if tok and chat:
        try: requests.post(f'https://api.telegram.org/bot{tok}/sendMessage', data=dict(chat_id=chat, text=text), timeout=30)
        except Exception: pass


def main():
    os.makedirs(os.path.dirname(DONE), exist_ok=True)
    try: done = json.load(open(DONE))
    except Exception: done = {}
    with SR.lock():
        SR.sync()
        try: queue = json.load(open(os.path.join(SR.REPO, 'control', 'queue.json')))
        except FileNotFoundError: queue = []
        except Exception as e: queue = []; notify(f'⚠️ Fernbedienung: queue.json kaputt ({e})')
        results = []
        for job in queue if isinstance(queue, list) else []:
            jid = str(job.get('id', ''))
            if not jid or jid in done: continue
            if not str(job.get('approved', '')).strip():
                res = dict(ok=False, result='abgelehnt: keine Zustimmung des Nutzers eingetragen')
            else:
                try: res = dict(ok=True, result=do(job))
                except Retry as e: print('später:', jid, e); continue
                except Exception as e: res = dict(ok=False, result=f'Fehler: {str(e)[:300]}')
            done[jid] = dt.datetime.now().isoformat(timespec='minutes')
            results.append(dict(id=jid, action=job.get('action'), args=job.get('args'), at=done[jid], **res))
            if job.get('action') == 'git_pull' and res['ok']: break       # new code -> remaining jobs run at the next tick with it
        if results:
            lp = os.path.join(SR.REPO, 'control', 'log.json'); os.makedirs(os.path.dirname(lp), exist_ok=True)
            try: log = json.load(open(lp))
            except Exception: log = []
            json.dump((log + results)[-300:], open(lp, 'w'), indent=1, ensure_ascii=False)
            json.dump(done, open(DONE, 'w'), indent=1)
            ok, err = SR.commit_push('control: ' + ', '.join(r['id'] for r in results))
            notify('🤖 Claude-Fernbedienung (von dir freigegeben):\n' + '\n'.join(('✅ ' if r['ok'] else '❌ ') + r['result'] for r in results)
                   + ('' if ok else f'\n⚠️ Ergebnis konnte nicht zu GitHub: {err[-120:]}'))
            for r in results: print(('OK ' if r['ok'] else 'FEHLER ') + r['id'] + ': ' + r['result'])


if __name__ == '__main__':
    main()
