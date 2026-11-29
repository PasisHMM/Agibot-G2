"""ros_image conversions, tested with fake Image objects (no ROS needed)."""
from types import SimpleNamespace

import numpy as np
import pytest

from ros_image import bgr_to_fields, depth_to_meters, image_to_bgr


def msg(arr, encoding, pad=0, bigendian=False):
    h, w = arr.shape[:2]
    row = arr.reshape(h, -1).view(np.uint8)
    if pad:
        row = np.hstack([row, np.zeros((h, pad), np.uint8)])
    return SimpleNamespace(height=h, width=w, encoding=encoding, is_bigendian=int(bigendian),
                           step=row.shape[1], data=row.tobytes())


def test_rgb8_to_bgr_with_row_padding():
    rgb = np.zeros((4, 5, 3), np.uint8)
    rgb[..., 0] = 200  # red
    out = image_to_bgr(msg(rgb, "rgb8", pad=3))
    assert out.shape == (4, 5, 3)
    assert (out[..., 2] == 200).all() and (out[..., 0] == 0).all()


def test_bgr8_mono8_bgra8():
    bgr = np.random.default_rng(0).integers(0, 255, (3, 4, 3), dtype=np.uint8)
    assert np.array_equal(image_to_bgr(msg(bgr, "bgr8")), bgr)
    mono = np.full((3, 4), 77, np.uint8)
    assert (image_to_bgr(msg(mono, "mono8")) == 77).all()
    bgra = np.dstack([bgr, np.full((3, 4), 255, np.uint8)])
    assert np.array_equal(image_to_bgr(msg(bgra, "bgra8")), bgr)


def test_unsupported_encoding():
    with pytest.raises(ValueError):
        image_to_bgr(msg(np.zeros((2, 2, 3), np.uint8), "yuv422"))


def test_depth_16uc1_and_32fc1():
    d16 = np.full((2, 3), 2500, np.uint16)
    assert np.allclose(depth_to_meters(msg(d16, "16UC1")), 2.5)
    d16be = d16.astype(">u2")
    assert np.allclose(depth_to_meters(msg(d16be, "16UC1", bigendian=True)), 2.5)
    d32 = np.array([[1.5, np.nan], [np.inf, 0.7]], np.float32)
    out = depth_to_meters(msg(d32, "32FC1"))
    assert np.allclose(out, [[1.5, 0.0], [0.0, 0.7]])


def test_bgr_to_fields_roundtrip():
    bgr = np.random.default_rng(1).integers(0, 255, (6, 7, 3), dtype=np.uint8)
    f = bgr_to_fields(bgr)
    back = image_to_bgr(SimpleNamespace(**f))
    assert np.array_equal(back, bgr)
