# Measures what TikTok actually plays out:  python -m bot.vidcheck LINK1 LINK2 ...
# Prints every quality TikTok offers (fps, codec, bitrate) and checks the best one for dropped/duplicated frames.
import sys, os, json, subprocess, tempfile, statistics


def analyse(path):
    s = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                                   'stream=codec_name,width,height,r_frame_rate,avg_frame_rate:format=bit_rate,duration',
                                   '-of', 'json', path], capture_output=True, text=True).stdout)
    raw = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'frame=pts_time',
                          '-of', 'default=nw=1:nk=1', path], capture_output=True, text=True).stdout.replace(',', ' ').split()
    ts = []
    for x in raw:
        try: ts.append(float(x))
        except ValueError: pass
    ts.sort()
    d = [b - a for a, b in zip(ts, ts[1:])]
    log = subprocess.run(['ffmpeg', '-v', 'info', '-i', path, '-an', '-vf', 'mpdecimate,showinfo', '-f', 'null', '-'],
                         capture_output=True, text=True).stderr
    kept = log.count(' n:')
    st, fm = s['streams'][0], s['format']
    return (f"   Datei: {st['width']}x{st['height']} {st['codec_name']}, fps {st['avg_frame_rate']}, "
            f"{int(fm.get('bit_rate', 0)) / 1e6:.1f} Mbit/s, {len(ts)} Bilder\n"
            f"   Bildabstand: Mittel {statistics.mean(d) * 1000:.1f} ms, Schwankung {statistics.pstdev(d) * 1000:.1f} ms, "
            f"max {max(d) * 1000:.0f} ms\n   Doppelte Bilder: {100 * (1 - kept / max(1, len(ts))):.0f} %")


for url in sys.argv[1:]:
    import yt_dlp
    tmp = tempfile.mkdtemp()
    try:
        with yt_dlp.YoutubeDL({'quiet': True, 'no_warnings': True, 'outtmpl': os.path.join(tmp, 'v.%(ext)s'), 'format': 'b[format_id!*=download]/b'}) as y:
            info = y.extract_info(url, download=True)
        print(f"\n=== {info.get('title', '')[:60]}  ({url})")
        for f in info.get('formats', []):
            if f.get('vcodec') not in (None, 'none'):
                print(f"   Angebot: {f.get('format_id')}  {f.get('width')}x{f.get('height')}  fps {f.get('fps')}  "
                      f"{f.get('vcodec')}  {f.get('tbr')} kbit/s")
        files = [os.path.join(tmp, x) for x in os.listdir(tmp)]
        print(f"   Gemessen wird: {info.get('format_id')}")
        print(analyse(files[0]))
    except Exception as e:
        print(f'\n=== {url}\n   Fehler: {e}')
