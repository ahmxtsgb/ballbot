# Zähler-Ziffern + Glas-Scherben (Voronoi) für den Renderer
import sys, struct, io, math
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from fontTools.ttLib import TTFont

out, run, woff = sys.argv[1], sys.argv[2], sys.argv[3]
f = TTFont(woff); f.flavor = None; b = io.BytesIO(); f.save(b); ttf = b.getvalue()

SS = 2
def font(px): return ImageFont.truetype(io.BytesIO(ttf), px)
def size_for_cap(cap):
    for s in range(20, 600):
        bb = font(s).getbbox("0")
        if bb[3]-bb[1] >= cap*SS: return s
big = font(size_for_cap(84)); small = font(size_for_cap(33))

glyphs = []
def add(name, text, fnt):
    bb = fnt.getbbox(text); asc = fnt.getmetrics()[0]
    w, h = bb[2]-bb[0]+8, bb[3]-bb[1]+8
    im = Image.new("L", (w, h), 0); ImageDraw.Draw(im).text((4-bb[0], 4-bb[1]), text, font=fnt, fill=255)
    base = bb[3]                       # Unterkante der Ziffern = Grundlinie
    glyphs.append((name, w, h, 4, h-4, fnt.getlength(text), np.asarray(im)))
for d in "0123456789": add(d, d, big)
ziel = [int(l.split()[6]) for l in open(f"{run}/events.txt") if l.startswith("X 30 ")][0]
add("G", "/ "+(f"{ziel:,}".replace(",", " ") if ziel > 9999 else str(ziel)), small)
with open(f"{out}/font.bin", "wb") as fo:
    fo.write(struct.pack("<i", len(glyphs)))
    for n, w, h, ox, oy, adv, a in glyphs:
        fo.write(struct.pack("<iiffff", w, h, ox/SS, oy/SS, adv/SS, 0)); fo.write(a.tobytes())
print("Ziffernbreite", [round(g[5]/SS, 1) for g in glyphs])

# ---- Ringform kurz vor der Explosion
idx = np.fromfile(f"{run}/index.bin", dtype=np.int64)
ev = open(f"{run}/events.txt").read().split("\n")
T = [l for l in ev if l.startswith("T ")][0].split(); tB, tX, tE, F = float(T[1]), float(T[2]), float(T[3]), int(T[4])
fx = int(math.ceil(tX*60))-1
hdr = np.dtype([("frame","<i4"),("n","<i4"),("p","<f4",10),("ring","<f4",360)])
# Hdr: frame,n,t,thA,wA,thB,wB,ri,ro,s,hold,burst,ring[360]
with open(f"{run}/states.bin","rb") as fs:
    fs.seek(idx[fx]); h = np.frombuffer(fs.read(hdr.itemsize), hdr)[0]
ring = np.array(h["ring"]); CX, CY = 540., 985.
th = np.radians(np.arange(360)); poly = np.c_[CX+ring*np.cos(th), CY+ring*np.sin(th)][::4]

rng = np.random.default_rng(11)
K = {int(l.split()[1]): float(l.split()[4]) for l in ev if l.startswith("K ")}
Rfin = lambda deg: np.interp(np.asarray(deg) % 360, np.arange(361), np.r_[ring, ring[0]])

def cut(P, a, n):                       # behält die Seite, auf der (p-a)·n >= 0
    out = []
    for j in range(len(P)):
        p, q = P[j], P[(j+1) % len(P)]; sp = (p[0]-a[0])*n[0]+(p[1]-a[1])*n[1]; sq = (q[0]-a[0])*n[0]+(q[1]-a[1])*n[1]
        if sp >= 0: out.append(p)
        if (sp >= 0) != (sq >= 0): t = sp/(sp-sq); out.append((p[0]+t*(q[0]-p[0]), p[1]+t*(q[1]-p[1])))
    return out
def area(P): return abs(sum(P[i][0]*P[(i+1)%len(P)][1]-P[(i+1)%len(P)][0]*P[i][1] for i in range(len(P))))/2

