# Glowtracks — Projekt-Kontext & Handover

> Diese Datei enthält den vollständigen Kontext zum Projekt, damit alle Entscheidungen, Defaults,
> Datenquellen und Bedienhinweise jederzeit an einem Ort nachlesbar sind. Stand: 28.12.2026 (v10).
> Produktname: **Glowtracks**; GitHub-Repo/Pages-URL bleibt `DudeAsDuck/kk7trackmap` und der
> kk7-Source-Parameter bleibt `?src=kk7trackmap`.
> Kurzanleitung für die tägliche Nutzung steht in `README.md`.

---

## 1. Ziel

Ein **dunkles Alpen-Poster / Print-Map** mit Gleitschirm-Flugspuren (kk7 Skyways), **ohne Thermik**,
zum Drucken – plus ein einfaches **Web-Auswahltool** zur Ausschnittswahl und zum PNG/PDF-Export.

- Ausgabe: druckfertiges Bild (PNG + optional PDF), Default **A4 quer, 150 dpi**.
- Abdeckung: Annecy (Westen) bis Schladming (Osten), inkl. Tolmin; Default-BBox
  `5.8, 44.5, 14.4, 48.6` (`W,S,E,N`), Nord/Süd für das Seitenverhältnis aufgefüllt.
- Kein Label/Text/Attribution auf dem Poster (privat/nicht-kommerziell); Quellenangaben nur in `README.md`.

## 2. Grundsatzentscheidungen

| Thema | Entscheidung |
|---|---|
| Architektur | **Hybrid**: statisches Web-Tool (`/web`, Leaflet, GitHub-Pages-fähig) für Ausschnitt/Optionen + lokaler Python-Renderer (`/src`) für garantierte Druckqualität |
| Spurdaten | kk7 **Raster-Tiles** `skyways_all_all` (TMS, nativ max. z13), **kein** IGC-Rohdaten-Export, keine Thermik |
| Terrain | AWS **Terrarium DEM** (XYZ), Hillshade/Relief lokal berechnet, dunkle Palette, ohne Beschriftung |
| Heatmap | Dichte über **Farbe**, nicht über aufgeblähte Deckkraft → einzelne Spuren bleiben dünn/scharf wie bei kk7, häufig geflogene Zonen werden „heißer“ |
| Rauschfilter | Pixel unter Dichteschwellwert werden transparent (da nur Raster vorliegen, keine einzelnen Track-Objekte) |
| Formate | **A4 (Default)**, A1, A2, A3, Custom; **kein A0** (viel zu groß) |
| DPI | **150 (Default)**, 200, 300 |
| Attribution | Nicht auf dem Poster; dokumentiert in `README.md` |

## 3. Datenquellen & Lizenz

- **Flugspuren:** `https://thermal.kk7.ch/tiles/skyways_all_all/{z}/{x}/{y}.png?src=kk7trackmap`
  (TMS: `y` muss invertiert werden: `tmsY = 2^z - 1 - xyzY`).
  kk7 / Paragliding Thermal Maps by M. von Känel, **CC BY-NC-SA 4.0** (nicht-kommerziell).
- **Höhendaten:** `https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png`
  (AWS Terrain Tiles, SRTM/ETOPO1 u. a.). Terrarium-Dekodierung:
  `elevation = R*256 + G + B/256 - 32768`.
- **Nur im Live-Browser (Vorschau):** CARTO `dark_nolabels` mit 35 % Deckkraft als Untergrund
  (`https://{s}.basemaps.cartocdn.com/dark_nolabels/{z}/{x}/{y}{r}.png`); nicht im Export.
- Projekt ist **privat / nicht-kommerziell**; jede Weiterverbreitung abgeleiteter Karten muss die
  kk7-Lizenz beachten.

## 4. Aktuelle Defaults (Stand v9)

