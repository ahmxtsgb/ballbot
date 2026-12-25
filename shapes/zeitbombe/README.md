# Zeitbombe – Videoprojekt

Fertiges, vom Nutzer abgenommenes Design für hochkante TikTok-Videos (1080×1920, 60 fps, mit Ton).
**Nichts neu erfinden:** Das Original ist hiermit exakt nachbaubar. Neue Videos entstehen über Seed und `src/config.h`.

**Für Claude, damit es wenig Limit kostet:** Diese README und `src/config.h` reichen für fast alles. `sim.c`, `render.c` und `audio.py` nur gezielt öffnen, wenn genau dort etwas geändert werden muss. `vorschau_original.jpg` zeigt den Look in 12 Bildern.

## 1. Worum es im Video geht

Eine Uhr ohne Zahlen. Zwei Zeiger drehen gegeneinander. Was sie zwischen sich einklemmen, teilt sich. Aus 1 Perle werden 10 000, der Uhrring schwillt an, das Glas reißt, alles explodiert, eine Perle bleibt übrig und das Video beginnt nahtlos von vorn.

Vorlage war ein TikTok-Video mit zwei silbernen Kegeln und türkisen Kugeln (@explainingincubes). Übernommen ist nur die Mechanik. Look und Sound sind bewusst eigenständig, also nicht wieder Richtung Original ziehen.

## 2. Bauen

```
bash build.sh vorschau 1              # 12 Standbilder -> out/vorschau.jpg (~1 min)
bash build.sh video 1 MeinName        # ganzes Video   -> out/MeinName.mp4 (~8 min auf 2 Kernen)
bash build.sh ton 1 MeinName          # nur Ton neu, Bild bleibt (~1 min)
```

- Die Zahl ist der Seed. **1 = Original.** Jede andere Zahl ergibt einen anderen Ablauf im selben Design (getestet: 1, 2, 3, 5, 7, 11, 42).
- `video` dauert länger als ein normaler Befehl: Timeout auf 10 Minuten setzen. Bricht es ab, denselben Befehl nochmal starten, fertige Teile werden übersprungen.
- `BILDER=240 bash build.sh video 1 test` baut nur 4 Sekunden (Schnelltest).
- `MB=150 bash build.sh video 1 Name` erlaubt eine größere Datei. Standard ist rund 70 MB, damit der Upload vom Handy klappt.
- Braucht Linux mit gcc, ffmpeg, python3. Python-Pakete installiert das Skript selbst.
- Auf anderer CPU kann der Ablauf bei gleichem Seed minimal abweichen, das Design bleibt gleich.

## 3. Design-Regeln (so lassen, außer der Nutzer will es anders)

| Element | Festlegung |
|---|---|
| Bild | Fast schwarzer, leicht blauer Hintergrund, wird zum Schluss dunkelrot. Kein Text außer dem Zähler. |
| Uhr | Dünner leuchtender Ring mit 60 Strichen außen. Pro Treffer füllen sich 2. Strich 1–36 warmweiß, 37–50 bernstein, 51–60 rot. Der rote Bereich ist von Anfang an dunkel sichtbar, wie bei einem Drehzahlmesser. |
| Zeiger | Facettierte Stahl-Uhrzeiger mit Leuchtstreifen (eisblau → orange → rot), drehen gegeneinander, beschleunigen beim Treffen wie eine Schere. |
| Perlen | Plastische, leuchtende Kugeln mit Glanzpunkt. Farbe = Hitze: Blau → Violett → Pink → Rot → Orange → Lava. Jede neue Generation ist heißer und kleiner. |
| Treffer | Perlen werden sichtbar eingeklemmt, dann Blitz und Teilung. Eine Lichtwelle läuft durch alle Perlen. |
| Zähler | Oben mittig „1 / 10 000“, Schrift Saira Semi Condensed. Anfang exakt 1, 2, 4, 8, 16, 32. Wird gegen Ende rot. |
| Steigerung | Takt zieht an. Ring wird oval, bernstein, dann rot, zittert. Ab Treffer 24 Risse im Uhrglas. |
| Finale | Treffer 30: 0,64 s fast Stillstand, das Glas reißt komplett. Dann Explosion, erst Zeitlupe, dann normal. Scherben, Ringstücke, Funkenregen kühlt von Orange nach Violett ab. |
| Loop | Eine Perle bleibt, der Ring zeichnet sich neu, letztes Bild = erstes Bild. Auch der Ton läuft nahtlos durch. |

## 4. Ablauf des Originals (39,7 s)

| Zeit | Was passiert |
|---|---|
| 1,02 s | erster Treffer, 1 → 2 |
| 8 s | 64 Perlen |
| 19 s | 1200, ab etwa 23 s schwillt der Ring |
| 29 s | erste Risse im Glas |
| 34,48 s | Treffer 30, 10 000 erreicht, Zeitlupe |
| 35,12 s | Explosion |
| 37,6–38,7 s | Ring zeichnet sich neu, danach Loop |

## 5. Sound (alles aus CC0-Packs in `sounds/`, exakt auf die Physik getaktet)

