# Sounddesign "Zeitbombe" – alle Klänge aus CC0-Packs, getaktet auf die Physik (events.txt / states.bin)
import subprocess, sys, os, glob, math, time; _t0=time.time()
from fractions import Fraction
import numpy as np
from scipy.signal import resample_poly, fftconvolve, butter, sosfilt, sosfiltfilt
from scipy.ndimage import maximum_filter1d, minimum_filter1d, uniform_filter1d
def gaussian_filter1d(x, sg, mode="reflect"):   # 3x Box = quasi Gauss, aber O(N)
    w = max(1, int(round(math.sqrt(12*sg*sg/3+1)))); x = np.asarray(x, float)
    for _ in range(3): x = uniform_filter1d(x, w, mode=mode)
    return x
SR = 48000; run, outwav = sys.argv[1], sys.argv[2]
HERE = os.path.dirname(os.path.abspath(__file__)); B = os.path.join(HERE, "..", "sounds")+"/"
V = B+"vcsl/"; WG = B+"vcsl/Wine Glasses/"
BD = B+"vcsl/Bass Drum 2/"
S = B+"wyzowl/"; K = B+"kenney/"; P = B+"sonicpi/"
rng = np.random.default_rng(7); db = lambda x: 10**(x/20)
# ---- Klang-Varianten (25.12.): 0 = Original. Andere Seeds bekommen eine andere Tonart + anderes Lead-Instrument,
#      damit nicht jedes Video gleich klingt. KLANG=<n> erzwingt eine Variante. Alles bleibt CC0 und auf die Physik getaktet.
_seed = int(''.join(ch for ch in os.path.basename(os.path.normpath(run)) if ch.isdigit()) or 1)
KLANG = int(os.environ.get('KLANG', 0 if _seed == 1 else 1 + _seed % 3))
KEY, LEAD = [(0, 'marimba'), (-2, 'vibes'), (3, 'marimba'), (-4, 'vibes')][KLANG % 4]

# ---- Ereignisse
ev = [l.split() for l in open(run+"/events.txt")]
T = next(e for e in ev if e[0] == "T"); tB, tX, tE, F = float(T[1]), float(T[2]), float(T[3]), int(T[4])
tk = {int(e[1]): float(e[2]) for e in ev if e[0] == "K"}; Tk = {int(e[1]): float(e[3]) for e in ev if e[0] == "K"}; psi = {int(e[1]): float(e[4]) for e in ev if e[0] == "K"}
cap = {int(e[1]): int(e[5]) for e in ev if e[0] == "X"}; Nn = {int(e[1]): int(e[6]) for e in ev if e[0] == "X"}
col = [(float(e[1]), e[2], float(e[3]), float(e[4]), float(e[5]), float(e[6])) for e in ev if e[0] == "C"]
tick = {2*k: tk[k] for k in range(1, 31)}; tick.update({2*k-1: tk[k]-Tk[k-1]*.5 for k in range(1, 31)})
FAST = float(os.environ.get('ZB_FAST', '1'))                 # ZB_FAST=2: Aufbau im Zeitraffer, ab dem letzten Treffer Echtzeit (wie das Bild)
def TM(t): return t/FAST if t < tB else tB/FAST+(t-tB)
N = int(round(TM(tE)*SR)); NX = N+SR*12                       # Überhang wird an den Anfang gefaltet => nahtloser Loop
panX = lambda x: float(np.clip((x-540)/540, -1, 1))*.75

# ---- Samples
_raw, _rs = {}, {}
def load(p):
    if p not in _raw:
        q = p if os.path.exists(p) else os.path.splitext(p)[0]+".flac"
        r = subprocess.run(["ffmpeg", "-v", "error", "-i", q, "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"], capture_output=True)
        a = np.frombuffer(r.stdout, np.float32).reshape(-1, 2).astype(np.float64); _raw[p] = a
    return _raw[p]
