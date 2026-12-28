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
    "B": {  # Gletscher: deep blue -> light blue -> white heatmap
        "name": "Gletscher",
        "stops": [
            (0.00, (8, 28, 70)),
            (0.18, (20, 60, 140)),
            (0.38, (40, 110, 210)),
            (0.60, (90, 170, 255)),
            (0.80, (170, 215, 255)),
            (1.00, (245, 250, 255)),
        ],
    },
    "D": {  # Aurora: magenta -> violet -> blue -> cyan/mint -> white
        "name": "Aurora",
        "stops": [
            (0.00, (90, 10, 70)),
            (0.15, (194, 24, 150)),
            (0.32, (209, 75, 210)),
            (0.50, (138, 124, 236)),
            (0.68, (95, 183, 240)),
            (0.84, (134, 234, 223)),
            (1.00, (233, 255, 248)),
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


def _box_blur2d(a: np.ndarray, radius: int = 1, passes: int = 2) -> np.ndarray:
    """Small box blur using integral image (no scipy dependency)."""
    out = a.astype(np.float32)
    h, w = out.shape
    for _ in range(passes):
        pad = radius
        p = np.pad(out, ((pad, pad), (pad, pad)), mode="edge")
        ii = np.pad(p, ((1, 0), (1, 0)), mode="constant").astype(np.float32)
        ii = ii.cumsum(axis=0).cumsum(axis=1)
        y0 = np.arange(0, h)
        y1 = y0 + 2 * pad + 1
        x0 = np.arange(0, w)
        x1 = x0 + 2 * pad + 1
        S = ii[y1[:, None], x1[None, :]] - ii[y0[:, None], x1[None, :]] - ii[y1[:, None], x0[None, :]] + ii[y0[:, None], x0[None, :]]
        out = S / float((2 * pad + 1) * (2 * pad + 1))
    return out


def _local_norm(raw: np.ndarray) -> np.ndarray:
    """Dynamic normalization field so dense overlap areas do not all go white."""
    h, w = raw.shape
    step = max(1, min(h, w) // 96)
    sh = max(8, (h + step - 1) // step)
    sw = max(8, (w + step - 1) // step)
    small = np.zeros((sh, sw), dtype=np.float32)
    counts = np.zeros((sh, sw), dtype=np.float32)
    ys = np.clip((np.arange(h) * sh // h), 0, sh - 1)
    xs = np.clip((np.arange(w) * sw // w), 0, sw - 1)
    for y in range(h):
        yy = ys[y]
        row = raw[y]
        np.add.at(small[yy], xs, row)
        np.add.at(counts[yy], xs, 1.0)
    small = np.divide(small, np.maximum(counts, 1.0))
    blurred = _box_blur2d(small, radius=1, passes=2)
    nz = blurred[blurred > 0.001]
    p95 = float(np.percentile(nz, 95)) if nz.size else 0.2
    p95 = max(0.08, p95)
    norm_small = np.maximum(0.10, p95 * 0.55 + blurred * 1.35)
    gy = (np.arange(h) * (sh - 1) / max(1, h - 1)).astype(np.float32)
    gx = (np.arange(w) * (sw - 1) / max(1, w - 1)).astype(np.float32)
    y0 = np.floor(gy).astype(np.int32); y1 = np.clip(y0 + 1, 0, sh - 1); ty = (gy - y0)[:, None]
    x0 = np.floor(gx).astype(np.int32); x1 = np.clip(x0 + 1, 0, sw - 1); tx = (gx - x0)[None, :]
    a = norm_small[y0[:, None], x0[None, :]]
    b = norm_small[y0[:, None], x1[None, :]]
    c = norm_small[y1[:, None], x0[None, :]]
    d = norm_small[y1[:, None], x1[None, :]]
    return (a * (1 - tx) * (1 - ty) + b * tx * (1 - ty) + c * (1 - tx) * ty + d * tx * ty).astype(np.float32)


def recolor_tracks(
    skyways_rgba: np.ndarray,
    palette: str = "A",
    intensity: float = 1.0,
    gamma: float = 0.78,
    min_density: float = 0.10,
) -> np.ndarray:
    """Convert kk7 skyways tile RGBA to a recolored RGBA heatmap for dark basemap.

    Heatmap is driven by COLOR (rare=deep, frequent=hot, peak=white) while
    preserving the original line alpha for sharp, kk7-like track definition.
    Uses a dynamic local normalization so dense overlap areas do not all turn white.
    Pixels below min_density are dropped to suppress stray single tracks.
    """
    pal = PALETTES.get(palette.upper(), PALETTES["A"])
    arr = skyways_rgba.astype(np.float32) / 255.0
    rgb = arr[..., :3]
    alpha = arr[..., 3]

    # density from source: preserve the sharp line shape (alpha) like kk7
    lum = 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]
    raw = np.maximum(alpha, lum)
    strength = np.clip(raw * float(intensity), 0.0, 1.0)

    # Dynamic heatmap: adapt threshold to local overlap density
    norm = _local_norm(raw)
    adaptive = np.clip(strength / (norm + 0.12), 0.0, 1.0)

    # Color curve: keep midtones colorful; white only near true local peaks
    t = np.power(adaptive, float(gamma))
    color = _interp_palette(pal["stops"], t) / 255.0

    # Keep alpha close to original for crisp edges; small boost only for very dense spots
    out_a = np.clip(alpha * (0.80 + 0.28 * t), 0.0, 1.0)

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
