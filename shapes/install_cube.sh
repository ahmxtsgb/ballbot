#!/bin/bash
# Adds cubethat to the Battle-Bot (same Zernio key, own account, own state, own time 05:00). Needs install_battle.sh first.
set -e
APP=/opt/ballbot; VENV=/opt/battlebot-venv; ENVF=/etc/battlebot.env
[ -f "$ENVF" ] || { echo "Zuerst den Battle-Bot installieren (install_battle.sh)."; exit 1; }
"$VENV/bin/pip" install -q -r "$APP/shapes/requirements.txt"
set -a; . "$ENVF"; set +a
echo "== cubethat-Account suchen =="
"$VENV/bin/python" "$APP/shapes/bot2.py" --accounts | tee /tmp/cube_acc.txt
if ! grep -q CUBE_ACCOUNT_ID "$ENVF"; then
  ID=$(grep -i tiktok /tmp/cube_acc.txt | grep -i cube | head -1 | cut -d' ' -f1)
  if [ -z "$ID" ]; then read -r -p "Kein cubethat gefunden. Account-ID von oben einfügen und Enter: " ID; fi
  echo "CUBE_ACCOUNT_ID=$ID" >> "$ENVF"; echo "-> nutze Account $ID"
fi
cat > /etc/systemd/system/cubebot-daily.service <<EOT
[Unit]
Description=cubethat (3 Merge-Videos)
After=network-online.target
[Service]
Type=oneshot
EnvironmentFile=$ENVF
ExecStartPre=-/usr/bin/git -C $APP pull --ff-only
ExecStart=$VENV/bin/python $APP/shapes/bot2.py --cube
Nice=10
TimeoutStartSec=3h
EOT
cat > /etc/systemd/system/cubebot-daily.timer <<EOT
[Unit]
Description=cubethat jeden Tag um 05:00
[Timer]
OnCalendar=*-*-* 05:00:00
Persistent=true
[Install]
WantedBy=timers.target
EOT
systemctl daemon-reload && systemctl enable --now cubebot-daily.timer >/dev/null
echo; echo "FERTIG ✅  Nächster Lauf:"; systemctl list-timers cubebot-daily.timer --no-pager | sed -n 2p