| Einstellung | Wert |
|---|---|
| Format / Orientierung / DPI | **A4 quer / 150 dpi** → 1754 × 1240 px (zusätzlich 16:9 / 21:9 Wallpaper, quer/hoch) |
| Palette | **A „Alpenglühen“** (tiefes Rot → Rot-Orange → Orange → Weiß; vormals Amber) |
| Track-Intensität | **100 %** (Schieberegler 40–180 %) |
| Schwache Spuren ausblenden (`minDensity`) | **10 %** (Schieberegler 0–40 %, `0.10` in Config/CLI) |
| Ausschnitt (Web) | Zentrum `[46.55, 9.9]`, Zoom 8, Druckrahmen = Exportausschnitt |
| BBox (Python-Default) | `5.8,44.5,14.4,48.6` (W,S,E,N) |
| Terrain / Tracks / Rahmen | alle an |

**Paletten (wählbar, identisch in Web + Python):**
- **A „Alpenglühen“ (Default, vormals Amber):** `#6e140a` → `#b4280a` → `#eb5510` → `#ff8c1a` → `#ffbe46` → `#fffaf5`
  (selten = tiefes Rot/Rot-Orange, häufig = sattes Orange, Maximum = Weiß).
- **B „Gletscher“ (umgedreht):** `#f5faff` → `#aad7ff` → `#5aaaff` → `#286ed2` → `#143c8c` → `#081c46`
  (wenig = Weiß/Eisblau, mehr = sattes Blau, Maximum = tiefes Blau).
- **D „Aurora“ (umgedreht):** `#e9fff8` → `#86eadf` → `#5fb7f0` → `#8a7cec` → `#d14bd2` → `#c21896` → `#5a0a46`
  (wenig = Mint/Weiß, mehr = Blau/Violett, Maximum = dunkles Magenta).
- **E „Original (kk7)“:** `#05105e` → `#0018eb` → `#0fadf6` → `#41efc8` → `#6efd97` → `#f6d70c` → `#ff6101` → `#e01400`
  (die kk7-Originalskala: wenig = tiefes Blau, dann Grün/Gelb/Orange, Maximum = Rot).
- `C` wird als Alias für `A` akzeptiert (alte Configs/CLI).

**Statischer Tile-Mirror:**
- `web/tiles/skyways_all_all/{z}/{x}/{tmsY}.png` enthält z6–z11 für die Default-Alpen-BBox
  (`5.8,44.5,14.4,48.6`; 2381 Dateien, ~193 MB; `src/fetch_kk7_tiles.py` zum Aktualisieren).
- Lade-Reihenfolge Web + Python: **lokaler Mirror → direkt kk7 → weserv-Proxy**.
- Grund: `thermal.kk7.ch` blockt Browser-Anfragen von `dudeasduck.github.io` (403/CORS);
  der Mirror macht GitHub Pages unabhängig davon.

**Recolor-Logik (Web `kk7Density`/`recolorImageData` ≡ Python `kk7_density`/`recolor_tracks`):**
- **Dichtequelle ist das kk7-Original-Farbschema selbst** (eindimensional, monoton in RGBA):
  - `alpha < 250`: `d = 0.5 * alpha/255` (schwache Spuren → tiefes Blau).
  - `alpha >= 250`: Farbtonskala `240° (Blau) → Cyan → Grün → Gelb → Orange → 0° (Rot)`,
    `d = 0.5 + 0.5 * clamp((240 - hue)/240, 0, 1)`.
  - `d = 0` = wenige Flüge, `d = 1` = Maximum (kk7-Rot). Einziger Stellknopf: `KK7_SPLIT = 0.5`.
- `t = clamp(d * intensity, 0, 1)` → `paletteColor(stops, t)`; Pixel mit `d < minDensity`
  werden transparent (Default 10 % = kk7-Dichte, entfernt nur schwächste Streuspuren).
