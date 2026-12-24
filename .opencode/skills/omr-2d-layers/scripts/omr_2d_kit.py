"""Reusable deterministic primitives for OMR multi-layered 2D animation (Python 2D).

MIT License — part of OMR (`omr-2d-layers` skill).
Dependencies: Pillow, numpy, scipy, and FFmpeg CLI for MP4 encoding.
Zero hardcoded paths; pure functions and stateful seeded engines.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

try:
    from scipy.ndimage import distance_transform_edt as _scipy_edt
    from scipy.ndimage import gaussian_filter as _scipy_gaussian_filter
    from scipy.ndimage import map_coordinates as _scipy_map_coordinates
except ImportError:
    _scipy_edt = None
    _scipy_gaussian_filter = None
    _scipy_map_coordinates = None


def _gaussian_1d_np(arr: np.ndarray, sigma: float, axis: int, mode: str) -> np.ndarray:
    """Pure-NumPy separable 1D Gaussian filter supporting 'reflect' and 'wrap'."""
    if sigma <= 1e-4:
        return arr.astype(np.float32, copy=True)
    radius = max(1, int(math.ceil(3.0 * sigma)))
    x = np.arange(-radius, radius + 1, dtype=np.float32)
    kernel = np.exp(-0.5 * (x / sigma) ** 2)
    kernel /= float(kernel.sum())
    pad_mode = "wrap" if mode == "wrap" else "reflect"
    moved = np.moveaxis(arr.astype(np.float32, copy=False), axis, -1)
    padded = np.pad(moved, [(0, 0)] * (moved.ndim - 1) + [(radius, radius)], mode=pad_mode)
    out = np.zeros_like(moved, dtype=np.float32)
    n = moved.shape[-1]
    for i, w in enumerate(kernel):
        out += w * padded[..., i : i + n]
    return np.moveaxis(out, -1, axis)


def gaussian_filter(arr: np.ndarray, sigma: float | tuple[float, ...], mode: str | tuple[str, ...] = "reflect") -> np.ndarray:
    """Gaussian filter using scipy when available, with exact pure-NumPy fallback."""
    if _scipy_gaussian_filter is not None:
        return _scipy_gaussian_filter(arr, sigma=sigma, mode=mode)
    sigs = (sigma,) * arr.ndim if isinstance(sigma, (int, float)) else sigma
    modes = (mode,) * arr.ndim if isinstance(mode, str) else mode
    out = arr.astype(np.float32, copy=True)
    for ax, (s, m) in enumerate(zip(sigs, modes)):
        out = _gaussian_1d_np(out, float(s), axis=ax, mode=m)
    return out


def map_coordinates(
    arr: np.ndarray,
    coords: Sequence[np.ndarray],
    order: int = 1,
    mode: str = "nearest",
    cval: float = 0.0,
) -> np.ndarray:
    """2D bilinear remap using scipy when available, with pure-NumPy fallback."""
    if _scipy_map_coordinates is not None:
        return _scipy_map_coordinates(arr, coords, order=order, mode=mode, cval=cval)
    h, w = arr.shape[:2]
    ry = np.asarray(coords[0], dtype=np.float32)
    rx = np.asarray(coords[1], dtype=np.float32)
    sy = np.clip(ry, 0.0, float(h - 1))
    sx = np.clip(rx, 0.0, float(w - 1))
    y0 = np.floor(sy).astype(np.int32)
    x0 = np.floor(sx).astype(np.int32)
    y1 = np.minimum(y0 + 1, h - 1)
    x1 = np.minimum(x0 + 1, w - 1)
    wy = (sy - y0).astype(np.float32)
    wx = (sx - x0).astype(np.float32)
    res = (
        arr[y0, x0] * (1.0 - wy) * (1.0 - wx)
        + arr[y0, x1] * (1.0 - wy) * wx
        + arr[y1, x0] * wy * (1.0 - wx)
        + arr[y1, x1] * wy * wx
    )
    if mode == "constant":
        oob = (ry < 0.0) | (ry > float(h - 1)) | (rx < 0.0) | (rx > float(w - 1))
        res = np.where(oob, np.float32(cval), res)
    return res


def distance_transform_edt(binary: np.ndarray) -> np.ndarray:
    """Euclidean distance transform using scipy when available, with vectorized Jump-Flooding NumPy fallback."""
    mask = np.asarray(binary, dtype=bool)
    if _scipy_edt is not None:
        return _scipy_edt(mask).astype(np.float32)
    h, w = mask.shape
    if not mask.any():
        return np.zeros((h, w), dtype=np.float32)
    if mask.all():
        return np.full((h, w), float(max(h, w)), dtype=np.float32)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    inf = np.float32(-1e5)
    seed_y = np.where(~mask, yy, inf)
    seed_x = np.where(~mask, xx, inf)
    best_d2 = np.where(~mask, np.float32(0.0), np.float32(1e12))

    max_dim = max(h, w)
    step = 1
    while step * 2 < max_dim:
        step *= 2
    while step >= 1:
        for dy in (-step, 0, step):
            for dx in (-step, 0, step):
                if dy == 0 and dx == 0:
                    continue
                ny = np.clip(yy.astype(np.int32) + dy, 0, h - 1)
                nx = np.clip(xx.astype(np.int32) + dx, 0, w - 1)
                cy = seed_y[ny, nx]
                cx = seed_x[ny, nx]
                valid = cy > -1e4
                d2 = np.where(valid, (yy - cy) ** 2 + (xx - cx) ** 2, np.float32(1e12))
                better = d2 < best_d2
                best_d2 = np.where(better, d2, best_d2)
                seed_y = np.where(better, cy, seed_y)
                seed_x = np.where(better, cx, seed_x)
        step //= 2
    return np.sqrt(np.maximum(best_d2, 0.0)).astype(np.float32)


# ---------------------------------------------------------------------------
# 1. Chroma-key (chroma excess + despill), sprite-sheet slicing & calibration
# ---------------------------------------------------------------------------

def chroma_key_excess(
    img: Image.Image,
    mode: str = "green",
    lo: float = 18.0,
    hi: float = 65.0,
    despill_rgb: tuple[float, float, float] = (90.0, 84.0, 78.0),
) -> Image.Image:
    """Remove flat '#00FF00' green or '#FF00FF' magenta including closed interior loops.

    Unlike boundary flood-fill, chroma-excess cleanly clears interior gaps
    (bicycle spokes, space between legs/branches) and despills translucent edges
    toward `despill_rgb` (typically the project's contour ink color).
    """
    rgba = np.array(img.convert("RGBA"), dtype=np.float32)
    r, g, b, a = rgba[..., 0], rgba[..., 1], rgba[..., 2], rgba[..., 3]

    if mode == "green":
        excess = g - np.maximum(r, b)
    elif mode == "magenta":
        excess = np.minimum(r, b) - g
    else:
        raise ValueError(f"Unsupported chroma mode: {mode!r} (expected 'green' or 'magenta')")

    key_alpha = np.clip((hi - excess) / max(1e-3, hi - lo), 0.0, 1.0)
    new_a = (a / 255.0) * key_alpha

    # Soft despill on semi-transparent fringe and residual chroma spill
    spill = np.clip((excess - lo * 0.4) / max(1e-3, hi - lo * 0.4), 0.0, 1.0)
    fringe = np.clip(spill * (1.0 - 0.55 * key_alpha), 0.0, 1.0)
    dr, dg, db = despill_rgb
    r_out = r * (1.0 - fringe) + dr * fringe
    g_out = g * (1.0 - fringe) + dg * fringe
    b_out = b * (1.0 - fringe) + db * fringe

    out = np.stack([r_out, g_out, b_out, new_a * 255.0], axis=-1)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")


def slice_sprite_sheet(
    sheet_path: str | Path,
    cols: int,
    rows: int,
    mode: str = "green",
    out_dir: str | Path | None = None,
    prefix: str = "frame",
    lo: float = 18.0,
    hi: float = 65.0,
    pad: int = 4,
    despill_rgb: tuple[float, float, float] = (90.0, 84.0, 78.0),
) -> list[Image.Image]:
    """Slice a `cols x rows` sprite sheet on flat chroma into bottom-center aligned RGBA frames."""
    sheet = Image.open(sheet_path).convert("RGBA")
    sw, sh = sheet.size
    cw, ch = sw // cols, sh // rows

    cropped_cells: list[Image.Image] = []
    for r in range(rows):
        for c in range(cols):
            cell = sheet.crop((c * cw, r * ch, (c + 1) * cw, (r + 1) * ch))
            keyed = chroma_key_excess(cell, mode=mode, lo=lo, hi=hi, despill_rgb=despill_rgb)
            bbox = keyed.getbbox()
            cropped_cells.append(keyed.crop(bbox) if bbox else Image.new("RGBA", (8, 8), (0, 0, 0, 0)))

    norm_w = max(im.width for im in cropped_cells) + pad * 2
    norm_h = max(im.height for im in cropped_cells) + pad * 2
    frames: list[Image.Image] = []

    if out_dir is not None:
        out_path = Path(out_dir)
        out_path.mkdir(parents=True, exist_ok=True)
    else:
        out_path = None

    for idx, crop in enumerate(cropped_cells):
        canvas = Image.new("RGBA", (norm_w, norm_h), (0, 0, 0, 0))
        ox = (norm_w - crop.width) // 2
        oy = norm_h - pad - crop.height
        canvas.paste(crop, (ox, oy))
        frames.append(canvas)
        if out_path is not None:
            canvas.save(out_path / f"{prefix}_{idx:02d}.png")

    return frames


def measure_anatomical_width(im: Image.Image, band_y_ratio: float = 0.22, alpha_thresh: int = 128) -> int:
    """Measure opaque span width at `band_y_ratio` down from the sprite's top bbox.

    Useful for computing cross-sheet `CHAR_CAL` ratios (e.g. eye-band head width)
    so switching between sitting, walking, and jumping sheets preserves exact 1:1 scale.
    """
    arr = np.array(im.convert("RGBA"))[..., 3] > alpha_thresh
    ys = np.where(arr.any(axis=1))[0]
    if len(ys) == 0:
        return 0
    y0, y1 = int(ys[0]), int(ys[-1])
    sample_y = min(y1, max(y0, y0 + int(round((y1 - y0) * band_y_ratio))))
    xs = np.where(arr[sample_y])[0]
    if len(xs) == 0:
        return 0
    return int(xs[-1] - xs[0] + 1)


# ---------------------------------------------------------------------------
# 2. Layer 1: Phase transitions (textured luma matte & directional smear)
# ---------------------------------------------------------------------------

def build_textured_matte(size: int = 384, seed: int = 55) -> np.ndarray:
    """Generate a smooth organic [0, 1] matte noise field for 2-frame pose transitions."""
    rng = np.random.default_rng(seed)
    coarse = gaussian_filter(rng.standard_normal((size, size)).astype(np.float32), sigma=size / 22.0)
    fine = gaussian_filter(rng.standard_normal((size, size)).astype(np.float32), sigma=size / 64.0)
    field = 0.72 * coarse + 0.28 * fine
    lo, hi = float(field.min()), float(field.max())
    return (field - lo) / max(1e-6, hi - lo)


def blend_luma_matte(
    img_a: Image.Image,
    img_b: Image.Image,
    t: float,
    matte_noise: np.ndarray,
    edge_softness: float = 0.18,
) -> Image.Image:
    """Organic 2-frame luma-matte reveal between two RGBA poses of equal or differing sizes."""
    t = max(0.0, min(1.0, float(t)))
    if t <= 0.0:
        return img_a
    if t >= 1.0:
        return img_b

    w = max(img_a.width, img_b.width)
    h = max(img_a.height, img_b.height)

    def pad_bottom_center(im: Image.Image) -> np.ndarray:
        if im.size == (w, h):
            return np.array(im.convert("RGBA"), dtype=np.float32)
        c = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        c.paste(im, ((w - im.width) // 2, h - im.height))
        return np.array(c, dtype=np.float32)

    a = pad_bottom_center(img_a)
    b = pad_bottom_center(img_b)

    matte_im = Image.fromarray((matte_noise * 255.0).astype(np.uint8), "L").resize((w, h), Image.Resampling.BILINEAR)
    m = np.array(matte_im, dtype=np.float32) / 255.0
    thr = t * (1.0 + edge_softness) - edge_softness * 0.5
    w_b = np.clip((thr - m) / max(1e-3, edge_softness) + 0.5, 0.0, 1.0)[..., None]

    # Blend in premultiplied alpha space to avoid dark/light haloing
    a_rgb, a_al = a[..., :3] * (a[..., 3:4] / 255.0), a[..., 3:4] / 255.0
    b_rgb, b_al = b[..., :3] * (b[..., 3:4] / 255.0), b[..., 3:4] / 255.0
    out_al = a_al * (1.0 - w_b) + b_al * w_b
    out_pm = a_rgb * (1.0 - w_b) + b_rgb * w_b
    out_rgb = np.where(out_al > 1e-4, out_pm / np.maximum(out_al, 1e-4), 0.0)
    out = np.concatenate([out_rgb, out_al * 255.0], axis=-1)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")


def directional_smear(
    img: Image.Image,
    vx: float,
    vy: float,
    strength: float = 0.28,
    copies: int = 3,
) -> Image.Image:
    """1-frame trailing motion smear along velocity vector `(vx, vy)` for fast leaps/flight."""
    if strength <= 0.01 or copies < 1 or (abs(vx) < 0.5 and abs(vy) < 0.5):
        return img
    src = img.convert("RGBA")
    pad_x = int(math.ceil(abs(vx) * copies * 0.55)) + 2
    pad_y = int(math.ceil(abs(vy) * copies * 0.55)) + 2
    out = Image.new("RGBA", (src.width + pad_x * 2, src.height + pad_y * 2), (0, 0, 0, 0))
    arr = np.array(src, dtype=np.float32)

    for k in range(copies, 0, -1):
        frac = k / float(copies + 1)
        fade = strength * (1.0 - 0.65 * frac)
        ghost = arr.copy()
        ghost[..., 3] *= fade
        dx = int(round(-vx * frac * 0.55))
        dy = int(round(-vy * frac * 0.55))
        out.alpha_composite(
            Image.fromarray(np.clip(ghost, 0, 255).astype(np.uint8), "RGBA"),
            dest=(pad_x + dx, pad_y + dy),
        )
    out.alpha_composite(src, dest=(pad_x, pad_y))
    return out


# ---------------------------------------------------------------------------
# 3. Layer 2: Timing & micro-physics
# ---------------------------------------------------------------------------

def posterize_time(t: float, char_fps: float = 10.0) -> float:
    """Quantize character time so position and footfalls step synchronously (zero ice-skating)."""
    if char_fps <= 0:
        return t
    return math.floor(t * char_fps + 1e-6) / char_fps


def anticipation_overshoot(
    dt: float,
    settle_s: float = 0.22,
    squash_y: float = 0.94,
    overshoot_y: float = 1.04,
) -> tuple[float, float]:
    """Volume-preserving squash-and-settle `(scale_x, scale_y)` around an action beat `dt = 0`."""
    if dt < -0.14 or dt > settle_s:
        return (1.0, 1.0)
    if dt < 0.0:
        u = 1.0 + dt / 0.14  # 0 -> 1 before beat
        sy = 1.0 + (squash_y - 1.0) * math.sin(u * math.pi)
    else:
        u = dt / max(1e-4, settle_s)
        sy = 1.0 + (overshoot_y - 1.0) * math.sin(u * math.pi) * math.exp(-2.2 * u)
    sy = max(0.80, min(1.20, sy))
    sx = 1.0 / math.sqrt(sy)
    return (sx, sy)


# ---------------------------------------------------------------------------
# 4. Layer 3: Seamless crown wind, cantilever plants, 2D camera & optical DOF
# ---------------------------------------------------------------------------

def build_seamless_eddy_field(width: int, height: int, seed: int = 303, sigma_x: float = 85.0, sigma_y: float = 70.0) -> np.ndarray:
    """Build a horizontally cyclic [0.25, 1.0] eddy field using `mode=('reflect', 'wrap')`.

    Prevents the traveling vertical heat-wave seam caused by non-cyclic `np.roll`.
    """
    rng = np.random.default_rng(seed)
    raw = rng.standard_normal((height, width)).astype(np.float32)
    smooth = gaussian_filter(raw, sigma=(sigma_y, sigma_x), mode=("reflect", "wrap"))
    lo, hi = float(smooth.min()), float(smooth.max())
    norm = (smooth - lo) / max(1e-6, hi - lo)
    return 0.25 + 0.75 * norm


def generate_calm_breeze(n_frames: int, fps: float = 24.0, smooth_s: float = 1.55, seed: int = 111) -> np.ndarray:
    """Generate a smooth, non-periodic calm breeze envelope in [-1, 1] with natural inertia."""
    rng = np.random.default_rng(seed)
    raw = rng.standard_normal(n_frames + int(fps * 4)).astype(np.float32)
    sig = max(1.0, smooth_s * fps)
    filtered = gaussian_filter(raw, sigma=sig, mode="reflect")
    pad = int(fps * 2)
    seg = filtered[pad : pad + n_frames]
    peak = max(1e-6, float(np.max(np.abs(seg))))
    return seg / peak


def warp_horizontal_only(arr_rgba: np.ndarray, dx_map: np.ndarray) -> np.ndarray:
    """Warp an RGBA image horizontally only (`dy = 0`) — eliminates aquarium-seaweed wobble.

    Callers should multiply `dx_map` by a strict crown mask (0 px armor on trunks,
    perches, architecture, roads, and ground).
    """
    h, w = arr_rgba.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    src_x = np.clip(xx - dx_map, 0.0, float(w - 1))
    out = np.empty_like(arr_rgba)
    for ch in range(arr_rgba.shape[2]):
        out[..., ch] = np.clip(
            map_coordinates(arr_rgba[..., ch].astype(np.float32), [yy, src_x], order=1, mode="nearest"),
            0.0,
            255.0,
        ).astype(np.uint8)
    return out


def bend_standalone_plant(arr_rgba: np.ndarray, shift_px: float, power: float = 1.75) -> Image.Image:
    """Cantilever bend (`h^power`) anchored strictly at the bottom root row (`shift = 0`)."""
    h, w = arr_rgba.shape[:2]
    if abs(shift_px) < 0.05:
        return Image.fromarray(arr_rgba, "RGBA")
    pad = int(math.ceil(abs(shift_px))) + 2
    padded = np.zeros((h, w + pad * 2, 4), dtype=np.uint8)
    padded[:, pad : pad + w, :] = arr_rgba
    pw = padded.shape[1]
    t_h = np.linspace(1.0, 0.0, h, dtype=np.float32) ** power  # 0 at root (bottom), 1 at tip (top)
    dx_map = np.broadcast_to((t_h * float(shift_px))[:, None], (h, pw))
    return Image.fromarray(warp_horizontal_only(padded, dx_map), "RGBA")


def apply_camera_2d(img: Image.Image, zoom: float, cx: float, cy: float) -> Image.Image:
    """Smooth 24fps 2D camera zoom & pan with boundary clamping."""
    w, h = img.size
    if zoom <= 1.0005:
        return img
    cw, ch = w / zoom, h / zoom
    x0 = max(0.0, min(w - cw, cx - cw * 0.5))
    y0 = max(0.0, min(h - ch, cy - ch * 0.5))
    return img.crop((x0, y0, x0 + cw, y0 + ch)).resize((w, h), Image.Resampling.LANCZOS)


def apply_vertical_dof(
    img: Image.Image,
    strength: float,
    focus_y: float = 390.0,
    fade_span: float = 180.0,
    max_radius: float = 2.1,
) -> Image.Image:
    """Distance-graded optical depth-of-field for low-angle shots (upper bg softens, foreground stays crisp)."""
    strength = max(0.0, min(1.0, float(strength)))
    if strength <= 0.02:
        return img
    h = img.height
    blurred = img.filter(ImageFilter.GaussianBlur(radius=max_radius * strength))
    y = np.linspace(0.0, float(h - 1), h, dtype=np.float32)[:, None]
    mask = np.clip((focus_y - y) / max(1.0, fade_span), 0.0, 1.0) * strength
    a = np.array(img.convert("RGBA"), dtype=np.float32)
    b = np.array(blurred.convert("RGBA"), dtype=np.float32)
    out = a * (1.0 - mask[..., None]) + b * mask[..., None]
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")


@dataclass(frozen=True)
class ParallaxLayer:
    """One depth plane for true subpixel 2.5D multi-plane camera compositing.

    `depth`:
      - `< 1.0` for far planes (e.g. `0.35` sky, `0.75` distant forest/horizon)
      - `1.0` for the main hero / ground action plane
      - `> 1.0` for closer foreground planes (e.g. `1.25` overhanging tree, `1.55` lens grass)
    """

    image: Image.Image
    depth: float = 1.0
    zoom_strength: float | None = None
    blur_radius: float = 0.0
    haze_alpha: float = 0.0
    haze_rgb: tuple[int, int, int] = (232, 236, 232)


def _blur_rgba_premul(img: Image.Image, radius: float) -> Image.Image:
    """Halo-free Gaussian blur for RGBA layers using premultiplied alpha."""
    if radius <= 0.05:
        return img
    arr = np.array(img.convert("RGBA"), dtype=np.float32)
    al = arr[..., 3:4] / 255.0
    pm_rgb = arr[..., :3] * al
    out_pm = np.empty_like(pm_rgb)
    for ch in range(3):
        out_pm[..., ch] = gaussian_filter(pm_rgb[..., ch], sigma=radius, mode="nearest")
    out_al = gaussian_filter(al[..., 0], sigma=radius, mode="nearest")[..., None]
    out_rgb = np.where(out_al > 1e-4, out_pm / np.maximum(out_al, 1e-4), 0.0)
    out = np.concatenate([out_rgb, out_al * 255.0], axis=-1)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")


def composite_parallax_25d(
    layers: Sequence[ParallaxLayer],
    out_size: tuple[int, int],
    cam_pan_x: float = 0.0,
    cam_pan_y: float = 0.0,
    cam_zoom: float = 1.0,
    focus_depth: float | None = None,
    dof_strength: float = 0.0,
    bg_rgba: tuple[int, int, int, int] = (243, 239, 228, 255),
) -> Image.Image:
    """Composite ordered back-to-front depth planes with subpixel 2.5D Z-parallax,
    differential dolly-zoom, atmospheric haze, and optional rack-focus bokeh.

    - Uses floating-point bicubic affine transforms (eliminates integer-pixel jitter).
    - Overscan background layers (e.g. 1.12x-1.20x `out_size`) or `cam_zoom >= 1.08`
      prevent exposing empty margins during horizontal/vertical camera pans.
    """
    out_w, out_h = out_size
    canvas = Image.new("RGBA", (out_w, out_h), bg_rgba)

    for layer in layers:
        src = layer.image.convert("RGBA")
        if layer.haze_alpha > 0.005:
            arr = np.array(src, dtype=np.float32)
            ha = max(0.0, min(1.0, float(layer.haze_alpha)))
            haze = np.array(layer.haze_rgb, dtype=np.float32)[None, None, :]
            arr[..., :3] = arr[..., :3] * (1.0 - ha) + haze * ha
            src = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")

        eff_blur = max(0.0, float(layer.blur_radius))
        if focus_depth is not None and dof_strength > 0.0:
            eff_blur += abs(float(layer.depth) - float(focus_depth)) * float(dof_strength)
        if eff_blur > 0.05:
            src = _blur_rgba_premul(src, eff_blur)

        z_mul = float(layer.depth if layer.zoom_strength is None else layer.zoom_strength)
        z_eff = max(0.25, 1.0 + (float(cam_zoom) - 1.0) * z_mul)
        shift_x = -float(cam_pan_x) * float(layer.depth)
        shift_y = -float(cam_pan_y) * float(layer.depth)

        lw, lh = src.size
        inv_z = 1.0 / z_eff
        c_x = lw * 0.5 - (out_w * 0.5 + shift_x) * inv_z
        c_y = lh * 0.5 - (out_h * 0.5 + shift_y) * inv_z

        transformed = src.transform(
            (out_w, out_h),
            Image.Transform.AFFINE,
            (inv_z, 0.0, c_x, 0.0, inv_z, c_y),
            resample=Image.Resampling.BICUBIC,
        )
        canvas.alpha_composite(transformed, dest=(0, 0))

    return canvas


# ---------------------------------------------------------------------------
# 5. Layer 4: Static paper grain (0 Hz) & character-only micro line boil (6 Hz)
# ---------------------------------------------------------------------------

class CharacterBoilEngine:
    """Subtle character-only micro line boil (never apply to static architecture/backgrounds!)."""

    def __init__(self, max_size: int = 512, n_states: int = 6, seed: int = 99) -> None:
        rng = np.random.default_rng(seed)
        self.states: list[tuple[np.ndarray, np.ndarray]] = []
        for _ in range(n_states):
            dx = gaussian_filter(rng.standard_normal((max_size, max_size)).astype(np.float32), sigma=10.0)
            dy = gaussian_filter(rng.standard_normal((max_size, max_size)).astype(np.float32), sigma=10.0)
            dx /= max(1e-6, float(np.std(dx)))
            dy /= max(1e-6, float(np.std(dy)))
            self.states.append((dx, dy))

    def apply(self, img: Image.Image, state_idx: int, amp_px: float = 0.38) -> Image.Image:
        if amp_px <= 0.01:
            return img
        arr = np.array(img.convert("RGBA"), dtype=np.uint8)
        h, w = arr.shape[:2]
        dx_f, dy_f = self.states[state_idx % len(self.states)]
        if h > dx_f.shape[0] or w > dx_f.shape[1]:
            return img
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        sy = np.clip(yy + dy_f[:h, :w] * amp_px, 0.0, float(h - 1))
        sx = np.clip(xx + dx_f[:h, :w] * amp_px, 0.0, float(w - 1))
        out = np.empty_like(arr)
        for ch in range(4):
            out[..., ch] = np.clip(
                map_coordinates(arr[..., ch].astype(np.float32), [sy, sx], order=1, mode="nearest"),
                0.0,
                255.0,
            ).astype(np.uint8)
        return Image.fromarray(out, "RGBA")


class StaticPaperGrain:
    """Subtle static (0 Hz) cold-press paper texture overlay applied AFTER camera motion."""

    def __init__(self, height: int, width: int, opacity: float = 0.024, seed: int = 77) -> None:
        rng = np.random.default_rng(seed)
        fine = rng.standard_normal((height, width)).astype(np.float32)
        fiber = gaussian_filter(rng.standard_normal((height, width)).astype(np.float32), sigma=(0.9, 3.2))
        grain = 0.55 * fine + 0.45 * fiber
        grain /= max(1e-6, float(np.std(grain)))
        self.delta = (grain * (255.0 * opacity))[..., None]

    def apply(self, rgb_arr: np.ndarray) -> np.ndarray:
        return np.clip(rgb_arr.astype(np.float32) + self.delta, 0.0, 255.0).astype(np.uint8)


# ---------------------------------------------------------------------------
# 6.5. Dynamic 2D Self-Shadowing, Rim Light & Pivoting/Cross-Object Cast Shadows
# ---------------------------------------------------------------------------

def _smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / (edge1 - edge0 + 1e-8), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


@dataclass(frozen=True)
class RelightableSprite:
    """Precomputed 2.5D volumetric SDF height field, smooth normals, and ink guard for 2D relighting.

    Best used on flat-lit / diffuse matte sprites (cel-shaded, gouache, storybook) without
    conflicting baked directional shadows.
    """

    rgb: np.ndarray
    alpha: np.ndarray
    height: np.ndarray
    nx: np.ndarray
    ny: np.ndarray
    nz: np.ndarray
    ink_guard: np.ndarray
    anchor_x: float
    anchor_y: float


def prepare_relightable_sprite(
    img: Image.Image,
    pad: int = 24,
    anchor_ratio: tuple[float, float] = (0.5, 1.0),
    normal_strength: float = 17.5,
    broad_sigma: float = 9.5,
    fine_sigma: float = 3.0,
) -> RelightableSprite:
    """Build a padded `RelightableSprite` with smooth dual-scale spherical-dome SDF normals."""
    src = img.convert("RGBA")
    nw, nh = src.size
    canvas = Image.new("RGBA", (nw + 2 * pad, nh + 2 * pad), (0, 0, 0, 0))
    canvas.paste(src, (pad, pad))
    rgba = np.asarray(canvas, dtype=np.float32) / 255.0
    rgb = rgba[..., :3]
    alpha = rgba[..., 3]

    dist = distance_transform_edt(alpha > 0.35)
    r_dome = max(float(dist.max()), 1.0) * 0.85
    t = np.clip(dist / r_dome, 0.0, 1.0)
    h_dome = np.sqrt(np.clip(2.0 * t - t * t, 0.0, 1.0))

    height = (
        0.68 * gaussian_filter(h_dome, sigma=broad_sigma)
        + 0.32 * gaussian_filter(h_dome, sigma=fine_sigma)
    ) * np.clip(alpha * 1.4, 0.0, 1.0)

    luma = 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]
    ink_guard = _smoothstep(0.16, 0.34, luma)

    gy, gx = np.gradient(height)
    nx = -gx * float(normal_strength)
    ny = -gy * float(normal_strength)
    nz = np.ones_like(gx, dtype=np.float32)
    nrm = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-8
    nx /= nrm
    ny /= nrm
    nz /= nrm

    return RelightableSprite(
        rgb=rgb,
        alpha=alpha,
        height=height,
        nx=nx,
        ny=ny,
        nz=nz,
        ink_guard=ink_guard,
        anchor_x=pad + nw * float(anchor_ratio[0]),
        anchor_y=pad + nh * float(anchor_ratio[1]) - 2.0,
    )


def compute_self_cast_occlusion(
    height: np.ndarray,
    alpha: np.ndarray,
    dir_x: float,
    dir_y: float,
    dir_z: float,
    step_pixels: Sequence[float] = (4.0, 8.0, 12.0, 16.0, 21.0, 26.0, 31.0, 37.0),
    strength: float = 0.72,
) -> np.ndarray:
    """Vectorized 2D height-field raymarch inside a sprite silhouette for soft self-cast shadows."""
    hh, ww = height.shape
    ys, xs = np.mgrid[0:hh, 0:ww].astype(np.float32)
    d2 = math.hypot(dir_x, dir_y)
    if d2 < 1e-4 or strength <= 0.01:
        return np.ones_like(height, dtype=np.float32)
    ux, uy = dir_x / d2, dir_y / d2
    z_slope = max(0.010, (dir_z / (d2 + 0.35)) * 0.042)
    max_step = max(float(max(step_pixels)), 1.0)
    max_occ = np.zeros_like(height, dtype=np.float32)
    for step_px in step_pixels:
        s = float(step_px)
        sx = np.clip(xs + ux * s, 0.0, float(ww - 1))
        sy = np.clip(ys + uy * s, 0.0, float(hh - 1))
        h_s = map_coordinates(height, [sy, sx], order=1, mode="nearest")
        occ = np.clip(((h_s - height) - z_slope * s) * 4.2, 0.0, 1.0)
        max_occ = np.maximum(max_occ, occ * (1.0 - 0.35 * (s / max_step)))
    soft_occ = gaussian_filter(max_occ, sigma=2.4)
    return 1.0 - np.clip(soft_occ * float(strength), 0.0, float(strength)) * (alpha > 0.1)


def project_caster_shadow_on_sprite(
    target_sprite: RelightableSprite,
    target_world_x: float,
    target_world_y: float,
    target_ground_y: float,
    caster: RelightableSprite,
    caster_x: float,
    caster_ground_y: float,
    light_x: float,
    light_y: float,
    light_base_y: float,
    ratio_x_scale: float = 1.12,
    height_tilt: float = 0.62,
    penumbra_sigma: float = 3.2,
) -> np.ndarray:
    """Project an occluding prop's silhouette shadow onto a target sprite along rays from a point light.

    Returns a `[0, 1]` occlusion mask matching `target_sprite.alpha.shape` (`1.0` = fully in caster shadow).
    """
    hh, ww = target_sprite.alpha.shape
    py, px = np.mgrid[0:hh, 0:ww].astype(np.float32)
    target_wx = (target_world_x - target_sprite.anchor_x) + px
    target_wy = (target_world_y - target_sprite.anchor_y) + py

    denom = max(10.0, float(target_ground_y - light_base_y))
    ratio = float(np.clip((caster_ground_y - light_base_y) / denom, 0.15, 0.92))
    caster_wx = light_x + (target_wx - light_x) * (ratio * float(ratio_x_scale))
    h_target = target_ground_y - target_wy
    light_h = light_base_y - light_y
    h_at_caster = (light_h * (1.0 - ratio) + h_target * ratio) * float(height_tilt)
    caster_wy = caster_ground_y - h_at_caster

    sx = caster_wx - (caster_x - caster.anchor_x)
    sy = caster_wy - (caster_ground_y - caster.anchor_y)
    occ = map_coordinates(caster.alpha, [sy, sx], order=1, mode="constant", cval=0.0)
    if penumbra_sigma > 0.05:
        occ = gaussian_filter(occ, sigma=float(penumbra_sigma))
    return np.clip(occ, 0.0, 1.0)


def relight_sprite_2d(
    sprite: RelightableSprite,
    world_x: float,
    world_y: float,
    light_x: float,
    light_y: float,
    light_z: float = 108.0,
    light_radius: float = 435.0,
    shadow_tint: tuple[float, float, float] = (0.30, 0.39, 0.59),
    key_tint: tuple[float, float, float] = (1.35, 0.99, 0.61),
    rim_tint: tuple[float, float, float] = (1.05, 0.78, 0.38),
    sss_tint: tuple[float, float, float] = (0.28, 0.10, 0.02),
    rim_strength: float = 0.88,
    rim_width_px: float = 5.2,
    flicker: float = 1.0,
    env_shadow: float = 1.0,
    external_shadow_mask: np.ndarray | None = None,
    external_shadow_strength: float = 0.88,
    secondary_rim_dir: tuple[float, float] | None = None,
    secondary_rim_tint: tuple[float, float, float] = (0.38, 0.56, 0.78),
    secondary_rim_strength: float = 0.34,
    enable_self_cast: bool = True,
) -> Image.Image:
    """Apply painterly 2D self-shadowing, self-cast raymarch, warm/cool grading, and rim light.

    Protects dark ink outlines via `sprite.ink_guard` and supports cross-object shadow masks
    (`external_shadow_mask`) that genuinely block both key light and rim light.
    """
    hh, ww = sprite.alpha.shape
    tl_x = world_x - sprite.anchor_x
    tl_y = world_y - sprite.anchor_y
    py, px = np.mgrid[0:hh, 0:ww].astype(np.float32)
    wx = tl_x + px
    wy = tl_y + py

    dx = light_x - wx
    dy = light_y - wy
    dz = np.full_like(dx, float(light_z))
    dist = np.sqrt(dx * dx + dy * dy + dz * dz) + 1e-6
    lx, ly, lz = dx / dist, dy / dist, dz / dist

    cdx = light_x - world_x
    cdy = light_y - (world_y - hh * 0.35)
    cdz = float(light_z)
    cdist = math.sqrt(cdx * cdx + cdy * cdy + cdz * cdz) + 1e-6
    clx, cly, clz = cdx / cdist, cdy / cdist, cdz / cdist

    ndotl = sprite.nx * lx + sprite.ny * ly + sprite.nz * lz
    self_cast = (
        compute_self_cast_occlusion(sprite.height, sprite.alpha, clx, cly, clz)
        if enable_self_cast
        else np.ones_like(sprite.alpha, dtype=np.float32)
    )
    lit_form = _smoothstep(-0.14, 0.54, ndotl)
    lit_total = lit_form * self_cast

    ext_block: np.ndarray | float = 1.0
    if external_shadow_mask is not None:
        ext_block = 1.0 - float(external_shadow_strength) * np.clip(external_shadow_mask, 0.0, 1.0)

    falloff = (1.0 / (1.0 + (dist / max(1.0, float(light_radius))) ** 1.85)) * float(flicker) * float(env_shadow)
    falloff = np.clip(falloff * 1.18, 0.0, 1.15) * ext_block

    amb_scale = 0.78 + 0.22 * float(env_shadow)
    sh_c = np.array(shadow_tint, dtype=np.float32) * amb_scale
    key_c = np.array(key_tint, dtype=np.float32)
    sky_fill = 0.86 + 0.14 * np.clip(-sprite.ny, -1.0, 1.0)

    light_rgb = (
        sh_c[None, None, :] * sky_fill[..., None]
        + (key_c - sh_c * 0.45)[None, None, :] * (lit_total * falloff)[..., None]
    )
    out = sprite.rgb * light_rgb

    # Painterly warm terminator subsurface scatter band
    term_band = 4.0 * lit_form * (1.0 - lit_form) * self_cast * falloff * sprite.ink_guard
    out = out + np.array(sss_tint, dtype=np.float32)[None, None, :] * term_band[..., None]

    # Directional rim light facing the primary light source
    if rim_strength > 0.01:
        d2 = math.hypot(clx, cly) + 1e-6
        sy_r = np.clip(py + (cly / d2) * float(rim_width_px), 0.0, float(hh - 1))
        sx_r = np.clip(px + (clx / d2) * float(rim_width_px), 0.0, float(ww - 1))
        a_sh = map_coordinates(sprite.alpha, [sy_r, sx_r], order=1, mode="constant", cval=0.0)
        rim_edge = gaussian_filter(np.clip(sprite.alpha - a_sh, 0.0, 1.0), sigma=0.9)
        rim_mask = rim_edge * _smoothstep(-0.08, 0.35, ndotl) * np.clip(falloff * 1.25, 0.0, 1.1) * sprite.ink_guard
        out = out + np.array(rim_tint, dtype=np.float32)[None, None, :] * (rim_mask * float(rim_strength))[..., None]

    # Optional faint secondary ambient rim (e.g., moonlight in shadowed areas)
    if secondary_rim_dir is not None and secondary_rim_strength > 0.01:
        sdx, sdy = float(secondary_rim_dir[0]), float(secondary_rim_dir[1])
        sn = math.hypot(sdx, sdy) + 1e-6
        m_sy = np.clip(py + (sdy / sn) * 3.2, 0.0, float(hh - 1))
        m_sx = np.clip(px + (sdx / sn) * 3.2, 0.0, float(ww - 1))
        a_m = map_coordinates(sprite.alpha, [m_sy, m_sx], order=1, mode="constant", cval=0.0)
        m_edge = np.clip(sprite.alpha - a_m, 0.0, 1.0) * (1.0 - np.clip(lit_total * falloff, 0.0, 1.0)) * sprite.ink_guard
        out = out + np.array(secondary_rim_tint, dtype=np.float32)[None, None, :] * (m_edge * float(secondary_rim_strength))[..., None]

    rgba = np.concatenate([np.clip(out, 0.0, 1.0) * 255.0, np.clip(sprite.alpha, 0.0, 1.0)[..., None] * 255.0], axis=-1)
    return Image.fromarray(np.clip(rgba, 0, 255).astype(np.uint8), "RGBA")


def render_silhouette_cast_shadow(
    canvas: Image.Image,
    sprite: RelightableSprite,
    world_x: float,
    world_y: float,
    light_x: float,
    flicker: float = 1.0,
    shear_scale: float = 165.0,
    scale_y_base: float = 0.34,
    opacity: float = 0.78,
    shadow_rgb: tuple[float, float, float] = (0.11, 0.15, 0.27),
    contact_rx: float = 88.0,
    contact_opacity: float = 0.48,
) -> Image.Image:
    """Multiply a pivoting directional silhouette shadow + contact AO onto `canvas` away from `light_x`."""
    arr = np.asarray(canvas.convert("RGBA"), dtype=np.float32) / 255.0
    ch, cw = arr.shape[:2]
    hh, ww = sprite.alpha.shape
    ax, ay = sprite.anchor_x, sprite.anchor_y

    dx = world_x - light_x
    shear_x = float(np.clip(dx / max(1.0, float(shear_scale)), -2.55, 2.55))
    scale_y = float(scale_y_base) + 0.06 * min(abs(dx) / 420.0, 1.0)
    dir_strength = (1.0 / (1.0 + (abs(dx) / 540.0) ** 1.9)) * float(flicker)

    y_min = max(0, int(world_y - 14))
    y_max = min(ch, int(world_y + ay * scale_y + 28))
    max_shift = abs(ay * shear_x * 0.78) + ww * 0.72 + 28
    x_min = max(0, int(world_x - max_shift))
    x_max = min(cw, int(world_x + max_shift))
    if y_max <= y_min or x_max <= x_min:
        return canvas.convert("RGBA")

    cy, cx = np.mgrid[y_min:y_max, x_min:x_max].astype(np.float32)
    h_above = (cy - world_y) / scale_y
    sy = ay - h_above
    sx = ax + (cx - world_x) - h_above * shear_x * 0.78

    sil = map_coordinates(sprite.alpha, [sy, sx], order=1, mode="constant", cval=0.0)
    sil_sharp = gaussian_filter(sil, sigma=1.4)
    sil_soft = gaussian_filter(sil, sigma=5.2)
    dist_fade = np.clip(h_above / 185.0, 0.0, 1.0)
    sil_prog = (sil_sharp * (1.0 - dist_fade) + sil_soft * dist_fade) * (1.0 - 0.36 * dist_fade)

    contact = np.exp(-(((cx - world_x) / max(1.0, float(contact_rx))) ** 2 + ((cy - (world_y + 2.0)) / 9.5) ** 2)) * float(contact_opacity)
    total_shadow = np.clip(contact + sil_prog * float(opacity) * dir_strength, 0.0, 0.86)

    plane_a = arr[y_min:y_max, x_min:x_max, 3:4]
    sh_c = np.array(shadow_rgb, dtype=np.float32)
    lit_factor = 1.0 - (total_shadow[..., None] * plane_a) * (1.0 - sh_c[None, None, :])
    arr[y_min:y_max, x_min:x_max, :3] *= lit_factor
    return Image.fromarray(np.clip(arr * 255.0, 0, 255).astype(np.uint8), "RGBA")


# ---------------------------------------------------------------------------
# 6. Shadows, 6-frame preview contact sheets & FFmpeg export command
# ---------------------------------------------------------------------------

def draw_soft_shadow(
    canvas: Image.Image,
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    alpha: int = 60,
    color: tuple[int, int, int] = (72, 65, 56),
) -> None:
    """Composite a soft elliptical contact shadow directly onto `canvas`."""
    if alpha <= 1 or rx < 1.5 or ry < 1.0:
        return
    pad = max(6, int(math.ceil(max(rx, ry) * 0.45)))
    bw = int(math.ceil(rx * 2.0)) + pad * 2
    bh = int(math.ceil(ry * 2.0)) + pad * 2
    patch = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    d = ImageDraw.Draw(patch)
    d.ellipse([pad, pad, bw - pad, bh - pad], fill=(*color, min(255, int(alpha))))
    patch = patch.filter(ImageFilter.GaussianBlur(radius=max(1.5, ry * 0.42)))
    px, py = int(round(cx - bw / 2.0)), int(round(cy - bh / 2.0))
    x0, y0 = max(0, px), max(0, py)
    x1, y1 = min(canvas.width, px + bw), min(canvas.height, py + bh)
    if x1 > x0 and y1 > y0:
        canvas.alpha_composite(patch.crop((x0 - px, y0 - py, x1 - px, y1 - py)), dest=(x0, y0))


def save_contact_sheet(
    labeled_frames: Sequence[tuple[str, Image.Image]],
    out_path: str | Path,
    cols: int = 3,
    thumb_size: tuple[int, int] = (640, 360),
    bg_rgb: tuple[int, int, int] = (243, 239, 228),
) -> Path:
    """Save a quick visual inspection contact sheet (mandatory preview gate before full renders)."""
    if not labeled_frames:
        raise ValueError("labeled_frames must not be empty")
    tw, th = thumb_size
    rows = math.ceil(len(labeled_frames) / cols)
    board = Image.new("RGB", (tw * cols, th * rows), bg_rgb)
    for idx, (label, frame) in enumerate(labeled_frames):
        tile = frame.convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
        d = ImageDraw.Draw(tile)
        d.rectangle([4, 4, min(tw - 4, 16 + len(label) * 7), 26], fill=(45, 40, 35))
        d.text((10, 8), label, fill=(243, 239, 228))
        r, c = divmod(idx, cols)
        board.paste(tile, (c * tw, r * th))
    dest = Path(out_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    board.save(dest)
    return dest


def encode_mp4_cmd(
    out_mp4: str | Path,
    width: int,
    height: int,
    fps: int = 24,
    wav_path: str | Path | None = None,
    crf: int = 18,
    preset: str = "medium",
) -> list[str]:
    """Build standard OMR FFmpeg pipe command with mandatory `yuv420p` and `-movflags +faststart`."""
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{width}x{height}", "-pix_fmt", "rgb24", "-r", str(fps),
        "-i", "-",
    ]
    if wav_path is not None:
        cmd.extend(["-i", str(wav_path)])
    cmd.extend([
        "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
    ])
    if wav_path is not None:
        cmd.extend(["-c:a", "aac", "-b:a", "192k", "-ar", "48000"])
    else:
        cmd.append("-an")
    cmd.append(str(out_mp4))
    return cmd
