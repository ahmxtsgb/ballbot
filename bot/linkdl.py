# Sound from a TikTok / YouTube / SoundCloud / Instagram ... link -> audio file (what ssstik.io does, without the website).
# TikTok (video AND sound links) tries several ways one after the other and keeps a short trace of what failed:
#   1. the page itself (TikTok puts the original sound's playUrl into the page data)   2. TikTok's embed page (videos)
#   3. TikTok's web API for sounds   4. tikwm.com (a public TikTok download API, like ssstik)   5. yt-dlp on a video (with that sound)
# yt-dlp is never used on a sound page directly: it needs TikTok's app API there, which TikTok blocked ("No working app info").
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
    """yt-dlp (+ curl-cffi so TikTok sees a real Chrome, deno for YouTube) in this venv; update=True: newest version"""
    if not update and subprocess.run([sys.executable, '-m', 'yt_dlp', '--version'], capture_output=True, timeout=60).returncode == 0: return True
    ok = _pip('yt-dlp[default,curl-cffi]') or _pip('yt-dlp[default]')
    _pip('deno')                                                       # optional JS runtime for YouTube, fine if it fails
    log.info('yt-dlp %s', 'updated' if ok else 'install FAILED'); return ok


def _session():
    try:
        from curl_cffi import requests as cr                          # looks like a real Chrome to TikTok
        s = cr.Session(impersonate='chrome'); kind = 'chrome'
    except Exception:
        s = requests.Session(); s.headers['User-Agent'] = UA; kind = 'requests'
    return s, kind


def _get(s, url, **kw):
    h = {'User-Agent': UA, 'Accept-Language': 'en-US,en;q=0.9', 'Referer': 'https://www.tiktok.com/'}; h.update(kw.pop('headers', {}))
    kw.setdefault('timeout', 30); return s.get(url, headers=h, **kw)


def _play(o):
    """the audio url of a TikTok music object (string, or {UrlList: [...]} in some responses)"""
    p = o.get('playUrl') or o.get('play_url')
    if isinstance(p, dict): p = (p.get('UrlList') or p.get('urlList') or p.get('url_list') or [None])[0]
    if isinstance(p, list): p = p[0] if p else None
    return p if isinstance(p, str) and p.startswith('http') else None


def _find_music(o):
    """first music object (audio url + title/author) anywhere in TikTok's page JSON"""
    if isinstance(o, dict):
        if _play(o) and ('title' in o or 'authorName' in o): return o
        o = list(o.values())
    if isinstance(o, list):
        for v in o:
            r = _find_music(v)
            if r: return r
    return None


def _video_ids(o, out):
    """ids of videos in TikTok's page JSON (a sound page lists videos that use the sound)"""
    if isinstance(o, dict):
        i = o.get('id')
        if isinstance(i, str) and i.isdigit() and len(i) >= 17 and isinstance(o.get('video'), dict): out.append(i)
        for v in o.values(): _video_ids(v, out)
    elif isinstance(o, list):
        for v in o: _video_ids(v, out)
    return out


def _by_id(o, i):
    """the dict whose 'id' is i (e.g. the sound object on a sound page)"""
    if isinstance(o, dict):
        if str(o.get('id')) == i: return o
        o = list(o.values())
    if isinstance(o, list):
        for v in o:
            r = _by_id(v, i)
            if r is not None: return r
    return None


def _id_lists(o, out):
    """video ids that TikTok sometimes keeps as plain lists of ids (itemList: ['74…', …])"""
    if isinstance(o, list) and o and all(isinstance(x, str) and x.isdigit() and 17 <= len(x) <= 20 for x in o): out += o
    elif isinstance(o, dict):
        for v in o.values(): _id_lists(v, out)
    elif isinstance(o, list):
        for v in o: _id_lists(v, out)
    return out


def _peek(r): return f"{getattr(r, 'status_code', '?')} {re.sub(r'\s+', ' ', (getattr(r, 'text', '') or '')[:70])}"


def page_json(html):
    out = []
    for m in re.finditer(r'<script[^>]*type="application/json"[^>]*>(.*?)</script>', html, re.S):
        try: out.append(json.loads(m.group(1)))
        except Exception: pass
    return out


def music_from_html(html):
    for d in page_json(html):
        mu = _find_music(d)
        if mu: return mu
    return None


