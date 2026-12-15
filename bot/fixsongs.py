# One-off repair: converts all songs in the library to clean MP3.   python -m bot.fixsongs
import os, shutil
from .common import P, state
from .library import convert
with state() as st:
    ok = bad = 0
    for s in st['songs']:
        src = s['file']; tmp = src + '.orig'
        if not os.path.exists(src): bad += 1; continue
        shutil.move(src, tmp); dst = P('songs', s['id'] + '.mp3')
        if convert(tmp, dst): s['file'] = dst; s['fails'] = 0; ok += 1; os.remove(tmp)
        else: shutil.move(tmp, src); bad += 1
    print(f'{ok} Songs repariert, {bad} nicht lesbar')
