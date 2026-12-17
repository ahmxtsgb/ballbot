#!/bin/bash
# Remote control helper (every 15 min): runs only whitelisted jobs from control/queue.json (branch stats). See CONTROL.md.
APP=/opt/ballbot
[ -d /srv/statsrepo/.git ] || bash $APP/shapes/install_stats.sh
mkdir -p /srv/control
cat > /etc/systemd/system/control-agent.service <<EOT
[Unit]
Description=Claude-Fernbedienung (nur erlaubte, freigegebene Aktionen)
After=network-online.target
[Service]
Type=oneshot
ExecStart=$APP/venv/bin/python $APP/shapes/control_agent.py
TimeoutStartSec=15min
EOT
cat > /etc/systemd/system/control-agent.timer <<EOT
[Unit]
Description=Claude-Fernbedienung alle 15 Minuten
[Timer]
OnCalendar=*:0/15
Persistent=true
[Install]
WantedBy=timers.target
EOT
systemctl daemon-reload && systemctl enable --now control-agent.timer >/dev/null
if $APP/venv/bin/python $APP/shapes/control_agent.py; then echo; echo "FERTIG ✅  Fernbedienung schaut alle 15 Minuten nach freigegebenen Aufträgen."
else echo "❌ Fehler beim ersten Lauf – bitte die Meldung oben an Claude schicken."; fi
