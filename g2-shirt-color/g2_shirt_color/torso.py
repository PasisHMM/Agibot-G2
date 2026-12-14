"""Torso region from COCO-17 keypoints (our module, step 2)."""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

NOSE, L_EYE, R_EYE = 0, 1, 2
L_SHOULDER, R_SHOULDER = 5, 6
L_HIP, R_HIP = 11, 12


@dataclass
class Torso:
    polygon: np.ndarray | None  # (4, 2) float32: top-a, top-b, bottom-b, bottom-a
    method: str                 # "shoulders+hips" | "shoulders+box" | "none"
    reason: str = ""            # why polygon is None


def _bilinear(a, b, c, d, u: float, v: float) -> np.ndarray:
    """Point in quad a(top-left) b(top-right) c(bottom-right) d(bottom-left)."""
    top = (1 - u) * a + u * b
    bottom = (1 - u) * d + u * c
    return (1 - v) * top + v * bottom


def torso_polygon(kpts: np.ndarray, box, cfg: dict, kpt_conf: float, image_shape=None) -> Torso:
    """Build the shrunken torso quadrilateral.

    kpts: (17, 3) array of x, y, confidence. box: x1, y1, x2, y2.
    cfg: the "torso" config section.
    """
    kpts = np.asarray(kpts, dtype=np.float32)
    ok = kpts[:, 2] >= kpt_conf
    if not (ok[L_SHOULDER] and ok[R_SHOULDER]):
        return Torso(None, "none", "no torso visible (shoulders not detected)")

    ls, rs = kpts[L_SHOULDER, :2], kpts[R_SHOULDER, :2]
    shoulder_w = float(np.linalg.norm(rs - ls))
    if shoulder_w < cfg["min_shoulder_px"]:
        return Torso(None, "none", "person too small or turned sideways")

    hips_ok = bool(ok[L_HIP] and ok[R_HIP])
    if hips_ok:
        # unreliable pose: hips (almost) at shoulder height -> ignore them
        drop = (kpts[L_HIP, 1] + kpts[R_HIP, 1]) / 2 - (ls[1] + rs[1]) / 2
        hips_ok = drop >= cfg.get("min_hip_drop_ratio", 0.0) * shoulder_w
    if hips_ok:
        lh, rh = kpts[L_HIP, :2], kpts[R_HIP, :2]
        method = "shoulders+hips"
    else:
        # Hips missing (person close to the camera): torso height from shoulder width,
        # limited by the bottom of the person box.
        height = cfg["height_ratio"] * shoulder_w
        bottom_y = min(float(box[3]), max(ls[1], rs[1]) + height)
        lh = np.array([ls[0], bottom_y], dtype=np.float32)
        rh = np.array([rs[0], bottom_y], dtype=np.float32)
        method = "shoulders+box"

    s, t, b = cfg["shrink_side"], cfg["shrink_top"], 1.0 - cfg["shrink_bottom"]
    poly = np.array(
        [
            _bilinear(ls, rs, rh, lh, s, t),
            _bilinear(ls, rs, rh, lh, 1 - s, t),
            _bilinear(ls, rs, rh, lh, 1 - s, b),
            _bilinear(ls, rs, rh, lh, s, b),
        ],
        dtype=np.float32,
    )
    if image_shape is not None:
        h, w = image_shape[:2]
        poly[:, 0] = np.clip(poly[:, 0], 0, w - 1)
        poly[:, 1] = np.clip(poly[:, 1], 0, h - 1)
    height_px = float(np.linalg.norm((poly[3] + poly[2]) / 2 - (poly[0] + poly[1]) / 2))
    if height_px < 3:
        return Torso(None, "none", "no torso visible (region too small)")
    return Torso(poly, method)


def polygon_mask(poly: np.ndarray, shape) -> np.ndarray:
    """uint8 mask (0/255) of the polygon, shape = image shape."""
    mask = np.zeros(shape[:2], dtype=np.uint8)
    cv2.fillPoly(mask, [np.round(poly).astype(np.int32)], 255)
    return mask


L_ELBOW, R_ELBOW, L_WRIST, R_WRIST = 7, 8, 9, 10


def arm_mask(kpts: np.ndarray, shape, kpt_conf: float, width_ratio: float,
             offset=(0, 0), torso_poly: np.ndarray | None = None) -> np.ndarray | None:
    """uint8 mask (255 = arm) of confident elbow-wrist segments, thickness width_ratio x shoulder width.

    Used to remove forearms / hands that CROSS the torso (skin, sleeves of another color). With
    `torso_poly` (image coordinates) only segments whose midpoint lies inside the torso are drawn, so arms
    hanging at the sides never remove torso pixels. `offset` (x0, y0) is subtracted from the keypoints
    (mask of a crop). None if no arm qualifies.
    """
    kpts = np.asarray(kpts, dtype=np.float32)
    ok = kpts[:, 2] >= kpt_conf
    if not (ok[L_SHOULDER] and ok[R_SHOULDER]):
        return None
    sw = float(np.linalg.norm(kpts[L_SHOULDER, :2] - kpts[R_SHOULDER, :2]))
    thick = max(2, int(round(width_ratio * sw)))
    mask = np.zeros(shape[:2], dtype=np.uint8)
    drawn = False
    off = np.asarray(offset, dtype=np.float32)
    for a, b in ((L_ELBOW, L_WRIST), (R_ELBOW, R_WRIST)):
        if ok[a] and ok[b]:
            if torso_poly is not None:
                mid = tuple(float(v) for v in (kpts[a, :2] + kpts[b, :2]) / 2)
                if cv2.pointPolygonTest(np.asarray(torso_poly, np.float32).reshape(-1, 1, 2), mid, False) < 0:
                    continue
            pa = tuple(int(round(v)) for v in kpts[a, :2] - off)
            pb = tuple(int(round(v)) for v in kpts[b, :2] - off)
            cv2.line(mask, pa, pb, 255, thick)
            cv2.circle(mask, pb, thick, 255, -1)  # hand around the wrist
            drawn = True
    return mask if drawn else None


def is_facing(kpts: np.ndarray, conf: float) -> bool:
    """Nose and both eyes visible -> person faces the camera."""
    kpts = np.asarray(kpts)
    return bool(np.all(kpts[[NOSE, L_EYE, R_EYE], 2] >= conf))
