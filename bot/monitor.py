# Reach check: warns in Telegram when an account suddenly gets almost no views, or when Zernio reports failed posts.
import datetime as dt
from .common import ACCOUNTS, NAMES, DRY, log, now, state, send, esc
from . import zernio


def _ts(p):
    for k in ('publishedAt', 'scheduledFor', 'createdAt'):
        v = p.get(k)
        if v:
            try: return dt.datetime.fromisoformat(str(v).replace('Z', '+00:00'))
            except ValueError: pass
    return None


def _views(p):
    a = p.get('analytics') if isinstance(p.get('analytics'), dict) else p
    for k in ('views', 'impressions', 'plays'):
        if isinstance(a.get(k), (int, float)): return a[k]
    return None


def check():
    if DRY: return
    warns = []; t_now = now(); frm = (t_now - dt.timedelta(days=21)).date().isoformat(); to = t_now.date().isoformat()
    for v, acc in ACCOUNTS.items():
        try: posts = zernio.analytics(acc, frm, to)
        except Exception as e: log.warning('analytics %s: %s', v, e); continue
        rows = [(t, w) for t, w in ((_ts(p), _views(p)) for p in posts) if t and w is not None]
        age = lambda t: (t_now - t).total_seconds() / 86400
        base = sorted(w for t, w in rows if 4 <= age(t) <= 21); recent = [w for t, w in rows if 1 <= age(t) < 4]
        if len(base) >= 5 and len(recent) >= 3:
            med = base[len(base) // 2]
            if med >= 300 and max(recent) < 0.15 * med:
                warns.append(f'📉 <b>{NAMES[v]}</b>: die letzten {len(recent)} Videos haben kaum Aufrufe (max {int(max(recent))}, sonst ~{int(med)}). '
                             'Vielleicht bremst TikTok gerade die Reichweite. Schau in der App, ob ein Video „nicht für die For-You-Seite geeignet“ ist.')
    try:
        for p in zernio.failed_posts():
            t = _ts(p)
            if t and (t_now - t).total_seconds() < 3 * 86400:
                err = p.get('error') or p.get('errorMessage') or (p.get('platforms') or [{}])[0].get('errorMessage') or 'unbekannter Fehler'
                warns.append(f'❌ Ein Post ist fehlgeschlagen ({t.astimezone(t_now.tzinfo):%d.%m. %H:%M}): {esc(str(err)[:200])}')
    except Exception as e: log.warning('failed posts: %s', e)
    with state() as st:
        new = [w for w in warns if w not in st['warned']]
        st['warned'] = (st['warned'] + new)[-50:]
    for w in new: send(w)
