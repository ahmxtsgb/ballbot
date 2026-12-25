# DreadNamed Post-Skript

Plant fertige Folgen auf TikTok und YouTube ein (beide Konten heißen dreadnamed). Läuft allein in /opt/neuesprojekt, Daten in /srv/neuesprojekt.
Der Zernio-Key wird nur aus /etc/neuesprojekt.env gelesen (Zeile ZERNIO_KEY=...).

- Zeiten: jeden Tag zwei Plätze, zufällig um 18:14 und 22:13 (+-15 Min.), mindestens 4 Stunden Abstand, auf beiden Konten dieselbe Minute
- Aufträge: auftraege.json (trägt Claude ein), Stand: Branch dreadnamed-status
- Befehle: `python3 /opt/neuesprojekt/posten.py --plan | --konten | --pause | --weiter | --weg ID`
