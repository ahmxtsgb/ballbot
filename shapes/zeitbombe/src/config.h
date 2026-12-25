// ============================================================================
//  ZEITBOMBE – alle Stellschrauben. Danach ./build.sh vorschau, dann ./build.sh video
//  Die Werte hier ergeben exakt das Original-Testvideo (Seed 1).
// ============================================================================
#pragma once

// ---- Länge / Tempo ---------------------------------------------------------
// Gesamtlänge in Sekunden = 34.5 * C_LANG + 5.2
//   1.00 = 40 s (Original)   1.62 = 61 s   0.80 = 33 s
#ifndef C_LANG                   // von außen setzbar: ZB_CFLAGS="-DC_LANG=0.40f" bash build.sh ...
#define C_LANG          1.00f
#endif
#define C_T1            1.02f     // erster Treffer (s)
#define C_ABSTAND_START 1.44f     // Abstand zwischen zwei Treffern am Anfang (s)
#define C_ABSTAND_ENDE  0.86f     // ... und kurz vor der Explosion (s)

// ---- Perlen ----------------------------------------------------------------
// Anzahl nach jedem der 30 Treffer (31 Werte). Die ersten 7 müssen verdoppeln
// (1,2,4,8,16,32,64), der letzte ist das Ziel und erscheint oben als "/ 10 000".
#define C_ZIEL   10000
#define C_PERLEN {1,2,4,8,16,32,64,106,162,234,324,440,580,750,955,1200,1500,1850,2250,2700,3200,3750,4350,5000,5700,6400,7100,7800,8530,9260,C_ZIEL}

// ---- Farben (Hex wie im Web) -----------------------------------------------
// Verlauf der Perlen von "kalt" (erste Perle) bis "heiß" (letzte Runde), 6 Stufen.
#ifndef C_PALETTE
#define C_PALETTE     {0x5468FF,0x9240FF,0xEA2FAE,0xFF3A55,0xFF6322,0xFFA229}
#endif
#define C_PALETTE_POS {0,.16f,.34f,.53f,.75f,1.f}
// Ring + Zeiger-Leuchtmasse (lineares Licht: r,g,b; >1 = leuchtet)
#define C_RING_KALT   .90f,.93f,1.0f
#define C_RING_WARM   1.f,.50f,.12f
#define C_RING_ROT    1.f,.030f,.020f     // g/b klein lassen, sonst wird es rosa
#define C_LUME_KALT   .62f,.80f,1.25f
#define C_LUME_WARM   1.7f,.75f,.16f
#define C_LUME_ROT    2.0f,.07f,.04f
#define C_ZAHL_ROT    1.30f,.030f,.022f
// Hintergrund: Mitte kalt / Mitte im roten Bereich / Rand
#define C_BG_KALT     .0072f,.0054f,.0205f
#define C_BG_ROT      .050f,.0060f,.0085f
#define C_BG_RAND     .0011f,.0009f,.0032f

// ---- Zähler oben ("1 / 10 000") -------------------------------------------
// 25.12.: Nutzer will keine Zahl oben, der Countdown läuft nur über die 60 Striche am Ring.
#define C_ZAEHLER     0       // 1 = Zahl oben anzeigen, 0 = ohne
