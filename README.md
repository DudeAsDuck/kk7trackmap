# Glowtracks — Alps Flight Track Poster

Dark-mode poster map of the Alps showing paragliding flight tracks, based on [kk7 thermal.kk7.ch](https://thermal.kk7.ch/) skyways data. 

**Hybrid project:** an interactive web tool to pick your map excerpt, plus a local Python renderer for guaranteed print-quality export.

> 📄 Vollständiger Projekt-Kontext (Entscheidungen, Defaults, Datenquellen, Troubleshooting): **[KONTEXT.md](KONTEXT.md)**

![preview](out/poster_alps_preview.jpg)

## Features

- **Interactive web map** (`/web`) — pan/zoom the Alps like the real map, pick your excerpt, choose format and palette, export as **PNG** or **PDF**.
- **Dark terrain basemap** — hillshade/shaded relief (no labels) so mountain structure stays readable.
- **Flight tracks** — kk7 `skyways_all_all` tracks, recolored for dark background.
- **Palettes** (switchable): **A "Alpenglühen"** (deep red/orange → white heatmap, default; formerly Amber), **B "Gletscher"** (white/ice blue → deep blue, inverted), **D "Aurora"** (light mint/white → violet → dark magenta, inverted), **E "Original (kk7)"** (deep blue → green → yellow → orange → red).
  All palettes recolor kk7's own density encoding (blue → green → yellow → orange → red), so web preview, web export and Python renderer match and use the full spectrum.
- **Print / wallpaper formats**: A4 (default), A1, A2, A3, **16:9 Wallpaper**, **21:9 Ultrawide**, Custom — portrait or landscape — selectable DPI (150/200/300).
- **UI**: collapsible settings bar to see the full map; checkboxes and sliders tucked into a **"Weitere Einstellungen"** section (closed by default). Settings persist across panel toggles and reloads (localStorage); **"Standard-Einstellungen"** resets them.
- **Local high-res renderer** (`/src`) — deterministic, guaranteed A1 @ 300 dpi output.

## Quick start (web tool)

Run `start-web.cmd` (Windows) — starts a local no-cache server (`serve-nocache.py`) and opens `http://localhost:8000`. Or serve `web/` yourself / use GitHub Pages.

1. Pan/zoom to your desired excerpt (default: Alps, Annecy–Schladming incl. Tolmin).
2. Pick format (A4 default; A1/A2/A3, 16:9 Wallpaper, 21:9 Ultrawide, Custom), orientation, DPI (150 default) and palette. Checkboxes and sliders live under **"Weitere Einstellungen"**; the settings bar can be hidden to view the full map.
3. Click **Export PNG** or **Export PDF**.
4. For very large prints (A1 @ 300 dpi) you can also copy the render config and use the local renderer.

> Note: Large exports (A1 @ 300 dpi = 9933×7016 px) are memory-intensive in the browser. If the browser export fails, use the local Python renderer below.

## Local renderer (guaranteed print quality)

Requires Python 3.10+.

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt

# Render default (A4 landscape, 150 dpi, palette A Alpenglühen, default Alps bbox)
python -m src.build_poster

# Custom example
python -m src.build_poster --format A4 --orientation landscape --dpi 150 --palette A --out out/my_poster.png

# Use a config exported from the web tool
python -m src.build_poster --config render-config.json
```

Output goes to `out/` (PNG + preview JPG; PDF optional via `--pdf`).

### CLI options

| Option | Default | Description |
|---|---|---|
| `--bbox` | `5.8,44.5,14.4,48.6` | `W,S,E,N` (lon/lat) |
| `--format` | `A4` | `A4` (default), `A1`, `A2`, `A3`, `16x9`, `21x9`, or `custom` |
| `--width-mm` / `--height-mm` | per format | Custom size (mm) |
| `--orientation` | `landscape` | `landscape` or `portrait` |
| `--dpi` | `150` | Output DPI |
| `--palette` | `A` | `A` (Alpenglühen, default), `B` (Gletscher), `D` (Aurora), `E` (Original/kk7); `C` accepted as alias for `A` |
| `--zoom` | auto | Force tile zoom (kk7 max native 13) |
| `--config` | — | JSON config from web tool |
| `--min-density` | `0.10` | Drop weak stray track pixels below this density (0..1) |

### Refresh mirrored kk7 tiles

```bash
python -m src.fetch_kk7_tiles --bbox 5.8,44.5,14.4,48.6 --min-zoom 6 --max-zoom 11
```
| `--out` | `out/glowtracks_alps.png` | Output path |
| `--pdf` | off | Also write a PDF |

## Project structure

```
Glowtracks/  (repo: kk7trackmap)
  web/                  # static web tool (GitHub Pages)
    index.html
    style.css
    app.js
    tiles/skyways_all_all/  # mirrored kk7 tiles for z6–z11 (default Alps bbox)
  src/                  # local Python renderer
    build_poster.py
    tiles.py
    terrain.py
    tracks.py
    fetch_kk7_tiles.py  # refresh the static tile mirror
  serve-nocache.py      # local dev server (no browser caching)
  start-web.cmd         # one-click launcher for the web tool
  render-poster.cmd     # one-click launcher for the Python renderer
  out/                  # rendered exports (gitignored)
  cache/                # tile cache (gitignored)
  requirements.txt
  README.md
  KONTEXT.md            # full project context / handover
```

## Data sources & attribution

- **Flight tracks:** [thermal.kk7.ch](https://thermal.kk7.ch/) skyways tiles (`skyways_all_all`). 
  kk7 / Paragliding Thermal Maps by M. von Känel, licensed [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) (non-commercial). 
  This project uses the tiles as a basemap/overlay source with `?src=kk7trackmap` and is a non-commercial, derived work.
- **Terrain / elevation:** AWS Terrain Tiles (Terrarium), elevation data derived from SRTM/ETOPO1 and other open sources (see [elevation-tiles-prod](https://registry.opendata.aws/terrain-tiles/)). Hillshade computed locally.

> This is a private/non-commercial project. The poster itself intentionally carries no attribution text; source attribution is documented here.

## License

Code in this repository is provided for personal/non-commercial use. 
Track data is derived from kk7 (CC BY-NC-SA 4.0, non-commercial) — any redistribution of derived maps must respect that license.


