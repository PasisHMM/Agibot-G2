"""Color naming on torso pixels (our module, step 3)."""
from __future__ import annotations

import cv2
import numpy as np

NAMES = ["black", "gray", "white", "red", "orange", "yellow", "green",
         "cyan", "blue", "purple", "pink", "brown", "beige"]
IDX = {n: i for i, n in enumerate(NAMES)}
PATTERN = "multicolor / pattern"


def _in_hue(h: np.ndarray, start: float, end: float) -> np.ndarray:
    if start <= end:
        return (h >= start) & (h < end)
    return (h >= start) | (h < end)


def label_pixels(bgr: np.ndarray, c: dict) -> tuple[np.ndarray, np.ndarray]:
    """Per-pixel color index into NAMES. bgr: (N, 3) uint8. Returns (labels, hsv)."""
    hsv = cv2.cvtColor(bgr.reshape(-1, 1, 3).astype(np.uint8), cv2.COLOR_BGR2HSV).reshape(-1, 3)
    h = hsv[:, 0].astype(np.float32) * 2.0
    s = hsv[:, 1].astype(np.int32)
    v = hsv[:, 2].astype(np.int32)
    lab = np.full(len(hsv), -1, dtype=np.int32)

    black = v < c["v_black"]
    achrom = ~black & (s < c["s_achromatic"])
    chrom = ~black & ~achrom
    lab[black] = IDX["black"]
    lab[achrom & (v >= c["v_white"])] = IDX["white"]
    lab[achrom & (v < c["v_white"])] = IDX["gray"]

    for name, start, end in c["hue_bins"]:
        lab[chrom & _in_hue(h, start, end)] = IDX[name]

    pr = c["pink_from_red"]
    lab[chrom & (lab == IDX["red"]) & (s < pr["s_max"]) & (v >= pr["v_min"])] = IDX["pink"]
    br = c["brown"]
    lab[chrom & (h >= br["h_min"]) & (h < br["h_max"]) & (v < br["v_max"])] = IDX["brown"]
    be = c["beige"]
    lab[chrom & (h >= be["h_min"]) & (h < be["h_max"]) & (s < be["s_max"]) & (v >= be["v_min"])] = IDX["beige"]
    return lab, hsv


def _prefixed(idx: int, sel: np.ndarray, hsv: np.ndarray, c: dict) -> str:
    name = NAMES[idx]
    if name in c["no_prefix"] or not sel.any():
        return name
    med_s = float(np.median(hsv[sel, 1]))
    med_v = float(np.median(hsv[sel, 2]))
    dark_v = c.get("dark_v_override", {}).get(name, c["dark_v"])
    if med_v < dark_v:
        return f"dark {name}"
    if name not in c["no_light"] and med_v >= c["light_v"] and med_s < c["light_s"]:
        return f"light {name}"
    return name


def classify_pixels(bgr: np.ndarray, c: dict, min_pixels: int = 1) -> dict | None:
    """Dominant color of (N, 3) BGR pixels. `c` is the "color" config section."""
    bgr = np.asarray(bgr, dtype=np.uint8).reshape(-1, 3)
    n = len(bgr)
    if n == 0:
        return None
    lab, hsv = label_pixels(bgr, c)
    counts = np.bincount(lab, minlength=len(NAMES)).astype(np.float64)
    order = np.argsort(-counts, kind="stable")
    dom, sec = int(order[0]), int(order[1])
    share = counts[dom] / n
    sec_share = counts[sec] / n
    dom_sel = lab == dom
    mean_bgr = bgr[dom_sel].mean(axis=0)
    dom_name = _prefixed(dom, dom_sel, hsv, c)
    sec_name = _prefixed(sec, lab == sec, hsv, c) if sec_share > 0 else None
    pattern = share < c["pattern_share"]
    return {
        "upper_color": PATTERN if pattern else dom_name,
        "color_name": dom_name,
        "base_color": NAMES[dom],
        "share": round(float(share), 3),
        "second_color": sec_name,
        "second_share": round(float(sec_share), 3),
        "mean_rgb": [int(round(x)) for x in mean_bgr[::-1]],
        "pattern": bool(pattern),
        "sure": bool(share >= c["sure_share"] and n >= min_pixels),
        "n_pixels": int(n),
        "shares": {NAMES[i]: round(float(counts[i] / n), 3) for i in order if counts[i] > 0},
    }


def wb_gains(frame_bgr: np.ndarray, max_gain: float, mask: np.ndarray | None = None,
             step: int = 4) -> np.ndarray | None:
    """Gray-world gains (B, G, R) from `mask` pixels (e.g. background), subsampled by `step`."""
    img = frame_bgr[::step, ::step]
    if mask is not None:
        px = img[mask[::step, ::step] > 0]
    else:
        px = img.reshape(-1, 3)
    px = px.astype(np.float32)
    lum = px.mean(axis=1)
    px = px[(lum > 20) & (lum < 235)]
    if len(px) < 100:
        return None
    means = px.mean(axis=0)
    return np.clip(means.mean() / np.maximum(means, 1e-3), 1.0 / max_gain, max_gain)


def apply_gains(pixels_bgr: np.ndarray, gains: np.ndarray | None) -> np.ndarray:
    if gains is None:
        return pixels_bgr
    return np.clip(pixels_bgr.astype(np.float32) * gains, 0, 255).astype(np.uint8)


def white_balance(frame_bgr: np.ndarray, max_gain: float, mask: np.ndarray | None = None) -> np.ndarray:
    """Gray-world white balance of a whole image (gains from `mask` pixels if given)."""
    return apply_gains(frame_bgr, wb_gains(frame_bgr, max_gain, mask, step=1))


def filter_pixels(pixels_bgr: np.ndarray, f: dict) -> np.ndarray:
    """Optional skin / shadow masks. Reverts to all pixels if too few remain."""
    keep = np.ones(len(pixels_bgr), dtype=bool)
    if f.get("skin_mask"):
        ycc = cv2.cvtColor(pixels_bgr.reshape(-1, 1, 3), cv2.COLOR_BGR2YCrCb).reshape(-1, 3)
        skin = (ycc[:, 1] >= 135) & (ycc[:, 1] <= 175) & (ycc[:, 2] >= 85) & (ycc[:, 2] <= 135)
        keep &= ~skin
    if f.get("shadow_mask"):
        keep &= pixels_bgr.max(axis=1) >= f["shadow_v"]
    if keep.sum() < f["min_pixels"]:
        return pixels_bgr
    return pixels_bgr[keep]
