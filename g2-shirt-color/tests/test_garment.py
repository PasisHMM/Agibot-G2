"""Garment rules (sleeves, open jacket) on synthetic people + wording in sentences, perception and Llama."""
from __future__ import annotations

import cv2
import numpy as np
import pytest

from g2_shirt_color import ShirtColorYOLO, load_config, make_sentence
from g2_shirt_color.garment import vote_garment
from g2_shirt_color.llm import build_context, fallback_answer, greeting_answer
from g2_shirt_color.perception import build_perception

SKIN_LIGHT, SKIN_DARK = (224, 172, 140), (141, 85, 36)          # RGB
BLUE, RED, WHITE, BEIGE, BLACK = (30, 60, 200), (200, 30, 30), (235, 235, 235), (215, 190, 150), (20, 20, 22)


def person_scene(torso, upper, fore, center=None, bg=(128, 128, 128)):
    """640x400 frame, one person facing the camera, arms hanging at the sides. Colors are RGB."""
    bgr = lambda c: tuple(int(v) for v in c[::-1])  # noqa: E731
    f = np.zeros((400, 640, 3), np.uint8)
    f[:] = bgr(bg)
    f[60:100, 230:270] = bgr(SKIN_LIGHT)                               # face
    f[100:262, 200:301] = bgr(torso)
    if center is not None:
        f[100:262, 236:265] = bgr(center)                             # open jacket: other top in the middle
    k = np.zeros((17, 3), np.float32)
    k[0], k[1], k[2] = (250, 75, .9), (258, 70, .9), (242, 70, .9)
    k[5], k[6] = (300, 100, .9), (200, 100, .9)                       # shoulders (person's left = image right)
    k[7], k[8] = (322, 180, .9), (178, 180, .9)                       # elbows
    k[9], k[10] = (328, 255, .9), (172, 255, .9)                      # wrists
    k[11], k[12] = (295, 260, .9), (205, 260, .9)                     # hips
    for s, e, w in ((5, 7, 9), (6, 8, 10)):
        cv2.line(f, tuple(int(v) for v in k[s, :2]), tuple(int(v) for v in k[e, :2]), bgr(upper), 26)
        cv2.line(f, tuple(int(v) for v in k[e, :2]), tuple(int(v) for v in k[w, :2]), bgr(fore), 22)
    return f, [{"box": [160, 40, 340, 395], "conf": 0.9, "kpts": k, "track_id": 1}]


@pytest.fixture(scope="module")
def sc():
    return ShirtColorYOLO(load_config(), load_model=False)


def run(sc, *a, **kw):
    frame, dets = person_scene(*a, **kw)
    r = sc.analyze_detections(frame, dets, name="Anna")
    return r, r["persons"][0]


@pytest.mark.parametrize("torso,upper,fore,sleeves,word", [
    (BLUE, BLUE, SKIN_LIGHT, "short", "t-shirt"),
    (RED, RED, SKIN_DARK, "short", "t-shirt"),
    (BLUE, BLUE, BLUE, "long", "long-sleeved top"),
    (WHITE, WHITE, WHITE, "long", "long-sleeved top"),
    (RED, SKIN_LIGHT, SKIN_LIGHT, "none", "sleeveless top"),
])
def test_sleeve_rules(sc, torso, upper, fore, sleeves, word):
    r, p = run(sc, torso, upper, fore)
    assert p["garment"]["sleeves"] == sleeves and p["garment"]["type"] == word, p["garment"]
    assert r["sentence"].endswith(f"nice {p['upper_color']} {word}."), r["sentence"]


def test_skin_colored_garment_never_guesses_sleeves(sc):
    _, p = run(sc, BEIGE, BEIGE, SKIN_LIGHT)          # beige looks like skin: sleeves cannot be judged
    assert p["garment"]["type"] == "top" and p["garment"]["sleeves"] == "unknown", p["garment"]


def test_open_jacket_over_other_top(sc):
    r, p = run(sc, BLUE, BLUE, BLUE, center=WHITE)
    g = p["garment"]
    assert g["type"] == "jacket" and g["open_front"] and "blue" in g["color"] and g["inner_color"] == "white", g
    assert "blue jacket over a white top" in r["sentence"], r["sentence"]


def test_plain_torso_is_not_a_jacket(sc):
    _, p = run(sc, BLACK, BLACK, BLACK)
    assert not p["garment"]["open_front"]


