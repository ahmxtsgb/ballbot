#!/usr/bin/env python3
"""DreadNamed: plant fertige Folgen auf TikTok und YouTube ein (alle 10 Min. per neuesprojekt-posten.timer).

Eigenständig: liegt in /opt/neuesprojekt, Daten in /srv/neuesprojekt, braucht nur Python (keine Zusatzpakete).
Der Zernio-Key steht NUR in /etc/neuesprojekt.env (Zeile ZERNIO_KEY=...) und wird nirgends ausgegeben oder kopiert.

Ablauf: Claude baut die Folgen und trägt sie in auftraege.json ein (Branch `dreadnamed`). Dieses Skript lädt das Video
herunter, lädt es zu Zernio hoch und legt auf beiden Konten einen Post mit genau derselben Uhrzeit an.
Jeden Tag 2 Plätze: um 18:14 und um 22:13, jeden Tag neu gewürfelt (+-15 Min.), immer mindestens 4 Stunden Abstand.

  posten.py              Aufträge holen, einplanen, Ergebnisse prüfen (normaler Lauf)
  posten.py --konten     zeigen, welche Konten benutzt werden
  posten.py --plan       zeigen, was geplant ist
  posten.py --pause / --weiter      nichts Neues mehr einplanen / wieder einplanen
  posten.py --weg ID     eine geplante Folge wieder löschen
  posten.py --probe      alles durchspielen, aber nichts hochladen und nichts posten"""
import datetime as dt, fcntl, glob, hashlib, json, os, random, subprocess, sys, time, urllib.error, urllib.parse, urllib.request
from zoneinfo import ZoneInfo

E = os.environ; ENVF = E.get('NP_ENV', '/etc/neuesprojekt.env'); DATA = E.get('NP_DATA', '/srv/neuesprojekt'); HIER = os.path.dirname(os.path.abspath(__file__))
JOBS = E.get('NP_JOBS', f'{HIER}/auftraege.json'); STATE = f'{DATA}/state.json'; BASE = E.get('NP_BASE', 'https://zernio.com/api/v1'); PROBE = '--probe' in sys.argv
STATUS_ZIEL = E.get('NP_STATUS', 'git@github.com:ahmxtsgb/ballbot.git'); TZN = 'Europe/Berlin'; TZ = ZoneInfo(TZN)
PLAETZE = ((18, 14), (22, 13)); STREUUNG = 15; ABSTAND = 240; VORLAUF = 20                                             # Minuten
NAMEN = {'tiktok': 'TikTok', 'youtube': 'YouTube'}; WUNSCHNAME = 'dreadnamed'
TIKTOK = dict(privacy_level='PUBLIC_TO_EVERYONE', allow_comment=True, allow_duet=True, allow_stitch=True, content_preview_confirmed=True, express_consent_given=True)


def log(*a):
    z = f"{dt.datetime.now(TZ):%d.%m. %H:%M:%S} " + ' '.join(str(x) for x in a); print(z, flush=True)
    try: open(f'{DATA}/posten.log', 'a').write(z + '\n')
    except OSError: pass


def lade(p, sonst):
    try: return json.load(open(p))
    except FileNotFoundError: return sonst


def speichere(p, d): json.dump(d, open(p + '.neu', 'w'), indent=1, ensure_ascii=False); os.replace(p + '.neu', p)


def zeile(datei, name):
    try:
        for l in open(datei):
            if '=' in l and l.split('=', 1)[0].strip().removeprefix('export ').strip() == name: return l.split('=', 1)[1].strip().strip('"').strip("'")
    except OSError: pass
    return ''


def tg(text):
    """Nachricht über den vorhandenen Telegram-Bot (dessen Einstellungen werden nur gelesen)"""
    log('Telegram:', text.replace('\n', ' | '))
    tok = zeile('/etc/ballbot.env', 'TELEGRAM_TOKEN'); chat = lade('/srv/ballbot/state.json', {}).get('owner_chat') if os.path.exists('/srv/ballbot/state.json') else None
    if PROBE or not tok or not chat: return
    try: urllib.request.urlopen(f'https://api.telegram.org/bot{tok}/sendMessage', urllib.parse.urlencode(dict(chat_id=chat, text=text)).encode(), timeout=30).read()
    except Exception as e: log('telegram ging nicht:', type(e).__name__)