# Einschlag am letzten Treffpunkt: Strahlen + unregelmässige Querrisse = echtes Glasbild
pk = math.radians(K[30]); imp = np.array([CX+math.cos(pk)*347, CY+math.sin(pk)*347])
disc = [tuple(p) for p in poly]
nR = 19; ang = np.sort((np.arange(nR)+rng.uniform(-.33, .33, nR))*2*math.pi/nR)
cells = []
for i in range(nR):
    a0, a1 = ang[i], ang[(i+1) % nR]
    S = cut(cut(disc, imp, (-math.sin(a0), math.cos(a0))), imp, (math.sin(a1), -math.cos(a1)))
    if len(S) < 3: continue
    am = (a0+((a1-a0) % (2*math.pi))/2); d = rng.uniform(34, 62); rest = S
    while True:
        tl = am+rng.uniform(-.5, .5); nn = (math.cos(tl), math.sin(tl)); c = imp+np.array([math.cos(am), math.sin(am)])*d
        near, far_ = cut(rest, c, (-nn[0], -nn[1])), cut(rest, c, nn)
        if len(near) >= 3: 
            if d > 260 and rng.random() < .75 and area(near) > 9000:   # breite Stücke nochmal längs teilen
                m = np.mean(near, 0); t2 = am+rng.uniform(-.30, .30); n2 = (-math.sin(t2), math.cos(t2)); cells += [cut(near, m, n2), cut(near, m, (-n2[0], -n2[1]))]
            else: cells.append(near)
        if len(far_) < 3: break
        rest = far_; d *= rng.uniform(1.42, 1.85)
        if d > 1300: cells.append(rest); break
def clean(P):
    q = []
    for p in P:
        if not q or math.hypot(p[0]-q[-1][0], p[1]-q[-1][1]) > 3: q.append(p)
    if len(q) > 2 and math.hypot(q[0][0]-q[-1][0], q[0][1]-q[-1][1]) < 3: q.pop()
    while len(q) > 12:                  # Bogenpunkte ausdünnen
        k = min(range(len(q)), key=lambda i: area([q[i-1], q[i], q[(i+1) % len(q)]])); q.pop(k)
    return q
cells = [np.array(c, dtype=np.float32) for c in (clean(c) for c in cells if len(c) >= 3) if len(c) >= 3 and area(c) > 60]
def nrm(p):                             # -> (Winkel in Grad, Anteil am Ringradius)
    d = math.hypot(p[0]-CX, p[1]-CY); w = math.degrees(math.atan2(p[1]-CY, p[0]-CX)) % 360; return w, d/float(Rfin(w))
segs = []                               # x: Winkel0,q0,Winkel1,q1, Treffer-Nr, Abstand0, Abstand1, Breite
for c in cells:
    for j in range(len(c)):
        p, q = c[j], c[(j+1) % len(c)]; m = (p+q)/2
        if nrm(m)[1] > .985: continue   # Aussenkante = Ring
        dp, dq = np.hypot(*(p-imp)), np.hypot(*(q-imp)); 
        if dp > dq: p, q, dp, dq = q, p, dq, dp
        segs.append((*nrm(p), *nrm(q), 30, dp, dq, .8+.5*rng.random()))
def ray(p, w, L, k, d0, wd, depth):
    n = max(2, int(L/17)); w0 = w
    for i in range(n):
        w = w0+rng.normal(0, .17); s = L/n*rng.uniform(.7, 1.3); q = p+np.array([math.cos(w), math.sin(w)])*s
        if nrm(q)[1] > .99: return
        segs.append((*nrm(p), *nrm(q), k, d0, d0+s, max(.45, wd*(1-.55*i/n))))
        if depth and rng.random() < .22: ray(q, w0+rng.choice([-1, 1])*rng.uniform(.4, .8), L*(1-i/n)*.5, k, d0+s, wd*.7, 0)
        p, d0 = q, d0+s; w0 += rng.normal(0, .06)
for k, L in [(24, 95), (25, 125), (26, 160), (27, 200), (28, 250), (29, 310)]:
    w = math.radians(K[k]); p = np.array([CX+math.cos(w)*float(Rfin(K[k]))*.985, CY+math.sin(w)*float(Rfin(K[k]))*.985]); nr = 4+(k-24)//2
    for i in range(nr): ray(p, w+math.pi+(i-(nr-1)/2)*(2.3/nr)+rng.normal(0, .12), L*rng.uniform(.5, 1.0), k, 0, 1.25, 1)
with open(f"{out}/glass.bin", "wb") as fo:
    fo.write(struct.pack("<ii", len(cells), len(segs)))
    for c in cells: fo.write(struct.pack("<i", len(c))); fo.write(c.astype(np.float32).tobytes())
    fo.write(np.array(segs, dtype=np.float32).tobytes()); fo.write(ring.astype(np.float32).tobytes())
print("Scherben", len(cells), "Risslinien", len(segs), "tB", tB, "tX", tX, "tE", tE, F)
