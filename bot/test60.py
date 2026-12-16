# Quality test as TikTok draft: today's first justliftballs video in 60 fps, only visible to you.   python -m bot.test60 2026-12-16
import sys, glob, subprocess, datetime as dt
from .common import P, ACCOUNTS, TZNAME, now
from . import zernio, captions
from .common import load, song_by_id
tag = sys.argv[1]
src = sorted(f for f in glob.glob(P('out', tag, '1_justliftballs_s*.mp4')) if 'preview' not in f and '_tt' not in f)[0]
dst = src[:-4] + '_60.mp4'
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src, '-c:v', 'libx264', '-preset', 'slow', '-crf', '18', '-maxrate', '20M',
                '-bufsize', '40M', '-profile:v', 'high', '-level', '4.2', '-pix_fmt', 'yuv420p', '-r', '60', '-g', '120',
                '-c:a', 'aac', '-b:a', '256k', '-ar', '44100', '-movflags', '+faststart', dst], check=True)
url = zernio.upload(dst)
when = (now() + dt.timedelta(minutes=3)).replace(tzinfo=None)
sid = src.split('_')[-1][:-4]; s = song_by_id(load(), sid) or {}
cap = captions.make('balls', s.get('title'), s.get('artist'), seed=f'{tag}-0-balls')
zernio.schedule(ACCOUNTS['balls'], url, cap, when, TZNAME, 'test60p-' + dst[-30:] + str(when))
print(f'✅ Privater 60-fps-Test eingeplant für {when:%H:%M} auf justliftballs (öffentlich, 60 fps)')
