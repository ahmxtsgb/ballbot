#!/usr/bin/env bash
# Ball-Bot installieren (Ubuntu 22.04 / 24.04).   Aufruf:  bash /opt/ballbot/install.sh
set -euo pipefail
APP="$(cd "$(dirname "$0")" && pwd)"; DATA=/srv/ballbot; ENVF=/etc/ballbot.env
[ "$(id -u)" = 0 ] || { echo "Bitte als root ausführen."; exit 1; }
echo "== 1/5 Pakete (dauert ein paar Minuten) =="
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq python3 python3-venv python3-dev build-essential ffmpeg libcairo2 libsndfile1 fontconfig git curl unzip >/dev/null
timedatectl set-timezone Europe/Berlin || true
if ! swapon --show | grep -q .; then fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile && echo '/swapfile none swap sw 0 0' >> /etc/fstab; fi
echo "== 2/5 Python-Umgebung =="
python3 -m venv "$APP/venv"
"$APP/venv/bin/pip" install -q --upgrade pip wheel
"$APP/venv/bin/pip" install -q -r "$APP/requirements.txt"
"$APP/venv/bin/pip" install -q shazamio || echo "(Songerkennung optional – übersprungen)"
echo "== 3/5 Schriften =="
mkdir -p /usr/local/share/fonts/ballbot "$DATA" && cp "$APP"/fonts/* /usr/local/share/fonts/ballbot/ && fc-cache -f >/dev/null
echo "== 4/5 Schlüssel =="
if [ ! -f "$ENVF" ]; then
  read -rp "Telegram-Bot-Token (von @BotFather): " TGT
  read -rp "Zernio-API-Key: " ZK
  printf 'TELEGRAM_TOKEN=%s\nZERNIO_API_KEY=%s\nZERNIO_BALLS_ID=6b210fc12f7e36fda9ac2595\nZERNIO_BRUV_ID=6aff1338b7eed013b9bcff7d\nBALLBOT_DATA=%s\nBALLBOT_TZ=Europe/Berlin\n' "$TGT" "$ZK" "$DATA" > "$ENVF"
  chmod 600 "$ENVF"
else echo "(vorhanden: $ENVF)"; fi
echo "== 5/5 Dienste =="
cat > /etc/systemd/system/ballbot-bot.service <<EOF
[Unit]
Description=Ball-Bot (Telegram)
After=network-online.target
Wants=network-online.target
[Service]
EnvironmentFile=$ENVF
WorkingDirectory=$APP
ExecStart=$APP/venv/bin/python -m bot.telegram_bot
Restart=always
RestartSec=10
[Install]
WantedBy=multi-user.target
EOF
cat > /etc/systemd/system/ballbot-daily.service <<EOF
[Unit]
Description=Ball-Bot Tageslauf (Videos fuer morgen)
After=network-online.target
[Service]
Type=oneshot
EnvironmentFile=$ENVF
WorkingDirectory=$APP
ExecStartPre=-/usr/bin/git -C $APP pull --ff-only
ExecStartPre=-$APP/venv/bin/pip install -q -r $APP/requirements.txt
ExecStartPre=-/bin/systemctl restart ballbot-bot.service
ExecStart=$APP/venv/bin/python -m bot.daily
TimeoutStartSec=5h
Nice=5
EOF
cat > /etc/systemd/system/ballbot-daily.timer <<EOF
[Unit]
Description=Ball-Bot jeden Abend um 19:00
[Timer]
OnCalendar=*-*-* 19:00:00
Persistent=true
[Install]
WantedBy=timers.target
EOF
systemctl daemon-reload
systemctl enable --now ballbot-bot.service ballbot-daily.timer >/dev/null
echo "== Selbsttest =="
set -a; . "$ENVF"; set +a
cd "$APP" && "$APP/venv/bin/python" -m bot.selftest || true
echo; echo "Fertig! Schreib deinem Bot in Telegram jetzt /start"