- Ausgabe-Alpha = `alpha * (0.80 + 0.28*t)` (nah am Original → scharfe Linien, kein Glow).
- **Vorschau:** Whole-Viewport-Canvas aus einem Offscreen-Stitch, **einmal** recolort →
  kein Aufblitzen des kk7-Originalthemas beim Palettenwechsel, keine Kachelnähte.
- **Export (Web + Python):** gleiche reine Pixel-Transformation über das gesamte Gestitchte →
  Vorschau ≙ Web-Export ≙ Python-Renderer, volles Spektrum, Weiß nur bei echten kk7-Maxima.

## 5. Projektstruktur

```
C:\repos\kk7 map\
  web\
    index.html        # UI (Format/DPI/Palette A/B/D/E/Filter/Export), Defaults A4+150, Cache-Buster ?v=9
    style.css         # Dark-UI, Rahmen, Paletten-Swatches, Versionslabel
    app.js            # Leaflet-Karte, Hillshade, Track-Recolor, Druckrahmen, PNG/PDF-Export, Config-Export
    tiles/skyways_all_all/  # statischer kk7-Tile-Mirror (z6–z11, Default-BBox)
  src\
    __init__.py
    build_poster.py   # CLI + Pipeline: BBox/Aspect/Auto-Zoom, Terrain, Tracks, Compositing, PNG/PDF/Preview/Config
    tiles.py          # Tile-Mathematik, kk7-TMS + Terrarium-URLs, Cache, Fetcher
    terrain.py        # DEM-Dekodierung, Hillshade, dunkle Terrain-Palette, m/px
    tracks.py         # Paletten A/B/D/E, kk7_density, recolor_tracks, composite_over, fetch_skyways_mask
    fetch_kk7_tiles.py # lädt den statischen Tile-Mirror nach web/tiles/
  serve-nocache.py    # lokaler No-Cache-Dev-Server für web/ auf Port 8000
  start-web.cmd       # 1-Klick-Start Web-Tool (Python finden, Server starten, Browser öffnen)
  render-poster.cmd   # 1-Klick-Start Python-Renderer (venv + pip + python -m src.build_poster %*)
  render-config.example.json  # Beispiel-Config (A4, 150 dpi, A, min_density 0.10, zoom 10)
  requirements.txt    # pillow>=10, numpy>=1.24, requests>=2.31
  README.md           # Bedienung, CLI-Optionen, Struktur, Attribution/Lizenz
  KONTEXT.md          # diese Datei
  .gitignore          # .venv, out/, cache/, __pycache__ ...
  .github/workflows/pages.yml  # GitHub Pages Deploy aus /web bei Push auf main
```

Repo: `https://github.com/DudeAsDuck/kk7trackmap.git`

## 6. Bedienung

### Web-Tool
- **1-Klick:** `start-web.cmd` → startet `serve-nocache.py` und öffnet `http://localhost:8000`.
- Alternativ manuell: `py -3 serve-nocache.py` oder `python -m http.server 8000 --directory web`.
- Karte verschieben/zoomen → Druckrahmen zeigt exakt den Exportausschnitt.
- Optionen wählen → **Export PNG** oder **Export PDF**, oder **Render-Config kopieren** (JSON für den Python-Renderer).
- Panel zeigt `Glowtracks` und `v10 · Default A4 / 150 dpi`, Rahmen-Label und Pixelgröße.
- Einstellungen-Leiste über `✕` ausblendbar (ganze Karte sichtbar), `⚙ Einstellungen` blendet sie wieder ein;
  Checkboxen + beide Regler stecken per Default eingeklappt unter **„Weitere Einstellungen”**,
  dort auch der Button **„Standard-Einstellungen”** (A4 / 150 dpi / A).
- **State-Persistenz (Chrome-Fix):** Alle Einstellungen + Panel-/Reiter-Zustand liegen in `uiState`
  und `localStorage` (`glowtracks_ui_v10`). Beim Aus-/Einblenden und beim Start werden die DOM-Werte
  explizit per `.value` wiederhergestellt; `#panel` wird per `opacity/visibility/transform` statt
  `display:none` versteckt, damit Chrome die nativen `<select>`-Widgets nicht zurücksetzt.

