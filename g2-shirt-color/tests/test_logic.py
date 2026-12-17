"""Selection, smoothing, sentences, name parsing and the pipeline without YOLO."""
import numpy as np

from g2_shirt_color import PATTERN, ShirtColorYOLO, load_config, make_sentence, parse_name
from g2_shirt_color.selection import select_target
from g2_shirt_color.smoothing import TrackVoter, majority


def P(box, facing=True, status="ok", dist=None):
    return {"box": box, "facing": facing, "status": status, "distance_m": dist}


def test_select_closest_facing():
    persons = [P((0, 0, 300, 600), facing=False), P((350, 0, 550, 400), facing=True)]
    assert select_target(persons, 640) == 1


def test_select_closest_when_nobody_faces():
    persons = [P((0, 0, 100, 200), facing=False), P((300, 0, 500, 400), facing=False)]
    assert select_target(persons, 640) == 1


def test_select_tie_prefers_center():
    persons = [P((0, 0, 200, 400)), P((220, 0, 420, 400))]
    assert select_target(persons, 640) == 1


def test_select_uses_depth_and_skips_skipped():
    persons = [P((0, 0, 300, 600), dist=3.0), P((350, 0, 450, 200), dist=1.2), P((0, 0, 640, 480), status="skipped")]
    assert select_target(persons, 640) == 1
    assert select_target([P((0, 0, 1, 1), status="skipped")], 640) is None


def test_majority_and_track_voter():
    assert majority(["red", "blue", "red"]) == ("red", 2)
    assert majority([None, None]) == (None, 0)
    v = TrackVoter(window=3, max_age=2)
    for lab in ["blue", "blue", "green"]:
        v.step()
        winner, _, _ = v.vote(7, lab)
    assert winner == "blue"
    v.step(); v.step(); v.step()
    assert v.vote(7, "green")[0] == "green"  # old track forgotten


def test_parse_name():
    assert parse_name("Hi Genie, hello, my name is anna") == "Anna"
    assert parse_name("I'm Jonas") == "Jonas"
    assert parse_name("I am fine, thanks") is None
    assert parse_name("what is the weather") is None
    assert parse_name(None) is None


def test_sentences():
    ok = {"status": "ok", "upper_color": "dark blue", "sure": True, "pattern": False}
    assert make_sentence(ok, "Anna") == "Hello Anna, nice to meet you! You have a nice dark blue shirt."
    assert make_sentence(ok) == "Hello! You have a nice dark blue shirt."
    unsure = dict(ok, sure=False)
    assert "not quite sure" in make_sentence(unsure, "Anna")
    pat = {"status": "ok", "upper_color": PATTERN, "pattern": True, "color_name": "blue",
           "second_color": "white", "sure": False}
    assert "colorful shirt with blue and white" in make_sentence(pat)
    assert "step a little closer" in make_sentence(None, "Anna")


def _frame_with_person(shirt_bgr):
    frame = np.full((480, 640, 3), 120, np.uint8)
    frame[100:300, 100:200] = shirt_bgr
    k = np.zeros((17, 3), np.float32)
    k[[0, 1, 2]] = [(150, 60, 0.9), (145, 55, 0.9), (155, 55, 0.9)]
    k[5], k[6] = (195, 100, 0.9), (105, 100, 0.9)
    k[11], k[12] = (190, 300, 0.9), (110, 300, 0.9)
    return frame, [{"box": [90, 40, 210, 470], "conf": 0.9, "kpts": k, "track_id": 1}]


def test_pipeline_without_model_reports_color_and_depth_filter():
    sc = ShirtColorYOLO(load_config(), load_model=False)
    frame, dets = _frame_with_person((40, 40, 200))  # BGR red
    r = sc.analyze_detections(frame, dets, name="Anna")
    p = r["persons"][0]
    assert p["status"] == "ok" and p["base_color"] == "red"
    assert r["target"] == 1
    assert r["sentence"] == "Hello Anna, nice to meet you! You have a nice red top."  # no arm keypoints -> "top"

    depth = np.full((480, 640), 5000, np.uint16)  # 5 m in millimeters
    r = sc.analyze_detections(frame, dets, depth=depth)
    assert r["persons"][0]["status"] == "skipped" and "too far" in r["persons"][0]["reason"]
    assert r["target"] is None


def test_pipeline_smoothing_by_track():
    sc = ShirtColorYOLO(load_config(), load_model=False)
    for bgr in [(200, 40, 40), (200, 40, 40), (40, 200, 40)]:  # blue, blue, green
        frame, dets = _frame_with_person(bgr)
        sc.voter.step()
        r = sc.analyze_detections(frame, dets, smooth=True)
    p = r["persons"][0]
    assert p["raw_color"] == "green" and p["upper_color"] == "blue" and p["votes"] == "2/3"
