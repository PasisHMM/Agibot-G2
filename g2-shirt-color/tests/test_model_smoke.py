"""Smoke test with the real YOLO-pose model on Ultralytics' bundled sample images.

Skipped when the model file has not been downloaded (python scripts/download_models.py).
"""
from pathlib import Path

import cv2
import pytest

from g2_shirt_color import ShirtColorYOLO, load_config
from g2_shirt_color.config import resolve_path

cfg = load_config()
MODEL = resolve_path(cfg["model"]["path"])
pytestmark = pytest.mark.skipif(not MODEL.is_file(), reason="model not downloaded")


def _asset(name):
    import ultralytics
    return Path(ultralytics.__file__).parent / "assets" / name


def test_bus_image_people_with_torso():
    sc = ShirtColorYOLO(cfg)
    r = sc(cv2.imread(str(_asset("bus.jpg"))))
    ok = [p for p in r["persons"] if p["status"] == "ok"]
    assert len(r["persons"]) >= 3
    assert len(ok) >= 2
    assert r["target"] is not None
    assert all(p["upper_color"] for p in ok)
    assert r["timings_ms"]["total"] > 0
