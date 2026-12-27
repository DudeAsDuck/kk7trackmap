"""Download kk7 skyways tiles into web/tiles/ for static hosting (GitHub Pages).

Usage:
  python -m src.fetch_kk7_tiles --bbox 5.8,44.5,14.4,48.6 --min-zoom 6 --max-zoom 11
"""
from __future__ import annotations

import argparse
import math
import time
import urllib.request
from pathlib import Path


def parse_bbox(s: str):
    parts = [float(x.strip()) for x in s.split(",")]
    if len(parts) != 4:
        raise argparse.ArgumentTypeError("bbox must be W,S,E,N")
    return parts[0], parts[1], parts[2], parts[3]


def lonlat_to_tile(lon: float, lat: float, zoom: int):
    lat_rad = math.radians(lat)
    n = 2 ** zoom
    x = int((lon + 180.0) / 360.0 * n)
    y = int((1.0 - math.log(math.tan(lat_rad) + 1.0 / math.cos(lat_rad)) / math.pi) / 2.0 * n)
    return x, y


def skyways_url_xyz(x: int, y: int, z: int) -> str:
    tms_y = (2 ** z - 1) - y
    return f"https://thermal.kk7.ch/tiles/skyways_all_all/{z}/{x}/{tms_y}.png?src=kk7trackmap"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--bbox", type=parse_bbox, default=parse_bbox("5.8,44.5,14.4,48.6"))
    p.add_argument("--min-zoom", type=int, default=6)
    p.add_argument("--max-zoom", type=int, default=11)
    p.add_argument("--out", default="web/tiles/skyways_all_all")
    p.add_argument("--delay", type=float, default=0.05, help="seconds between requests")
    p.add_argument("--limit", type=int, default=0, help="max tiles (0=all)")
    args = p.parse_args()

    w, s, e, n = args.bbox
    out = Path(args.out)
    headers = {
        "User-Agent": "kk7trackmap-tile-mirror/1.0 (+https://github.com/DudeAsDuck/kk7trackmap; contact: christoph.ross@gmx.net)",
        "Accept": "image/png,image/*;q=0.8,*/*;q=0.5",
    }

    total = 0
    downloaded = 0
    skipped = 0
    failed = 0
    for z in range(args.min_zoom, args.max_zoom + 1):
        x0, y0 = lonlat_to_tile(w, n, z)
        x1, y1 = lonlat_to_tile(e, s, z)
        for x in range(min(x0, x1), max(x0, x1) + 1):
            for y in range(min(y0, y1), max(y0, y1) + 1):
                tms_y = (2 ** z - 1) - y
                dest = out / str(z) / str(x) / f"{tms_y}.png"
                total += 1
                if dest.exists() and dest.stat().st_size > 0:
                    skipped += 1
                    continue
                if args.limit and (downloaded + failed) >= args.limit:
                    print(f"limit reached at {downloaded+failed}")
                    print(f"done total={total} downloaded={downloaded} skipped={skipped} failed={failed}")
                    return
                dest.parent.mkdir(parents=True, exist_ok=True)
                url = skyways_url_xyz(x, y, z)
                try:
                    req = urllib.request.Request(url, headers=headers)
                    with urllib.request.urlopen(req, timeout=20) as r:
                        content = r.read()
                    if content:
                        dest.write_bytes(content)
                        downloaded += 1
                    else:
                        failed += 1
                        print(f"FAIL empty z={z} {x}/{y}")
                except Exception as ex:
                    failed += 1
                    print(f"ERR z={z} {x}/{y}: {ex}")
                if (downloaded + failed) % 100 == 0:
                    print(f"progress z={z} downloaded={downloaded} skipped={skipped} failed={failed}")
                time.sleep(args.delay)
        print(f"z{z} done. downloaded={downloaded} skipped={skipped} failed={failed}")
    print(f"done total={total} downloaded={downloaded} skipped={skipped} failed={failed}")


if __name__ == "__main__":
    main()
