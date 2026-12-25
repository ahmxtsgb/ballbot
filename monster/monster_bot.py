#!/usr/bin/env python3
"""Monster-Serie: plant fertige Folgen auf TikTok, YouTube und Instagram ein (alle 20 Min. per monsterbot.timer).

Ablauf: Claude baut abends die Folgen, legt das Video unter einer geheimen Adresse ab und schreibt einen VERSCHLÜSSELTEN
Auftrag in den Branch `monster` (auftraege.json). Lesen kann ihn nur dieser Server (privater Schlüssel in /etc/monsterbot.pem).
Jeden Tag 2 Plätze: um 18:14 und um 22:13, jeden Tag neu ausgewürfelt (+-15 Min.), immer mindestens 4 Stunden Abstand,
auf allen Konten exakt dieselbe Minute.

  monster_bot.py              Aufträge holen, einplanen, Ergebnisse prüfen (normaler Lauf)
  monster_bot.py --einrichten Keys und Konten hinterlegen (macht install_monster.sh)
  monster_bot.py --konten     alle TikTok-/YouTube-/Instagram-Konten der hinterlegten Zernio-Keys anzeigen
  monster_bot.py --plan       zeigen, was geplant ist
  monster_bot.py --pause / --weiter / --weg ID    neue Folgen anhalten / weitermachen / eine geplante Folge löschen
MONSTER_DRY=1: nichts posten, nichts hochladen."""
import base64, datetime as dt, fcntl, glob, hashlib, json, logging, os, random, subprocess, sys, tempfile, time
from zoneinfo import ZoneInfo
import requests
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shapes'))

E = os.environ; DRY = E.get('MONSTER_DRY') == '1'; ETC = E.get('MONSTER_ETC', '/etc'); DATA = E.get('MONSTER_DATA', '/srv/monsterbot')
ENVF, PEM = f'{ETC}/monsterbot.json', f'{ETC}/monsterbot.pem'; STATE = f'{DATA}/state.json'
JOBS = E.get('MONSTER_JOBS', 'https://raw.githubusercontent.com/ahmxtsgb/ballbot/monster/auftraege.json')
TZN = 'Europe/Berlin'; TZ = ZoneInfo(TZN); BASE = E.get('MONSTER_BASE', 'https://zernio.com/api/v1')
PLAETZE = ((18, 14), (22, 13)); STREUUNG = 15; ABSTAND = 240; VORLAUF = 25                     # Minuten
NAMEN = {'tiktok': 'TikTok', 'youtube': 'YouTube', 'instagram': 'Instagram'}
TIKTOK = dict(privacy_level='PUBLIC_TO_EVERYONE', allow_comment=True, allow_duet=True, allow_stitch=True, content_preview_confirmed=True, express_consent_given=True)
os.makedirs(DATA, exist_ok=True)
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s', handlers=[logging.StreamHandler(), logging.FileHandler(f'{DATA}/monsterbot.log')])
log = logging.getLogger('monster')


def lade(p, sonst):
    try: return json.load(open(p))
    except FileNotFoundError: return sonst


def speichere(p, d):
    t = p + '.neu'; json.dump(d, open(t, 'w'), indent=1, ensure_ascii=False); os.replace(t, p)


CFG = lade(ENVF, {})                                     # {"keys": ["..."], "konten": {"tiktok": {"key": 0, "id": "...", "name": "..."}, ...}}


def env_datei(name):
    out = {}
    try:
        for l in open(f'{ETC}/{name}'):
            if '=' in l and not l.lstrip().startswith('#'): k, v = l.split('=', 1); out[k.strip()] = v.strip().strip('"').strip("'")
    except FileNotFoundError: pass
    return out


def tg(text):
    tok = env_datei('ballbot.env').get('TELEGRAM_TOKEN'); chat = lade('/srv/ballbot/state.json', {}).get('owner_chat')
    if DRY or not tok or not chat: log.info('TG %s', text); return
    try: requests.post(f'https://api.telegram.org/bot{tok}/sendMessage', data=dict(chat_id=chat, text=text), timeout=60)
    except Exception as e: log.warning('telegram: %s', e)


