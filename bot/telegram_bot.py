# Telegram bot: songs in, status and controls.   python -m bot.telegram_bot
import os, sys, re, time, json, shutil, tempfile, threading, subprocess
import requests
from .common import P, ROOT, TG_TOKEN, AUDIO_EXT, log, load, state, send, tg, label, esc, now
from . import library

HELP = ('🎛 <b>Befehle</b>\n'
        'Schick mir einfach Songs (MP3 & Co., gern viele auf einmal), eine ZIP bis 20 MB oder einen Google-Drive-/Dropbox-Link zu einer ZIP.\n\n'
        '/status – Überblick\n/naechste – die nächsten Songs\n/skip – nächsten Song nach hinten schieben\n'
        '/zeiten 14:00 18:30 22:30 – Post-Zeiten (justliftbruv postet 30–60 Min. später)\n'
        '/pause – nichts mehr planen · /weiter – wieder einschalten\n'
        '/test – 1 Song als Vorschau rendern (postet nichts)\n/jetzt – den Tageslauf sofort starten (plant für morgen)\n/hilfe – diese Liste')


def download(file_id, dst):
    j = tg('getFile', file_id=file_id)
    if not j.get('ok'): raise RuntimeError(j.get('description') or 'Datei nicht abrufbar (über 20 MB?)')
    with requests.get(f"https://api.telegram.org/file/bot{TG_TOKEN}/{j['result']['file_path']}", stream=True, timeout=300) as r:
        r.raise_for_status()
        with open(dst, 'wb') as f:
            for b in r.iter_content(1 << 20): f.write(b)


def status_text():
    st = load(); nxt = (st['priority'] + st['queue'])[:3]
    sid2 = {s['id']: s for s in st['songs']}
    return (f"📊 <b>Status</b>\nSongs in der Sammlung: {len(st['songs'])}\nRunde {st['cycle']} · noch {len(st['queue']) + len(st['priority'])} in dieser Runde\n"
            f"{'⏸ pausiert' if st['paused'] else '▶️ läuft'} · Post-Zeiten: {', '.join(st['times'])}\n"
            f"Nächste Songs: {', '.join(esc(label(sid2.get(x))) for x in nxt) or '–'}\nLetzter Lauf: {st['last_run'] or '–'}")


