"""Upper-garment type from what we already have (pose keypoints + pixels), no extra model.

Rules (per person, only when the torso color was measured):
  sleeves      forearm (elbow -> wrist) and upper arm (shoulder -> elbow) pixels are compared with the torso:
               forearm skin + upper arm fabric  -> short sleeves      -> "t-shirt"
               forearm skin + upper arm skin    -> no sleeves         -> "sleeveless top"
               forearm = torso fabric           -> long sleeves       -> "long-sleeved top"
               forearm another color            -> no decision (could be a sleeve OR skin the skin test missed)
  open front   the torso's middle strip differs from both side strips while the sides match each other
               (an open jacket / cardigan over another top)            -> "jacket" (color = the side strips)
Anything not clear -> "top". The type is a cautious guess: the sentence says "top" rather than a wrong word.

Skin tones: the YCrCb skin range (Chai & Ngan: Cr 133-173, Cb 77-127) uses chroma, not brightness, so it covers
light to very dark skin in normal light (tests/test_garment.py checks seven tones). It fails for the deepest tones
in dark / backlit frames. A missed skin test must never turn into a wrong word, so "long sleeves" needs POSITIVE
evidence (the forearm matches the torso fabric) and is not trusted on very dark clothing, where dark skin and
dark fabric look alike. Then the word is the neutral "top".
Known limits: skin-colored garments (beige, light brown, orange, pink) -> sleeves "unknown". Arms behind the back
or crossed are skipped.
"""
from __future__ import annotations

from collections import Counter

import cv2
import numpy as np

from .color import apply_gains, classify_pixels
from .torso import L_ELBOW, L_SHOULDER, L_WRIST, R_ELBOW, R_SHOULDER, R_WRIST, _bilinear

GARMENT_WORDS = {"short": "t-shirt", "none": "sleeveless top", "long": "long-sleeved top"}
SKIN_LIKE_COLORS = ("beige", "brown", "orange", "pink")

DEFAULTS = {
    "enabled": True,
    "patch_ratio": 0.07,          # sample radius around arm points = ratio x shoulder width
    "skin_share": 0.55,           # share of skin pixels that makes a segment "skin"
    "same_de": 22.0,              # Lab distance (CIE76) below -> same fabric as the torso
    "min_v": 35,                  # arm pixels darker than this (median V) -> too dark to judge
    "open_center_de": 28.0,       # middle strip vs sides at least this different
    "open_sides_de": 16.0,        # ... while the two sides are at most this different
    "dark_torso_v": 70,           # torso median V below this: "same fabric" forearm is not trusted (dark skin vs
                                  # black clothing cannot be told apart) -> no long-sleeve decision
}


