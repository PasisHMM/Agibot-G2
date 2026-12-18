import numpy as np

from g2_shirt_color import ShirtColorYOLO, load_config
from g2_shirt_color.perception import (SCHEMA_VERSION, ObservationMemory, arm_pose, bearing_deg, build_perception,
                                       is_stale, relative_position)

CFG = load_config()


def _result():
    frame = np.full((400, 640, 3), 120, np.uint8)
    frame[100:300, 100:200] = (40, 40, 200)
    k = np.zeros((17, 3), np.float32)
    k[[0, 1, 2]] = [(150, 60, 0.9), (145, 55, 0.9), (155, 55, 0.9)]
    k[5], k[6], k[11], k[12] = (195, 100, 0.9), (105, 100, 0.9), (190, 300, 0.9), (110, 300, 0.9)
    k[9], k[10] = (200, 320, 0.9), (100, 320, 0.9)
    dets = [{"box": [90, 40, 210, 390], "conf": 0.91, "kpts": k, "track_id": 4},
            {"box": [500, 40, 560, 120], "conf": 0.6, "kpts": np.zeros((17, 3)), "track_id": 5}]
    return ShirtColorYOLO(CFG, load_model=False).analyze_detections(frame, dets)


def test_schema_fields_and_nulls():
    p = build_perception(_result(), "isaac_sim", CFG, timestamp=100.0, frame_stamp=12.5, frame_id="cam", fps=9.87)
    assert p["schema_version"] == SCHEMA_VERSION and p["source"] == "isaac_sim" and p["timestamp"] == 100.0
    assert p["num_visible"] == 2 and p["fps"] == 9.87
    a, b = p["visible_people"]
    assert a["shirt_color"] == "red" and a["track_id"] == 4 and a["selected_target"]
    assert a["distance_m"] is None and a["distance_source"] is None          # no depth -> no distance
    assert 0 < a["color_confidence"] <= 1 and a["detection_confidence"] == 0.91
    assert a["arm_pose"] == "arms_down" and a["relative_position"] == "left"
    assert b["status"] == "skipped" and b["shirt_color"] == "unknown" and b["color_confidence"] is None
    assert p["selected_target_id"] == 4


def test_position_bearing_and_pose_helpers():
    assert relative_position([300, 0, 340, 10], 640) == "center"
    assert relative_position([560, 0, 620, 10], 640) == "right"
    assert bearing_deg([620, 0, 640, 10], 640, 304.3) > 40 and bearing_deg([0, 0, 1, 1], 640, None) is None
    t = np.zeros((17, 3)); t[:, 2] = 0.9
    t[5], t[6], t[9], t[10] = (300, 100, .9), (200, 100, .9), (480, 105, .9), (20, 98, .9)
    assert arm_pose(t) == "t_pose" and arm_pose(None) == "unknown"


def test_stale_and_memory():
    p = build_perception(_result(), "isaac_sim", CFG, timestamp=1000.0)
    assert not is_stale(p, 3.0, now=1002.0) and is_stale(p, 3.0, now=1004.0) and is_stale(None, 3.0)
    m = ObservationMemory(history_s=60)
    m.update(p)
    s = m.summary(now=1010.0)
    assert s["colors_observed_so_far"] == ["red"]
    assert s["previously_observed"][0]["track_id"] == 4 and s["previously_observed"][0]["last_seen_s_ago"] == 10.0
    assert m.summary(now=1010.0, exclude_track_ids=[4])["previously_observed"] == []
    m.update(dict(p, timestamp=2000.0, visible_people=[]))
    assert m.summary(now=2000.0)["previously_observed"] == []               # forgotten after history_s


def test_bearing_uses_principal_point_and_scales_with_width():
    # a box centered on the principal point is straight ahead, not on the image center
    assert bearing_deg([312, 0, 332, 10], 640, 306.4, 322.0) == 0.0
    assert bearing_deg([312, 0, 332, 10], 640, 306.4) > 0
    cfg = {"perception": {"fx": 306.4, "cx": 322.0, "calib_width": 640}}
    r = {"image_size": [1280, 800], "target": 1,
         "persons": [{"person": 1, "box": [624, 0, 664, 100], "status": "ok", "upper_color": "red"}]}
    p = build_perception(r, "test", cfg)
    assert p["visible_people"][0]["bearing_deg"] == 0.0     # 644 = 2 x 322 at double width
