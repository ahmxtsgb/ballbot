#!/bin/bash
# Richtet die Monster-Serie NEBEN allen anderen Bots ein. Fasst nichts von den anderen an:
# eigene Einstellungen (/etc/monsterbot.json, /etc/monsterbot.pem), eigene Daten (/srv/monsterbot), eigener Zeitplan (monsterbot.timer).
# Nochmal starten = Konten ändern oder nachtragen.
set -e
APP=/opt/ballbot; PY=$APP/venv/bin/python; PEM=/etc/monsterbot.pem
command -v ffmpeg >/dev/null || apt-get install -y -qq ffmpeg >/dev/null
mkdir -p /srv/monsterbot
[ -f $PEM ] || (umask 077; openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out $PEM 2>/dev/null)
[ -d /srv/statsrepo/.git ] || bash $APP/shapes/install_stats.sh
$PY $APP/monster/monster_bot.py --einrichten
cat > /etc/systemd/system/monsterbot.service <<EOT
[Unit]
Description=Monster-Serie: Folgen auf TikTok, YouTube und Instagram einplanen
After=network-online.target
[Service]
Type=oneshot
ExecStart=$PY $APP/monster/monster_bot.py
Nice=10
TimeoutStartSec=2h
EOT
cat > /etc/systemd/system/monsterbot.timer <<EOT
[Unit]
Description=Monster-Serie alle 20 Minuten
[Timer]
OnCalendar=*:7/20
Persistent=true
[Install]
WantedBy=timers.target
EOT
systemctl daemon-reload && systemctl enable --now monsterbot.timer >/dev/null
if $PY $APP/monster/monster_bot.py; then echo; echo "FERTIG ✅  Die Monster-Serie ist eingerichtet. Geplant ist:"; $PY $APP/monster/monster_bot.py --plan
else echo "❌ Fehler beim ersten Lauf. Bitte die Meldung oben an Claude schicken."; fi