def _lab(pixels_bgr: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(pixels_bgr.reshape(-1, 1, 3), cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32) \
        * np.array([100 / 255, 1, 1], np.float32) - np.array([0, 128, 128], np.float32)


def _de(a_bgr: np.ndarray, b_bgr: np.ndarray) -> float:
    """CIE76 distance between the medians of two pixel sets."""
    return float(np.linalg.norm(np.median(_lab(a_bgr), axis=0) - np.median(_lab(b_bgr), axis=0)))


def _skin_share(pixels_bgr: np.ndarray) -> float:
    ycc = cv2.cvtColor(pixels_bgr.reshape(-1, 1, 3), cv2.COLOR_BGR2YCrCb).reshape(-1, 3)
    skin = (ycc[:, 1] >= 133) & (ycc[:, 1] <= 173) & (ycc[:, 2] >= 77) & (ycc[:, 2] <= 127)
    return float(skin.mean()) if len(skin) else 0.0


def _segment_pixels(frame: np.ndarray, p0: np.ndarray, p1: np.ndarray, t0: float, t1: float, r: int,
                    n: int = 5) -> np.ndarray:
    """Pixels in small squares at n points between p0 and p1 (fractions t0..t1 of the segment)."""
    h, w = frame.shape[:2]
    out = []
    for t in np.linspace(t0, t1, n):
        x, y = (p0 + t * (p1 - p0)).round().astype(int)
        if 0 <= x < w and 0 <= y < h:
            out.append(frame[max(0, y - r):y + r + 1, max(0, x - r):x + r + 1].reshape(-1, 3))
    return np.concatenate(out) if out else np.empty((0, 3), np.uint8)


def classify_segment(pix: np.ndarray, torso_pix: np.ndarray, c: dict) -> str:
    """'skin' | 'same' (torso fabric) | 'other' (other fabric) | 'unknown' (too few / too dark)."""
    if len(pix) < 20:
        return "unknown"
    if float(np.median(pix.max(axis=1))) < c["min_v"]:
        return "unknown"
    if _skin_share(pix) >= c["skin_share"]:
        return "skin"
    return "same" if _de(pix, torso_pix) <= c["same_de"] else "other"


def sleeves(frame: np.ndarray, k: np.ndarray, torso_pix: np.ndarray, kpt_conf: float, c: dict,
            gains=None, skin_unreliable: bool = False) -> tuple[str, list]:
    """('short' | 'long' | 'none' | 'unknown', per-arm evidence)."""
    ok = k[:, 2] >= kpt_conf
    if not (ok[L_SHOULDER] and ok[R_SHOULDER]):
        return "unknown", []
    sw = float(np.linalg.norm(k[L_SHOULDER, :2] - k[R_SHOULDER, :2]))
    r = max(1, int(round(c["patch_ratio"] * sw)))
    votes, evidence = [], []
    dark_torso = len(torso_pix) > 0 and float(np.median(torso_pix.max(axis=1))) < c["dark_torso_v"]
    for s, e, wr in ((L_SHOULDER, L_ELBOW, L_WRIST), (R_SHOULDER, R_ELBOW, R_WRIST)):
        if not (ok[e] and ok[wr]):
            continue
        fore = apply_gains(_segment_pixels(frame, k[e, :2], k[wr, :2], 0.25, 0.7, r), gains)
        upper = apply_gains(_segment_pixels(frame, k[s, :2], k[e, :2], 0.45, 0.85, r), gains)
        f_cls, u_cls = classify_segment(fore, torso_pix, c), classify_segment(upper, torso_pix, c)
        evidence.append({"forearm": f_cls, "upper_arm": u_cls})
        if f_cls == "unknown":
            continue
        if f_cls == "skin":
            if skin_unreliable:
                continue
            votes.append("none" if u_cls == "skin" else "short")
        elif f_cls == "same" and not dark_torso:
            votes.append("long")
        # "other": a sleeve of another color, or skin the test missed -> no vote (never a wrong word)
    if not votes or len(set(votes)) > 1:
        return "unknown", evidence
    return votes[0], evidence


def _strip_pixels(frame: np.ndarray, poly: np.ndarray, u0: float, u1: float, nu: int = 4, nv: int = 10) -> np.ndarray:
    a, b, cc, d = (np.asarray(p, np.float32) for p in poly)
    h, w = frame.shape[:2]
    pts = [_bilinear(a, b, cc, d, u, v) for u in np.linspace(u0, u1, nu) for v in np.linspace(0.15, 0.85, nv)]
    pix = [frame[int(round(y)), int(round(x))] for x, y in pts if 0 <= round(x) < w and 0 <= round(y) < h]
    return np.asarray(pix, np.uint8).reshape(-1, 3)


def open_front(frame: np.ndarray, poly: np.ndarray, c: dict, gains=None) -> dict | None:
    """{'outer_bgr': side pixels, 'inner_bgr': middle pixels} if the torso looks like an open jacket."""
    left = apply_gains(_strip_pixels(frame, poly, 0.04, 0.24), gains)
    mid = apply_gains(_strip_pixels(frame, poly, 0.40, 0.60), gains)
    right = apply_gains(_strip_pixels(frame, poly, 0.76, 0.96), gains)
    if min(len(left), len(mid), len(right)) < 20:
        return None
    if _de(left, right) > c["open_sides_de"]:
        return None
    sides = np.concatenate([left, right])
    if _de(mid, sides) < c["open_center_de"]:
        return None
    return {"outer_bgr": sides, "inner_bgr": mid}


def analyze_garment(frame: np.ndarray, k: np.ndarray, poly: np.ndarray, torso_pix: np.ndarray, col: dict,
                    cfg: dict, kpt_conf: float, gains=None) -> dict:
    """Garment record for one person: type word, sleeves, open front, colors to say."""
    c = {**DEFAULTS, **(cfg.get("garment") or {})}
    k = np.asarray(k, np.float32)
    base = col.get("base_color") or col.get("upper_color")
    skin_unreliable = base in SKIN_LIKE_COLORS
    sl, evidence = sleeves(frame, k, torso_pix, kpt_conf, c, gains, skin_unreliable)
    rec = {"sleeves": sl, "open_front": False, "type": GARMENT_WORDS.get(sl, "top"), "color": col.get("upper_color"),
           "arms": evidence}
    if not col.get("pattern"):
        of = open_front(frame, poly, c, gains)
        if of is not None:
            outer = classify_pixels(of["outer_bgr"], cfg["color"], 1)
            inner = classify_pixels(of["inner_bgr"], cfg["color"], 1)
            if outer and outer["upper_color"] not in ("unknown", "multicolor / pattern"):
                rec.update(open_front=True, type="jacket", color=outer["upper_color"],
                           inner_color=None if inner is None else inner["upper_color"])
    return rec


def vote_garment(records: list[dict | None]) -> dict | None:
    """Burst: most frequent type among frames; 'top' only if nothing else was seen."""
    recs = [r for r in records if r]
    if not recs:
        return None
    best, n = Counter(r["type"] for r in recs).most_common(1)[0]
    if n * 2 <= len(recs):          # no majority -> say the neutral word
        return dict(recs[-1], type="top", sleeves="unknown", open_front=False, color=recs[-1].get("color"))
    return next(r for r in reversed(recs) if r["type"] == best)
