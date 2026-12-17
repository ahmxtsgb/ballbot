# Different caption voice per account, varied per post.
import random, re
BALLS = ['{t} but with perfect timing 🎶', '{t} but every drop hits perfectly', 'wait for the drop… {t} 🔥', '{t} but the ball escapes on every beat']
BALLS_NO = ['perfect timing on every drop 🎶', 'wait for the drop… 🔥', 'this ball escapes on every beat 🎶']
BRUV = ['can it escape the black hole? 🕳️ {t}', '{t} × black hole 🌌', 'the star escapes on every drop… {t} ✨', 'black hole vs {t} 🕳️']
BRUV_NO = ['can it escape the black hole? 🕳️', 'the star escapes on every drop ✨', 'black hole but it’s synced to the beat 🌌']
TAGS = {'balls': (['#escapeball', '#perfecttiming', '#fy'], ['#satisfying', '#oddlysatisfying', '#beatdrop', '#music']),
        'bruv': (['#blackhole', '#space', '#satisfying', '#fyp'], ['#visualizer', '#beatsync', '#musicvisualizer', '#edit'])}


def song_tag(title):
    t = re.sub(r'[^a-z0-9]', '', (title or '').lower())
    return '#' + t[:28] if len(t) >= 3 else ''


def make(variant, title, artist=None, seed=None):
    r = random.Random(seed)
    txt = r.choice(BALLS if variant == 'balls' else BRUV).format(t=title) if title else r.choice(BALLS_NO if variant == 'balls' else BRUV_NO)
    base, extra = TAGS[variant]
    tags = base + [r.choice(extra)] + ([song_tag(title)] if song_tag(title) else [])
    return txt + '\n' + ' '.join(tags)