### Python-Renderer (garantierte Druckqualität)
```bat
render-poster.cmd
render-poster.cmd --format A1 --dpi 300 --palette A --pdf
render-poster.cmd --config render-config.json
```
```bash
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements.txt
python -m src.build_poster
```
Ausgabe nach `out/`: `glowtracks_alps.png`, `glowtracks_alps_preview.jpg`, optional `.pdf` (`--pdf`)
und `glowtracks_alps_config.json` (aufgelöste Config).

Hinweis: `render-config.example.json` enthält `"zoom": 10` (fixer Track-Zoom). Ohne `zoom` in der
Config wählt `build_poster.py` automatisch den niedrigsten ausreichenden Zoom (`auto_zoom`, bis max. z13).

## 7. Technische Details / Umsetzung

- **Export-Zoom** wird aus der **Zielpixelbreite** gewählt (nicht aus dem aktuellen Karten-Zoom),
  um Hochskalierung/Unschärfe zu vermeiden: Browser bis z12 für Tracks, z10 für Terrain;
  Python bis z13 für Tracks, `z_dem = min(z_tracks, 12)`.
- **Nahtloses Terrain:** Im Web-Export werden alle DEM-Kacheln zu einem Canvas gestitcht, mit
  Meereshöhe (`rgb(128,0,0)` = 0 m) vorgefüllt (keine Nodata-Klippen an fehlenden Kacheln),
  und die Hillshade wird **einmal** über den gesamten Stitch berechnet, dann zugeschnitten/skaliert.
- **Browser-Guard:** ab 16 MP (`outW*outH > 16_000_000`) erscheint eine Rückfrage.
- **PDF:** im Browser ein minimaler eingebetteter JPEG-PDF-Builder (`buildSimplePdf`, ohne Dependencies);
  im Python-Renderer Pillow-PDF mit DPI-Metadaten.
- **Cache:** `serve-nocache.py` sendet `Cache-Control: no-store, no-cache, must-revalidate, max-age=0`
  sowie `Pragma/Expires`; zus?tzlich `style.css?v=10` und `app.js?v=10` in `index.html`.

## 8. Bekannte Grenzen & Troubleshooting

- **kk7 liefert nur Raster:** Die Schärfe ist auf die native Tile-Auflösung (max. z13) begrenzt;
  „einzelne Tracks“ können nicht als Objekte entfernt werden, sondern nur über die Pixel-Dichte
  (`minDensity`). Bei Bedarf Regler auf 15–20 % stellen.
- **Browser-Speicher:** Sehr große Exporte (z. B. A1/A2 bei 300 dpi oder stark gezoomte Ausschnitte)
  können im Browser an Speichergrenzen stoßen → dann den lokalen Python-Renderer mit kopierter Config nutzen.
- **GitHub Pages:** deployt nur bei Push auf `main`; solange nicht gepusht wurde, zeigt die
  Pages-URL den alten Stand (lokal immer `start-web.cmd` nutzen).
- **Veraltete Version im Browser:** Früher kam es bei `http://localhost:8000/` zu gecachtem
  `index.html`/`app.js` (unter `/?v=2` sah es anders aus). Behoben durch No-Cache-Server + `?v=10`.
- **Harmloser Konsolenfehler:** `favicon.ico` 404 (keine Favicon-Datei vorhanden) – ohne Auswirkung.
- **Repo:** `C:\repos\kk7_print` (Git, Push auf `main` → GitHub Pages); `C:\repos\kk7 map` ist eine lokale Arbeitskopie ohne Git.

## 9. Chronik (was schon entschieden / behoben wurde)

