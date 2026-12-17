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


# ---------------------------------------------------------------- dark chromatic clothing vs genuine black
# Labeled pixel colors (RGB) of dark garments as measured in underexposed real frames (2026-12-14 diagnostics:
# dark red tunic ~ (47, 15, 17), brown apron, green hood ~ (24, 28, 17)) and of black fabric with sensor noise.
import pytest  # noqa: E402

from g2_shirt_color import ShirtColorYOLO  # noqa: E402
from g2_shirt_color.color import exposure_gain  # noqa: E402


@pytest.mark.parametrize("rgb,base", [
    ((20, 25, 48), "blue"),      # navy
    ((47, 15, 17), "red"),       # dark red (measured)
    ((18, 46, 22), "green"),     # dark green
    ((45, 28, 14), "brown"),     # dark brown leather
    ((55, 18, 50), "purple"),    # dark purple
])
def test_dark_chromatic_keeps_hue(rgb, base):
    r = classify_pixels(solid(rgb, noise=2), C, min_pixels=150)
    assert r["base_color"] == base and r["upper_color"].startswith(("dark ", base)), r["upper_color"]


@pytest.mark.parametrize("rgb,noise", [((8, 8, 9), 3), ((18, 18, 20), 3), ((30, 30, 33), 4), ((14, 13, 18), 4),
                                       ((40, 38, 42), 3)])
def test_genuine_black_stays_black(rgb, noise):
    r = classify_pixels(solid(rgb, noise=noise, seed=3), C, min_pixels=150)
    assert r["base_color"] == "black", r["shares"]


def test_very_dark_noise_never_colored():
    # below dark_v_min every pixel is black, whatever the noisy hue
    r = classify_pixels(solid((6, 3, 12), noise=3), C, min_pixels=150)
    assert r["base_color"] == "black"


def _scene(bg, shirt):
    frame = np.zeros((400, 640, 3), np.uint8)
    frame[:] = bg[::-1]
    frame[100:300, 100:200] = shirt[::-1]
    k = np.zeros((17, 3), np.float32)
    k[[0, 1, 2]] = [(150, 60, 0.9), (145, 55, 0.9), (155, 55, 0.9)]
    k[5], k[6], k[11], k[12] = (195, 100, 0.9), (105, 100, 0.9), (190, 300, 0.9), (110, 300, 0.9)
    return frame, [{"box": [90, 40, 210, 390], "conf": 0.9, "kpts": k, "track_id": 1}]


@pytest.mark.parametrize("bg,shirt,base", [
    ((28, 26, 24), (30, 9, 10), "red"),      # underexposed scene, dark red: exposure gain + dark-chroma rule
    ((28, 26, 24), (12, 15, 30), "blue"),    # underexposed scene, navy
    ((28, 26, 24), (6, 6, 7), "black"),      # underexposed scene, black stays black (dark relative to scene)
    ((170, 165, 160), (18, 18, 20), "black"),  # normal exposure, black
    ((170, 165, 160), (22, 26, 52), "blue"),   # normal exposure, navy
])
def test_pipeline_exposure_dark_vs_black(bg, shirt, base):
    from g2_shirt_color import load_config as lc
    sc = ShirtColorYOLO(lc(), load_model=False)
    frame, dets = _scene(bg, shirt)
    p = sc.analyze_detections(frame, dets)["persons"][0]
    assert p["base_color"] == base, (p["upper_color"], p["shares"])


def test_exposure_gain_never_darkens_and_is_capped():
    bright = np.full((40, 40, 3), 200, np.uint8)
    dark = np.full((40, 40, 3), 10, np.uint8)
    assert exposure_gain(bright, 140, 4.0) == 1.0
    assert exposure_gain(dark, 140, 4.0) == 4.0
    assert exposure_gain(np.zeros((40, 40, 3), np.uint8), 140, 4.0) == 1.0


# --- exposure_ref: face (backup for backlit people, lab plan 2026-12-18) --------------------------------------
# Real G2 run 2026-12-16: bright background -> frame-wide gain 1.0, gray shirt measured RGB ~(48, 50, 50) -> "black".
def _face_scene(bg, face, shirt):
    frame, dets = _scene(bg, shirt)
    frame[30:90, 120:180] = face[::-1]          # face patch around the nose/eye keypoints (150, 55..60)
    return frame, dets


def _face_cfg(mode):
    from g2_shirt_color import load_config as lc
    return lc(overrides={"filters": {"exposure_ref": mode}})


@pytest.mark.parametrize("mode,base", [("frame", "black"), ("face", "gray")])
def test_backlit_gray_shirt_needs_face_reference(mode, base):
    frame, dets = _face_scene((200, 200, 200), (60, 50, 45), (48, 50, 50))
    p = ShirtColorYOLO(_face_cfg(mode), load_model=False).analyze_detections(frame, dets)["persons"][0]
    assert p["base_color"] == base, (mode, p["upper_color"], p.get("exposure_gain"))


@pytest.mark.parametrize("face", [(190, 150, 130), (110, 80, 60)])   # light and darker skin, normal light
def test_face_reference_keeps_black_black(face):
    frame, dets = _face_scene((170, 165, 160), face, (18, 18, 20))
    p = ShirtColorYOLO(_face_cfg("face"), load_model=False).analyze_detections(frame, dets)["persons"][0]
    assert p["base_color"] == "black", (p["upper_color"], p.get("exposure_gain"))


def test_face_reference_needs_face_keypoints():
    from g2_shirt_color.pipeline import face_exposure_gain
    frame, dets = _face_scene((200, 200, 200), (60, 50, 45), (48, 50, 50))
    k = np.array(dets[0]["kpts"], np.float32)
    assert face_exposure_gain(frame, k, 0.5, 150, 2.5) == 2.5          # dark face -> capped gain
    k[:5, 2] = 0.1                                                       # turned away: no face keypoints
    assert face_exposure_gain(frame, k, 0.5, 150, 2.5) is None
    frame2, _ = _face_scene((200, 200, 200), (230, 220, 210), (48, 50, 50))
    assert face_exposure_gain(frame2, np.array(dets[0]["kpts"], np.float32), 0.5, 150, 2.5) == 1.0  # never darkens
