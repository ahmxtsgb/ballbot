# prüft ein fertiges Video: python3 -I src/check.py out/Zeitbombe.mp4 build/run_1
import subprocess, sys, json, math, os
import numpy as np
f, run = sys.argv[1], sys.argv[2]; ok = True
def zeile(name, wert, gut):
    global ok; ok &= bool(gut); print(("  OK       " if gut else "  ACHTUNG  ")+name.ljust(22)+wert)
j = json.loads(subprocess.run(["ffprobe","-v","error","-show_streams","-show_format","-of","json",f],capture_output=True,text=True).stdout)
v = next(s for s in j["streams"] if s["codec_type"]=="video"); D = float(v["duration"]); mb = os.path.getsize(f)/1e6
zeile("Format", f"{v['width']}x{v['height']} {v['r_frame_rate']} fps, {D:.1f} s, {mb:.1f} MB", (v["width"],v["height"],v["r_frame_rate"])==(1080,1920,"60/1"))
g = np.frombuffer(subprocess.run(["ffmpeg","-v","error","-i",f,"-vf","scale=108:192,format=gray","-f","rawvideo","-"],capture_output=True).stdout,np.uint8).reshape(-1,192,108).astype(float)
a = np.frombuffer(subprocess.run(["ffmpeg","-v","error","-i",f,"-vn","-f","f32le","-ac","1","-ar","48000","-"],capture_output=True).stdout,np.float32)
ev = [l.split() for l in open(run+"/events.txt")]; tk = {int(e[1]): float(e[2]) for e in ev if e[0]=="X"}; T = next(e for e in ev if e[0]=="T")
FAST = int(float(os.environ.get("ZB_FAST", "1"))); tB_ = float(T[1]); TM = lambda t: t/FAST if t < tB_ else tB_/FAST+(t-tB_)
FB = int(tB_*60) if FAST > 1 else 0; ganz = len(g) >= (-(-FB//FAST)+int(T[4])-FB)-1
d = np.abs(np.diff(g,axis=0)).mean((1,2)); zeile("Standbilder", str(int((d<.01).sum())), (d<.01).sum()==0)
e = np.sqrt(np.convolve(a**2,np.ones(192)/192,"same"))[::48]; off = []
for t in [tk[k] for k in (1,3,5,12,24)]+[float(T[2])]:
    i = int(TM(t)*1000)
    if i+90 < len(e): off.append(int(np.argmax(np.diff(e[i-60:i+90]))-60))
zeile("Ton-Versatz (ms)", " ".join(f"{o:+d}" for o in off), np.median(np.abs(off))<=20)
if ganz: n = np.abs(g[-1]-g[0]).mean(); m = np.median(d[:20]); zeile("Loop letztes->erstes", f"{n:.2f} (normal {m:.2f})", n < 4*m+.5)
r = subprocess.run(["ffmpeg","-hide_banner","-i",f,"-map","0:a","-af","ebur128=peak=true","-f","null","-"],capture_output=True,text=True).stderr
I = float(r.split("I:")[-1].split("LUFS")[0]); P = float(r.split("Peak:")[-1].split("dBFS")[0]); zeile("Lautheit", f"{I:.1f} LUFS, Spitze {P:.1f} dB", (not ganz or abs(I+13)<1.2) and P<-.3)
print("ERGEBNIS:", "alles in Ordnung" if ok else "bitte die Punkte mit ACHTUNG ansehen")