def zr(method, path, daten=None, kopf=None):
    """Zernio-Aufruf mit Wiederholung bei Aussetzern"""
    if PROBE and method != 'GET': log('PROBE', method, path, json.dumps(daten, ensure_ascii=False)[:500]); return {'post': {'_id': 'probe'}, 'publicUrl': 'https://probe/x.mp4'}
    key = zeile(ENVF, 'ZERNIO_KEY'); last = ''
    if not key: sys.exit(f'In {ENVF} steht keine Zeile ZERNIO_KEY=...')
    for i in range(4):
        q = urllib.request.Request(BASE + path, method=method, data=json.dumps(daten).encode() if daten is not None else None, headers={'Authorization': f'Bearer {key}', 'Content-Type': 'application/json', 'User-Agent': 'dreadnamed/1.0', **(kopf or {})})
        try:
            with urllib.request.urlopen(q, timeout=120) as r: t = r.read().decode(); return json.loads(t) if t.strip() else {}
        except urllib.error.HTTPError as e:
            t = e.read().decode(errors='replace')[:300]
            if e.code == 409: return {'doppelt': True}
            if e.code < 500 and e.code != 429: raise RuntimeError(f'Zernio {e.code}: {t}') from None
            last = f'{e.code} {t}'
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e: last = str(e)
        time.sleep(E.get('NP_SCHNELL') and .1 or 6 * (i + 1))
    raise RuntimeError(f'Zernio {method} {path}: {last}')


def konten():
    """das TikTok- und das YouTube-Konto, die beide dreadnamed heißen; auf alle anderen Namen wird nie gepostet"""
    j = zr('GET', '/accounts'); alle = j.get('accounts', j) if isinstance(j, dict) else j; out = {}
    for p in NAMEN:
        k = [(a.get('_id') or a.get('id'), a.get('username') or a.get('displayName') or '?', ''.join(str(a.get(x) or '') for x in ('username', 'displayName')).lower().replace(' ', '').replace('_', '').replace('.', '')) for a in alle if str(a.get('platform', '')).lower() == p]
        gut = [x for x in k if WUNSCHNAME in x[2]]
        if len(gut) == 1: out[p] = dict(id=gut[0][0], name=gut[0][1])
        elif len(gut) > 1: raise RuntimeError(f"{NAMEN[p]}: {len(gut)} Konten heißen dreadnamed ({', '.join(x[1] for x in gut)}). Ich poste lieber nichts.")
        elif k: log(f"{NAMEN[p]}: verbunden ist nur {', '.join(x[1] for x in k)}, aber kein dreadnamed. Dort wird nichts gepostet.")
    return out


def tageszeiten(st, tag):
    """zwei zufällige Uhrzeiten für diesen Tag (einmal gewürfelt, dann fest), mind. 4 Std. Abstand, andere Minuten als am Vortag"""
    k = tag.isoformat()
    if k not in st['zeiten']:
        alt = st['zeiten'].get((tag - dt.timedelta(days=1)).isoformat(), []); w = random.SystemRandom()
        while True:
            m = [h * 60 + mi + w.randint(-STREUUNG, STREUUNG) for h, mi in PLAETZE]; z = [f'{x // 60:02d}:{x % 60:02d}' for x in m]
            if m[1] - m[0] >= ABSTAND and not {x[3:] for x in z} & {x[3:] for x in alt}: break
        st['zeiten'][k] = z
    return [dt.datetime.combine(tag, dt.time(int(z[:2]), int(z[3:])), TZ) for z in st['zeiten'][k]]


def platz(st, a):
    """Zeitpunkt für einen Auftrag: "sofort", der gewünschte Tag+Platz oder der nächste freie Platz"""
    jetzt = dt.datetime.now(TZ).replace(second=0, microsecond=0); belegt = {f['zeit'] for f in st['folgen'].values() if not f.get('weg')}; geht = lambda z: z > jetzt + dt.timedelta(minutes=VORLAUF) and z.isoformat() not in belegt
    if a.get('wann') == 'sofort': return jetzt + dt.timedelta(minutes=6)
    if a.get('tag'):
        z = tageszeiten(st, dt.date.fromisoformat(a['tag']))[a.get('platz', 1) - 1]
        if geht(z): return z
    start = max(jetzt.date(), dt.date.fromisoformat(a['tag'])) if a.get('tag') else jetzt.date()
    for d in range(90):
        for z in tageszeiten(st, start + dt.timedelta(days=d)):
            if geht(z): return z