def _save(s, url, out_dir, name, trace, tag):
    try:
        a = _get(s, url, timeout=120)
        if a.status_code != 200 or len(a.content) < 20000: trace.append(f'{tag}: Audio {a.status_code}, {len(a.content)} B'); return None
        ct = (a.headers.get('content-type') or '').lower()
        dst = os.path.join(out_dir, safe(name) + ('.mp3' if 'mpeg' in ct or url.split('?')[0].endswith('.mp3') else '.m4a'))
        open(dst, 'wb').write(a.content); return dst
    except Exception as e:
        trace.append(f'{tag}: Audio-Fehler {str(e)[:80]}'); return None


def _name(mu): return f"{mu.get('authorName') or mu.get('author') or ''} - {mu.get('title') or 'sound'}"


def tiktok(url, out_dir, trace):
    """TikTok video or sound link -> [audio file] (empty list if every way failed; the trace says why)"""
    s, kind = _session(); trace.append(f'Client: {kind}')
    try: _get(s, 'https://www.tiktok.com/', timeout=20)                 # cookies first, like a browser
    except Exception: pass
    try:
        r = _get(s, url, allow_redirects=True); final = str(r.url); html = r.text
    except Exception as e:
        trace.append(f'Seite: {str(e)[:100]}'); final, html = url, ''
    m = re.search(r'/music/[^/?#]*?(\d{8,})', final); music_id = m.group(1) if m else None
    v = re.search(r'/(?:video|photo)/(\d+)', final); video_id = v.group(1) if v else None
    trace.append(f"Ziel: {'Sound ' + music_id if music_id else 'Video ' + video_id if video_id else final[:80]} ({len(html)} Zeichen)")
    data = page_json(html)
    mu = next((x for x in (_find_music(d) for d in data) if x), None)                       # 1. the page's own data
    if mu:
        f = _save(s, _play(mu), out_dir, _name(mu), trace, 'Seite')
        if f: trace.append('✓ Seite'); return [f]
    else:
        so = next((x for x in (_by_id(d, music_id) for d in data) if x is not None), None) if music_id else None
        if so is not None:
            urls = {k: (str(v)[:40] or 'leer') for k, v in so.items() if 'url' in k.lower() or 'play' in k.lower()}
            trace.append(f"Seite: Sound ohne Audio ({', '.join(f'{k}={v}' for k, v in urls.items()) or 'keine Audio-Felder'}; {so.get('title', '')[:40]})")
        else: trace.append(f"Seite: keine Sound-Daten ({len(data)} JSON-Blöcke)")
    if video_id:                                                                            # 2. embed page (videos)
        try:
            mu = music_from_html(_get(s, f'https://www.tiktok.com/embed/v2/{video_id}').text)
            if mu:
                f = _save(s, _play(mu), out_dir, _name(mu), trace, 'Embed')
                if f: trace.append('✓ Embed'); return [f]
            else: trace.append('Embed: keine Sound-Daten')
        except Exception as e: trace.append(f'Embed: {str(e)[:80]}')
    if music_id:                                                                            # 3. TikTok web API for sounds
        try:
            rr = _get(s, 'https://www.tiktok.com/api/music/detail/', params=dict(musicId=music_id, aid='1988', app_name='tiktok_web',
                                                                               device_platform='web_pc', app_language='en')); j = rr.json()
            mu = _find_music(j)
            if mu:
                f = _save(s, _play(mu), out_dir, _name(mu), trace, 'API')
                if f: trace.append('✓ API'); return [f]
            else: trace.append(f"API: {str(j.get('statusMsg') or j.get('status_msg') or j.get('statusCode') or 'kein Sound')[:60]}")
        except Exception as e: trace.append(f'API: {str(e)[:50]} / {_peek(locals().get("rr"))}')
    api = 'https://www.tikwm.com/api/music/info' if music_id else 'https://www.tikwm.com/api/'           # 4. tikwm.com (like ssstik)
    for how in ('get', 'post'):
        rr = None
        try:
            q = {'url': final if (music_id or video_id) else url, 'hd': '1'}
            rr = s.get(api, params=q, headers={'User-Agent': UA}, timeout=30) if how == 'get' else s.post(api, data=q, headers={'User-Agent': UA}, timeout=30)
            j = rr.json(); d = j.get('data') or {}
            mi = d if music_id else (d.get('music_info') or {}); p = mi.get('play') or (None if music_id else d.get('music'))
            if j.get('code') == 0 and isinstance(p, str) and p:
                p = p if p.startswith('http') else 'https://www.tikwm.com' + p
                f = _save(s, p, out_dir, f"{mi.get('author') or ''} - {mi.get('title') or d.get('title') or 'sound'}", trace, 'tikwm')
                if f: trace.append(f'✓ tikwm ({how})'); return [f]
            else: trace.append(f"tikwm {how}: {str(j.get('msg') or 'kein Audio')[:60]}")
        except Exception as e: trace.append(f'tikwm {how}: {str(e)[:40]} / {_peek(rr)}')
    vids = [video_id] if video_id else list(dict.fromkeys(_video_ids(data, []) + _id_lists(data, []) +                      # 5. yt-dlp on a video
                                                          re.findall(r'/video/(\d{17,20})', html)))[:4]                         #    that uses the sound
    trace.append(f'Videos mit dem Sound: {len(vids)}')
    if not vids: trace.append('yt-dlp: kein Video zum Sound gefunden')
    for vid in vids:
        r = ytdlp_audio(f'https://www.tiktok.com/@_/video/{vid}', out_dir); f = found(out_dir)
        if f: trace.append('✓ yt-dlp'); return f
        trace.append(f'yt-dlp: {_why(r.stderr)[:90]}')
    return []


