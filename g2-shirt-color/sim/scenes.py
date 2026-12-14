"""Scene configurations for the Isaac Sim demo (standard library only: runs inside omni_python too).

A scene file (configs/scenes/*.json) lists people by color, distance and angle around the robot.
load_scene() validates it (no collisions, inside the room, away from the robot) and returns the
placements used by sim/spawn_people_publish.py and the ground truth used ONLY for evaluation.
"""
from __future__ import annotations

import json
import math
import os

# Character USDs that loaded on Isaac Sim 5.1 (lab, 2026-11-30) and 6.2 (laptop). "|" = candidates.
DEFAULT_ASSETS = [
    "original_male_adult_construction_03/male_adult_construction_03.usd|"
    "origial_male_adult_construction_03/male_adult_construction_03.usd|"
    "male_adult_construction_03/male_adult_construction_03.usd",
    "female_adult_police_02/female_adult_police_02.usd|"
    "original_female_adult_police_02/female_adult_police_02.usd",
    "original_male_adult_medical_01/male_adult_medical_01.usd|"
    "origial_male_adult_medical_01/male_adult_medical_01.usd|"
    "M_Medical_01/M_Medical_01.usd",
]

# Linear RGB 0-1 for the recolored shirt material. Evaluation uses only the color NAME (ground truth).
COLOR_RGB = {
    "red": (0.80, 0.05, 0.05), "blue": (0.05, 0.20, 0.75), "green": (0.10, 0.60, 0.15),
    "yellow": (0.90, 0.80, 0.05), "orange": (0.95, 0.40, 0.02), "purple": (0.40, 0.08, 0.60),
    "pink": (0.95, 0.45, 0.65), "brown": (0.35, 0.18, 0.06), "white": (0.90, 0.90, 0.90),
    "black": (0.03, 0.03, 0.03), "gray": (0.35, 0.35, 0.35),
}

LIGHTING = {   # dome intensity, sun intensity, sun rotation XYZ deg, light color RGB
    "default": {"dome": 900.0, "sun": 2500.0, "sun_rot": [-40.0, 25.0, 0.0], "color": [1.0, 1.0, 1.0]},
    "bright": {"dome": 1500.0, "sun": 4000.0, "sun_rot": [-60.0, 10.0, 0.0], "color": [1.0, 1.0, 1.0]},
    "dim": {"dome": 300.0, "sun": 600.0, "sun_rot": [-40.0, 25.0, 0.0], "color": [1.0, 1.0, 1.0]},
    "warm": {"dome": 800.0, "sun": 2200.0, "sun_rot": [-40.0, 25.0, 0.0], "color": [1.0, 0.82, 0.62]},
    "side": {"dome": 250.0, "sun": 5000.0, "sun_rot": [-10.0, 80.0, 0.0], "color": [1.0, 1.0, 1.0]},
}

ROBOT_CLEARANCE_M = 1.0   # person center to robot axis
MIN_SEPARATION_M = 0.7    # between person centers (shoulder width ~0.5 m)


class SceneError(ValueError):
    pass


def scene_path(name_or_path: str, root: str | None = None) -> str:
    if os.path.isfile(name_or_path):
        return name_or_path
    root = root or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "configs", "scenes")
    p = os.path.join(root, f"{name_or_path}.json")
    if not os.path.isfile(p):
        avail = sorted(f[:-5] for f in os.listdir(root) if f.endswith(".json")) if os.path.isdir(root) else []
        raise SceneError(f"scene {name_or_path!r} not found (available: {avail})")
    return p


def load_scene(name_or_path: str, root: str | None = None) -> dict:
    path = scene_path(name_or_path, root)
    with open(path, encoding="utf-8") as fh:
        sc = json.load(fh)
    sc["_path"] = os.path.abspath(path)
    return resolve_scene(sc)


def resolve_scene(sc: dict) -> dict:
    """Fill defaults, compute x/y and facing, validate. Returns a new dict."""
    sc = dict(sc)
    sc.setdefault("name", "custom")
    sc.setdefault("lighting", "default")
    if sc["lighting"] not in LIGHTING:
        raise SceneError(f"lighting {sc['lighting']!r} unknown; use one of {sorted(LIGHTING)}")
    cam = dict({"mode": "sweep", "dwell_s": 10.0, "pitch_down_deg": 12.0, "yaw_deg": None}, **sc.get("camera", {}))
    sc["camera"] = cam
    room = dict({"half_size_m": 6.0}, **sc.get("room", {}))
    sc["room"] = room
    assets = sc.get("assets") or DEFAULT_ASSETS
    people = []
    for i, p in enumerate(sc.get("people", [])):
        label = str(p.get("color", p.get("label", ""))).lower()
        rgb = p.get("shirt_rgb") or COLOR_RGB.get(label)
        if rgb is None:
            raise SceneError(f"person {i}: unknown color {label!r}; give shirt_rgb [r, g, b] (0-1)")
        d, a = float(p["distance_m"]), float(p["angle_deg"])
        people.append({
            "person": i, "color": label, "shirt_rgb": [float(v) for v in rgb], "distance_m": d, "angle_deg": a,
            "x": round(d * math.cos(math.radians(a)), 3), "y": round(d * math.sin(math.radians(a)), 3),
            "asset": p.get("asset") or assets[i % len(assets)],
            "facing": p.get("facing", "robot"),
        })
    if not people:
        raise SceneError("scene has no people")
    sc["people"] = people
    problems = validate(people, room["half_size_m"])
    if problems:
        raise SceneError("; ".join(problems))
    return sc


def validate(people: list[dict], room_half: float) -> list[str]:
    out = []
    for p in people:
        if math.hypot(p["x"], p["y"]) < ROBOT_CLEARANCE_M:
            out.append(f"person {p['person']} closer than {ROBOT_CLEARANCE_M} m to the robot")
        if max(abs(p["x"]), abs(p["y"])) > room_half - 0.5:
            out.append(f"person {p['person']} too close to the walls (room half size {room_half} m)")
    for i in range(len(people)):
        for j in range(i + 1, len(people)):
            d = math.hypot(people[i]["x"] - people[j]["x"], people[i]["y"] - people[j]["y"])
            if d < MIN_SEPARATION_M:
                out.append(f"persons {i} and {j} only {d:.2f} m apart (min {MIN_SEPARATION_M})")
    return out


def facing_yaw(p: dict, cam_xy=(0.0, 0.0)) -> float:
    """World yaw [deg] the person should look along: towards the robot axis, the camera, or a number."""
    f = p.get("facing", "robot")
    if isinstance(f, (int, float)):
        return float(f)
    tx, ty = (0.0, 0.0) if f == "robot" else cam_xy
    return math.degrees(math.atan2(ty - p["y"], tx - p["x"]))


def ground_truth(sc: dict) -> dict:
    """Evaluation-only ground truth. Never passed to the perception pipeline or to the LLM."""
    return {"scene": sc["name"], "lighting": sc["lighting"], "units": "m, deg (0 = robot front +x, ccw)",
            "note": "ground truth for evaluation only; not an input of YOLO or the LLM",
            "people": [{k: p[k] for k in ("person", "color", "distance_m", "angle_deg", "x", "y", "asset")}
                       for p in sc["people"]]}


def targets(sc: dict) -> list[tuple]:
    """(index, yaw_deg, label, distance_m) for the camera controller's sweep / look-at."""
    return [(p["person"], p["angle_deg"] % 360.0, p["color"], p["distance_m"])
            for p in sc["people"]]