def smp(p, rate=1., a=0., b=None, norm=True, hp=None, lp=None, fo=.012, trim=True):
    key = (p, round(rate, 3), a, b, norm, hp, lp, fo)
    if key in _rs: return _rs[key]
    x = load(p); x = x[int(a*SR):(None if b is None else int(b*SR))].copy()
    if trim and a == 0:
        e = np.abs(x).max(1); on = int(np.argmax(e > .04*e.max())); x = x[max(0, on-24):]
    if hp: x = sosfilt(butter(2, hp, "hp", fs=SR, output="sos"), x, axis=0)
    if lp: x = sosfilt(butter(2, lp, "lp", fs=SR, output="sos"), x, axis=0)
    if abs(rate-1) > .002:
        fr = Fraction(1/rate).limit_denominator(160); x = resample_poly(x, fr.numerator, fr.denominator, axis=0)
    if norm: x = x/(np.abs(x).max()+1e-9)
    n = min(len(x), int(fo*SR));
    if n > 1: x[-n:] *= np.linspace(1, 0, n)[:, None]
    _rs[key] = x; return x
stems = {n: np.zeros((NX, 2)) for n in ["musik", "flaeche", "uhr", "perlen", "fx", "bass", "bumm"]}; send = np.zeros((NX, 2))
def put(st, x, t, g=0., pan=0., rv=0., env=None, to=None):     # to = Zeit im fertigen Video (für Klänge, die an einem Ereignis ENDEN)
    i = int(round((TM(t) if to is None else to)*SR));
    if i < 0: i += N
    n = min(len(x), NX-i);
    if n <= 0: return
    y = x[:n]*db(g);
    if env is not None: y = y*env[:n, None]
    th = (pan+1)*math.pi/4; y = y*np.array([math.cos(th), math.sin(th)])*1.414 if pan else y
    stems[st][i:i+n] += y
    if rv > 0: send[i:i+n] += y*rv

# ---- Instrumente (VCSL-Namen liegen eine Oktave tiefer als klingend)
SEMI = dict(zip(["C","C#","D","D#","E","F","F#","G","G#","A","A#","B"], range(12)))
def midi(n): nm = n[:-1]; return 12*(int(n[-1])+1)+SEMI[nm]
def nm2f(m): return 440*2**((m-69)/12)
MAR = {midi(n)+12: (n, q) for n in ["F1","C2","G2","B2","F3","C4","G4","B4","F5","C6"] for q in [0]}
VIB = {midi(n)+12: n for n in ["F2","A2","C3","E3","G3","B3","D4","F4","A4","C5","E5"]}
GLO = {midi(n)+12: n for n in ["G4","C5","G5","C6","G6","C7"]}
def near(tab, m): return min(tab, key=lambda q: abs(q-m)+(.3 if q > m else 0))
def marimba(m, vel):
    m = m+KEY; q = near(MAR, m); lay = "loud" if vel > .72 else "med" if vel > .35 else "soft"
    return smp(glob.glob(V+f"Marimba/*_{glob.escape(MAR[q][0])}_{lay}_01.flac")[0], 2**((m-q)/12), b=2.4, fo=.25)
def vibes(m, hard=False, L=5.):
    m = m+KEY; q = near(VIB, m); d = "Hard Mallets/Vibes_hard" if hard else "Soft Mallets/Vibes_soft"
    return smp(sorted(glob.glob(V+f"Vibraphone/{d}_{glob.escape(VIB[q])}_v2_*"))[0], 2**((m-q)/12), b=L, fo=.8)
def glock(m, lay="medium"):
    m = m+KEY; q = near(GLO, m); g = glob.glob(V+f"Glockenspiel/glock_{lay}_{glob.escape(GLO[q])}_*.flac")
    return smp(g[0], 2**((m-q)/12), b=2.6, fo=.5, hp=300)
BOW = {57: ("Vibraphone/Bowed/Vibes_bowed_A2_rr1_Main.wav", 1.6, 9.5), 64: ("Vibraphone/Bowed/Vibes_bowed_E3_rr1_Main.wav", 1.8, 12.), 67: ("Vibraphone/Bowed/Vibes_bowed_G3_rr1_Main.wav", 2.2, 12.),
       74: ("Vibraphone/Bowed/Vibes_bowed_D4_rr1_Main.wav", 2., 12.), 81: ("Vibraphone/Bowed/Vibes_bowed_A4_rr1_Main.wav", 1.8, 11.), 88: ("Vibraphone/Bowed/Vibes_bowed_E5_rr1_Main.wav", 1., 7.)}
