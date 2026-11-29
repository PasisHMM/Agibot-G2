import numpy as np

from g2_shirt_color.config import load_config
from g2_shirt_color.torso import is_facing, polygon_mask, torso_polygon

T = load_config()["torso"]


def kpts(shoulders=True, hips=True, face=True):
    k = np.zeros((17, 3), np.float32)
    if face:
        k[0] = (150, 50, 0.9)
        k[1] = (140, 45, 0.9)
        k[2] = (160, 45, 0.9)
    if shoulders:
        k[5] = (200, 100, 0.9)  # left shoulder (image right for a person facing us)
        k[6] = (100, 100, 0.9)
    if hips:
        k[11] = (190, 300, 0.9)
        k[12] = (110, 300, 0.9)
    return k


BOX = (80, 20, 220, 500)


def test_full_torso_shrunk_inside_quad():
    t = torso_polygon(kpts(), BOX, T, 0.5, (480, 640))
    assert t.method == "shoulders+hips"
    p = t.polygon
    assert p.shape == (4, 2)
    assert abs(p[:, 1].min() - (100 + 0.12 * 200)) < 0.5   # skip collar
    assert abs(p[:, 1].max() - (100 + 0.92 * 200)) < 0.5
    assert p[:, 0].min() > 100 + 0.15 * 100 and p[:, 0].max() < 200 - 0.15 * 100  # away from arms


def test_hips_missing_uses_shoulder_width():
    t = torso_polygon(kpts(hips=False), BOX, T, 0.5)
    assert t.method == "shoulders+box"
    expected_bottom = 100 + 1.4 * 100
    assert abs(t.polygon[:, 1].max() - (100 + 0.92 * (expected_bottom - 100))) < 0.5


def test_hips_missing_limited_by_box_bottom():
    t = torso_polygon(kpts(hips=False), (80, 20, 220, 160), T, 0.5)
    assert t.polygon[:, 1].max() <= 160


def test_shoulders_missing_skips_person():
    t = torso_polygon(kpts(shoulders=False), BOX, T, 0.5)
    assert t.polygon is None
    assert "no torso visible" in t.reason


def test_low_confidence_shoulder_skips_person():
    k = kpts()
    k[5, 2] = 0.3
    assert torso_polygon(k, BOX, T, 0.5).polygon is None


def test_tiny_person_skipped():
    k = kpts()
    k[5, :2] = (105, 100)
    t = torso_polygon(k, BOX, T, 0.5)
    assert t.polygon is None and "too small" in t.reason


def test_polygon_clipped_and_mask():
    k = kpts() + np.array([500, 0, 0], np.float32)
    t = torso_polygon(k, BOX, T, 0.5, (480, 640))
    assert t.polygon[:, 0].max() <= 639
    m = polygon_mask(t.polygon, (480, 640))
    assert m.dtype == np.uint8 and m.max() == 255 and m.sum() > 0


def test_facing():
    assert is_facing(kpts(), 0.5)
    assert not is_facing(kpts(face=False), 0.5)