def zr(key, method, path, **kw):
    if DRY and method != 'GET': log.info('ZERNIO %s %s %s', method, path, json.dumps(kw.get('json'), ensure_ascii=False)[:600]); return {'post': {'_id': 'dry'}, 'publicUrl': 'https://dry/x.mp4', 'uploadUrl': None}
    h = dict(kw.pop('headers', {})); h['Authorization'] = f'Bearer {key}'; last = ''
    for i in range(4):
        try:
            r = requests.request(method, BASE + path, headers=h, timeout=120, **kw)
            if r.status_code == 409: return {'duplicate': True}
            if r.status_code < 500 and r.status_code != 429:
                if r.status_code >= 400: raise RuntimeError(f'Zernio {r.status_code}: {r.text[:300]}')
                return r.json() if r.text.strip() else {}
            last = f'{r.status_code} {r.text[:200]}'
        except requests.RequestException as e: last = str(e)
        time.sleep(6 * (i + 1))
    raise RuntimeError(f'Zernio {method} {path}: {last}')


def konten(keys):
    """alle passenden Konten: [(nummer des keys, plattform, id, name)]"""
    out = []
    for n, k in enumerate(keys):
        try: j = zr(k, 'GET', '/accounts')
        except Exception as e: print(f'Key {n + 1}: {e}'); continue
        for a in (j.get('accounts', j) if isinstance(j, dict) else j):
            p = str(a.get('platform', '')).lower()
            if p in NAMEN: out.append((n, p, a.get('_id') or a.get('id'), a.get('username') or a.get('displayName') or '?'))
    return out


def einrichten():
    """fragt Keys ab (unsichtbar), zeigt alle Konten und merkt sich, welche zur Monster-Serie gehören"""
    import getpass
    keys = list(CFG.get('keys', [])); eigene = len(keys)
    for datei, name in (('ballbot.env', 'ZERNIO_API_KEY'), ('battlebot.env', 'BATTLE_ZERNIO_KEY'), ('ballbot2.env', 'B2_ZERNIO_KEY')):
        k = env_datei(datei).get(name)
        if k and k not in keys: keys.append(k)
    print('\nZernio-Key für die Monster-Konten einfügen und Enter (wird beim Einfügen NICHT angezeigt).\nMehrere Keys: einen nach dem anderen. Wenn du fertig bist oder der Key schon auf dem Server ist: einfach nur Enter.')
    while True:
        k = getpass.getpass('Key: ').strip()
        if not k: break
        if k not in keys: keys.append(k)
        print(f'  ok, gespeichert ({len(k)} Zeichen)')
    fremd = json.dumps([env_datei(d) for d in ('ballbot.env', 'battlebot.env', 'ballbot2.env')]) + '6b210fc12f7e36fda9ac2595 6aff1338b7eed013b9bcff7d 6b2455da3b352e8cb34868e3 6b2454e4f7d9d941e59bc7eb'
    liste = konten(keys); print('\nGefundene Konten:')
    for i, (n, p, a, name) in enumerate(liste, 1): print(f"  {i:2d}  {NAMEN[p]:10s} {name}" + ('   (gehört schon zu einem anderen Bot)' if a in fremd else ''))
    if not liste: sys.exit('Keine Konten gefunden. Erst die Konten bei Zernio verbinden, dann nochmal starten.')
    vor = {}
    for i, (n, p, a, name) in enumerate(liste, 1):
        if 'dreadnamed' in name.lower().replace(' ', '').replace('_', '').replace('.', '') and a not in fremd: vor.setdefault(p, str(i))
    while True:
        w = input('\nWelche gehören zur Monster-Serie? Nummern mit Leerzeichen eintippen (z. B. 4 5 6) und Enter' + (f" [nur Enter = {' '.join(vor.values())}]" if vor else '') + ': ').split() or list(vor.values())
        try: aus = [liste[int(x) - 1] for x in w]
        except (ValueError, IndexError): print('Bitte nur Nummern aus der Liste.'); continue
        if aus and len({p for _, p, _, _ in aus}) == len(aus) and not any(a in fremd for _, _, a, _ in aus): break
        print('Bitte höchstens ein Konto pro Plattform, und keins von einem anderen Bot.')
    nutzt = sorted({n for n, *_ in aus}); d = dict(keys=[keys[n] for n in nutzt], konten={p: dict(key=nutzt.index(n), id=a, name=name) for n, p, a, name in aus})
    alt = os.umask(0o077); speichere(ENVF, d); os.umask(alt); print('\nGemerkt: ' + ', '.join(f"{NAMEN[p]} {k['name']}" for p, k in d['konten'].items()))
    fehlt = [NAMEN[p] for p in NAMEN if p not in d['konten']]
    if fehlt: print(f"Noch ohne: {', '.join(fehlt)}. Kannst du später nachholen: einfach nochmal starten.")


