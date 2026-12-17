#!/bin/bash
# Installs Ball-Bot 2 (letballout = synthwave, 2nd account = ocean) NEXT TO everything else.
# Uses the ball bot's Python environment read-only (same render engine), own env file /etc/ballbot2.env,
# own data /srv/ballbot2, own systemd units (ballbot2-*), runs at 01:00.
set -e
APP=/opt/ballbot; VENV=/opt/ballbot/venv; ENVF=/etc/ballbot2.env
mkdir -p /srv/ballbot2
if ! grep -q B2_ZERNIO_KEY "$ENVF" 2>/dev/null; then
  read -r -s -p "Zernio-API-Key vom DRITTEN Zernio-Account einfügen (wird nicht angezeigt) und Enter: " K; echo
  TGT=$(grep -E '^TELEGRAM_TOKEN=' /etc/ballbot.env | cut -d= -f2-)
  umask 077; printf 'B2_ZERNIO_KEY=%s\nTELEGRAM_TOKEN=%s\n' "$K" "$TGT" > "$ENVF"
fi
set -a; . "$ENVF"; set +a
echo "== Accounts =="
"$VENV/bin/python" "$APP/shapes/ballbot2.py" --accounts | tee /tmp/b2_acc.txt
if ! grep -q B2_NEO_ID "$ENVF"; then
  NEO=$(grep -i tiktok /tmp/b2_acc.txt | grep -i letballout | head -1)
  OCE=$(grep -i tiktok /tmp/b2_acc.txt | grep -vi letballout | head -1)
  [ -z "$NEO" ] && { read -r -p "letballout nicht gefunden – Account-ID einfügen und Enter: " ID; NEO="$ID tiktok letballout"; }
  [ -z "$OCE" ] && { read -r -p "Zweiten (Ocean-)Account nicht gefunden – Account-ID einfügen und Enter: " ID; OCE="$ID tiktok ocean"; }
  printf 'B2_NEO_ID=%s\nB2_NEO_NAME=%s\nB2_OCEAN_ID=%s\nB2_OCEAN_NAME=%s\n' "$(echo $NEO | cut -d' ' -f1)" "$(echo $NEO | cut -d' ' -f3)" \
         "$(echo $OCE | cut -d' ' -f1)" "$(echo $OCE | cut -d' ' -f3)" >> "$ENVF"
fi
echo "-> Synthwave: $(grep B2_NEO_NAME $ENVF | cut -d= -f2)   Ocean: $(grep B2_OCEAN_NAME $ENVF | cut -d= -f2)"
cat > /etc/systemd/system/ballbot2-daily.service <<EOT
[Unit]
Description=Ball-Bot 2 (letballout + ocean)
After=network-online.target
[Service]
Type=oneshot
EnvironmentFile=$ENVF
ExecStartPre=-/usr/bin/git -C $APP pull --ff-only
ExecStart=$VENV/bin/python $APP/shapes/ballbot2.py
Nice=10
TimeoutStartSec=4h
EOT
cat > /etc/systemd/system/ballbot2-daily.timer <<EOT
[Unit]
Description=Ball-Bot 2 jeden Tag um 01:00
[Timer]
OnCalendar=*-*-* 01:00:00
Persistent=true
[Install]
WantedBy=timers.target
EOT
systemctl daemon-reload && systemctl enable --now ballbot2-daily.timer >/dev/null
echo; echo "FERTIG ✅  Nächster Lauf:"; systemctl list-timers ballbot2-daily.timer --no-pager | sed -n 2p