def test_garment_rules_can_be_switched_off():
    sc = ShirtColorYOLO(load_config(overrides={"garment": {"enabled": False}}), load_model=False)
    r, p = run(sc, BLUE, BLUE, SKIN_LIGHT)
    assert "garment" not in p and r["sentence"].endswith("shirt.")


def test_sentence_wording():
    base = {"status": "ok", "upper_color": "green", "sure": True}
    assert make_sentence(base) == "Hello! You have a nice green shirt."                # no garment info: old text
    assert make_sentence(dict(base, garment={"type": "t-shirt"})) == "Hello! You have a nice green t-shirt."
    assert make_sentence(dict(base, garment={"type": "top"}), "Tom").endswith("nice green top.")
    assert "your t-shirt looks green" in make_sentence(dict(base, sure=False, garment={"type": "t-shirt"}))
    unk = dict(base, upper_color="unknown", garment={"type": "jacket"})
    assert "color of your jacket" in make_sentence(unk)


def test_burst_vote_needs_a_majority():
    t, ls = {"type": "t-shirt", "sleeves": "short"}, {"type": "long-sleeved top", "sleeves": "long"}
    assert vote_garment([t, t, t, ls, None])["type"] == "t-shirt"
    assert vote_garment([t, ls, {"type": "top"}, None])["type"] == "top"     # no majority -> neutral word
    assert vote_garment([None, None]) is None


def test_burst_result_uses_voted_garment(sc):
    frames = [person_scene(BLUE, BLUE, SKIN_LIGHT)[0]] * 3
    sc.detect = lambda f, track=False: person_scene(BLUE, BLUE, SKIN_LIGHT)[1]  # no YOLO model in tests
    r = sc.analyze_burst(frames, name="Anna")
    assert r["burst"]["garment_votes"] == {"t-shirt": 3} and r["sentence"].endswith("t-shirt.")


def test_perception_and_llm_use_the_garment(sc):
    r, _ = run(sc, BLUE, BLUE, SKIN_LIGHT)
    perc = build_perception(r, "test")
    g = perc["visible_people"][0]["upper_garment"]
    assert g["type"] == "t-shirt" and g["sleeves"] == "short"
    ctx = build_context(perc, None, 3.0, "Hello, my name is Anna", now=perc["timestamp"])
    assert ctx["currently_visible_people"][0]["upper_garment"]["type"] == "t-shirt"
    assert greeting_answer(ctx, "Hello, my name is Anna").endswith("t-shirt!")
    assert "t-shirt" in fallback_answer(ctx, "what do you see?")


# --- skin tones: the sleeve rule must work for light to very dark skin, and a missed skin test must never
# turn into a wrong "long-sleeved" (it may only fall back to the neutral "top")
TONES = {"very light": (255, 224, 196), "light": (224, 172, 140), "medium": (198, 134, 66), "tan": (141, 85, 36),
         "dark": (92, 58, 40), "very dark": (60, 40, 32), "deepest": (45, 34, 30)}
NAVY = (25, 30, 70)


@pytest.mark.parametrize("tone", list(TONES))
@pytest.mark.parametrize("torso", [BLACK, NAVY, WHITE, RED], ids=["black", "navy", "white", "red"])
def test_t_shirt_recognized_for_every_skin_tone(sc, tone, torso):
    _, p = run(sc, torso, torso, TONES[tone])
    assert p["garment"]["type"] == "t-shirt", (tone, p["garment"])


@pytest.mark.parametrize("tone", list(TONES))
@pytest.mark.parametrize("torso", [BLACK, NAVY, WHITE, RED], ids=["black", "navy", "white", "red"])
def test_dim_frame_never_calls_bare_arms_long_sleeved(sc, tone, torso):
    frame, dets = person_scene(torso, torso, TONES[tone])
    dim = (frame.astype(np.float32) * 0.5).astype(np.uint8)            # underexposed like the 2026-12-16 robot runs
    p = sc.analyze_detections(dim, dets)["persons"][0]
    assert p.get("garment", {}).get("type", "top") in ("t-shirt", "top"), (tone, p.get("garment"))


def test_black_long_sleeves_are_not_trusted(sc):
    # dark skin and black fabric look alike: on black clothing the "same fabric" forearm gives no decision
    _, p = run(sc, BLACK, BLACK, BLACK)
    assert p["garment"]["type"] == "top", p["garment"]