def entschluessle(a):
    """Auftrag = {"id","k","d"}: k = Einmal-Schlüssel (RSA), d = Inhalt (AES-256)"""
    with tempfile.TemporaryDirectory() as t:
        open(f'{t}/k', 'wb').write(base64.b64decode(a['k'])); open(f'{t}/d', 'wb').write(base64.b64decode(a['d']))
        run = lambda *c: subprocess.run(c, check=True, capture_output=True).stdout
        run('openssl', 'pkeyutl', '-decrypt', '-inkey', PEM, '-in', f'{t}/k', '-out', f'{t}/p', '-pkeyopt', 'rsa_padding_mode:oaep')
        return json.loads(run('openssl', 'enc', '-d', '-aes-256-cbc', '-pbkdf2', '-pass', f'file:{t}/p', '-in', f'{t}/d'))


def tageszeiten(st, tag):
    """zwei zufällige Uhrzeiten für diesen Tag (einmal gewürfelt, dann fest), mind. 4 Std. Abstand, nicht dieselben Minuten wie am Vortag"""
    k = tag.isoformat()
    if k not in st['zeiten']:
        alt = st['zeiten'].get((tag - dt.timedelta(days=1)).isoformat(), []); rnd = random.SystemRandom()
        while True:
            m = [h * 60 + mi + rnd.randint(-STREUUNG, STREUUNG) for h, mi in PLAETZE]; z = [f'{x // 60:02d}:{x % 60:02d}' for x in m]
            if m[1] - m[0] >= ABSTAND and not set(z) & set(alt): break
        st['zeiten'][k] = z
    return [dt.datetime.combine(tag, dt.time(int(z[:2]), int(z[3:])), TZ) for z in st['zeiten'][k]]


def naechster_platz(st):
    belegt = {f['zeit'] for f in st['folgen'].values() if not f.get('weg')}; jetzt = dt.datetime.now(TZ)
    for d in range(60):
        for z in tageszeiten(st, jetzt.date() + dt.timedelta(days=d)):
            if z > jetzt + dt.timedelta(minutes=VORLAUF) and z.isoformat() not in belegt: return z


def hole_video(a):
    p = f"{DATA}/{a['id']}.mp4"
    if not os.path.exists(p):
        with requests.get(a['video_url'], stream=True, timeout=300) as r:
            r.raise_for_status()
            with open(p + '.teil', 'wb') as f:
                for b in r.iter_content(1 << 20): f.write(b)
        os.replace(p + '.teil', p)
    if a.get('sha256') and hashlib.sha256(open(p, 'rb').read()).hexdigest() != a['sha256']: os.remove(p); raise RuntimeError('Video beschädigt angekommen')
    return p


def fuer_tiktok(src):
    """TikTok zeigt Uploads über die Schnittstelle mit 30 Bildern/s: sauber halbieren statt TikTok überblenden lassen"""
    dst = src[:-4] + '_tt.mp4'
    if not os.path.exists(dst):
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src, '-vf', 'fps=30,format=yuv420p,setsar=1', '-c:v', 'libx264', '-preset', 'medium', '-tune', 'animation', '-crf', '18', '-maxrate', '7500k', '-bufsize', '7500k',
                        '-profile:v', 'high', '-level', '4.2', '-g', '60', '-c:a', 'aac', '-b:a', '192k', '-ar', '44100', '-movflags', '+faststart', dst + '.teil.mp4'], check=True); os.replace(dst + '.teil.mp4', dst)
    return dst


def hochladen(key, p):
    pre = zr(key, 'POST', '/media/presign', json={'filename': os.path.basename(p), 'contentType': 'video/mp4', 'size': os.path.getsize(p)})
    if DRY: return pre['publicUrl']
    for _ in range(3):
        try:
            with open(p, 'rb') as f: r = requests.put(pre['uploadUrl'], data=f, headers={'Content-Type': 'video/mp4'}, timeout=1800)
            if r.status_code < 300: return pre['publicUrl']
            log.warning('upload %s', r.status_code)
        except requests.RequestException as e: log.warning('upload: %s', e)
        time.sleep(8)
    raise RuntimeError('Upload zu Zernio fehlgeschlagen')