def ytdlp_audio(url, out_dir):
    ensure()
    args = [sys.executable, '-m', 'yt_dlp', '-x', '--audio-format', 'mp3', '--audio-quality', '0', '--no-warnings', '--no-progress', '--no-playlist',
            '--match-filter', 'duration < 1200', '--trim-filenames', '120', '--max-downloads', '1',
            '-o', os.path.join(out_dir, '%(artist,creator,uploader)s - %(track,title)s.%(ext)s'), url]
    return subprocess.run(args, capture_output=True, text=True, timeout=900, env=_env())


def found(out_dir): return [os.path.join(out_dir, f) for f in sorted(os.listdir(out_dir)) if f.lower().endswith(AUDIO_EXT)]


def _why(err):
    e = (err or '').strip(); last = ([l for l in e.splitlines() if 'ERROR' in l] or e.splitlines() or [''])[-1]
    if 'confirm you' in e and 'bot' in e: return 'YouTube blockt gerade Server-Downloads. Schick mir lieber den TikTok-Link oder die MP3.'
    if re.search(r'private|login|log in|sign in', e, re.I): return 'Das Video ist privat oder braucht einen Login.'
    if 'Unsupported URL' in e and 'tiktok.com' in e: return 'Der TikTok-Link führt zu keinem Video oder Sound. Kopier ihn bitte nochmal (Teilen → Link kopieren).'
    if 'Unsupported URL' in e: return 'Diese Seite kenne ich nicht.'
    return re.sub(r'^.*?ERROR:\s*', '', last)[:220] or 'unbekannter Fehler'


def fetch(url, out_dir, trace=None):
    """downloads the sound behind a media link into out_dir, returns [audio files]; raises RuntimeError with a readable reason"""
    trace = [] if trace is None else trace
    if 'spotify.com' in host(url): raise RuntimeError('Spotify-Links gehen leider nicht (Kopierschutz). Schick mir den TikTok-, YouTube- oder SoundCloud-Link zum Song.')
    if 'tiktok.com' in host(url):
        for attempt in range(2):
            try: f = tiktok(url, out_dir, trace)
            except Exception as e: f = []; trace.append(f'Fehler: {str(e)[:100]}')
            if f: log.info('tiktok ok: %s | %s', os.path.basename(f[0]), ' · '.join(trace)); return f
            if attempt == 0: ensure(update=True); trace.append('— 2. Versuch mit frischem yt-dlp —')
        log.warning('tiktok failed: %s', ' · '.join(trace))
        raise RuntimeError('TikTok hat den Sound nicht rausgegeben. Schick mir bitte den Link zu einem Video mit dem Sound oder die MP3. '
                           f"[{' · '.join(t for t in trace if not t.startswith('Client'))[:400]}]")
    r = None
    for attempt in range(2):
        r = ytdlp_audio(url, out_dir)
        if found(out_dir): return found(out_dir)
        log.warning('yt-dlp try %d: %s', attempt + 1, (r.stderr or '')[-400:])
        if attempt == 0: ensure(update=True)                         # site changed? newest yt-dlp, then once more
    raise RuntimeError(_why(r.stderr if r else ''))


if __name__ == '__main__':                                            # server test: python -m bot.linkdl <url>
    import tempfile, shutil
    d = tempfile.mkdtemp(); tr = []
    try: res = [os.path.basename(f) + f' ({os.path.getsize(f) // 1024} KB)' for f in fetch(sys.argv[1], d, tr)]
    except Exception as e: res = ['FEHLER: ' + str(e)[:300]]
    print(json.dumps(dict(result=res, trace=tr), ensure_ascii=False)); shutil.rmtree(d, ignore_errors=True)
