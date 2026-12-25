# Claude-Fernbedienung für den Server (nur mit Zustimmung des Nutzers!)

Claude hat KEINEN SSH-Zugang. Gesteuert wird über GitHub (Repo `ahmxtsgb/ballbot`):

## 1. Code ändern (Designs, Captions, Songs-Logik, Rivalitäten …)
- Auf `main` ändern, vorher testen (`python3 -m py_compile`, Probeläufe mit `BATTLE_DRY=1` / `B2_DRY=1` / `BALLBOT_DRY=1`), dann pushen.
- Jeder Bot holt sich vor seinem nächsten Lauf automatisch die neue Version (`git pull` im systemd-Service).
  Sofort (z. B. für den Telegram-Bot): Auftrag `git_pull` (s. u.).

## 2. Server-Aktionen: Auftrag in `control/queue.json` (Branch `stats`)
Der Server prüft alle 15 Min. (`control-agent.timer`) und führt NUR diese Aktionen aus:

| action | args | Wirkung |
|---|---|---|
| `set_times` | `bot`, `times` (1–6 × "HH:MM") | Post-Zeiten ab dem nächsten Lauf |
| `pause` / `resume` | `bot` | Bot an/aus (ballbot = wie /pause, sonst Zeitplan aus/an) |
| `test_post` | `bot` (triangletho, cubethat, ballbot2) | 1 Testvideo jetzt rendern und in ~5 Min. posten |
| `fill_bruv` | `date` (heute/morgen, YYYY-MM-DD) | Ball-Bot: fehlende justliftbruv-Videos dieses Tages nachplanen |
| `posts` | `bot` oder `account` (triangletho, cubethat, justliftballs, justliftbruv, letballout, justproductslift) | nur lesen: Posts des Accounts bei Zernio inkl. TikTok-Fehlertexten → `control/posts_<bot>.json` |
| `clear_scheduled` | `bot` oder `account` (wie bei posts) | löscht NUR noch nicht veröffentlichte Posts genau dieses Accounts |
| `catchup` | `bot` (triangletho/cubethat) | 1 Video sofort + die restlichen Zeiten von heute rendern und einplanen; Telegram meldet, ob TikTok es angenommen hat |
| `restart_telegram` | – | Telegram-Bot neu starten |
| `git_pull` | – | neuen Code sofort holen (wartet, falls gerade gerendert wird); Aufträge danach laufen beim nächsten Durchgang mit dem neuen Code |
| `status` | – | Server-Zustand → `control/status.json` (Timer, letzte Ergebnisse, Logs, Speicher) |

`bot`: `ballbot` (justliftballs + justliftbruv), `triangletho`, `cubethat`, `ballbot2` (letballout + justproductslift).

Format (an die Liste anhängen, `id` eindeutig, NIE alte Einträge ändern):
```json
{"id": "2026-12-20-1", "action": "set_times", "args": {"bot": "triangletho", "times": ["12:45", "17:15", "21:45"]},
 "reason": "Analyse: Abend-Posts laufen besser", "approved": "Nutzer am 20.12.: 'ja mach 1 und 3'"}
```
- `approved` MUSS die Zustimmung des Nutzers enthalten, sonst lehnt der Server ab. Ohne ausdrückliches Ja des Nutzers: nichts eintragen, nichts pushen.
- Ergebnis: `control/log.json` (nach max. 15 Min.) + Telegram-Nachricht an den Nutzer.

## Bots
| Bot | Accounts | Rendert | Posts | Code |
|---|---|---|---|---|
| ballbot | justliftballs + justliftbruv | 19:00 (für morgen) | 14:00/18:30/22:30 (+30–60 Min.) | `bot/`, `engine/` |
| ballbot2 | letballout (Synthwave) + justproductslift (Ocean) | 01:00 | 11:30/15:30/19:30 (+30–60 Min.) | `shapes/ballbot2.py`, `engine/skin_neo.py`, `engine/skin_ocean.py` |
| triangletho | Parkour-Rennen ohne Musik (seit 23.12.; 13:00+21:30 Marken-Duelle, 17:30 Länder) | 04:00 | 13:00/17:30/21:30 | `shapes/bot2.py`, `shapes/parkour.py`, `shapes/matchups.json` (alter Look: `BATTLE_STYLE=classic`) |
| cubethat | $2 → $4 billion | 05:00 | 12:00/16:30/20:30 | `shapes/bot2.py --cube`, `shapes/merge.py`, `shapes/compare.json` |
| monsterbot | Monster-Serie DreadNamed (TikTok, YouTube, Instagram), gebaut abends von Claude | – (alle 20 Min. Aufträge holen) | täglich 2x, zufällig um 18:14 und 22:13 (±15 Min., mind. 4 Std. Abstand) | `monster/` (Status: `control/monster_status.json`) |
Statistik: `shapes/stats_push.py` (20:40) → `latest.json`, `snapshots/`. Analyse alle 3 Tage (geplante Aufgabe) → `analyses/`.