def hole(url, sha, ziel):
    if not os.path.exists(ziel):
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'dreadnamed/1.0'}), timeout=300) as r, open(ziel + '.teil', 'wb') as f:
            while b := r.read(1 << 20): f.write(b)
        os.replace(ziel + '.teil', ziel)
    h = hashlib.sha256()
    with open(ziel, 'rb') as f:
        while b := f.read(1 << 20): h.update(b)
    if sha and h.hexdigest() != sha: os.remove(ziel); raise RuntimeError('Video ist beschädigt angekommen')
    return ziel


def hochladen(p):
    g = os.path.getsize(p); pre = zr('POST', '/media/presign', {'filename': os.path.basename(p), 'contentType': 'video/mp4', 'size': g})
    if PROBE: return pre['publicUrl']
    for i in range(4):
        try:
            with open(p, 'rb') as f:
                with urllib.request.urlopen(urllib.request.Request(pre['uploadUrl'], data=f, method='PUT', headers={'Content-Type': 'video/mp4', 'Content-Length': str(g)}), timeout=1800) as r:
                    if r.status < 300: return pre['publicUrl']
        except Exception as e: log('Upload, Versuch', i + 1, type(e).__name__, getattr(e, 'code', ''))
        time.sleep(E.get('NP_SCHNELL') and .1 or 10)
    raise RuntimeError('Hochladen zu Zernio hat nicht geklappt')


def anlegen(a, pl, konto, url, wann):
    t = a['texte'][pl]; e = {'platform': pl, 'accountId': konto['id']}
    b = {'content': t['text'], 'mediaItems': [{'type': 'video', 'url': url}], 'platforms': [e], 'scheduledFor': f'{wann:%Y-%m-%dT%H:%M:%S}', 'timezone': TZN}
    if pl == 'tiktok': b['tiktokSettings'] = TIKTOK
    else: e['platformSpecificData'] = {'title': t['titel'][:100], 'visibility': 'public', 'madeForKids': False, 'categoryId': '24'}; b['tags'] = t.get('tags', [])
    r = zr('POST', '/posts', b, {'Idempotency-Key': f"dn-{a['id']}-{pl}-{wann:%Y%m%d%H%M}"}); p = r.get('post', r) or {}
    return p.get('_id') or p.get('id') or ('doppelt' if r.get('doppelt') else None)


def neue_folgen(st, K):
    for a in lade(JOBS, []):
        fid = a['id']; f = st['folgen'].get(fid); offen = [p for p in K if not f or (p not in f['posts'] and f['versuche'].get(p, 0) < 3)]
        if not offen or (f and (f.get('weg') or dt.datetime.fromisoformat(f['zeit']) < dt.datetime.now(TZ) + dt.timedelta(minutes=4))): continue
        try:
            if not f: f = dict(titel=a['titel'], zeit=platz(st, a).isoformat(), posts={}, status={}, fehler={}, versuche={})
            wann = dt.datetime.fromisoformat(f['zeit']); vorher = json.dumps([f['posts'], f['fehler']])
            urls = {}
            for pl in offen:                                                                  # erst alle Videos hochladen ...
                f['versuche'][pl] = f['versuche'].get(pl, 0) + 1
                try: v = a.get(f'video_{pl}') or a['video']; log(fid, NAMEN[pl], 'wird hochgeladen'); urls[pl] = hochladen(hole(v['url'], v.get('sha256'), f'{DATA}/{fid}_{hashlib.md5(v["url"].encode()).hexdigest()[:6]}.mp4'))
                except Exception as e: f['fehler'][pl] = str(e)[:300]; log(fid, NAMEN[pl], 'FEHLER', e)
            if a.get('wann') == 'sofort' and not f['posts']: wann = platz(st, a); f['zeit'] = wann.isoformat()
            for pl, url in urls.items():                                                      # ... dann alle Posts mit derselben Uhrzeit anlegen
                try: f['posts'][pl] = anlegen(a, pl, K[pl], url, wann); f['status'][pl] = 'geplant'; f['fehler'].pop(pl, None)
                except Exception as e: f['fehler'][pl] = str(e)[:300]; log(fid, NAMEN[pl], 'FEHLER', e)
                st['folgen'][fid] = f; PROBE or speichere(STATE, st)
            st['folgen'][fid] = f
            if json.dumps([f['posts'], f['fehler']]) != vorher: tg(f"👹 DreadNamed: „{f['titel']}“ geplant für {wann:%d.%m. um %H:%M} Uhr auf {' + '.join(NAMEN[x] for x in f['posts']) or 'keinem Konto'}" + ''.join(f'\n❌ {NAMEN[x]}: {e}' for x, e in f['fehler'].items()))
        except Exception as e:
            log('Auftrag', fid, 'FEHLER', e); n = st['pech'][fid] = st['pech'].get(fid, 0) + 1
            if n in (1, 12): tg(f'👹 ❌ DreadNamed: Folge {fid} konnte nicht geplant werden: {str(e)[:250]}')


