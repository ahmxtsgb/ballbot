# Song library: add single files, ZIPs or a download link (Google Drive, Dropbox, direct).
import os, re, shutil, zipfile, hashlib, tempfile, subprocess, requests
from .common import P, AUDIO_EXT, LIBS, log, now, lib_of


def _sha(path):
    h = hashlib.sha1()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()


def convert(src, dst):
    """Every song becomes a clean MP3 (TikTok downloads are often AAC/MP4 with a wrong .mp3 name)."""
    r = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src, '-vn', '-ac', '2', '-ar', '44100', '-c:a', 'libmp3lame', '-b:a', '192k', dst],
                       capture_output=True)
    ok = r.returncode == 0 and os.path.exists(dst) and os.path.getsize(dst) > 20000
    if not ok:
        log.warning('not audio: %s %s', src, r.stderr.decode()[-200:])
        if os.path.exists(dst): os.remove(dst)
    return ok


def add_file(st, src, orig_name, priority=False, lib='en'):
    """Adds one audio file to library lib ('en' or 'de'). priority=True: it is posted next (a single new trend song)."""
    sha = _sha(src)
    if any(s.get('sha') == sha and lib_of(s) == lib for s in st['songs']): return 0
    sid = f"s{st['next_id']:04d}"
    dst = P('songs', sid + '.mp3')
    if not convert(src, dst): return 0            # not real audio (e.g. broken download)
    st['next_id'] += 1
    st['songs'].append(dict(id=sid, file=dst, orig=os.path.basename(orig_name), sha=sha, title=None, artist=None, idtried=False,
                            added=now().isoformat(timespec='seconds'), uses=0, fails=0, last_w0=None, lib=lib))
    q, pr, _ = LIBS[lib]
    (st[pr] if priority else st[q]).append(sid)
    return 1


def import_zip(st, zpath, priority=False, lib='en'):
    n = 0; tmp = tempfile.mkdtemp(dir=P('work'))
    try:
        with zipfile.ZipFile(zpath) as z:
            names = sorted(x for x in z.namelist() if x.lower().endswith(AUDIO_EXT) and '__MACOSX' not in x and not os.path.basename(x).startswith('.'))
            for x in names:
                out = os.path.join(tmp, f'{n:05d}' + os.path.splitext(x)[1].lower())
                with z.open(x) as a, open(out, 'wb') as b: shutil.copyfileobj(a, b)
                n += add_file(st, out, os.path.basename(x), priority, lib)
    finally: shutil.rmtree(tmp, ignore_errors=True)
    return n


def download_link(url):
    """Downloads a shared link into a temp dir, returns the list of files."""
    tmp = tempfile.mkdtemp(dir=P('work'))
    from . import linkdl
    if linkdl.is_media(url):                     # TikTok / YouTube / SoundCloud ...: fetch the sound itself (like ssstik.io)
        try: return tmp, linkdl.fetch(url, tmp)
        except Exception: shutil.rmtree(tmp, ignore_errors=True); raise
    if 'drive.google.com' in url or 'docs.google.com' in url:
        import gdown, time
        last = None
        for i in range(6):                       # unstable connections: retry and continue where it stopped
            try:
                if '/folders/' in url: gdown.download_folder(url, output=tmp, quiet=True, use_cookies=False, resume=True)
                else:
                    out = os.path.join(tmp, 'drive_download.zip') if i == 0 or not os.listdir(tmp) else os.path.join(tmp, sorted(os.listdir(tmp))[0])
                    gdown.download(url, output=out, quiet=True, fuzzy=True, resume=True)
                last = None; break
            except Exception as e:
                last = e; log.warning('drive download try %d: %s', i + 1, e); time.sleep(10 * (i + 1))
        if last: raise last
    else:
        if 'dropbox.com' in url: url = re.sub(r'([?&])dl=0', r'\1dl=1', url) + ('' if 'dl=1' in url else ('&' if '?' in url else '?') + 'dl=1')
        with requests.get(url, stream=True, timeout=120) as r:
            r.raise_for_status()
            name = os.path.basename(url.split('?')[0]) or 'download'
            cd = r.headers.get('content-disposition', ''); m = re.search(r'filename="?([^";]+)', cd)
            if m: name = m.group(1)
            with open(os.path.join(tmp, name), 'wb') as f:
                for b in r.iter_content(1 << 20): f.write(b)
    files = []
    for dp, _, fs in os.walk(tmp): files += [os.path.join(dp, f) for f in sorted(fs)]
    return tmp, files


def import_files(st, files, lib='en', priority=False):
    n = 0
    for f in files:
        if f.lower().endswith('.zip'): n += import_zip(st, f, lib=lib)
        elif f.lower().endswith(AUDIO_EXT): n += add_file(st, f, os.path.basename(f), priority=priority, lib=lib)
    return n
