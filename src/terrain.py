"""Terrain (DEM) fetch and hillshade rendering for a dark basemap."""

from __future__ import annotations

import io
import math
from typing import Tuple

import numpy as np
from PIL import Image

from .tiles import TileFetcher, bbox_to_pixel_bounds, ensure_cache_dir, terrarium_url


def decode_terrarium(rgb: np.ndarray) -> np.ndarray:
    """Terrarium encoding: elevation = (R*256 + G + B/256) - 32768"""
    r = rgb[..., 0].astype(np.float32)
    g = rgb[..., 1].astype(np.float32)
    b = rgb[..., 2].astype(np.float32)
    return (r * 256.0 + g + b / 256.0) - 32768.0


def fetch_dem(bbox: Tuple[float, float, float, float], zoom: int, fetcher: TileFetcher) -> tuple[np.ndarray, Tuple[float, float, float, float]]:
    """Return (elevation array, pixel_bounds) covering bbox at zoom."""
    x0, y0, x1, y1 = bbox_to_pixel_bounds(bbox, zoom)
    tx0 = int(math.floor(x0 / 256))
    tx1 = int(math.floor((x1 - 1) / 256))
    ty0 = int(math.floor(y0 / 256))
    ty1 = int(math.floor((y1 - 1) / 256))
    tiles_x = tx1 - tx0 + 1
    tiles_y = ty1 - ty0 + 1
    dem = np.zeros((tiles_y * 256, tiles_x * 256), dtype=np.float32)
    cache_dir = ensure_cache_dir("terrarium", str(zoom))

    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            # Terrarium uses XYZ (y from top)
            url = terrarium_url(tx, ty, zoom)
            cache_path = cache_dir / f"{tx}_{ty}.png"
            data = fetcher.fetch(url, cache_path)
            if data is None:
                continue
            img = Image.open(io.BytesIO(data)).convert("RGB")
            arr = np.asarray(img, dtype=np.float32)
            elev = decode_terrarium(arr)
            oy = (ty - ty0) * 256
            ox = (tx - tx0) * 256
            dem[oy : oy + 256, ox : ox + 256] = elev

    # crop to exact pixel bounds
    ix0 = int(math.floor(x0 - tx0 * 256))
    iy0 = int(math.floor(y0 - ty0 * 256))
    ix1 = ix0 + int(math.ceil(x1 - x0))
    iy1 = iy0 + int(math.ceil(y1 - y0))
    ix0 = max(0, ix0); iy0 = max(0, iy0)
    ix1 = min(dem.shape[1], ix1); iy1 = min(dem.shape[0], iy1)
    dem = dem[iy0:iy1, ix0:ix1]
    return dem, (x0, y0, x1, y1)


def hillshade(dem: np.ndarray, pixel_size_m: float, azimuth_deg: float = 315.0, altitude_deg: float = 45.0, z_factor: float = 1.3) -> np.ndarray:
    """Return hillshade as float32 0..1."""
    # gradient
    gy, gx = np.gradient(dem, pixel_size_m, pixel_size_m)
    slope = np.arctan(z_factor * np.hypot(gx, gy))
    aspect = np.arctan2(-gx, gy)  # aspect facing direction
    az = math.radians(azimuth_deg)
    alt = math.radians(altitude_deg)
    hs = np.sin(alt) * np.cos(slope) + np.cos(alt) * np.sin(slope) * np.cos(az - aspect)
    hs = np.clip(hs, 0.0, 1.0)
    return hs.astype(np.float32)


def meters_per_pixel(lat: float, zoom: int) -> float:
    return 156543.03392 * math.cos(math.radians(lat)) / (2**zoom)


def render_dark_terrain(dem: np.ndarray, hill: np.ndarray) -> np.ndarray:
    """Return RGBA uint8 image: dark hypsometric tint + hillshade."""
    h, w = dem.shape
    # normalize elevation for color ramp (focus on alpine range)
    elev = dem.copy()
    # sea/valley floor clamp
    e_min, e_max = -200.0, 4200.0
    t = np.clip((elev - e_min) / (e_max - e_min), 0.0, 1.0)

    # dark palette stops (low -> high): deep valley, forest/low, rock, high rock, snow
    stops_t = np.array([0.0, 0.18, 0.35, 0.55, 0.75, 1.0], dtype=np.float32)
    stops_c = np.array([
        [18, 24, 28],    # deep valley
        [28, 38, 40],    # low
        [52, 54, 56],    # mid mountain
        [88, 86, 84],    # high rock
        [130, 130, 132], # high
        [200, 205, 212], # snow tops
    ], dtype=np.float32)

    # interpolate
    r = np.interp(t, stops_t, stops_c[:, 0])
    g = np.interp(t, stops_t, stops_c[:, 1])
    b = np.interp(t, stops_t, stops_c[:, 2])
    base = np.stack([r, g, b], axis=-1) / 255.0

    # hillshade shading: combine ambient + directional
    ambient = 0.55
    shade = ambient + (1.0 - ambient) * hill
    # soften very dark valleys a touch
    shade = np.clip(shade, 0.0, 1.0)
    lit = base * shade[..., None]

    # subtle cool tint in shadows
    shadow = (1.0 - hill)[..., None]
    lit[..., 2] = np.clip(lit[..., 2] + 0.03 * shadow[..., 0], 0, 1)

    out = np.clip(lit * 255.0, 0, 255).astype(np.uint8)
    alpha = np.full((h, w, 1), 255, dtype=np.uint8)
    return np.concatenate([out, alpha], axis=-1)
