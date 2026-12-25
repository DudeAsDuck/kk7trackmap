"""Tile math, download, and on-disk cache for WebMercator XYZ/TMS tiles."""

from __future__ import annotations

import math
import time
from pathlib import Path
from typing import Tuple

import requests

CACHE_DIR = Path(__file__).resolve().parent.parent / "cache"
USER_AGENT = "kk7trackmap/1.0 (+https://github.com/DudeAsDuck/kk7trackmap)"
SRC_PARAM = "kk7trackmap"


def lonlat_to_pixel(lon: float, lat: float, zoom: int) -> Tuple[float, float]:
    lat = max(min(lat, 85.05112878), -85.05112878)
    n = 2**zoom * 256
    x = (lon + 180.0) / 360.0 * n
    lat_r = math.radians(lat)
    y = (1.0 - math.log(math.tan(lat_r) + 1.0 / math.cos(lat_r)) / math.pi) / 2.0 * n
    return x, y


def pixel_to_lonlat(x: float, y: float, zoom: int) -> Tuple[float, float]:
    n = 2**zoom * 256
    lon = x / n * 360.0 - 180.0
    lat = math.degrees(math.atan(math.sinh(math.pi * (1.0 - 2.0 * y / n))))
    return lon, lat


def bbox_to_pixel_bounds(bbox: Tuple[float, float, float, float], zoom: int) -> Tuple[float, float, float, float]:
    """bbox = (W,S,E,N) -> (x_min, y_min, x_max, y_max) in pixel coords."""
    w, s, e, n = bbox
    x0, y_north = lonlat_to_pixel(w, n, zoom)
    x1, y_south = lonlat_to_pixel(e, s, zoom)
    return x0, y_north, x1, y_south


def tile_range_for_bbox(bbox: Tuple[float, float, float, float], zoom: int) -> Tuple[int, int, int, int]:
    x0, y0, x1, y1 = bbox_to_pixel_bounds(bbox, zoom)
    tx0 = int(math.floor(x0 / 256))
    tx1 = int(math.floor((x1 - 1) / 256))
    ty0 = int(math.floor(y0 / 256))
    ty1 = int(math.floor((y1 - 1) / 256))
    return tx0, ty0, tx1, ty1


def ensure_cache_dir(*parts: str) -> Path:
    p = CACHE_DIR.joinpath(*parts)
    p.mkdir(parents=True, exist_ok=True)
    return p


class TileFetcher:
    def __init__(self, min_interval: float = 0.35, timeout: int = 30):
        self.min_interval = min_interval
        self.timeout = timeout
        self._last = 0.0
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT})

    def _throttle(self) -> None:
        dt = time.time() - self._last
        if dt < self.min_interval:
            time.sleep(self.min_interval - dt)
        self._last = time.time()

    def fetch(self, url: str, cache_path: Path, retries: int = 3) -> bytes | None:
        if cache_path.exists() and cache_path.stat().st_size > 0:
            return cache_path.read_bytes()
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        for attempt in range(retries):
            try:
                self._throttle()
                r = self.session.get(url, timeout=self.timeout)
                if r.status_code == 200 and r.content:
                    cache_path.write_bytes(r.content)
                    return r.content
                if r.status_code in (404, 204):
                    return None
            except Exception:
                if attempt == retries - 1:
                    return None
                time.sleep(1 + attempt)
        return None


def skyways_url(x: int, y: int, z: int, tms: bool = True) -> str:
    # kk7 uses TMS (y origin bottom-left). Leaflet with tms:true handles it;
    # for direct XYZ->TMS conversion: tms_y = (2^z - 1) - y
    yy = ((2**z - 1) - y) if not tms else y
    # kk7 tiles are addressed as /tiles/skyways_all_all/{z}/{x}/{y}.png (TMS y)
    return f"https://thermal.kk7.ch/tiles/skyways_all_all/{z}/{x}/{yy}.png?src={SRC_PARAM}"


def skyways_url_xyz(x: int, y_xyz: int, z: int) -> str:
    # convert XYZ (slippy, y=0 at top) to TMS y
    tms_y = (2**z - 1) - y_xyz
    return f"https://thermal.kk7.ch/tiles/skyways_all_all/{z}/{x}/{tms_y}.png?src={SRC_PARAM}"


def terrarium_url(x: int, y_xyz: int, z: int) -> str:
    # AWS terrain tiles (Terrarium), XYZ scheme
    return f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y_xyz}.png"
