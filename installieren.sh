#!/bin/bash
# Richtet das DreadNamed-Post-Skript ein. Eigener Ordner (/opt/neuesprojekt), eigene Daten (/srv/neuesprojekt), eigener Zeitplan.
# Fasst /opt/ballbot und die anderen Bots nicht an. Kann beliebig oft gestartet werden.
set -e
APP=/opt/neuesprojekt; ENVF=/etc/neuesprojekt.env; cd $APP
[ "$(id -u)" = 0 ] || { echo "Bitte als root anmelden."; exit 1; }
grep -qE '^(export )?ZERNIO_KEY=.+' $ENVF || { echo "In $ENVF fehlt die Zeile ZERNIO_KEY=..."; exit 1; }
mkdir -p /srv/neuesprojekt; chmod 700 /srv/neuesprojekt
echo; echo "Diese Konten hängen an deinem Zernio-Key:"; python3 posten.py --konten
while read -r -t 0.3 _; do :; done   # versehentlich mitkopierte Enter verwerfen
echo; read -r -p "Stimmt das? Enter = ja, dann geht das Testvideo raus. n = abbrechen: " A; [ "$A" = "n" ] && { echo "Abgebrochen, es wurde nichts gepostet."; exit 0; }
cat > /etc/systemd/system/neuesprojekt-posten.service <<EOT
[Unit]
Description=DreadNamed: Folgen auf TikTok und YouTube einplanen
After=network-online.target
[Service]
Type=oneshot
ExecStartPre=-/usr/bin/git -C $APP pull -q --ff-only
ExecStart=/usr/bin/python3 $APP/posten.py
Nice=10
TimeoutStartSec=2h
EOT
cat > /etc/systemd/system/neuesprojekt-posten.timer <<EOT
[Unit]
Description=DreadNamed alle 10 Minuten
[Timer]
OnCalendar=*:3/10
Persistent=true
[Install]
WantedBy=timers.target
EOT
systemctl daemon-reload; systemctl enable --now neuesprojekt-posten.timer >/dev/null 2>&1
echo; echo "Lade hoch (dauert 1-3 Minuten) ..."; python3 posten.py
echo; echo "FERTIG ✅  Geplant ist:"; python3 posten.py --plan
