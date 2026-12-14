"""Robustness additions of the color module: unknown, confidence, chroma, trimming, hue-edge merge."""
import numpy as np

from g2_shirt_color.color import PATTERN, UNKNOWN, classify_pixels, color_confidence
from g2_shirt_color.config import load_config

C = load_config()["color"]


def solid(rgb, n=2000, noise=0.0, seed=0):
    px = np.tile(np.array(rgb[::-1], np.float32), (n, 1))
    if noise:
        px += np.random.default_rng(seed).normal(0, noise, px.shape)
    return np.clip(px, 0, 255).astype(np.uint8)


def test_confidence_high_for_clean_color_low_for_tie():
    r = classify_pixels(solid((0, 60, 255), noise=4), C, min_pixels=150)
    assert r["color_confidence"] > 0.85 and not r["unknown"]
    assert color_confidence(0.5, 0.5, 2000, 150, C) == 0.3


def test_unknown_when_too_few_pixels():
    r = classify_pixels(solid((255, 0, 0), 20), C, min_pixels=150)
    assert r["upper_color"] == UNKNOWN and r["unknown"] and not r["sure"]
    assert r["base_color"] == "red"          # the raw evidence is still reported


def test_unknown_when_two_colors_tie_without_pattern():
    px = np.vstack([solid((220, 20, 20), 700), solid((20, 40, 220), 690), solid((20, 160, 20), 610)])
    r = classify_pixels(px, C, min_pixels=150)
    assert r["upper_color"] in (PATTERN, UNKNOWN)   # never a confident single color


def test_dull_dark_pixels_are_achromatic_not_colored():
    # (70, 60, 55): s=55, v=70 -> chroma 15 -> gray family, not brown/orange from noisy hue
    r = classify_pixels(solid((70, 64, 60), noise=2), C)
    assert r["base_color"] in ("gray", "black")


def test_highlights_and_shadows_trimmed():
    shirt = solid((20, 40, 200), 1800, noise=3)
    highlights = solid((250, 250, 250), 90)
    shadows = solid((5, 5, 5), 90)
    r = classify_pixels(np.vstack([shirt, highlights, shadows]), C, min_pixels=150)
    assert r["base_color"] == "blue"
    assert r["n_pixels"] < r["n_pixels_in"]
    assert r["shares"]["blue"] > 0.97


def test_red_orange_border_merged_by_mean_hue():
    # hues around the 12 deg red/orange edge: 8 deg and 15 deg -> mean ~11.5 -> red, one color
    a = solid((255, 34, 0), 1000)   # ~8 deg
    b = solid((255, 64, 0), 1000)   # ~15 deg
    r = classify_pixels(np.vstack([a, b]), C, min_pixels=150)
    assert r["merged_hues"] and r["base_color"] in ("red", "orange")
    assert r["share"] > 0.95 and not r["pattern"]


def test_black_white_gray_separation():
    assert classify_pixels(solid((25, 25, 25), noise=3), C)["base_color"] == "black"
    assert classify_pixels(solid((120, 120, 125), noise=3), C)["base_color"] == "gray"
    assert classify_pixels(solid((235, 235, 240), noise=3), C)["base_color"] == "white"


def test_shadowed_red_shirt_stays_red():
    lit = solid((200, 20, 25), 1200, noise=4)
    shade = solid((110, 10, 14), 800, noise=4)  # same fabric in shadow
    r = classify_pixels(np.vstack([lit, shade]), C, min_pixels=150)
    assert r["base_color"] == "red" and not r["unknown"]
