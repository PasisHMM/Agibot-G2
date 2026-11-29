import numpy as np
import pytest

from g2_shirt_color.color import PATTERN, classify_pixels, white_balance
from g2_shirt_color.config import load_config

C = load_config()["color"]


def solid(rgb, n=2000, noise=0.0, seed=0):
    px = np.tile(np.array(rgb[::-1], np.float32), (n, 1))
    if noise:
        px += np.random.default_rng(seed).normal(0, noise, px.shape)
    return np.clip(px, 0, 255).astype(np.uint8)


@pytest.mark.parametrize("rgb,name", [
    ((255, 0, 0), "red"),
    ((255, 128, 0), "orange"),
    ((255, 220, 0), "yellow"),
    ((0, 200, 0), "green"),
    ((64, 224, 208), "cyan"),
    ((0, 60, 255), "blue"),
    ((128, 0, 128), "purple"),
    ((255, 105, 180), "pink"),
    ((255, 192, 203), "pink"),
    ((139, 69, 19), "brown"),
    ((200, 180, 140), "beige"),
    ((10, 10, 10), "black"),
    ((40, 40, 45), "black"),
    ((128, 128, 128), "gray"),
    ((245, 245, 245), "white"),
])
def test_solid_colors(rgb, name):
    r = classify_pixels(solid(rgb, noise=4), C)
    assert r["base_color"] == name
    assert r["share"] > 0.9
    assert r["sure"] and not r["pattern"]


@pytest.mark.parametrize("rgb,expected", [
    ((20, 30, 100), "dark blue"),
    ((144, 238, 144), "light green"),
    ((135, 206, 235), "light blue"),
    ((255, 0, 0), "red"),
    ((139, 69, 19), "brown"),
    ((60, 30, 10), "dark brown"),
    ((128, 128, 128), "gray"),
])
def test_dark_light_prefix(rgb, expected):
    assert classify_pixels(solid(rgb), C)["upper_color"] == expected


def test_dark_lighting_keeps_hue():
    blue = np.array([0, 60, 255]) * 0.4
    r = classify_pixels(solid(blue, noise=3), C)
    assert r["base_color"] == "blue"
    assert r["upper_color"] == "dark blue"


def test_two_color_stripes():
    px = np.vstack([solid((220, 20, 20), 1000), solid((245, 245, 245), 1000)])
    r = classify_pixels(px, C)
    assert r["base_color"] in ("red", "white")
    assert {r["color_name"], r["second_color"]} == {"red", "white"}
    assert not r["pattern"]
    assert abs(r["share"] - 0.5) < 0.01
    assert r["second_share"] > 0.49


def test_three_color_pattern():
    px = np.vstack([solid((220, 20, 20), 680), solid((20, 160, 20), 660), solid((20, 40, 220), 660)])
    r = classify_pixels(px, C)
    assert r["pattern"]
    assert r["upper_color"] == PATTERN
    assert r["second_color"] is not None


def test_mean_rgb_and_empty():
    r = classify_pixels(solid((0, 200, 0)), C)
    assert r["mean_rgb"] == [0, 200, 0]
    assert classify_pixels(np.zeros((0, 3), np.uint8), C) is None


def test_few_pixels_not_sure():
    r = classify_pixels(solid((255, 0, 0), 20), C, min_pixels=150)
    assert r["base_color"] == "red" and not r["sure"]


def test_white_shirt_under_warm_light_with_white_balance():
    warm = np.array([1.0, 0.9, 0.75])  # RGB gains of warm indoor light
    frame = np.zeros((200, 200, 3), np.uint8)
    frame[:] = (np.array([150, 150, 150]) * warm)[::-1]          # gray wall
    frame[60:140, 60:140] = (np.array([245, 245, 245]) * warm)[::-1]  # white shirt
    torso = frame[60:140, 60:140].reshape(-1, 3)
    assert classify_pixels(torso, C)["base_color"] == "beige"  # the problem
    bg = np.full((200, 200), 255, np.uint8)
    bg[60:140, 60:140] = 0
    fixed = white_balance(frame, 1.4, bg)[60:140, 60:140].reshape(-1, 3)
    assert classify_pixels(fixed, C)["base_color"] == "white"


def test_white_balance_keeps_neutral_frame():
    frame = np.full((50, 50, 3), 128, np.uint8)
    assert np.array_equal(white_balance(frame, 1.4), frame)