class Bot:
    def __init__(self): self.pending = 0; self.last_add = 0.0; self.lock = threading.Lock()

    def handle(self, m):
        chat = m['chat']['id']; text = (m.get('text') or m.get('caption') or '').strip()
        st = load()
        if st['owner_chat'] is None:
            if text.startswith('/start'):
                with state() as s2: s2['owner_chat'] = chat
                send('👋 Hi! Ich bin dein Ball-Bot. Ab jetzt höre ich nur auf dich.\n\n' + HELP, chat)
            return
        if chat != st['owner_chat']: return
        f = m.get('audio') or m.get('document') or m.get('voice')
        if f: return self.on_file(f, chat)
        if text: self.on_text(text, chat)

    def on_file(self, f, chat):
        name = f.get('file_name') or ((f.get('performer') + ' - ' if f.get('performer') else '') + (f.get('title') or 'song') + '.mp3')
        if (f.get('file_size') or 0) > 20 * 1024 * 1024:
            return send('⚠️ Telegram lässt Bots nur Dateien bis 20 MB laden. Lade die Datei in Google Drive hoch und schick mir den Freigabe-Link.', chat)
        tmp = tempfile.mkdtemp(dir=P('work')); dst = os.path.join(tmp, os.path.basename(name))
        try:
            download(f['file_id'], dst)
            with state() as st:
                if name.lower().endswith('.zip'): n = library.import_zip(st, dst)
                elif name.lower().endswith(AUDIO_EXT): n = library.add_file(st, dst, name, priority=True)
                else: n = -1
        finally: shutil.rmtree(tmp, ignore_errors=True)
        if n < 0: return send('🤔 Das ist keine Audio-Datei.', chat)
        with self.lock: self.pending += n; self.last_add = time.time()

    def flush(self):
        with self.lock:
            if self.pending and time.time() - self.last_add > 6:
                st = load(); send(f"✅ {self.pending} neue(r) Song(s) gespeichert. In der Sammlung: {len(st['songs'])}.", st['owner_chat']); self.pending = 0

    def import_link(self, url, chat):
        send('⬇️ Lade den Link herunter …', chat)
        try:
            tmp, files = library.download_link(url)
            try:
                with state() as st: n = library.import_files(st, files); tot = len(st['songs'])
            finally: shutil.rmtree(tmp, ignore_errors=True)
            send(f'✅ {n} Song(s) aus dem Link übernommen. In der Sammlung: {tot}.' if n else '🤔 Im Link waren keine (neuen) Audio-Dateien.', chat)
        except Exception as e:
            log.exception('link'); send(f'⚠️ Download hat nicht geklappt: {esc(e)}\nIst der Link auf „Jeder mit dem Link“ freigegeben?', chat)

    def on_text(self, text, chat):
        url = re.search(r'https?://\S+', text)
        if url: return threading.Thread(target=self.import_link, args=(url.group(0), chat), daemon=True).start()
        cmd, *args = text.split(); cmd = cmd.lower().split('@')[0]
        if cmd in ('/start', '/hilfe', '/help'): send(HELP, chat)
        elif cmd == '/status': send(status_text(), chat)
        elif cmd in ('/pause', '/weiter'):
            with state() as st: st['paused'] = cmd == '/pause'
            send('⏸ Pausiert. Ab jetzt plane ich nichts Neues (schon geplante Posts laufen noch). /weiter schaltet es wieder ein.' if cmd == '/pause' else '▶️ Läuft wieder.', chat)
        elif cmd == '/zeiten':
            ok = [a for a in args if re.fullmatch(r'([01]?\d|2[0-3]):[0-5]\d', a)]
            if not ok or len(ok) != len(args) or len(ok) > 6: return send('So geht’s: /zeiten 14:00 18:30 22:30 (1 bis 6 Uhrzeiten)', chat)
            with state() as st: st['times'] = sorted(f'{int(a.split(":")[0]):02d}:{a.split(":")[1]}' for a in ok); t = st['times']
            send(f"🕒 Neue Post-Zeiten: {', '.join(t)} – also {len(t)} Songs pro Tag. Gilt ab dem nächsten Lauf.", chat)
        elif cmd == '/naechste':
            st = load(); sid2 = {s['id']: s for s in st['songs']}; nxt = (st['priority'] + st['queue'])[:8]
            send('🎵 Als Nächstes:\n' + '\n'.join(f'{i + 1}. {esc(label(sid2.get(x)))}' for i, x in enumerate(nxt)) if nxt else 'Keine Songs in der Warteschlange.', chat)
        elif cmd == '/skip':
            with state() as st:
                src = st['priority'] if st['priority'] else st['queue']
                if not src: return send('Nichts zum Überspringen.', chat)
                sid = src.pop(0); st['queue'].append(sid); s = next((x for x in st['songs'] if x['id'] == sid), None)
            send(f'⏭ {esc(label(s))} ist jetzt ganz hinten.', chat)
        elif cmd in ('/jetzt', '/test'):
            subprocess.Popen([sys.executable, '-m', 'bot.daily'] + (['--test'] if cmd == '/test' else []), cwd=ROOT,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            send('🚀 Gestartet. Ich melde mich, wenn es fertig ist.', chat)
        else: send('🤷 Kenne ich nicht. /hilfe zeigt alle Befehle.', chat)

    def run(self):
        offf = P('tg_offset'); off = int(open(offf).read()) if os.path.exists(offf) else 0
        log.info('bot started')
        while True:
            try:
                r = requests.get(f'https://api.telegram.org/bot{TG_TOKEN}/getUpdates', params={'offset': off, 'timeout': 10}, timeout=40).json()
                ups = r.get('result', []) if r.get('ok') else []
                if not r.get('ok'): log.warning('getUpdates: %s', r.get('description')); time.sleep(5)
            except Exception as e:
                log.warning('poll: %s', e); time.sleep(5); continue
            for u in ups:
                off = u['update_id'] + 1; open(offf, 'w').write(str(off))
                m = u.get('message')
                if not m: continue
                try: self.handle(m)
                except Exception as e:
                    log.exception('handle'); send(f'⚠️ Fehler: {esc(e)}', m['chat']['id'])
            self.flush()


if __name__ == '__main__':
    Bot().run()
