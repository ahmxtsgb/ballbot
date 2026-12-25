#!/bin/bash
# ZEITBOMBE bauen (Linux, braucht gcc, ffmpeg, python3)
#   ./build.sh vorschau [seed]          12 Standbilder            -> out/vorschau.jpg   (~1 min)
#   ./build.sh video    [seed] [name]   komplettes Video + Prüfung -> out/<name>.mp4    (~8 min auf 2 Kernen)
#   ./build.sh ton      [seed] [name]   nur Ton neu, Bild bleibt   -> out/<name>.mp4    (~1 min)
# Seed 1 = Original. Jede andere Zahl = anderer Ablauf im selben Design.
# Abgebrochen? Einfach denselben Befehl nochmal starten, fertige Teile werden übersprungen.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
MODE=${1:-vorschau}; SEED=${2:-1}; NAME=${3:-Zeitbombe}; MB=${MB:-68.5}      # MB = Zielgröße der Datei
for t in gcc ffmpeg ffprobe python3; do command -v $t >/dev/null || { echo "FEHLT: $t"; exit 1; }; done
python3 -c 'import numpy,scipy,PIL,fontTools' 2>/dev/null || python3 -m pip install -q --break-system-packages numpy scipy pillow fonttools || python3 -m pip install -q numpy scipy pillow fonttools
RUN=build/run_$SEED; mkdir -p $RUN out
CC="gcc -O3 -march=native -ffast-math ${ZB_CFLAGS:-}"; $CC src/sim.c -o build/sim -lm 2>/dev/null; $CC src/render.c -o build/render -lm 2>/dev/null
HS=$(cat src/config.h src/sim.c src/assets.py <(echo "${ZB_CFLAGS:-}") | sha1sum | cut -c1-10)
if [ "$(cat $RUN/stand 2>/dev/null || true)" != "$HS" ]; then
  echo "Physik (Seed $SEED) ..."; build/sim "$SEED" $RUN 2>&1 | grep -E "Suche|frames" || true
  python3 src/assets.py $RUN $RUN font/*.woff; echo "$HS" > $RUN/stand
fi
F=$(awk '/^T /{print $5}' $RUN/events.txt); F=${BILDER:-$F}                  # BILDER=240 = nur 4 s als Schnelltest

mische(){ echo "Ton ..."; python3 -I src/audio.py $RUN $RUN/mix.wav | tail -1; }

if [ "$MODE" = vorschau ]; then
  FR=$(awk '/^T /{tb=$2;tx=$3} /^K /{t[$2]=$3} END{printf "0 "; n=split("2:.08 5:.45 8:.15 11:.5 15:.4 19:.1 23:.4 27:.3",a," "); for(i=1;i<=n;i++){split(a[i],p,":"); printf "%d ",(t[p[1]]+p[2])*60} printf "%d %d %d",(tb+.42)*60,(tx+.15)*60,(tx+.9)*60}' $RUN/events.txt)
  i=0; rm -f build/v_*.png; for f in $FR; do build/render $RUN $RUN $f $((f+1)) 1 | ffmpeg -v error -y -f rawvideo -pix_fmt rgb24 -s 1080x1920 -i - -frames:v 1 build/v_$(printf %02d $i).png; i=$((i+1)); done
  ffmpeg -v error -y -framerate 1 -i build/v_%02d.png -vf "scale=300:-1:flags=lanczos,tile=6x2" -frames:v 1 -q:v 2 out/vorschau.jpg; echo "fertig: out/vorschau.jpg"

elif [ "$MODE" = video ]; then
  FAST=${ZB_FAST:-1}; FB=0; [ "$FAST" != 1 ] && FB=$(awk '/^T /{printf "%d", $2*60}' $RUN/events.txt)   # ZB_FAST=2: Aufbau doppelt so schnell, ab dem letzten Treffer Echtzeit
  HV=$(cat src/config.h src/sim.c src/assets.py src/render.c <(echo "$SEED $F ${ZB_CFLAGS:-} $FAST") | sha1sum | cut -c1-10); N=$(nproc); SEG=$((N*3))
  FO=$(python3 -c "print(-(-$FB//$FAST)+$F-$FB)")                                   # Bilder im fertigen Video
  teil(){ [ -s build/s_$5_$4.mp4 ] && return 0; build/render $6 $6 $1 $2 $3 | ffmpeg -v error -y -f rawvideo -pix_fmt rgb24 -s 1080x1920 -r 60 -i - -vf "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p" -c:v libx264 -preset veryfast -crf 9 -g 60 -colorspace bt709 -color_primaries bt709 -color_trc bt709 build/t_$5_$4.mp4 && mv build/t_$5_$4.mp4 build/s_$5_$4.mp4; }
  export -f teil; echo "Bild: $FO Bilder (Zeitraffer x$FAST bis Bild $FB) in $SEG Teilen ..."
  python3 - "$F" "$FB" "$FAST" "$SEG" > build/chunks.txt <<'PY'
import sys
F, FB, S, SEG = map(int, sys.argv[1:5]); ch = []
if FB > 0:
    nf = max(1, SEG // 2); n = -(-FB // S)
    for i in range(nf):
        a, b = (n * i // nf) * S, min(FB, (n * (i + 1) // nf) * S)
        if b > a: ch.append((a, b, S))
rest = max(1, SEG - len(ch))
for i in range(rest):
    a, b = FB + (F - FB) * i // rest, FB + (F - FB) * (i + 1) // rest
    if b > a: ch.append((a, b, 1))
for k, (a, b, st) in enumerate(ch): print(a, b, st, f'{k:02d}')
PY
  while read a b st k; do echo "$a $b $st $k $HV $RUN"; done < build/chunks.txt | xargs -P $N -L 1 bash -c 'teil "$0" "$1" "$2" "$3" "$4" "$5"'
  while read a b st k; do echo "file 's_${HV}_$k.mp4'"; done < build/chunks.txt > build/liste.txt; ffmpeg -v error -y -f concat -safe 0 -i build/liste.txt -c copy build/master.mp4
  mische; VB=$(python3 -c "print(min(24000,int($MB*8e6/($FO/60)/1000-340)))"); X="aq-mode=3:aq-strength=0.9:deblock=-1,-1"
  E="-c:v libx264 -preset medium -b:v ${VB}k -maxrate 30M -bufsize 45M -profile:v high -level 4.2 -g 60 -pix_fmt yuv420p -x264-params $X -passlogfile build/p2"
  echo "Kodieren in 2 Durchgängen (${VB}k) ..."; ffmpeg -v error -y -i build/master.mp4 -an $E -pass 1 -f null -
  ffmpeg -v error -y -i build/master.mp4 -i $RUN/mix.wav -map 0:v -map 1:a $E -pass 2 -colorspace bt709 -color_primaries bt709 -color_trc bt709 -c:a aac -b:a 320k -ar 48000 -shortest -movflags +faststart "out/$NAME.mp4"
  python3 -I src/check.py "out/$NAME.mp4" $RUN

elif [ "$MODE" = ton ]; then
  [ -s "out/$NAME.mp4" ] || { echo "Erst ./build.sh video $SEED $NAME"; exit 1; }
  mische; ffmpeg -v error -y -i "out/$NAME.mp4" -i $RUN/mix.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 320k -ar 48000 -movflags +faststart "build/neu.mp4"; mv build/neu.mp4 "out/$NAME.mp4"; python3 -I src/check.py "out/$NAME.mp4" $RUN
else sed -n 2,8p "$0"; exit 1; fi
