# Different caption voice per account, varied per post.
# B4 (20.12.): captions ask a question (comments) and carry the series number; the weak "but with perfect timing" is gone.
import random, re
BALLS = ['wait for the drop… {t} 🔥 did it hit?', 'can the ball escape on every beat? {t} 🎶', '{t} but every drop hits perfectly – which song next? 👇',
         'did this drop hit? {t} 🔥']
BALLS_NO = ['wait for the drop… 🔥 did it hit?', 'can the ball escape on every beat? 🎶', 'which song should be next? 👇']
BRUV = ['can it escape? ✨ {t}', '{t} but it’s pure light 🤍 which song next? 👇', 'does it escape on every drop? {t} ✨', '{t} × neon halo 🤍 did the drop hit?']
BRUV_NO = ['can it escape? ✨', 'does it escape on every drop? 🤍', 'which song should be next? 👇']
TAGS = {'balls': (['#escapeball', '#perfecttiming', '#fy'], ['#satisfying', '#oddlysatisfying', '#beatdrop', '#music']),
        'bruv': (['#neon', '#satisfying', '#aesthetic', '#fyp'], ['#visualizer', '#beatsync', '#musicvisualizer', '#edit'])}


def song_tag(title):
    t = re.sub(r'[^a-z0-9]', '', (title or '').lower())
    return '#' + t[:28] if len(t) >= 3 else ''


def make(variant, title, artist=None, seed=None, part=None):
    r = random.Random(seed)
    txt = r.choice(BALLS if variant == 'balls' else BRUV).format(t=title) if title else r.choice(BALLS_NO if variant == 'balls' else BRUV_NO)
    if part: txt = f'part {part} · ' + txt
    base, extra = TAGS[variant]
    tags = base + [r.choice(extra)] + ([song_tag(title)] if song_tag(title) else [])
    return txt + '\n' + ' '.join(tags)