def einplanen(a, plattform, url, wann):
    k = CFG['konten'][plattform]; t = a['texte'][plattform]; e = {'platform': plattform, 'accountId': k['id']}
    body = {'content': t['text'], 'mediaItems': [{'type': 'video', 'url': url}], 'platforms': [e], 'scheduledFor': wann.strftime('%Y-%m-%dT%H:%M:%S'), 'timezone': TZN}
    if plattform == 'tiktok': body['tiktokSettings'] = TIKTOK
    if plattform == 'youtube': e['platformSpecificData'] = {'title': t['titel'][:100], 'visibility': 'public', 'madeForKids': False, 'categoryId': '24'}; body['tags'] = t.get('tags', [])
    r = zr(CFG['keys'][k['key']], 'POST', '/posts', json=body, headers={'Idempotency-Key': f"monster-{a['id']}-{plattform}-{wann:%Y%m%d%H%M}"}); p = r.get('post', r)
    return p.get('_id') or p.get('id') or ('doppelt' if r.get('duplicate') else None)


def fehlertexte(o):
    out = []
    if isinstance(o, dict):
        for k, v in o.items(): out += [v.strip()[:200]] if 'error' in k.lower() and isinstance(v, str) and v.strip() else fehlertexte(v)
    elif isinstance(o, list):
        for v in o: out += fehlertexte(v)
    return out


def neue_folgen(st):
    try: liste = requests.get(JOBS, params={'t': int(time.time())}, timeout=60); liste = liste.json() if liste.status_code == 200 else []
    except Exception as e: log.warning('aufträge: %s', e); return
    for roh in liste:
        fid = roh['id']; f = st['folgen'].get(fid)
        if f and all(p in f['posts'] or f.get('versuche', {}).get(p, 0) >= 3 for p in CFG['konten']): continue
        if f and dt.datetime.fromisoformat(f['zeit']) < dt.datetime.now(TZ) + dt.timedelta(minutes=5): continue           # zu spät für Nachzügler
        try:
            a = entschluessle(roh); wann = dt.datetime.fromisoformat(f['zeit']) if f else naechster_platz(st); p = hole_video(a); f = f or dict(titel=a['titel'], zeit=wann.isoformat(), posts={}, status={}); st['folgen'][fid] = f; urls = {}; v = f.setdefault('versuche', {}); vorher = (sorted(f['posts']), sorted(f.get('fehler', {})))
            for pl in CFG['konten']:
                if pl in f['posts'] or v.get(pl, 0) >= 3: continue
                v[pl] = v.get(pl, 0) + 1
                try:
                    n = CFG['konten'][pl]['key']; art = (n, pl == 'tiktok')
                    if art not in urls: urls[art] = hochladen(CFG['keys'][n], fuer_tiktok(p) if pl == 'tiktok' and not DRY else p)
                    f['posts'][pl] = einplanen(a, pl, urls[art], wann); f['status'][pl] = 'geplant'; f.setdefault('fehler', {}).pop(pl, None)
                except Exception as e: log.exception(pl); f.setdefault('fehler', {})[pl] = str(e)[:300]
            speichere(STATE, st); gut = [NAMEN[x] for x in f['posts']]; schlecht = f.get('fehler', {})
            if vorher != (sorted(f['posts']), sorted(schlecht)): tg(f"👹 Monster-Folge „{f['titel']}“ geplant: {wann:%d.%m. um %H:%M} auf {', '.join(gut) or 'keiner Plattform'}" + ''.join(f'\n❌ {NAMEN[x]}: {e}' for x, e in schlecht.items()))
        except Exception as e:
            log.exception('auftrag %s', fid); n = st['pech'].get(fid, 0) + 1; st['pech'][fid] = n
            if n in (1, 6): tg(f'👹 ❌ Monster-Folge {fid} konnte nicht geplant werden (Versuch {n}): {str(e)[:250]}')