def fehlertexte(o):
    out = []
    if isinstance(o, dict):
        for k, v in o.items(): out += [v.strip()[:200]] if 'error' in k.lower() and isinstance(v, str) and v.strip() else fehlertexte(v)
    elif isinstance(o, list):
        for v in o: out += fehlertexte(v)
    return out


def pruefen(st):
    """nach der Post-Zeit nachsehen, ob beide Posts rausgegangen sind"""
    jetzt = dt.datetime.now(TZ)
    for fid, f in st['folgen'].items():
        z = dt.datetime.fromisoformat(f['zeit'])
        if f.get('fertig') or f.get('weg') or not f['posts'] or z + dt.timedelta(minutes=3) > jetzt: continue
        zeilen, offen = [], False
        for pl, pid in f['posts'].items():
            try: j = zr('GET', f'/posts/{pid}'); p = j.get('post', j)
            except Exception as e: p = {'status': 'unklar', 'error': str(e)}
            s = str(p.get('status')); err = fehlertexte(p); url = next((x.get(q) for x in p.get('platforms', []) if isinstance(x, dict) for q in ('platformPostUrl', 'postUrl', 'url') if x.get(q)), '')
            if s == 'published': f['status'][pl] = 'online'; f.setdefault('url', {})[pl] = url; zeilen.append(f'✅ {NAMEN[pl]} {url}')
            elif s in ('failed', 'partial'): f['status'][pl] = 'fehlgeschlagen'; f['fehler'][pl] = (err or ['Zernio nennt keinen Grund'])[0]; zeilen.append(f"❌ {NAMEN[pl]}: {f['fehler'][pl]}")
            elif jetzt - z > dt.timedelta(hours=2): f['status'][pl] = s; zeilen.append(f'⚠️ {NAMEN[pl]}: hängt noch (Status {s})')
            else: offen = True
        if not offen:
            f['fertig'] = True; tg(f"👹 DreadNamed: „{f['titel']}“\n" + '\n'.join(zeilen))
            for p in glob.glob(f'{DATA}/{fid}_*.mp4'): os.remove(p)


def zahlen(st, K):
    """Aufrufe, Likes usw. der letzten 30 Tage, damit Claude daraus lernt (höchstens alle 5 Stunden)"""
    if time.time() - st.get('zahlen_um', 0) < 5 * 3600: return
    st['zahlen_um'] = time.time(); heute = dt.date.today(); Z = st['zahlen'] = {}
    for pl, k in K.items():
        try:
            j = zr('GET', '/analytics?' + urllib.parse.urlencode(dict(platform=pl, accountId=k['id'], fromDate=(heute - dt.timedelta(days=30)).isoformat(), toDate=heute.isoformat(), limit=100)))
            Z[pl] = [dict(text=str(p.get('content') or p.get('title') or '')[:70], am=p.get('publishedAt') or p.get('scheduledFor'), **{a: b for a, b in (p.get('analytics') or p.get('metrics') or {}).items() if isinstance(b, (int, float))}) for p in j.get('posts', [])][:60]
        except Exception as e: Z[pl] = f'nicht verfügbar: {str(e)[:160]}'


