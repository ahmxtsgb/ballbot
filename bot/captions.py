# Different caption voice per account, varied per post.
# B4 (20.12.): captions ask a question (comments) and carry the series number; the weak "but with perfect timing" is gone.
import random, re
BALLS = ['wait for the drop… {t} 🔥 did it hit?', 'can the ball escape on every beat? {t} 🎶', '{t} but every drop hits perfectly – which song next? 👇',
         'did this drop hit? {t} 🔥']
BALLS_NO = ['wait for the drop… 🔥 did it hit?', 'can the ball escape on every beat? 🎶', 'which song should be next? 👇']
BRUV = ['can it escape? ✨ {t}', '{t} but it’s pure light 🤍 which song next? 👇', 'does it escape on every drop? {t} ✨', '{t} × neon halo 🤍 did the drop hit?']
BRUV_NO = ['can it escape? ✨', 'does it escape on every drop? 🤍', 'which song should be next? 👇']
# 24.12.: every escape-ball account (justliftballs, justliftbruv, justproductslift) uses the justliftballs hashtags (test), TikTok max 5
ESCAPE_TAGS = (['#escapeball', '#perfecttiming', '#fy'], ['#satisfying', '#oddlysatisfying', '#beatdrop', '#music'])
TAGS = {'balls': ESCAPE_TAGS, 'bruv': ESCAPE_TAGS}
MAX_TAGS = 5


def five(tags):
    """TikTok: at most 5 hashtags, no doubles"""
    return list(dict.fromkeys(t for t in tags if t and len(t) > 2))[:MAX_TAGS]


def escape_tags(r, title=None):
    base, extra = ESCAPE_TAGS
    return five(base + [r.choice(extra)] + ([song_tag(title)] if song_tag(title) else []))


def song_tag(title):
    t = re.sub(r'[^a-z0-9]', '', (title or '').lower())
    return '#' + t[:28] if len(t) >= 3 else ''


def make(variant, title, artist=None, seed=None, part=None):
    r = random.Random(seed)
    txt = r.choice(BALLS if variant == 'balls' else BRUV).format(t=title) if title else r.choice(BALLS_NO if variant == 'balls' else BRUV_NO)
    if part: txt = f'part {part} · ' + txt
    return txt + '\n' + ' '.join(escape_tags(r, title))
