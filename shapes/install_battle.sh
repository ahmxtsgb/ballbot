#!/bin/bash
# Installs the Battle-Bot for triangletho NEXT TO the ball bot. Touches nothing of the ball bot:
# own venv (/opt/battlebot-venv), own env file (/etc/battlebot.env), own data (/srv/battlebot), own systemd units (battlebot-*).
set -e
APP=/opt/ballbot; VENV=/opt/battlebot-venv; ENVF=/etc/battlebot.env
echo "== 1/5 Pakete =="
apt-get install -y -qq fonts-noto-color-emoji >/dev/null
echo "== 2/5 Eigene Python-Umgebung (dauert 2-4 Min.) =="
[ -d "$VENV" ] || python3 -m venv "$VENV"
"$VENV/bin/pip" install -q --upgrade pip wheel
"$VENV/bin/pip" install -q -r "$APP/shapes/requirements.txt"
mkdir -p /srv/battlebot
echo "== 3/5 Zernio-Key =="
if ! grep -q BATTLE_ZERNIO_KEY "$ENVF" 2>/dev/null; then
  read -r -s -p "Neuen Zernio-API-Key einfügen (wird nicht angezeigt) und Enter: " K; echo
  TGT=$(grep -E '^TELEGRAM_TOKEN=' /etc/ballbot.env | cut -d= -f2-)
  umask 077; printf 'BATTLE_ZERNIO_KEY=%s\nTELEGRAM_TOKEN=%s\n' "$K" "$TGT" > "$ENVF"
fi
set -a; . "$ENVF"; set +a
echo "== 4/5 TikTok-Account suchen =="
"$VENV/bin/python" "$APP/shapes/bot2.py" --accounts | tee /tmp/battle_acc.txt
if ! grep -q BATTLE_ACCOUNT_ID "$ENVF"; then
  ID=$(grep -i tiktok /tmp/battle_acc.txt | grep -i triangle | head -1 | cut -d' ' -f1)
  if [ -z "$ID" ]; then read -r -p "Kein triangletho gefunden. Account-ID von oben einfügen und Enter: " ID; fi
  echo "BATTLE_ACCOUNT_ID=$ID" >> "$ENVF"; echo "-> nutze Account $ID"
fi
echo "== 5/5 Zeitplan (jeden Tag 04:00, Posts 13:00 / 17:30 / 21:30) =="
cat > /etc/systemd/system/battlebot-daily.service <<EOF
[Unit]
Description=Battle-Bot triangletho (3 Videos)
After=network-online.target
[Service]
Type=oneshot
EnvironmentFile=$ENVF
ExecStartPre=-/usr/bin/git -C $APP pull --ff-only
ExecStartPre=-$VENV/bin/pip install -q -r $APP/shapes/requirements.txt
ExecStart=$VENV/bin/python $APP/shapes/bot2.py
Nice=10
TimeoutStartSec=3h
EOF
cat > /etc/systemd/system/battlebot-daily.timer <<EOF
[Unit]
Description=Battle-Bot jeden Tag um 04:00
[Timer]
OnCalendar=*-*-* 04:00:00
Persistent=true
[Install]
WantedBy=timers.target
EOF
systemctl daemon-reload && systemctl enable --now battlebot-daily.timer >/dev/null
echo; echo "FERTIG ✅  Nächster Lauf:"; systemctl list-timers battlebot-daily.timer --no-pager | sed -n 2p
