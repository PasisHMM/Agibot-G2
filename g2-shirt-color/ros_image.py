"""sensor_msgs/Image <-> NumPy without cv_bridge (avoids the NumPy 1.x/2.x clash of apt cv_bridge).

Works on any object with the Image fields (height, width, encoding, is_bigendian, step, data),
so it can be unit-tested without ROS.
"""
from __future__ import annotations

import cv2
import numpy as np

_CHANNELS = {"rgb8": 3, "bgr8": 3, "rgba8": 4, "bgra8": 4, "mono8": 1, "8UC1": 1, "8UC3": 3}


def _rows(msg, dtype, channels: int) -> np.ndarray:
    item = np.dtype(dtype).itemsize
    buf = np.frombuffer(bytes(msg.data), dtype=np.uint8).reshape(msg.height, msg.step)
    row = buf[:, : msg.width * channels * item].copy()
    arr = row.view(np.dtype(dtype).newbyteorder(">" if msg.is_bigendian else "<"))
    return arr.reshape(msg.height, msg.width, channels) if channels > 1 else arr.reshape(msg.height, msg.width)


def image_to_bgr(msg) -> np.ndarray:
    """Color/mono Image -> BGR uint8 (H, W, 3)."""
    enc = msg.encoding.lower() if msg.encoding.lower() in _CHANNELS else msg.encoding
    if enc not in _CHANNELS:
        raise ValueError(f"unsupported image encoding {msg.encoding!r}")
    img = _rows(msg, np.uint8, _CHANNELS[enc])
    if enc == "rgb8":
        return cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
    if enc == "rgba8":
        return cv2.cvtColor(img, cv2.COLOR_RGBA2BGR)
    if enc == "bgra8":
        return cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
    if enc in ("mono8", "8UC1"):
        return cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    return np.ascontiguousarray(img)


def depth_to_meters(msg) -> np.ndarray:
    """Depth Image (16UC1 / mono16 in mm, or 32FC1 in m) -> float32 meters; invalid -> 0."""
    enc = msg.encoding.upper()
    if enc in ("16UC1", "MONO16"):
        d = _rows(msg, np.uint16, 1).astype(np.float32) * 0.001
    elif enc == "32FC1":
        d = _rows(msg, np.float32, 1).astype(np.float32)
    else:
        raise ValueError(f"unsupported depth encoding {msg.encoding!r}")
    d[~np.isfinite(d)] = 0.0
    return d


def bgr_to_fields(bgr: np.ndarray) -> dict:
    """BGR uint8 image -> keyword fields for sensor_msgs/Image (encoding bgr8)."""
    h, w = bgr.shape[:2]
    return {"height": h, "width": w, "encoding": "bgr8", "is_bigendian": 0,
            "step": w * 3, "data": np.ascontiguousarray(bgr).tobytes()}
