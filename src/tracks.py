"""Load kk7 skyways tiles and recolor for dark background."""

from __future__ import annotations

import io
import math
from typing import Tuple

import numpy as np
from PIL import Image

from .tiles import TileFetcher, bbox_to_pixel_bounds, ensure_cache_dir, skyways_url_xyz


PALETTES = {
    "A": {  # Alpenglühen: deep red/orange -> magenta/white (heatmap)
        "name": "Alpenglühen",
        "stops": [
            (0.00, (90, 30, 20)),
            (0.15, (200, 70, 30)),
            (0.35, (255, 130, 40)),
            (0.65, (255, 80, 140)),
            (1.00, (255, 230, 245)),
        ],
    },
    "B": {  # Gletscher: deep teal -> cyan/lime/white (heatmap)
        "name": "Gletscher",
        "stops": [
            (0.00, (15, 55, 80)),
            (0.18, (40, 170, 230)),
            (0.45, (40, 230, 190)),
            (0.75, (140, 255, 120)),
            (1.00, (235, 255, 245)),
        ],
    },
    "C": {  # Amber heatmap (default): deep red/orange -> orange -> white
        "name": "Amber",
        "stops": [
            (0.00, (110, 20, 10)),
            (0.12, (180, 40, 10)),
            (0.30, (235, 85, 15)),
            (0.55, (255, 140, 25)),
            (0.78, (255, 190, 70)),
            (1.00, (255, 250, 245)),
        ],
    },
}


def _interp_palette(stops: list[tuple[float, tuple[int, int, int]]], t: np.ndarray) -> np.ndarray:
    ts = np.array([s[0] for s in stops], dtype=np.float32)
    cs = np.array([s[1] for s in stops], dtype=np.float32)
    r = np.interp(t, ts, cs[:, 0])
    g = np.interp(t, ts, cs[:, 1])
    b = np.interp(t, ts, cs[:, 2])
    return np.stack([r, g, b], axis=-1)


def fetch_skyways_mask(bbox: Tuple[float, float, float, float], zoom: int, fetcher: TileFetcher) -> tuple[np.ndarray, Tuple[float, float, float, float]]:
    """Return (RGBA uint8 array, pixel_bounds) of raw skyways tiles stitched for bbox."""
    x0, y0, x1, y1 = bbox_to_pixel_bounds(bbox, zoom)
    tx0 = int(math.floor(x0 / 256))
    tx1 = int(math.floor((x1 - 1) / 256))
    ty0 = int(math.floor(y0 / 256))
    ty1 = int(math.floor((y1 - 1) / 256))
    tiles_x = tx1 - tx0 + 1
    tiles_y = ty1 - ty0 + 1
    canvas = np.zeros((tiles_y * 256, tiles_x * 256, 4), dtype=np.uint8)
    cache_dir = ensure_cache_dir("kk7_skyways_all_all", str(zoom))

    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            url = skyways_url_xyz(tx, ty, zoom)
            cache_path = cache_dir / f"{tx}_{ty}.png"
            data = fetcher.fetch(url, cache_path)
            if data is None:
                continue
            img = Image.open(io.BytesIO(data)).convert("RGBA")
            arr = np.asarray(img, dtype=np.uint8)
            oy = (ty - ty0) * 256
            ox = (tx - tx0) * 256
            canvas[oy : oy + 256, ox : ox + 256] = arr

    ix0 = int(math.floor(x0 - tx0 * 256))
    iy0 = int(math.floor(y0 - ty0 * 256))
    ix1 = ix0 + int(math.ceil(x1 - x0))
    iy1 = iy0 + int(math.ceil(y1 - y0))
    ix0 = max(0, ix0); iy0 = max(0, iy0)
    ix1 = min(canvas.shape[1], ix1); iy1 = min(canvas.shape[0], iy1)
    canvas = canvas[iy0:iy1, ix0:ix1]
    return canvas, (x0, y0, x1, y1)


def recolor_tracks(
    skyways_rgba: np.ndarray,
    palette: str = "C",
    intensity: float = 1.0,
    gamma: float = 0.60,
    min_density: float = 0.10,
) -> np.ndarray:
    """Convert kk7 skyways tile RGBA to a recolored RGBA heatmap for dark basemap.

    Heatmap is driven by COLOR (rare=deep red/orange, frequent=hot orange/white) while
    preserving the original line alpha for sharp, kk7-like track definition.
    Pixels below min_density are dropped to suppress stray single tracks.
    """
    pal = PALETTES.get(palette.upper(), PALETTES["C"])
    arr = skyways_rgba.astype(np.float32) / 255.0
    rgb = arr[..., :3]
    alpha = arr[..., 3]

    # density from source: preserve the sharp line shape (alpha) like kk7
    lum = 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]
    raw = np.maximum(alpha, lum)
    strength = np.clip(raw * float(intensity), 0.0, 1.0)

    # Heatmap via COLOR, not fat alpha: rare -> deep red/orange, frequent -> white
    t = np.power(strength, float(gamma))
    color = _interp_palette(pal["stops"], t) / 255.0

    # Keep alpha close to original for crisp edges; small boost only for very dense spots
    out_a = np.clip(alpha * (0.85 + 0.35 * t), 0.0, 1.0)

    out = np.zeros_like(arr)
    out[..., :3] = color
    out[..., 3] = out_a
    # fully transparent where there is no track or only weak stray tracks
    mask = (alpha <= 0.001) | (raw < float(min_density))
    out[..., 3][mask] = 0.0
    return (out * 255.0).astype(np.uint8)


def composite_over(base_rgba: np.ndarray, overlay_rgba: np.ndarray) -> np.ndarray:
    """Alpha-composite overlay over base (both uint8 RGBA).

    Uses mostly normal alpha compositing to keep track lines sharp/crisp (kk7-like).
    A small additive lift is applied only where tracks are very dense.
    """
    base = base_rgba.astype(np.float32) / 255.0
    over = overlay_rgba.astype(np.float32) / 255.0
    a = over[..., 3:4]
    normal = over[..., :3] * a + base[..., :3] * (1.0 - a)
    # subtle additive lift only for dense/hot pixels
    hot = np.clip((a - 0.35) / 0.65, 0.0, 1.0)
    additive = np.clip(base[..., :3] + over[..., :3] * a * 0.6, 0.0, 1.0)
    rgb = np.clip(normal * (1.0 - 0.25 * hot) + additive * (0.25 * hot), 0.0, 1.0)
    out = np.concatenate([rgb, np.ones_like(a)], axis=-1)
    return (out * 255.0).astype(np.uint8)





