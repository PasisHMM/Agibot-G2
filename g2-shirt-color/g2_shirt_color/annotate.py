"""Annotated output image: box, keypoints, torso polygon, label and color swatch.

Every element can be switched off through `opts` (configs/default.yaml -> annotate:), so the overlay stays
readable at 640 x 400.
"""
from __future__ import annotations

import cv2
import numpy as np

_SKELETON = [(5, 6), (5, 11), (6, 12), (11, 12), (5, 7), (7, 9), (6, 8), (8, 10), (0, 1), (0, 2)]
DEFAULT_OPTS = {"skeleton": True, "torso": True, "track_id": True, "det_conf": True,
                "color_conf": True, "distance": True, "sentence": True, "font_scale": 0.45}


def _text(img, txt, org, scale=0.5, color=(255, 255, 255)):
    cv2.putText(img, txt, org, cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), 3, cv2.LINE_AA)
    cv2.putText(img, txt, org, cv2.FONT_HERSHEY_SIMPLEX, scale, color, 1, cv2.LINE_AA)


def person_label(p: dict, o: dict) -> str:
    """'#3 red 91% d.88 c.74 2.1m' (track id, color, share, detection / color confidence, distance)."""
    ident = f"#{p['track_id']}" if o["track_id"] and p.get("track_id") is not None else str(p["person"])
    parts = [ident]
    if p["status"] == "ok":
        parts.append(f"{p['upper_color']} {int(round(p.get('share', 0) * 100))}%")
    else:
        parts.append(p.get("reason", ""))
    if o["det_conf"]:
        parts.append(f"d{p['conf']:.2f}")
    if o["color_conf"] and p.get("color_confidence") is not None:
        parts.append(f"c{p['color_confidence']:.2f}")
    if o["distance"] and p.get("distance_m") is not None:
        parts.append(f"{p['distance_m']:.1f}m")
    return " ".join(parts)


def draw(frame_bgr: np.ndarray, result: dict, kpt_conf: float = 0.5, extra_lines=(), opts=None) -> np.ndarray:
    o = dict(DEFAULT_OPTS, **(opts or {}))
    fs = float(o["font_scale"])
    img = frame_bgr.copy()
    for p in result["persons"]:
        is_target = p["person"] == result.get("target")
        color = (0, 220, 0) if is_target else (0, 200, 255) if p["status"] == "ok" else (128, 128, 128)
        x1, y1, x2, y2 = (int(v) for v in p["box"])
        cv2.rectangle(img, (x1, y1), (x2, y2), color, 3 if is_target else 1)
        if o["skeleton"] and p.get("kpts") is not None:
            k = np.asarray(p["kpts"])
            for a, b in _SKELETON:
                if k[a, 2] >= kpt_conf and k[b, 2] >= kpt_conf:
                    cv2.line(img, tuple(int(v) for v in k[a, :2]), tuple(int(v) for v in k[b, :2]), (255, 200, 0), 1)
            for x, y, c in k[:13]:
                if c >= kpt_conf:
                    cv2.circle(img, (int(x), int(y)), 3, (255, 0, 255), -1)
        if o["torso"] and p.get("torso") is not None:
            cv2.polylines(img, [np.round(np.asarray(p["torso"])).astype(np.int32)], True, (0, 255, 255), 2)
        label = person_label(p, o) + ("  TARGET" if is_target else "")
        ty = max(14, y1 - 8)
        tx = x1
        if p["status"] == "ok" and p.get("mean_rgb"):
            r, g, b = p["mean_rgb"]
            sw = (x1, max(0, y1 - 22))
            cv2.rectangle(img, sw, (sw[0] + 18, sw[1] + 18), (b, g, r), -1)
            cv2.rectangle(img, sw, (sw[0] + 18, sw[1] + 18), (255, 255, 255), 1)
            tx = x1 + 22
        # keep the label inside the frame
        (tw, _), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, fs, 1)
        tx = max(0, min(tx, img.shape[1] - tw - 2))
        _text(img, label, (tx, ty), fs, color)
    lines = list(extra_lines)
    if o["sentence"] and result.get("sentence"):
        lines.append(result["sentence"])
    h = img.shape[0]
    if lines:
        top = max(0, h - 10 - 20 * len(lines) - 6)
        img[top:] = (img[top:] * 0.4).astype(np.uint8)  # dark band behind the text
    for i, line in enumerate(reversed(lines)):
        _text(img, line, (8, h - 10 - 20 * i), 0.5)
    return img
