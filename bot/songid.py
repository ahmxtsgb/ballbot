# Find out which song a file is (for the caption): tags -> "Artist - Title" file name -> Shazam -> nothing.
import os, re, asyncio
from .common import log
JUNK = re.compile(r'ssstik|snaptik|savefrom|sf_|tiktok|musicaldown|^v\d|_\d{6,}|^\d+$|audio|sound|untitled', re.I)


def identify(path, orig_name):
    try:
        from mutagen import File
        m = File(path, easy=True)
        if m is not None and m.get('title'):
            t = m['title'][0].strip(); a = (m.get('artist') or [None])[0]
            if t and not JUNK.search(t): return t, a
    except Exception: pass
    base = os.path.splitext(os.path.basename(orig_name or ''))[0].replace('_', ' ').strip()
    if ' - ' in base and not JUNK.search(base):
        a, t = base.split(' - ', 1); return t.strip(), a.strip()
    try:
        from shazamio import Shazam
        sh = Shazam(); fn = getattr(sh, 'recognize', None) or sh.recognize_song
        out = asyncio.run(asyncio.wait_for(fn(path), 45))
        tr = (out or {}).get('track') or {}
        if tr.get('title'): return tr['title'], tr.get('subtitle')
    except Exception as e: log.info('shazam: %s', e)
    if re.search(r'[A-Za-z]{3,}', base) and not JUNK.search(base): return re.sub(r'\s+', ' ', base)[:60], None
    return None, None