1. Projekt aufgebaut: Web-Tool + Python-Renderer, kk7 TMS + Terrarium DEM, A1/A2/A3/A4/Custom,
   Paletten A/B (A Alpenglühen als Default, dynamische Heatmap), lokaler kk7-Tile-Mirror, keine Attribution im Bild.
2. Terrain-Übergänge im Web-Export: DEM-Stitch + Meereshöhe-Füllwert, Hillshade in einem Pass.
3. Farbthema C auf Rot/Rot-Orange → Orange → Weiß umgestellt (A/B als Heatmap erhalten);
   Schärfe durch farbgetriebene Heatmap statt Glow/Alpha-Boost; Compositing weniger additiv.
4. **A0 explizit ausgeschlossen**, **A4 ergänzt** (Web + `FORMATS_MM` + README).
5. **Default auf A4 quer + 150 dpi** gestellt (Web, Python, Beispiel-Config, README, CMD-Hinweis).
6. **„Schwache Spuren ausblenden“** eingeführt (`minDensity`, Default 10 %, Web-Regler 0–40 %,
   Python `--min-density`), konsistent in Preview, Web-Export und Python-Renderer.
7. **Bugfix v3:** `A4` fehlte in `FORMATS` in `web\app.js` → `TypeError` beim Start/Export
   (Export funktionierte nicht mehr). Ergänzt, Format-Fallback + Fehleranzeige im Export,
   alte A1/300-Texte entfernt, `?v=8`-Cache-Buster und `serve-nocache.py` eingeführt.
8. **Verifikation v3:** `py_compile` aller `.py`-Dateien ok; im Browser A4/150-D defaults,
   PNG-Export (`1754×1240px`) und PDF-Export (`297×210 mm`) erfolgreich, keine JS-Fehler.
9. **v4:** Amber → **A „Alpenglühen“** (Default), **B „Gletscher“**, altes Alpenglühen entfernt;
   `C` bleibt Alias für `A`.
10. **v5:** kk7 blockt CORS für `github.io` → statischer Tile-Mirror (z6–z11, Default-BBox),
   lokale-first Lade-Reihenfolge; dynamische lokale Heatmap (Dichtefeld + p95) gegen Weißlauf.
11. **v6:** Palette **D „Aurora“** ergänzt; Vorschau zunächst tile-global gegen Kachelnähte.
12. **v7:** Heatmap-Parameter entzerrt (`norm/offset/gamma`), volles Farbspektrum; Vorschau als
   Whole-Viewport-Canvas mit identischer dynamischer Heatmap wie Export (Preview ≙ Export, keine Nähte).
13. **v8:** Dichtequelle ist kk7s Original-Farbschema (Alpha + Farbton Blau→Grün→Gelb→Orange→Rot)
   → `kk7Density`/`kk7_density` identisch in Web + Python, volles Spektrum, kein Weißlauf; Palette
   **E „Original (kk7)”** ergänzt; Offscreen-Stitch verhindert das Aufblitzen der Originalfarben.
14. **v9:** Formate **16:9 Wallpaper** / **21:9 Ultrawide** (quer/hoch, Web + Python);
    Paletten **B Gletscher** und **D Aurora** umgedreht (wenig = hell, viele = dunkel/blau bzw.
    Magenta; A und E unverändert); ein-/ausblendbare Einstellungen-Leiste + Standard-eingeklappte
    „Weitere Einstellungen” (Checkboxen + Regler); Cache-Buster `?v=9`.
15. **v10:** Produktname **Glowtracks** (UI, Exportdateien, Docs, CMDs, User-Agent; Repo/Pages-URL
    und `?src=kk7trackmap` bleiben stabil); Chrome-Fix für Einstellungs-Verlust beim Schließen des
    Panels: `uiState` + `localStorage`, explizites Wiederherstellen der DOM-Werte, Panel-Hide ohne
    `display:none`, Button **?Standard-Einstellungen?**; Cache-Buster `?v=10`.
