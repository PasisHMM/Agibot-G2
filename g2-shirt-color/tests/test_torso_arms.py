import numpy as np

from g2_shirt_color import ShirtColorYOLO, load_config
from g2_shirt_color.torso import arm_mask, torso_polygon

T = load_config()["torso"]


def kp(hips_y=300.0, arms=False):
    k = np.zeros((17, 3), np.float32)
    k[0], k[1], k[2] = (150, 60, 0.9), (145, 55, 0.9), (155, 55, 0.9)
    k[5], k[6] = (195, 100, 0.9), (105, 100, 0.9)
    k[11], k[12] = (190, hips_y, 0.9), (110, hips_y, 0.9)
    if arms:  # forearm across the belly
        k[7], k[9] = (200, 200, 0.9), (110, 230, 0.9)
    return k


def test_unreliable_hips_fall_back_to_box():
    t = torso_polygon(kp(hips_y=110), (90, 40, 210, 470), T, 0.5, (480, 640))
    assert t.method == "shoulders+box"


def test_arm_mask_drawn_only_for_confident_arms():
    assert arm_mask(kp(), (480, 640), 0.5, 0.22) is None
    m = arm_mask(kp(arms=True), (480, 640), 0.5, 0.22)
    assert m is not None and m[215, 155] == 255 and m[150, 150] == 0


def test_arm_crossing_torso_is_excluded_from_color():
    frame = np.full((480, 640, 3), 120, np.uint8)
    frame[100:300, 100:200] = (200, 40, 40)               # BGR blue shirt
    k = kp(arms=True)
    import cv2
    cv2.line(frame, (200, 200), (110, 230), (80, 150, 230), 22)  # skin-colored forearm
    sc = ShirtColorYOLO(load_config(), load_model=False)
    p = sc.analyze_detections(frame, [{"box": [90, 40, 210, 470], "conf": 0.9, "kpts": k, "track_id": 1}])["persons"][0]
    assert p["base_color"] == "blue" and p.get("arms_masked_px", 0) > 0
    assert p["shares"].get("orange", 0) + p["shares"].get("beige", 0) < 0.05
