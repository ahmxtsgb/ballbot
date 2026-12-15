# Checks the installation:  python -m bot.selftest
import os, shutil, subprocess
from .common import TG_TOKEN, ZERNIO_KEY, ACCOUNTS, NAMES, ROOT, DATA, tg
from . import zernio
ok = True
def chk(name, cond, info=''):
    global ok; ok &= bool(cond); print(('✅' if cond else '❌'), name, info)
chk('ffmpeg', shutil.which('ffmpeg'))
fl = subprocess.run(['fc-list', ':', 'family'], capture_output=True, text=True).stdout
chk('Schriften (Anton, Inter Display)', 'Anton' in fl and 'Inter Display' in fl)
chk('Poppins', os.path.exists(os.path.join(ROOT, 'fonts', 'Poppins-Bold.ttf')))
try:
    import librosa, cv2, cairocffi, scipy, soundfile, PIL  # noqa
    chk('Python-Pakete', True)
except Exception as e: chk('Python-Pakete', False, str(e))
me = tg('getMe') if TG_TOKEN else {}
chk('Telegram-Bot', me.get('ok'), '@' + me.get('result', {}).get('username', '?') if me.get('ok') else 'Token prüfen')
try:
    accs = zernio.accounts(); ids = {a.get('_id') or a.get('id'): a for a in accs}
    for v, acc in ACCOUNTS.items():
        a = ids.get(acc); chk(f'Zernio-Account {NAMES[v]}', a, (a or {}).get('username') or (a or {}).get('displayName') or acc)
except Exception as e: chk('Zernio-Key', False, str(e)[:200])
st = shutil.disk_usage(DATA); chk('Speicher frei', st.free > 5e9, f'{st.free / 1e9:.0f} GB')
print('\nALLES OK 🎉' if ok else '\nEtwas fehlt – siehe ❌ oben.')