def bericht(st, K):
    """Stand in den Branch dreadnamed-status legen (nur ein Commit, wächst nicht), damit Claude sieht, was gelaufen ist"""
    d = dict(konten={p: k['name'] for p, k in K.items()}, pause=bool(st.get('pause')), wartet=sum(1 for f in st['folgen'].values() if not f.get('weg') and dt.datetime.fromisoformat(f['zeit']) > dt.datetime.now(TZ)),
             folgen={i: {k: f.get(k) for k in ('titel', 'zeit', 'status', 'fehler', 'url', 'fertig', 'weg') if f.get(k)} for i, f in sorted(st['folgen'].items(), key=lambda x: x[1]['zeit'])[-60:]}, zahlen=st.get('zahlen', {}), pech=st['pech'])
    h = hashlib.md5(json.dumps(d, sort_keys=True).encode()).hexdigest()
    if PROBE: print(json.dumps(d, indent=1, ensure_ascii=False)); return
    if st.get('bericht') == h: return
    r = f'{DATA}/status'; g = lambda *a: subprocess.run(['git', '-C', r, *a], capture_output=True, text=True, timeout=120)
    if not os.path.isdir(f'{r}/.git'): os.makedirs(r, exist_ok=True); g('init', '-q'); g('remote', 'add', 'origin', STATUS_ZIEL)
    speichere(f'{r}/status.json', dict(stand=f'{dt.datetime.now(TZ):%Y-%m-%d %H:%M}', **d)); g('add', '-A'); n = ['--amend'] if g('rev-parse', 'HEAD').returncode == 0 else []
    g('-c', 'user.name=server', '-c', 'user.email=server@localhost', 'commit', '-q', *n, '-m', 'Stand'); p = g('push', '-q', '--force', 'origin', 'HEAD:refs/heads/dreadnamed-status')
    if p.returncode == 0: st['bericht'] = h
    else: log('Stand konnte nicht zu GitHub:', p.stderr.strip()[-200:])


def main():
    os.makedirs(DATA, exist_ok=True); st = lade(STATE, {}); [st.setdefault(k, {}) for k in ('folgen', 'zeiten', 'pech')]
    if '--plan' in sys.argv:
        for i, f in sorted(st['folgen'].items(), key=lambda x: x[1]['zeit']): print(f"  {f['zeit'][8:10]}.{f['zeit'][5:7]}. {f['zeit'][11:16]} Uhr  {f['titel']}  " + ', '.join(f'{NAMEN[p]}: {s}' for p, s in f['status'].items()) + (f"  FEHLER {f['fehler']}" if f['fehler'] else ''))
        return
    if '--pause' in sys.argv or '--weiter' in sys.argv: st['pause'] = '--pause' in sys.argv; speichere(STATE, st); print('pausiert' if st['pause'] else 'läuft wieder'); return
    if '--weg' in sys.argv:
        f = st['folgen'][sys.argv[sys.argv.index('--weg') + 1]]; [zr('DELETE', f'/posts/{i}') for i in f['posts'].values()]; f['weg'] = True; speichere(STATE, st); print('gelöscht:', f['titel']); return
    K = konten()
    if '--konten' in sys.argv: [print(f'  {NAMEN[p]}: ' + (K[p]['name'] if p in K else 'NICHT VERBUNDEN')) for p in NAMEN]; return
    if not K: sys.exit('Bei Zernio ist noch kein Konto mit dem Namen dreadnamed verbunden.')
    lk = open(f'{DATA}/lock', 'w')
    try: fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError: print('läuft gerade schon'); return
    if not st.get('pause'): neue_folgen(st, K)
    for schritt in (lambda: pruefen(st), lambda: zahlen(st, K), lambda: bericht(st, K)):
        PROBE or speichere(STATE, st)
        try: schritt()
        except Exception as e: log('FEHLER', type(e).__name__, e)
    PROBE or speichere(STATE, st)


if __name__ == '__main__': main()
