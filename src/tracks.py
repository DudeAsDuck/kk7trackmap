"""Load kk7 skyways tiles and recolor for dark background."""

from __future__ import annotations

import io
import math
from pathlib import Path
from typing import Tuple

import numpy as np
from PIL import Image

from .tiles import TileFetcher, bbox_to_pixel_bounds, ensure_cache_dir, skyways_url_xyz


PALETTES = {
    "A": {  # Alpenglühen (default): deep red/orange -> orange -> white heatmap
        "name": "Alpenglühen",
        "stops": [
            (0.00, (110, 20, 10)),
            (0.12, (180, 40, 10)),
            (0.30, (235, 85, 15)),
            (0.55, (255, 140, 25)),
            (0.78, (255, 190, 70)),
            (1.00, (255, 250, 245)),
        ],
    },
    "B": {  # Gletscher inverted: few flights = white/ice, dense = deep blue
        "name": "Gletscher",
        "stops": [
            (0.00, (245, 250, 255)),
            (0.20, (170, 215, 255)),
            (0.40, (90, 170, 255)),
            (0.62, (40, 110, 210)),
            (0.82, (20, 60, 140)),
            (1.00, (8, 28, 70)),
        ],
    },
    "D": {  # Aurora inverted: few flights = mint/white, dense = magenta/violet
        "name": "Aurora",
        "stops": [
            (0.00, (233, 255, 248)),
            (0.16, (134, 234, 223)),
            (0.32, (95, 183, 240)),
            (0.50, (138, 124, 236)),
            (0.68, (209, 75, 210)),
            (0.85, (194, 24, 150)),
            (1.00, (90, 10, 70)),
        ],
    },
    "E": {  # Original kk7 ramp: deep blue -> cyan -> green -> yellow -> orange -> red
        "name": "Original",
        "stops": [
            (0.00, (5, 16, 94)),
            (0.25, (0, 24, 235)),
            (0.50, (0, 60, 244)),
            (0.60, (15, 173, 246)),
            (0.70, (65, 239, 200)),
            (0.78, (110, 253, 151)),
            (0.86, (246, 215, 12)),
            (0.94, (255, 97, 0)),
            (1.00, (224, 20, 0)),
        ],
    },
}
# Backward compat for old configs (Amber -> Alpenglühen)
PALETTES["C"] = PALETTES["A"]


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
            # Prefer mirrored static tiles shipped with /web (avoids kk7 origin blocks/downtime)
            tms_y = (2 ** zoom - 1) - ty
            mirror = Path(__file__).resolve().parent.parent / "web" / "tiles" / "skyways_all_all" / str(zoom) / str(tx) / f"{tms_y}.png"
            if mirror.exists() and mirror.stat().st_size > 0:
                data = mirror.read_bytes()
            else:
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


KK7_SPLIT = 0.5


def kk7_density(rgb: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """Invert kk7's original RGBA density ramp to d in [0,1] (few flights -> max).

    alpha 0..255 -> faint -> deep blue; alpha ~255 -> hue 240° (blue) ->
    cyan -> green -> yellow -> orange -> red 0° (maximum).
    Mirrors kk7Density() in web/app.js.
    """
    r = rgb[..., 0].astype(np.float32)
    g = rgb[..., 1].astype(np.float32)
    b = rgb[..., 2].astype(np.float32)
    a = alpha.astype(np.float32)
    hi = a >= 250.0
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    df = mx - mn
    safe = np.maximum(df, 1e-6)
    hr = np.mod((g - b) / safe, 6.0)
    hg = (b - r) / safe + 2.0
    hb = (r - g) / safe + 4.0
    h = np.where(mx == r, hr, np.where(mx == g, hg, hb)) * 60.0
    h = np.mod(h, 360.0)
    t_hue = np.clip((240.0 - h) / 240.0, 0.0, 1.0)
    hue_d = KK7_SPLIT + (1.0 - KK7_SPLIT) * t_hue
    hue_d = np.where(df < 8.0, KK7_SPLIT, hue_d)
    return np.where(hi, hue_d, KK7_SPLIT * (a / 255.0)).astype(np.float32)


def recolor_tracks(
    skyways_rgba: np.ndarray,
    palette: str = "A",
    intensity: float = 1.0,
    min_density: float = 0.10,
) -> np.ndarray:
    """Recolor kk7 skyways RGBA using kk7's own density ramp as the color axis.

    kk7's original colors encode flight density monotonically (deep blue -> green ->
    yellow -> orange -> red). We invert that to d in [0,1] and look up the chosen
    palette, so all palettes use the full spectrum and peaks are only at true kk7
    maxima. Identical to recolorImageData() in web/app.js.
    """
    pal = PALETTES.get(palette.upper(), PALETTES["A"])
    src = skyways_rgba.astype(np.float32)
    alpha = src[..., 3] / 255.0
    dens = kk7_density(src[..., :3], src[..., 3])
    t = np.clip(dens * float(intensity), 0.0, 1.0)
    color = _interp_palette(pal["stops"], t) / 255.0
    # Keep alpha close to original for crisp edges; small boost only for very dense spots
    out_a = np.clip(alpha * (0.80 + 0.28 * t), 0.0, 1.0)

    out = np.zeros_like(src)
    out[..., :3] = color
    out[..., 3] = out_a
    # fully transparent where there is no track or only weak stray tracks
    mask = (alpha <= 0.001) | (dens < float(min_density))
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
