#!/bin/bash
# Daily statistics of all 6 accounts -> GitHub branch "stats" (20:40), for the analysis every 3 days.
APP=/opt/ballbot; REPO=/srv/statsrepo
URL=$(git -C $APP remote get-url origin)
if [ ! -d $REPO/.git ]; then
  git clone -q --depth 1 "$URL" $REPO || exit 1
  cd $REPO
  if git ls-remote --exit-code --heads origin stats >/dev/null 2>&1; then git fetch -q origin stats && git checkout -q -B stats origin/stats
  else git checkout -q --orphan stats && git rm -rf -q . && echo "# TikTok-Statistik (automatisch)" > README.md; fi
fi
cat > /etc/systemd/system/stats-push.service <<EOT
[Unit]
Description=TikTok-Statistik aller Accounts nach GitHub
After=network-online.target
[Service]
Type=oneshot
ExecStart=$APP/venv/bin/python $APP/shapes/stats_push.py
EOT
cat > /etc/systemd/system/stats-push.timer <<EOT
[Unit]
Description=Statistik jeden Tag um 20:40
[Timer]
OnCalendar=*-*-* 20:40:00
Persistent=true
[Install]
WantedBy=timers.target
EOT
systemctl daemon-reload && systemctl enable --now stats-push.timer >/dev/null
echo "== Erster Upload (Test) =="
if $APP/venv/bin/python $APP/shapes/stats_push.py; then
  echo; echo "FERTIG ✅  Statistik läuft jeden Tag um 20:40."
else
  echo; echo "❌ GitHub erlaubt dem Server noch kein Hochladen. Kopiere die Zeile unter dieser Linie (ganz, von ssh- bis zum Ende):"
  echo "------------------------------------------------------------"
  cat ~/.ssh/id_ed25519.pub 2>/dev/null || cat ~/.ssh/id_rsa.pub
  echo "------------------------------------------------------------"
  echo "und mach dann die Schritte aus dem Chat (Deploy key mit 'Allow write access')."
fi