WIN = {75.33: ("glass1_D#4_Slow_1_Main.wav", 2., 22.), 77.83: ("glass2_F#4_Slow_1_Main.wav", 2., 14.), 82.56: ("glass3_A#4_Slow_1_Main.wav", 2., 16.), 86.05: ("glass4_D5_Slow_2_Main.wav", 2., 10.)}
def sustain(m, L, src="bow"):
    m = m+KEY; tab, base = (BOW, V) if src == "bow" else (WIN, WG); q = min(tab, key=lambda z: abs(z-m)); f, a, b = tab[q]
    x = smp(base+f, 2**((m-q)/12), a=a, b=b, trim=False, fo=.001); e = gaussian_filter1d(np.abs(x).max(1), SR*.12); x = x/(e[:, None]+.12*e.max()); x /= np.sqrt((x**2).mean())*4.5
    xf = int(.9*SR); need = int(L*SR); out = x.copy(); w = np.sin(np.linspace(0, math.pi/2, xf))[:, None]
    while len(out) < need: out[-xf:] = out[-xf:]*w[::-1]+x[:xf]*w; out = np.concatenate([out, x[xf:]])
    return out[:need]
def pad(notes, t0, t1, g, fi=.7, fo=.7, src="bow", rv=.5):
    L = TM(t1)-TM(t0)+fo; n = int(L*SR); e = np.ones(n); a, b = min(int(fi*SR), n//2), min(int(fo*SR), n//2); e[:a] = np.sin(np.linspace(0, math.pi/2, a))**2; e[-b:] *= np.cos(np.linspace(0, math.pi/2, b))**2
    for j, m in enumerate(notes): put("flaeche", sustain(m, L, src), t0, g, pan=[-.35, .35, -.1, .55, -.55][j % 5], rv=rv, env=e)

# ---- Harmonie: Am – F – C – G – Am – F – Dm – E(7) … Auflösung Fmaj7 -> Am (Loop)
CH = {}
for r, c in [((1,4),"Am"),((5,8),"F"),((9,12),"C"),((13,16),"G"),((17,20),"Am"),((21,23),"F"),((24,26),"Dm"),((27,28),"E"),((29,30),"E7")]:
    for k in range(r[0], r[1]+1): CH[k] = c
TON = {"Am":[9,0,4],"F":[5,9,0,4],"C":[0,4,7],"G":[7,11,2],"Dm":[2,5,9],"E":[4,8,11],"E7":[4,8,11,2]}
ROOT = {"Am":45,"F":41,"C":48,"G":43,"Dm":50,"E":40,"E7":40}
PADN = {"Am":[57,64,71,72],"F":[53,60,64,69],"C":[60,64,67,74],"G":[55,62,67,71],"Dm":[50,57,65,69],"E":[52,59,64,68],"E7":[52,59,68,74]}
TOP = [76,81,84,88, 81,84,88,89, 79,84,88,91, 83,86,91,86, 88,93,91,88, 89,93,96, 86,89,93, 92,95, 95,100]
seg = []; k = 1
while k <= 30:
    j = k
    while j < 30 and CH[j+1] == CH[k]: j += 1
    seg.append((CH[k], tk[k], tk[j+1] if j < 30 else tB)); k = j+1
for i, (c, a, b) in enumerate(seg):
    if i == 0: continue                                    # Am läuft vom Loop-Ende durch
    last = i == len(seg)-1; g = -29+4.5*i/len(seg)
    pad(PADN[c], a-.25, b-(.0 if last else .25), g, fo=.05 if last else .8); pad([PADN[c][1]+12, PADN[c][2]+12], a, b-(.0 if last else .1), g-5, fi=1., fo=.05 if last else .9, src="glas")
pad(PADN["Am"], tX+2.15, tE+tk[5]-.25, -29, fi=1.3, fo=.8); pad([76, 83], tX+2.4, tE+tk[5]-.2, -34, fi=1.4, fo=.9, src="glas")
pad([53, 60, 69, 76, 79], tX+.25, tX+2.3, -23, fi=.9, fo=1.4, rv=.8); pad([84, 88], tX+.5, tX+2.3, -28, fi=1., fo=1.5, src="glas", rv=.8)

# ---- Treffer: Marimba-Lauf (so viele Töne wie neue Perlen, max. 8) + Pop + Wusch + Bass
for k in range(1, 31):
    t, u = tk[k], (k-1)/29; pc = TON[CH[k]]; top = TOP[k-1]; new = Nn[k]-(Nn[k-1] if k > 1 else 1)
    n = min(8, max(2, new)); scale = [m for m in range(40, 105) if m % 12 in pc and m < top][-(n-1):]+[top]
    sp = .050-.022*u; pn = math.cos(math.radians(psi[k]))*.45
    for j, m in enumerate(scale):
        w = (j+1)/n; put("musik", marimba(m, .35+.6*w) if LEAD == 'marimba' else vibes(m, hard=True, L=1.7), t, -15+7*w-6*(n > 4)*(1-w), pan=pn+(.25*(j/n-.5)), rv=.30, to=TM(t)+j*sp)
    te = t+(n-1)*sp; teo = TM(t)+(n-1)*sp
    put("musik", glock(top+(0 if top >= 88 else 12), "soft" if k < 12 else "medium"), te, -23+5*u, pan=-pn*.6, rv=.5, to=teo)
    put("musik", vibes(ROOT[CH[k]]+12, L=4.), t, -19+3*u, rv=.35)
    if k >= 13: put("musik", vibes(top-12, hard=True, L=3.), te, -21+5*u, pan=pn*.5, rv=.4, to=teo)
    sz = "small" if k < 5 else "medium" if k < 14 else "large"
    put("fx", smp(S+f"pops/pop-{sz}-bubble.flac", 1.16-.22*((k*5) % 7)/7), t, -13+3*u, pan=pn, rv=.12)
    if k >= 3: put("fx", smp(S+f"pops/pop-{sz}-out.flac", .85+.25*rng.random()), t+.035, -22+5*u, pan=-pn, rv=.1)
    wh, sy = ("whoosh-fast-soft", .095) if k < 10 else ("whoosh-fast-medium", .095) if k < 21 else ("whoosh-fast-hard", .092)
    put("fx", smp(S+f"whooshes/{wh}.flac", .92, trim=False), t-sy/.92, -25+8*u, pan=pn*.6, rv=.1)
    f0 = nm2f(ROOT[CH[k]]+KEY-(12 if ROOT[CH[k]] > 47 else 0));
    if k >= 2: put("bass", smp(S+"booms-and-bass/bass-808-"+("short" if Tk[k] < 1.1 else "medium")+".flac", f0/65.4), t, -25+13*min(1, k/16), rv=0)
    if k >= 8: put("bass", smp(S+"impacts/impact-deep-soft.flac", 1.0), t, -24+11*u)
    if k >= 19:                                            # Ring dehnt sich / Herzschlag
        put("fx", smp(S+"shape-changes/transform-inflate.flac", .78+.25*u, hp=180), t+.03, -27+9*(k-19)/11, pan=pn*.5, rv=.15)
        for d, g in [(0, 0), (.21*Tk[k], -4)]: put("bass", smp(BD+"bassdrum_hit_mp1.wav", 1.12, b=1.0, lp=420), t+Tk[k]*.5+d, -20+9*(k-19)/11+g) if k < 30 else None
    if k >= 27: put("musik", smp(V+"Tubular Bells 1/chimes_E3_ff_rr2.wav", 1.0, b=4., fo=1.2), t, -19+4*(k-27)/3, rv=.4)

# ---- Uhr: Tick (Treffer) / Tack (halber Schlag), im roten Bereich lauter + Warnton
TI, TA = smp(S+"time/time-clock.flac", 1.0, a=0, b=.22), smp(S+"time/time-clock.flac", .90, a=1.0, b=1.22, trim=False)
SW = smp(S+"time/time-stopwatch.flac", 1.0, a=0, b=.12); BEEP = smp(S+"time/time-countdown.flac", 1.0, a=0, b=.16, fo=.05)
for i, t in tick.items():
    u = (i-1)/59; g = -9.5+6*max(0, (u-.45)/.55)**1.3
    put("uhr", TI if i % 2 == 0 else TA, t, g+(0 if i % 2 else -2), pan=.18 if i % 2 else -.18, rv=.14)
    if i > 30: put("uhr", SW, t, g-9, pan=-.1, rv=.1)
    if i > 50: put("uhr", smp(S+"time/time-countdown.flac", 2**((i-51)/12*.55), a=0, b=.16, fo=.05), t, -20+8*(i-51)/9, rv=.25)
for d in (.42, 1.14, 1.86): put("uhr", TI if abs(d-1.14) < .01 else TA, tE-(d if False else (Tk[0]*.5*(round((d-.42)/.72)+1)-(tk[1]-Tk[0]*.5))), -10.5-5*(d > 1.5), rv=.14)

# ---- Perlen: echte Kollisionen (früh) + Rieseln nach Bewegungsenergie (spät)
GL = [K+f"glass_00{q}.wav" for q in (2, 5, 6)]
def bead(size): return smp(GL[int(rng.integers(3))], float(np.clip(1.95-size*.034+rng.normal(0, .10), .95, 2.5)), b=.11, hp=700, fo=.05)
lastt = {}
for t, kd, x, y, sp, r in col:
    n = max([1]+[Nn[k] for k in Nn if tk[k] <= t]); g = -17+min(9, 20*math.log10(max(sp, 120)/400))*.6-4.2*math.log10(max(1, n/4))
    if kd == "h": g -= 2
    put("perlen", bead(r), t+rng.uniform(0, .004), g, pan=panX(x), rv=.28)
idx = np.fromfile(run+"/index.bin", dtype=np.int64); fs = open(run+"/states.bin", "rb")
hd = np.dtype([("frame","<i4"),("n","<i4"),("p","<f4",10),("ring","<f4",360)]); rd = np.dtype([("x","<f4"),("y","<f4"),("vx","<i2"),("vy","<i2"),("r","<f4"),("a","u1",4),("b","u1",4)])
EN = np.zeros(F); EX = np.zeros(F)
for f in range(0, int(tB*60)):
    fs.seek(idx[f]); h = np.frombuffer(fs.read(hd.itemsize), hd)[0]; q = np.frombuffer(fs.read(rd.itemsize*int(h["n"])), rd); v = np.minimum(np.hypot(q["vx"].astype(float), q["vy"]), 1300); EN[f] = v.sum(); EX[f] = (v*q["x"]).sum()/(v.sum()+1e-6)
EN = gaussian_filter1d(EN, 1.2); mxE = EN.max()
for f in range(F):
    if f/60 < 9.: continue
    a = (max(EN[f], 0.)/mxE)**.55; lam = 150*a/60*min(1, (f/60-9)/5)
    for _ in range(rng.poisson(lam)): put("perlen", bead(rng.uniform(3, 16)), (f+rng.random())/60, -33.5+9*a+rng.normal(0, 3), pan=float(np.clip(panX(EX[f])+rng.normal(0, .4), -.9, .9)), rv=.12)

# ---- Risse
def crack(t, g, n, dur, pan=0., lo=.8, hi=1.9):
    put("fx", smp(S+"interface/click-snap-firm.flac", .82), t, g, pan=pan, rv=.3); put("fx", smp(K+"glass_001.wav", .80), t+.004, g-3, pan=pan, rv=.35); put("fx", smp(S+"foley/foley-glass-touch.flac", .9), t+.01, g-5, pan=pan, rv=.4)
    for _ in range(n):
        q = dur*rng.random()**1.5; s = rng.choice([S+"interface/click-snap-medium.flac", S+"interface/click-snap-soft.flac", K+"glass_005.wav", K+"glass_006.wav"]); put("fx", smp(str(s), round(rng.uniform(lo, hi), 1), hp=400), t+q, g-7-9*q/dur+rng.normal(0, 2), pan=float(np.clip(pan+rng.normal(0, .25), -.9, .9)), rv=.25)
for k in range(24, 30): crack(tk[k]+.012, -17+7*(k-24)/5, 5+2*(k-24), .16+.03*(k-24), math.cos(math.radians(psi[k]))*.6)

# ---- Spannung bis zum letzten Treffer
R4 = S+"risers-and-fallers/riser-4s-strong.flac"
x = smp(R4, .5, trim=False); put("fx", x, 0, -21, rv=.12, to=TM(tB)-3.984/.5); x = smp(R4, 1., trim=False); put("fx", x, 0, -14, rv=.12, to=TM(tB)-3.984)
x = smp(BD+"bassdrum_roll_mf.wav", .9, a=0, b=7., trim=False, fo=.05); L = len(x)/SR; e = np.linspace(0, 1, len(x))**2.2; put("bass", x[:int((L)*SR)], 0, -9, env=e, to=TM(tB)-L)
x = smp(P+"ambi_dark_woosh.flac", .8, trim=False); put("fx", x, 0, -15, rv=.2, to=TM(tB)-1.273/.8-.2)

# ---- Letzter Treffer -> Glas reisst -> Stille -> Einatmen
put("bumm", smp(S+"impacts/impact-heavy-hard.flac", .8), tB, -5, rv=.3); put("bumm", smp(S+"booms-and-bass/boom-hit-medium.flac", 1.0), tB, -6, rv=.15)
crack(tB+.015, -3, 40, .50, -.25, .7, 2.2); put("fx", smp(K+"glass_004.wav", .5), tB+.03, -19, rv=.6)
for q in range(26): put("fx", smp(GL[q % 3], round(rng.uniform(.7, 1.8), 1), hp=500), tB+.04+.46*(q/26)**.8, -20+6*q/26+rng.normal(0, 2), pan=float(rng.uniform(-.7, .8)), rv=.3)
RW = smp(S+"reverse-whooshes/reverse-whoosh-short-strong.flac", .80, trim=False); put("fx", RW, tX-.338/.80, -9, rv=.05)

# ---- EXPLOSION
put("bumm", smp(S+"cinematic-hits/cinematic-slam-massive.flac", hp=55), tX, 1, rv=.35); put("bumm", smp(S+"cinematic-hits/cinematic-metal-massive.flac", 1.12, hp=160), tX, -4, rv=.4); put("fx", smp(P+"perc_impact1.flac", 1.0, hp=140), tX, -7, rv=.3); put("bumm", smp(S+"cinematic-hits/cinematic-thunder-massive.flac", 1.0, hp=90), tX, -1, rv=.3)
put("bumm", smp(S+"booms-and-bass/boom-hit-strong.flac"), tX, -4); put("bumm", smp(S+"booms-and-bass/bass-sub-drop-medium.flac", 1.0, fo=.6), tX+.01, -10)
put("bumm", smp(V+"Gong 1/gong_fff.wav", 1.1, b=6., fo=3.5, hp=250), tX, -13, rv=.4)
for j, m in enumerate([53, 60, 65, 69, 72, 76, 81]): put("musik", vibes(m, hard=True, L=5.), tX+.02+j*.012, -13-j*.5, pan=(-1)**j*.3, rv=.6)
put("musik", smp(V+"Tubular Bells 1/chimes_C4_ff_rr2.wav", 2**(KEY/12), b=5., fo=2.), tX+.02, -13, rv=.6); put("bass", smp(S+"booms-and-bass/bass-808-long.flac", nm2f(41+KEY)/65.4), tX+.02, -9)
for q in range(230):                                       # Glasregen: erst Zeitlupe (tief), dann Tempo
    d = float(rng.exponential(.42));
    if d > 2.6: continue
    slow = .55+.45*min(1, d/.7); s = str(rng.choice([K+f"glass_00{z}.wav" for z in (1, 2, 5, 6)]+[S+"foley/foley-glass-touch.flac"])); put("fx", smp(s, round(float(rng.uniform(.8, 2.3))*slow, 1), hp=350), tX+.012+d, -5.5-11*d/1.6+rng.normal(0, 3), pan=float(rng.uniform(-.95, .95)), rv=.35)
for q in range(16): put("fx", smp(K+"glass_004.wav", round(float(rng.uniform(.35, .9)), 2)), tX+.02+float(rng.exponential(.3)), -19+rng.normal(0, 2), pan=float(rng.uniform(-.9, .9)), rv=.6)

# ---- Goldregen + Ring zeichnet sich neu
put("fx", smp(S+"shimmers/shimmer-long-sparkle.flac", .84), tX+.32, -18, rv=.6); put("fx", smp(S+"shimmers/shimmer-long-bright.flac", .75), tX+.75, -22, rv=.6)
x = smp(V+"Mark Trees/Legacy/windchimes_slowDesc1.wav", 1.0, a=.6, b=4.6, trim=False, fo=2.2, hp=900); put("fx", x, tX+.35, -8, rv=.5)
for q, m in enumerate([100, 96, 93, 91, 88, 84, 81, 79, 76]): put("musik", glock(m, "soft"), tX+.55+q*.205, -25-.4*q, pan=.6*math.sin(q*2.1), rv=.8)
put("fx", smp(S+"reverse-whooshes/reverse-whoosh-long-soft.flac", .9, trim=False), tX+3.5-1.173/.9, -21, rv=.3)
for q, m in enumerate([69, 72, 76, 81, 84, 88]): put("musik", marimba(m, .4), tX+2.62+q*.155, -23+q*.8, pan=(-1)**q*.35, rv=.5)
put("musik", vibes(81, L=4.), tX+3.55, -17, rv=.6); put("musik", glock(88, "soft"), tX+3.55, -22, rv=.7); put("uhr", smp(S+"mechanical/mechanical-latch-light.flac"), tX+3.55, -22, rv=.3)
put("musik", marimba(57, .4), tE-.12, -19, rv=.4); put("fx", smp(S+"pops/pop-small-bubble.flac", 1.0), tE-.12, -21, rv=.2)

# ---- Hall (eigene Impulsantwort)
def ir(rt=2.4):
    n = int(rt*1.25*SR); t = np.arange(n)/SR; o = np.zeros((n, 2))
    for lo, hi, r in [(120, 700, 1.05), (700, 3000, .9), (3000, 11000, .5)]:
        o += sosfilt(butter(2, [lo, hi], "bp", fs=SR, output="sos"), rng.normal(size=(n, 2)), axis=0)*np.exp(-6.9*t/(rt*r))[:, None]
    o *= np.minimum(1, t/.02)[:, None]; o = np.concatenate([np.zeros((int(.014*SR), 2)), o]); return o/np.sqrt((o**2).sum(0))
wet = np.stack([fftconvolve(sosfilt(butter(1, 180, "hp", fs=SR, output="sos"), send[:, c]), ir()[:, c])[:NX] for c in (0, 1)], 1)*.62
# Stille vor dem Knall: alles ausser Rissen/Einatmen kurz abdrehen
g = np.ones(NX); a, b, c = int((tB+.05)*SR), int((tB+.22)*SR), int(tX*SR); g[a:b] = np.linspace(1, .10, b-a); g[b:c] = .10
for n in ["musik", "flaeche", "uhr", "perlen", "bass"]: stems[n] *= g[:, None]
gw = np.ones(NX); gw[a:b] = np.linspace(1, .22, b-a); gw[b:c] = .22; wet *= gw[:, None]
# Sidechain: Fläche/Perlen ducken unter jedem Treffer minimal
sc = np.ones(NX)
for k in range(10, 31): i = int(tk[k]*SR); n = int(.28*SR); sc[i:i+n] = np.minimum(sc[i:i+n], 1-(.45*(1-np.linspace(0, 1, n))**1.5))
stems["flaeche"] *= sc[:, None]; stems["perlen"] *= (.4+.6*sc)[:, None]
stems["hall"] = wet
circ = lambda fn, x: fn(np.concatenate([x[-SR*2:], x]))[SR*2:]
stems["bass"] = circ(lambda z: sosfilt(butter(2, 38, 'hp', fs=SR, output='sos'), z, axis=0), .55*stems["bass"]+.45*np.tanh(stems["bass"]*5)/2.4)
fold = lambda x: x[:N]+np.pad(x[N:2*N], ((0, max(0, N-len(x[N:2*N]))), (0, 0)))
stems = {n: fold(x) for n, x in stems.items()}
def st(x): return 20*np.log10(np.sqrt((x**2).mean())+1e-9)
marks = [0, 3, 6, 10, 15, 20, 25, 30, 34.4, 35.1, 36, 37.5, 39.7]
print("RMS dB".ljust(9), *[f"{a:g}-{b:g}".rjust(10) for a, b in zip(marks, marks[1:])])
for n, x in stems.items(): print(n.ljust(9), *[f"{st(x[int(a*SR):int(b*SR)]):10.1f}" for a, b in zip(marks, marks[1:])])
def shelf(x, f0, g, hi=True):
    A = 10**(g/40); w = 2*math.pi*f0/SR; c, sn = math.cos(w), math.sin(w); al = sn/2*math.sqrt(2); q = 2*math.sqrt(A)*al; s_ = 1 if hi else -1
    b = [A*((A+1)+s_*(A-1)*c+q), -2*s_*A*((A-1)+s_*(A+1)*c), A*((A+1)+s_*(A-1)*c-q)]; a = [(A+1)-s_*(A-1)*c+q, 2*s_*((A-1)-s_*(A+1)*c), (A+1)-s_*(A-1)*c-q]
    return sosfilt(np.array([[b[0]/a[0], b[1]/a[0], b[2]/a[0], 1, a[1]/a[0], a[2]/a[0]]]), x, axis=0)
def bell(x, f0, g, Q=.8):
    A = 10**(g/40); w = 2*math.pi*f0/SR; al = math.sin(w)/(2*Q); c = math.cos(w); a0 = 1+al/A
    return sosfilt(np.array([[(1+al*A)/a0, -2*c/a0, (1-al*A)/a0, 1, -2*c/a0, (1-al/A)/a0]]), x, axis=0)
stems["musik"] = circ(lambda z: shelf(z, 2600, 4.5), stems["musik"])
mix = sum(stems.values()); mix = np.concatenate([mix[-SR*2:], mix]); mix = shelf(mix, 105, -3.5, hi=False); mix = bell(mix, 2400, 2.); mix = shelf(mix, 4200, 5.5); mix = mix[SR*2:]
mix = sosfilt(butter(2, 28, "hp", fs=SR, output="sos"), np.concatenate([mix[-SR:], mix]), axis=0)[SR:]

# ---- Mastering: sanfte Verdichtung, Limiter, -14 LUFS / -1 dBTP
def lufs(x):
    p = run+"/_pegel.wav"; save(x, p); r = subprocess.run(["ffmpeg", "-hide_banner", "-i", p, "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True).stderr
    I = float(r.split("I:")[-1].split("LUFS")[0]); pk = float(r.split("Peak:")[-1].split("dBFS")[0]); return I, pk
def save(x, p):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", "-c:a", "pcm_s24le", p], input=x.astype(np.float32).tobytes(), check=True)
def comp(x, thr=-20., ratio=2.2, at=.012, rl=.18):
    e = np.sqrt(gaussian_filter1d((x**2).mean(1), SR*at, mode="wrap")); e = np.maximum(e, 1e-6); lv = 20*np.log10(e); gr = np.minimum(0, (thr-lv)*(1-1/ratio)); gr = gaussian_filter1d(minimum_filter1d(gr, int(SR*.02), mode="wrap"), SR*rl*.35, mode="wrap"); return x*db(gr)[:, None]
def limit(x, c=-1.6):
    pk = maximum_filter1d(np.abs(x).max(1), int(SR*.005), mode="wrap"); g = np.minimum(1, db(c)/np.maximum(pk, 1e-9)); g = gaussian_filter1d(minimum_filter1d(g, int(SR*.006), mode="wrap"), SR*.0022, mode="wrap"); y = x*g[:, None]; return np.clip(y, -db(c), db(c))
m = comp(mix*db(6)); G = 0.
for _ in range(7):
    y = limit(m*db(G)); I, pk = lufs(y); G += (-13.0-I)*.9
print(f"Master: {I:.1f} LUFS, Spitze {pk:.1f} dBTP, Gain {G:.1f}")
save(y, outwav)
