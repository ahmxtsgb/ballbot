# Shared settings, state file and Telegram helpers.
import subprocess
import os, json, fcntl, logging, time, html, datetime as dt
from zoneinfo import ZoneInfo
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.environ.get('BALLBOT_DATA', '/srv/ballbot')
TZNAME = os.environ.get('BALLBOT_TZ', 'Europe/Berlin'); TZ = ZoneInfo(TZNAME)
DRY = os.environ.get('BALLBOT_DRY') == '1'
TG_TOKEN = os.environ.get('TELEGRAM_TOKEN', '')
ZERNIO_KEY = os.environ.get('ZERNIO_API_KEY', '')
ACCOUNTS = {'balls': os.environ.get('ZERNIO_BALLS_ID', '6b210fc12f7e36fda9ac2595'),
            'bruv': os.environ.get('ZERNIO_BRUV_ID', '6aff1338b7eed013b9bcff7d')}
NAMES = {'balls': 'justliftballs', 'bruv': 'justliftbruv'}
AUDIO_EXT = ('.mp3', '.m4a', '.wav', '.ogg', '.oga', '.opus', '.aac', '.flac', '.webm')
ACCOUNTS_OFF = {'bruv'}     # 21.12. 18:24: justliftbruv paused by the user ("da kommt bald was neues"): nothing is rendered or planned for it
DEFAULTS = dict(songs=[], queue=[], priority=[], cycle=1, paused=False, times=['14:00', '18:30', '22:30'], offset_min=[30, 60],
                owner_chat=None, history=[], pal_i=0, next_id=1, last_run=None, warned=[],
                de_queue=[], de_priority=[], de_cycle=1, bruv_long=False)

for _d in ('songs', 'work', 'out', 'logs'): os.makedirs(os.path.join(DATA, _d), exist_ok=True)
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s',
                    handlers=[logging.StreamHandler(), logging.FileHandler(os.path.join(DATA, 'logs', 'ballbot.log'))])
log = logging.getLogger('ballbot')


def P(*p): return os.path.join(DATA, *p)
def now(): return dt.datetime.now(TZ)
def esc(s): return html.escape(str(s or ''))


def load():
    try: d = json.load(open(P('state.json')))
    except FileNotFoundError: d = {}
    for k, v in DEFAULTS.items(): d.setdefault(k, json.loads(json.dumps(v)))
    return d


def save(d):
    tmp = P('state.json.tmp')
    with open(tmp, 'w') as f: json.dump(d, f, indent=1, ensure_ascii=False)
    os.replace(tmp, P('state.json'))


class state:
    """with state() as st: ...   short critical sections only (file lock)."""
    def __enter__(self):
        self.lk = open(P('state.lock'), 'w'); fcntl.flock(self.lk, fcntl.LOCK_EX); self.d = load(); return self.d
    def __exit__(self, et, ev, tb):
        if et is None: save(self.d)
        fcntl.flock(self.lk, fcntl.LOCK_UN); self.lk.close()


# Two song libraries: 'en' (main, both accounts) and 'de' (1-minute sounds for justliftbruv, used only when bruv_long is on).
LIBS = {'en': ('queue', 'priority', 'cycle'), 'de': ('de_queue', 'de_priority', 'de_cycle')}
LIB_OF = {'balls': 'en', 'bruv': 'de'}
LIBNAME = {'en': 'Hauptsammlung', 'de': '1-Minuten-Sammlung (justliftbruv)'}
def lib_of(s): return (s or {}).get('lib', 'en')
def lib_songs(st, lib): return [s for s in st['songs'] if lib_of(s) == lib]


def song_by_id(st, sid): return next((s for s in st['songs'] if s['id'] == sid), None)
def label(s):
    if not s: return '?'
    if s.get('title'): return f"{s['title']}" + (f" – {s['artist']}" if s.get('artist') else '')
    return s.get('orig') or s['id']


def tg(method, files=None, **params):
    if DRY or not TG_TOKEN:
        log.info('TG %s %s', method, {k: str(v)[:160] for k, v in params.items()}); return {'ok': True, 'result': {}}
    for i in range(3):
        try:
            for f in (files or {}).values(): f.seek(0)
            r = requests.post(f'https://api.telegram.org/bot{TG_TOKEN}/{method}', data=params, files=files, timeout=300)
            j = r.json()
            if j.get('ok') or r.status_code < 500:
                if not j.get('ok'): log.warning('tg %s: %s', method, j.get('description'))
                return j
        except Exception as e: log.warning('tg %s failed: %s', method, e)
        time.sleep(4 * (i + 1))
    return {'ok': False}


def owner(): return load().get('owner_chat')


def send(text, chat=None):
    chat = chat or owner()
    if chat: return tg('sendMessage', chat_id=chat, text=text, parse_mode='HTML', disable_web_page_preview='true')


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


def send_video(path, caption='', chat=None):
    chat = chat or owner()
    if not chat: return
    if DRY or not TG_TOKEN: return tg('sendVideo', chat_id=chat, caption=caption, video=path)
    meta, thumb = tg_video_meta(path)
    with open(path, 'rb') as f:
        files = {'video': f}
        if thumb: files['thumb'] = open(thumb, 'rb'); meta['thumbnail'] = 'attach://thumb'
        try: return tg('sendVideo', files=files, chat_id=chat, caption=caption[:1000], supports_streaming='true', **meta)
        finally:
            if thumb: files['thumb'].close(); os.remove(thumb)
