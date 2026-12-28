"""Build a high-resolution dark Alps poster with kk7 skyways tracks.

Usage examples:
  python -m src.build_poster
  python -m src.build_poster --format A2 --palette B
  python -m src.build_poster --config render-config.json
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image

from .terrain import fetch_dem, hillshade, meters_per_pixel, render_dark_terrain
from .tiles import TileFetcher, bbox_to_pixel_bounds
from .tracks import composite_over, fetch_skyways_mask, recolor_tracks

FORMATS_MM = {
    "A1": (841.0, 594.0),
    "A2": (594.0, 420.0),
    "A3": (420.0, 297.0),
    "A4": (297.0, 210.0),
    "16X9": (480.0, 270.0),
    "21X9": (420.0, 180.0),
}

# Default: Annecy (west) to Schladming (east), incl. Tolmin. North/south padded to fit A1 landscape.
DEFAULT_BBOX = (5.8, 44.5, 14.4, 48.6)  # W,S,E,N


def parse_bbox(s: str) -> tuple[float, float, float, float]:
    parts = [float(p.strip()) for p in s.split(",")]
    if len(parts) != 4:
        raise argparse.ArgumentTypeError("bbox must be W,S,E,N")
    return parts[0], parts[1], parts[2], parts[3]


def resolve_size(fmt: str, orientation: str, width_mm: float | None, height_mm: float | None) -> tuple[float, float]:
    fmt_u = fmt.upper()
    if fmt_u == "CUSTOM":
        if not width_mm or not height_mm:
            raise ValueError("custom format requires --width-mm and --height-mm")
        wmm, hmm = float(width_mm), float(height_mm)
    else:
        if fmt_u not in FORMATS_MM:
            raise ValueError(f"unknown format: {fmt}")
        wmm, hmm = FORMATS_MM[fmt_u]
    if orientation.lower() == "portrait":
        if wmm > hmm:
            wmm, hmm = hmm, wmm
    else:
        if wmm < hmm:
            wmm, hmm = hmm, wmm
    return wmm, hmm


def fit_bbox_to_aspect(bbox: tuple[float, float, float, float], aspect_wh: float) -> tuple[float, float, float, float]:
    """Expand bbox (centered) minimally to match target aspect ratio in mercator pixels."""
    w, s, e, n = bbox
    z = 10
    x0, y0, x1, y1 = bbox_to_pixel_bounds(bbox, z)
    pw = x1 - x0
    ph = y1 - y0
    cur = pw / max(1e-9, ph)
    if cur > aspect_wh:
        # too wide -> expand height
        new_ph = pw / aspect_wh
        pad = (new_ph - ph) / 2
        y0 -= pad
        y1 += pad
    else:
        # too tall -> expand width
        new_pw = ph * aspect_wh
        pad = (new_pw - pw) / 2
        x0 -= pad
        x1 += pad
    # convert back
    from .tiles import pixel_to_lonlat

    lon_w, lat_n = pixel_to_lonlat(x0, y0, z)
    lon_e, lat_s = pixel_to_lonlat(x1, y1, z)
    return (lon_w, lat_s, lon_e, lat_n)


def auto_zoom(bbox: tuple[float, float, float, float], target_w_px: int, max_zoom: int = 13) -> int:
    # Choose the lowest zoom that is sharp enough (>= 90% of target). Avoids unnecessary tile count.
    for z in range(6, max_zoom + 1):
        x0, _, x1, _ = bbox_to_pixel_bounds(bbox, z)
        wpx = x1 - x0
        if wpx >= target_w_px * 0.9:
            return z
    return max_zoom


def build(args: argparse.Namespace) -> Path:
    # load config if provided
    cfg = {}
    if args.config:
        cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))

    fmt = cfg.get("format", args.format)
    orientation = cfg.get("orientation", args.orientation)
    dpi = int(cfg.get("dpi", args.dpi))
    palette = str(cfg.get("palette", args.palette)).upper()
    min_density = float(cfg.get("min_density", args.min_density))
    width_mm = cfg.get("width_mm", args.width_mm)
    height_mm = cfg.get("height_mm", args.height_mm)

    if cfg.get("bbox"):
        b = cfg["bbox"]
        bbox = (float(b[0]), float(b[1]), float(b[2]), float(b[3]))
    elif args.bbox:
        bbox = parse_bbox(args.bbox)
    else:
        bbox = DEFAULT_BBOX

    wmm, hmm = resolve_size(fmt, orientation, width_mm, height_mm)
    aspect = wmm / hmm
    bbox = fit_bbox_to_aspect(bbox, aspect)

    target_w = int(round(wmm / 25.4 * dpi))
    target_h = int(round(hmm / 25.4 * dpi))

    if cfg.get("zoom") or args.zoom:
        z_tracks = int(cfg.get("zoom", args.zoom))
    else:
        z_tracks = auto_zoom(bbox, target_w, max_zoom=min(args.max_zoom, 13))
    z_tracks = max(5, min(13, z_tracks))
    z_dem = min(z_tracks, 12)  # terrarium available up to 15; 10-12 is enough and lighter

    print(f"format={fmt} {wmm}x{hmm}mm dpi={dpi} -> {target_w}x{target_h}px")
    print(f"bbox W={bbox[0]:.4f} S={bbox[1]:.4f} E={bbox[2]:.4f} N={bbox[3]:.4f}")
    print(f"zoom tracks={z_tracks} dem={z_dem} palette={palette}")

    fetcher = TileFetcher(min_interval=args.delay)

    # 1) terrain
    print("Fetching DEM / rendering terrain...")
    dem, _dem_bounds = fetch_dem(bbox, z_dem, fetcher)
    if dem.size == 0:
        raise RuntimeError("DEM came back empty")
    lat_center = (bbox[1] + bbox[3]) / 2
    mpp = meters_per_pixel(lat_center, z_dem)
    hs = hillshade(dem, pixel_size_m=mpp, azimuth_deg=315, altitude_deg=45, z_factor=1.25)
    terrain = render_dark_terrain(dem, hs)
    terrain_img = Image.fromarray(terrain, mode="RGBA")

    # 2) tracks
    print("Fetching kk7 skyways tracks...")
    sky, _sky_bounds = fetch_skyways_mask(bbox, z_tracks, fetcher)
    tracks = recolor_tracks(sky, palette=palette, intensity=1.0, min_density=min_density)
    tracks_img = Image.fromarray(tracks, mode="RGBA")

    # 3) align to same pixel size and composite
    print("Compositing...")
    terrain_img = terrain_img.resize((target_w, target_h), Image.LANCZOS)
    tracks_img = tracks_img.resize((target_w, target_h), Image.LANCZOS)

    base = np.asarray(terrain_img, dtype=np.uint8)
    over = np.asarray(tracks_img, dtype=np.uint8)
    comp = composite_over(base, over)
    out_img = Image.fromarray(comp, mode="RGBA").convert("RGB")

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_img.save(out_path, format="PNG", dpi=(dpi, dpi), optimize=False)
    print(f"Wrote {out_path} ({out_img.size[0]}x{out_img.size[1]})")

    # preview
    preview_path = out_path.with_name(out_path.stem + "_preview.jpg")
    preview = out_img.copy()
    preview.thumbnail((2400, 2400), Image.LANCZOS)
    preview.save(preview_path, format="JPEG", quality=88, optimize=True)
    print(f"Wrote {preview_path} ({preview.size[0]}x{preview.size[1]})")

    if args.pdf or cfg.get("pdf"):
        pdf_path = out_path.with_suffix(".pdf")
        # Pillow saves PDF; resolution metadata is in points-per-inch
        out_img.save(pdf_path, format="PDF", resolution=float(dpi))
        print(f"Wrote {pdf_path}")

    # save resolved config next to output
    resolved = {
        "bbox": [bbox[0], bbox[1], bbox[2], bbox[3]],
        "format": fmt.upper(),
        "orientation": orientation,
        "width_mm": wmm,
        "height_mm": hmm,
        "dpi": dpi,
        "min_density": min_density,
        "palette": palette.upper(),
        "zoom_tracks": z_tracks,
        "zoom_dem": z_dem,
    }
    (out_path.with_name(out_path.stem + "_config.json")).write_text(json.dumps(resolved, indent=2), encoding="utf-8")
    print(f"Wrote {out_path.with_name(out_path.stem + '_config.json')}")
    return out_path


def main() -> None:
    p = argparse.ArgumentParser(description="Build a dark Alps poster from kk7 skyways + terrain hillshade")
    p.add_argument("--config", help="JSON config (from web tool)")
    p.add_argument("--bbox", help="W,S,E,N lon/lat")
    p.add_argument("--format", default="A4", choices=["A1", "A2", "A3", "A4", "16x9", "21x9", "16X9", "21X9", "custom"])
    p.add_argument("--orientation", default="landscape", choices=["landscape", "portrait"])
    p.add_argument("--width-mm", type=float)
    p.add_argument("--height-mm", type=float)
    p.add_argument("--dpi", type=int, default=150)
    p.add_argument("--palette", default="A", choices=["A", "B", "C", "D", "E", "a", "b", "c", "d", "e"], help="A=Alpenglühen (default), B=Gletscher, D=Aurora, E=Original (kk7), C=Alias für A")
    p.add_argument("--min-density", type=float, default=0.10, help="drop weak stray track pixels below this density (0..1)")
    p.add_argument("--zoom", type=int, help="force track zoom (default: auto)")
    p.add_argument("--max-zoom", type=int, default=12)
    p.add_argument("--delay", type=float, default=0.35, help="seconds between tile requests")
    p.add_argument("--out", default="out/glowtracks_alps.png")
    p.add_argument("--pdf", action="store_true", help="also write PDF")
    args = p.parse_args()
    build(args)


if __name__ == "__main__":
    main()






