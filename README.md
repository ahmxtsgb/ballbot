# Ball-Bot

Macht jeden Abend um 19:00 aus den nächsten Songs deiner Sammlung je zwei Videos und plant sie über Zernio für den nächsten Tag:

- **justliftballs**: das virale Ring-Design (wie bisher)
- **justliftbruv**: das „Schwarzes Loch“-Design, 30–60 Minuten später gepostet, mit eigener Caption

Gleiche Physik, perfektes Timing, beide Videos werden einzeln berechnet.

## Bedienung (Telegram)
Songs einfach an den Bot schicken (gern viele auf einmal), oder einen Google-Drive-/Dropbox-Link zu einer ZIP.
`/status` `/naechste` `/skip` `/zeiten 14:00 18:30 22:30` `/pause` `/weiter` `/test` `/jetzt` `/hilfe`

## Server
- Code: `/opt/ballbot` (holt sich vor jedem Lauf automatisch Updates von GitHub)
- Daten: `/srv/ballbot` (songs, out, logs, state.json)
- Schlüssel: `/etc/ballbot.env`
- Logs: `journalctl -u ballbot-daily -u ballbot-bot -n 100`
- Hinweis: nutzt Zernio API v1 (Support bis 07.03.2027) – vorher auf v2 umstellen.
