"""Color naming on torso pixels (our module, step 3).

Pixels arrive as BGR uint8 (OpenCV order). All callers convert to BGR first:
ros_image.image_to_bgr (rgb8 -> BGR), g2_adapter (JPEG/RGB -> BGR), cv2.imread (BGR).
"""
from __future__ import annotations

import cv2
import numpy as np

NAMES = ["black", "gray", "white", "red", "orange", "yellow", "green",
         "cyan", "blue", "purple", "pink", "brown", "beige"]
IDX = {n: i for i, n in enumerate(NAMES)}
PATTERN = "multicolor / pattern"
UNKNOWN = "unknown"   # explicit result when the torso evidence is insufficient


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
    # dark but clearly colored (navy, dark red, dark green): absolute chroma max-min over the noise level
    dcm = c.get("dark_chroma_min")
    if dcm:
        rng = bgr.reshape(-1, 3).max(axis=1).astype(np.int32) - bgr.reshape(-1, 3).min(axis=1).astype(np.int32)
        black &= ~((rng >= dcm) & (v >= c.get("dark_v_min", 20)))
    # HSV saturation is unreliable on dull / dark pixels: low chroma (s*v/255) counts as achromatic too
    chroma = s * v / 255.0
    achrom = ~black & ((s < c["s_achromatic"]) | (chroma < c.get("chroma_min", 0)))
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


def _trim_v(bgr: np.ndarray, percent: float) -> np.ndarray:
    """Drop the darkest / brightest `percent` % of pixels by brightness (shadows, highlights).

    Pixels equal to the percentile limits are kept, so uniform regions are never trimmed.
    """
    if percent <= 0 or len(bgr) < 100:
        return bgr
    v = bgr.max(axis=1)
    lo, hi = np.percentile(v, [percent, 100 - percent])
    keep = (v >= lo) & (v <= hi)
    return bgr[keep] if keep.sum() >= 0.5 * len(bgr) else bgr


def _adjacent(a: str, b: str, c: dict) -> bool:
    order = [name for name, _, _ in c["hue_bins"]]
    if a not in order or b not in order:
        return False
    d = abs(order.index(a) - order.index(b))
    return d == 1 or d == len(order) - 1


def _circular_mean_deg(h_deg: np.ndarray) -> float:
    r = np.deg2rad(h_deg)
    return float(np.rad2deg(np.arctan2(np.sin(r).mean(), np.cos(r).mean())) % 360.0)


def color_confidence(share: float, second_share: float, n: int, min_pixels: int, c: dict) -> float:
    """Color reliability score in [0, 1]. A documented heuristic, NOT a calibrated probability.

    support * (0.6 * dominant share + 0.4 * dominance), where
    dominance = min(1, (share - second share) / dominance_margin) and support = min(1, n / min_pixels).
    """
    margin = c.get("dominance_margin", 0.4)
    dominance = min(1.0, max(0.0, share - second_share) / max(margin, 1e-6))
    support = min(1.0, n / max(min_pixels, 1))
    return round(float(support * (0.6 * share + 0.4 * dominance)), 3)


def classify_pixels(bgr: np.ndarray, c: dict, min_pixels: int = 1) -> dict | None:
    """Dominant color of (N, 3) BGR pixels. `c` is the "color" config section.

    Returns None for no pixels. `upper_color` is UNKNOWN when the evidence is insufficient (fewer than
    `unknown_min_pixels` pixels, or color_confidence below `unknown_conf`), PATTERN for multicolor
    clothing, else the color name with an optional dark/light prefix.
    """
    bgr = np.asarray(bgr, dtype=np.uint8).reshape(-1, 3)
    n_in = len(bgr)
    if n_in == 0:
        return None
    bgr = _trim_v(bgr, float(c.get("trim_v_percent", 0)))
    n = len(bgr)
    lab, hsv = label_pixels(bgr, c)
    counts = np.bincount(lab, minlength=len(NAMES)).astype(np.float64)
    order = np.argsort(-counts, kind="stable")
    dom, sec = int(order[0]), int(order[1])

    # Two neighbouring hue classes (e.g. red/orange around the 12 deg border) are usually ONE color
    # split by a bin edge: decide by the circular mean hue of both instead of calling it a pattern.
    merged = False
    if (c.get("merge_adjacent", False) and counts[sec] / n >= 0.15
            and _adjacent(NAMES[dom], NAMES[sec], c)):
        union = (lab == dom) | (lab == sec)
        mean_h = _circular_mean_deg(hsv[union, 0].astype(np.float32) * 2.0)
        for name, start, end in c["hue_bins"]:
            if name in (NAMES[dom], NAMES[sec]) and _in_hue(np.array([mean_h]), start, end)[0]:
                lab[union] = IDX[name]
                merged = True
                break
        if merged:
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
    conf = color_confidence(share, sec_share, n, min_pixels, c)
    unknown = bool(n < c.get("unknown_min_pixels", 0)
                   or (not pattern and conf < c.get("unknown_conf", 0.0)))
    label = UNKNOWN if unknown else PATTERN if pattern else dom_name
    return {
        "upper_color": label,
        "color_name": dom_name,
        "base_color": NAMES[dom],
        "share": round(float(share), 3),
        "second_color": sec_name,
        "second_share": round(float(sec_share), 3),
        "mean_rgb": [int(round(x)) for x in mean_bgr[::-1]],
        "pattern": bool(pattern) and not unknown,
        "sure": bool(share >= c["sure_share"] and n >= min_pixels and not unknown),
        "unknown": unknown,
        "color_confidence": conf,
        "merged_hues": merged,
        "n_pixels": int(n),
        "n_pixels_in": int(n_in),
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


def exposure_gain(frame_bgr: np.ndarray, target_v: float, max_gain: float, percentile: float = 75.0,
                  step: int = 4) -> float:
    """Scene-relative exposure correction (like a camera's auto exposure): gain that brings the frame's
    `percentile` brightness (V = max channel) to `target_v`. Never darkens (>= 1), capped at max_gain.

    Underexposed frames otherwise push every dark-but-colored garment below v_black ("black").
    A genuinely black garment stays black: it is dark RELATIVE to the scene as well.
    """
    v = frame_bgr[::step, ::step].max(axis=2)
    ref = float(np.percentile(v, percentile))
    if ref <= 1.0:
        return 1.0
    return float(np.clip(target_v / ref, 1.0, max_gain))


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
