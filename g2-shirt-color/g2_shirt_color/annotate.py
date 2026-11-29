"""Annotated output image: box, keypoints, torso polygon, label and color swatch."""
from __future__ import annotations

import cv2
import numpy as np

_SKELETON = [(5, 6), (5, 11), (6, 12), (11, 12), (5, 7), (7, 9), (6, 8), (8, 10), (0, 1), (0, 2)]


def _text(img, txt, org, scale=0.5, color=(255, 255, 255)):
    cv2.putText(img, txt, org, cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), 3, cv2.LINE_AA)
    cv2.putText(img, txt, org, cv2.FONT_HERSHEY_SIMPLEX, scale, color, 1, cv2.LINE_AA)


def draw(frame_bgr: np.ndarray, result: dict, kpt_conf: float = 0.5, extra_lines=()) -> np.ndarray:
    img = frame_bgr.copy()
    for p in result["persons"]:
        is_target = p["person"] == result.get("target")
        color = (0, 220, 0) if is_target else (0, 200, 255) if p["status"] == "ok" else (128, 128, 128)
        x1, y1, x2, y2 = (int(v) for v in p["box"])
        cv2.rectangle(img, (x1, y1), (x2, y2), color, 3 if is_target else 1)
        k = np.asarray(p["kpts"])
        for a, b in _SKELETON:
            if k[a, 2] >= kpt_conf and k[b, 2] >= kpt_conf:
                cv2.line(img, tuple(int(v) for v in k[a, :2]), tuple(int(v) for v in k[b, :2]), (255, 200, 0), 1)
        for x, y, c in k[:13]:
            if c >= kpt_conf:
                cv2.circle(img, (int(x), int(y)), 3, (255, 0, 255), -1)
        if p["torso"] is not None:
            cv2.polylines(img, [np.round(np.asarray(p["torso"])).astype(np.int32)], True, (0, 255, 255), 2)
        if p["status"] == "ok":
            label = f"{p['person']}: {p['upper_color']} {int(round(p['share'] * 100))}%"
            r, g, b = p["mean_rgb"]
            sw = (x1, max(0, y1 - 22))
            cv2.rectangle(img, sw, (sw[0] + 18, sw[1] + 18), (b, g, r), -1)
            cv2.rectangle(img, sw, (sw[0] + 18, sw[1] + 18), (255, 255, 255), 1)
            _text(img, label, (x1 + 22, max(14, y1 - 8)), 0.5, color)
        else:
            _text(img, f"{p['person']}: {p['reason']}", (x1, max(14, y1 - 8)), 0.45, color)
    lines = list(extra_lines)
    if result.get("sentence"):
        lines.append(result["sentence"])
    h = img.shape[0]
    if lines:
        top = max(0, h - 10 - 20 * len(lines) - 6)
        img[top:] = (img[top:] * 0.4).astype(np.uint8)  # dark band behind the text
    for i, line in enumerate(reversed(lines)):
        _text(img, line, (8, h - 10 - 20 * i), 0.5)
    return img