| Ereignis | Klang |
|---|---|
| Treffer | Marimba-Lauf aufwärts (so viele Töne wie neue Perlen, max. 8), Glockenspiel-Spitze, Vibraphon-Grundton, Blasen-Pop, Wusch, 808-Bass |
| Halber Schlag | Uhr „Tack“, beim Treffer „Tick“. Die letzten 10 Striche mit steigendem Warnton |
| Perlenstöße | kleine Glasklicks aus den echten Kollisionen, später Rieseln je nach Bewegung |
| Ab Treffer 19 | Herzschlag und Dehnen des Rings, ab 24 Glasrisse |
| Letzte Sekunden | Riser, dann fast Stille mit Knistern und Einatmen |
| Explosion | Einschlag, Donner, Glasregen, Gong, Auflösung in einen warmen F-Dur-Akkord, danach Windspiel |

Harmonie: Am – F – C – G – Am – F – Dm – E, dann F-Dur und zurück zu Am für den Loop. Lautheit −13 LUFS, Höhen angehoben für Handy-Lautsprecher.

## 6. Was wo geändert wird

| Wunsch | Stelle |
|---|---|
| Neues Video, gleicher Look | anderer Seed |
| Länge | `C_LANG` in `config.h` (1.00 = 40 s, 1.62 = 61 s) |
| Perlenfarben | `C_PALETTE` in `config.h` (6 Hex-Werte, kalt → heiß) |
| Ring-, Zeiger-, Hintergrundfarben | `C_RING_*`, `C_LUME_*`, `C_BG_*` in `config.h` |
| Andere Zielzahl | `C_ZIEL` und `C_PERLEN` in `config.h` (5000 ist getestet) |
| Melodie, Akkorde | `CH`, `TOP`, `PADN` in `audio.py` |
| Gesamtlautstärke | `-13.0` am Ende von `audio.py` |
| Risse, Scherben | `assets.py` |

Immer zuerst `vorschau` bauen und ansehen, erst dann das ganze Video.

## 7. Fallstricke

- **30 Treffer sind fest verdrahtet** (60 Striche, Akkorde, Melodie, Risse). Länge nur über `C_LANG` ändern.
- `HOLD` und `OUTRO` in `sim.c` nicht ändern, Bild und Ton nach der Explosion hängen an festen Zeiten.
- Die ersten 7 Werte in `C_PERLEN` müssen verdoppeln. Eine Suche in `sim.c` sorgt dafür, dass die Zeiger am Anfang wirklich jede Perle erwischen.
- Mehr als 10 000 Perlen sind nicht getestet, dafür müssten sie kleiner werden (`radNew` in `sim.c`).
- Kein kräftiges Gelb als letzte Farbe: Dicht gepackt sieht das aus wie Maiskörner.
- Rot braucht sehr wenig Grün und Blau (etwa 0.03), sonst wirkt es rosa.
- Nicht überbelichten: Auch bei 9000 Perlen muss jede einzelne erkennbar bleiben. Die Dämpfung steckt in `big` und `mid` in `renderFrame`.
- Glasrisse sind Strahlen mit Querrissen vom letzten Treffpunkt aus. Zufällige Zellen (Voronoi) sahen aus wie ein Fußball.
- Meldet ffmpeg, es habe „veryfast“ statt eines anderen Presets benutzt, ist das harmlos. Die Endfassung wird in zwei Durchgängen kodiert.

## 8. Vor dem Abschicken

`build.sh` startet am Ende selbst `src/check.py` und prüft Format, Standbilder, Ton-Versatz, Loop und Lautheit. Es muss „alles in Ordnung“ melden. Den Klang kann Claude nur messen, nicht anhören. Bei Tonänderungen den Nutzer bitten, einmal reinzuhören.

## 9. Änderungen 25.12. (Bot für triangletho)

- **Keine Zahl oben** (Nutzerwunsch): `C_ZAEHLER 0` in `config.h`, Countdown nur über die 60 Striche.
- **Kurze Videos 15–23 s:** `ZB_FAST=2` = Aufbau im Zeitraffer (jedes 2. Physikbild), ab dem letzten Treffer Echtzeit (Zeitlupe, Explosion, Loop bleiben). Ton und Prüfung nutzen dieselbe Zeitkarte, alle Klänge behalten ihre natürliche Länge. Mit `C_LANG` 0.80–1.00 ergibt das 19–22,5 s. (Nur `C_LANG` < 0.8 geht nicht: dann erwischen die Zeiger am Anfang nicht jede Perle.)
- **Von außen setzbar:** `ZB_CFLAGS="-DC_LANG=0.90f -DC_PALETTE={...}"`.
- **Klang-Varianten:** `KLANG=0..3` (0 = Original; 1 = Vibraphon, Tonart −2; 2 = Marimba, +3; 3 = Vibraphon, −4). Ohne Angabe: Seed 1 = 0, sonst 1 + Seed % 3.
- Der Bot (`shapes/bot2.py`, triangletho) wählt pro Video Seed, Länge, Klang und ab und zu einen anderen Farbverlauf.

## 10. Lizenzen

Alle Sounds sind CC0 (frei, auch kommerziell, ohne Namensnennung): VCSL (Versilian Studios), SFX Kit by Wyzowl, Kenney Interface Sounds, Sonic-Pi-Samples von Freesound. Schrift Saira: SIL Open Font License. Lizenztexte liegen in den Ordnern. Bei neuen Sounds ebenfalls nur CC0 nehmen.
