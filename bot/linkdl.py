# Sound from a TikTok / YouTube / SoundCloud / Instagram ... link -> mp3 (does what ssstik.io does, without the website).
# TikTok: the original sound (music.playUrl from the page, same file as ssstik's "MP3" button); otherwise yt-dlp extracts the audio.
# yt-dlp installs itself into the bot's venv on first use and updates itself when a download fails (sites change often).
import os, re, sys, json, subprocess
import requests
from .common import AUDIO_EXT, log

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
MEDIA = ('tiktok.com', 'youtube.com', 'youtu.be', 'soundcloud.com', 'instagram.com', 'x.com', 'twitter.com', 'facebook.com', 'fb.watch',
         'vimeo.com', 'twitch.tv', 'snapchat.com', 'reddit.com', 'bandcamp.com', 'mixcloud.com', 'audiomack.com', 'spotify.com')


def host(url): return re.sub(r'^https?://', '', url.strip()).split('/')[0].split('?')[0].lower()
def is_media(url): h = host(url); return any(h == m or h.endswith('.' + m) for m in MEDIA)
def safe(s): s = re.sub(r'[\\/:*?"<>|\r\n\t]+', ' ', str(s or '')); return re.sub(r'\s+', ' ', s).strip(' .-')[:90] or 'sound'


def _env():
    e = dict(os.environ); e['PATH'] = os.path.dirname(sys.executable) + os.pathsep + e.get('PATH', ''); return e   # venv bin (deno) in PATH


def _pip(*pkgs):
    cmd = [sys.executable, '-m', 'pip', 'install', '-q', '-U', *pkgs]; r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    if r.returncode and 'externally-managed' in (r.stderr or ''): r = subprocess.run(cmd + ['--break-system-packages'], capture_output=True, text=True, timeout=900)
    return r.returncode == 0


def ensure(update=False):
    """yt-dlp (+ curl-cffi for TikTok, deno for YouTube) in this venv; update=True: newest version"""
    if not update and subprocess.run([sys.executable, '-m', 'yt_dlp', '--version'], capture_output=True, timeout=60).returncode == 0: return True
    ok = _pip('yt-dlp[default,curl-cffi]') or _pip('yt-dlp[default]')
    _pip('deno')                                                       # optional JS runtime for YouTube, fine if it fails
    log.info('yt-dlp %s', 'updated' if ok else 'install FAILED'); return ok


def _session():
    try:
        from curl_cffi import requests as cr                          # looks like a real Chrome to TikTok
        return cr.Session(impersonate='chrome')
    except Exception:
        s = requests.Session(); s.headers['User-Agent'] = UA; return s


def _find_music(o):
    """first dict with an http 'playUrl' and a title/author (TikTok's music object) anywhere in the page JSON"""
    if isinstance(o, dict):
        pu = o.get('playUrl')
        if isinstance(pu, str) and pu.startswith('http') and ('title' in o or 'authorName' in o): return o
        o = list(o.values())
    if isinstance(o, list):
        for v in o:
            r = _find_music(v)
            if r: return r
    return None


def music_from_html(html):
    for m in re.finditer(r'<script[^>]*type="application/json"[^>]*>(.*?)</script>', html, re.S):
        try: mu = _find_music(json.loads(m.group(1)))
        except Exception: continue
        if mu: return mu
    return None


def tiktok_sound(url, out_dir):
    s = _session()
    html = s.get(url, headers={'User-Agent': UA, 'Accept-Language': 'en-US,en;q=0.9'}, timeout=30, allow_redirects=True).text
    mu = music_from_html(html)
    if not mu: return None
    name = safe(f"{mu.get('authorName') or ''} - {mu.get('title') or 'sound'}")
    a = s.get(mu['playUrl'], headers={'User-Agent': UA, 'Referer': 'https://www.tiktok.com/'}, timeout=120)
    if a.status_code != 200 or len(a.content) < 20000: return None
    dst = os.path.join(out_dir, name + '.mp3'); open(dst, 'wb').write(a.content); return dst


def ytdlp_audio(url, out_dir, music_page=False):
    args = [sys.executable, '-m', 'yt_dlp', '-x', '--audio-format', 'mp3', '--audio-quality', '0', '--no-warnings', '--no-progress',
            '--match-filter', 'duration < 1200', '--trim-filenames', '120', '--max-downloads', '1',
            '-o', os.path.join(out_dir, '%(artist,creator,uploader)s - %(track,title)s.%(ext)s')]
    args += ['--yes-playlist', '--playlist-items', '1'] if music_page else ['--no-playlist']
    return subprocess.run(args + [url], capture_output=True, text=True, timeout=900, env=_env())


def _why(err):
    e = (err or '').strip(); last = ([l for l in e.splitlines() if 'ERROR' in l] or e.splitlines() or [''])[-1]
    if 'confirm you' in e and 'bot' in e: return 'YouTube blockt gerade Server-Downloads. Schick mir lieber den TikTok-Link oder die MP3.'
    if re.search(r'private|login|log in|sign in', e, re.I): return 'Das Video ist privat oder braucht einen Login.'
    if 'Unsupported URL' in e and 'tiktok.com' in e: return 'Der TikTok-Link führt zu keinem Video oder Sound. Kopier ihn bitte nochmal (Teilen → Link kopieren).'
    if 'Unsupported URL' in e: return 'Diese Seite kenne ich nicht.'
    return re.sub(r'^.*?ERROR:\s*', '', last)[:220] or 'unbekannter Fehler'


def fetch(url, out_dir):
    """downloads the sound behind a media link into out_dir, returns [audio files]; raises RuntimeError with a readable reason"""
    if 'spotify.com' in host(url): raise RuntimeError('Spotify-Links gehen leider nicht (Kopierschutz). Schick mir den TikTok-, YouTube- oder SoundCloud-Link zum Song.')
    found = lambda: [os.path.join(out_dir, f) for f in sorted(os.listdir(out_dir)) if f.lower().endswith(AUDIO_EXT)]
    if 'tiktok.com' in host(url):
        try:
            f = tiktok_sound(url, out_dir)
            if f: log.info('tiktok sound: %s', os.path.basename(f)); return [f]
        except Exception as e: log.warning('tiktok sound page: %s', e)
    ensure(); r = None
    for attempt in range(2):
        r = ytdlp_audio(url, out_dir, music_page='/music/' in url)
        if found(): return found()
        log.warning('yt-dlp try %d: %s', attempt + 1, (r.stderr or '')[-400:])
        if attempt == 0: ensure(update=True)                         # site changed? newest yt-dlp, then once more
    raise RuntimeError(_why(r.stderr if r else ''))
