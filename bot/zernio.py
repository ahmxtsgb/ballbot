# Zernio REST client. Uses API v1 (proven with these accounts). v1 support ends 2027-03-07: switch BASE/paths to v2 before.
import os, time, requests
from .common import ZERNIO_KEY, DRY, log
BASE = os.environ.get('ZERNIO_BASE', 'https://zernio.com/api/v1')
TIKTOK = dict(privacy_level='PUBLIC_TO_EVERYONE', allow_comment=True, allow_duet=True, allow_stitch=True,
              content_preview_confirmed=True, express_consent_given=True)


def _req(method, path, **kw):
    if DRY:
        log.info('ZERNIO %s %s %s', method, path, str(kw.get('json') or kw.get('params') or '')[:400])
        return {'post': {'_id': 'dry-run'}, 'uploadUrl': None, 'publicUrl': 'https://media.example/dry.mp4', 'accounts': [], 'posts': []}
    h = dict(kw.pop('headers', {})); h['Authorization'] = f'Bearer {ZERNIO_KEY}'
    last = ''
    for i in range(4):
        try:
            r = requests.request(method, BASE + path, headers=h, timeout=120, **kw)
            if r.status_code == 409: return {'duplicate': True}
            if r.status_code < 500 and r.status_code != 429:
                if r.status_code >= 400: raise RuntimeError(f'Zernio {r.status_code}: {r.text[:300]}')
                return r.json()
            last = f'{r.status_code} {r.text[:200]}'
        except requests.RequestException as e: last = str(e); log.warning('zernio %s %s: %s', method, path, e)
        time.sleep(6 * (i + 1))
    raise RuntimeError(f'Zernio {method} {path}: {last}')


def upload(path):
    pre = _req('POST', '/media/presign', json={'filename': os.path.basename(path), 'contentType': 'video/mp4', 'size': os.path.getsize(path)})
    if DRY: return pre['publicUrl']
    for i in range(3):
        try:
            with open(path, 'rb') as f:
                r = requests.put(pre['uploadUrl'], data=f, headers={'Content-Type': 'video/mp4'}, timeout=1200)
            if r.status_code < 300: return pre['publicUrl']
            log.warning('upload status %s %s', r.status_code, r.text[:200])
        except requests.RequestException as e: log.warning('upload: %s', e)
        time.sleep(8)
    raise RuntimeError('Upload zu Zernio fehlgeschlagen')


def schedule(account_id, video_url, caption, when_local, tz, key, privacy=None):
    body = {'content': caption, 'mediaItems': [{'type': 'video', 'url': video_url}],
            'platforms': [{'platform': 'tiktok', 'accountId': account_id}],
            'scheduledFor': when_local.strftime('%Y-%m-%dT%H:%M:%S'), 'timezone': tz,
            'tiktokSettings': dict(TIKTOK, **({'draft': True} if privacy == 'DRAFT' else {}))}
    j = _req('POST', '/posts', json=body, headers={'Idempotency-Key': key})
    p = j.get('post') or j
    return p.get('_id') or p.get('id') or ('duplicate' if j.get('duplicate') else None)


def accounts():
    j = _req('GET', '/accounts'); return j.get('accounts', j if isinstance(j, list) else [])


def analytics(account_id, frm, to):
    return _req('GET', '/analytics', params={'platform': 'tiktok', 'accountId': account_id, 'fromDate': frm, 'toDate': to}).get('posts', [])


def failed_posts():
    return _req('GET', '/posts', params={'status': 'failed', 'limit': 25}).get('posts', [])