def pruefen(st):
    """nach der Post-Zeit nachsehen, ob es überall rausgegangen ist, und Bescheid sagen"""
    jetzt = dt.datetime.now(TZ)
    for fid, f in st['folgen'].items():
        if f.get('fertig') or f.get('weg') or dt.datetime.fromisoformat(f['zeit']) + dt.timedelta(minutes=12) > jetzt: continue
        zeilen = []; offen = False; alt = jetzt - dt.datetime.fromisoformat(f['zeit']) > dt.timedelta(hours=3)
        for pl, pid in f['posts'].items():
            try: j = zr(CFG['keys'][CFG['konten'][pl]['key']], 'GET', f'/posts/{pid}'); p = j.get('post', j)
            except Exception as e: p = {'status': 'unklar', 'error': str(e)}
            s = str(p.get('status')); err = fehlertexte(p); url = next((x.get(q) for x in p.get('platforms', []) if isinstance(x, dict) for q in ('platformPostUrl', 'postUrl', 'url') if x.get(q)), '')
            if s == 'published' and not err: f['status'][pl] = 'online'; zeilen.append(f'✅ {NAMEN[pl]} {url}')
            elif s in ('failed', 'partial') or err: f['status'][pl] = 'fehlgeschlagen'; f.setdefault('fehler', {})[pl] = (err or ['ohne Angabe'])[0]; zeilen.append(f"❌ {NAMEN[pl]}: {(err or ['Zernio nennt keinen Grund'])[0]}")
            elif alt: f['status'][pl] = s; zeilen.append(f'⚠️ {NAMEN[pl]}: Status {s}')
            else: offen = True
        if not offen:
            f['fertig'] = True; tg(f"👹 „{f['titel']}“\n" + '\n'.join(zeilen))
            for p in glob.glob(f'{DATA}/{fid}*.mp4'): os.remove(p)


def bericht(st):
    """Zustand in den Branch stats schreiben, damit Claude abends sieht, was gelaufen ist"""
    import statsrepo as SR
    d = dict(stand=dt.datetime.now(TZ).isoformat(timespec='minutes'), konten={p: k['name'] for p, k in CFG.get('konten', {}).items()}, pause=st.get('pause', False),
             folgen={i: {k: f.get(k) for k in ('titel', 'zeit', 'status', 'fehler', 'fertig', 'weg')} for i, f in sorted(st['folgen'].items(), key=lambda x: x[1]['zeit'])[-30:]}, zeiten=dict(sorted(st['zeiten'].items())[-5:]))
    d['wartet'] = sum(1 for f in st['folgen'].values() if not f.get('weg') and dt.datetime.fromisoformat(f['zeit']) > dt.datetime.now(TZ)); kern = json.dumps({k: v for k, v in d.items() if k != 'stand'}, sort_keys=True)
    if DRY: print(json.dumps(d, indent=1, ensure_ascii=False)); return
    if st.get('bericht') == hashlib.md5(kern.encode()).hexdigest(): return
    with SR.lock():
        if not SR.sync(): return
        os.makedirs(f'{SR.REPO}/control', exist_ok=True); speichere(f'{SR.REPO}/control/monster_status.json', d); pub = subprocess.run(['openssl', 'pkey', '-in', PEM, '-pubout'], capture_output=True, text=True).stdout
        if pub: open(f'{SR.REPO}/control/monster_pub.pem', 'w').write(pub)
        ok, err = SR.commit_push('monster: Status')
    if ok: st['bericht'] = hashlib.md5(kern.encode()).hexdigest()
    else: log.warning('bericht: %s', err)


def main():
    st = lade(STATE, dict(folgen={}, zeiten={}, pech={}))
    if '--einrichten' in sys.argv: return einrichten()
    if '--konten' in sys.argv:
        for n, p, i, name in konten(CFG.get('keys', [])): print(f'Key {n + 1}: {NAMEN[p]:10s} {name:28s} {i}')
        return
    if '--plan' in sys.argv:
        for i, f in sorted(st['folgen'].items(), key=lambda x: x[1]['zeit']): print(f['zeit'][:16].replace('T', ' '), i, f['titel'], f['status'], f.get('fehler') or '')
        return
    if '--pause' in sys.argv or '--weiter' in sys.argv: st['pause'] = '--pause' in sys.argv; speichere(STATE, st); print('pausiert' if st['pause'] else 'läuft'); return
    if '--weg' in sys.argv:
        fid = sys.argv[sys.argv.index('--weg') + 1]; f = st['folgen'][fid]
        for pl, pid in f['posts'].items(): zr(CFG['keys'][CFG['konten'][pl]['key']], 'DELETE', f'/posts/{pid}')
        f['weg'] = True; speichere(STATE, st); print('gelöscht:', f['titel']); return
    if not CFG.get('konten') or not os.path.exists(PEM): sys.exit('Noch nicht eingerichtet: bash /opt/ballbot/monster/install_monster.sh')
    lk = open(f'{DATA}/lock', 'w')
    try: fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError: print('läuft schon'); return
    if not st.get('pause'): neue_folgen(st)
    speichere(STATE, st); pruefen(st); speichere(STATE, st)
    try: bericht(st)
    except Exception as e: log.warning('bericht: %s', e)
    speichere(STATE, st)


if __name__ == '__main__': main()
