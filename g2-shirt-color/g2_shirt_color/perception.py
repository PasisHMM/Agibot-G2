"""Versioned, structured perception data (schema 1.0) for the language model and for logging.

Camera -> YOLO + torso/color module -> build_perception() -> /shirt_color/result["perception"] -> LLM

Conventions (also in docs/ISAAC_SIM_LLAMA_LAB_TUTORIAL.md, "Perception schema"):
  * timestamp: UNIX time [s] when the frame was analyzed; frame_stamp: sensor header stamp [s] (sim time in
    Isaac Sim, may differ from wall clock) or null.
  * bounding_box: [x1, y1, x2, y2] image pixels, origin top-left, x right, y down.
  * bearing_deg: horizontal angle from the optical axis from the pinhole model (fx, cx); + = right in the image.
    fx / cx are given for perception.calib_width (640) and scaled to the actual image width.
  * relative_position: "left" | "center" | "right" in the image (not in the world).
  * distance_m: median depth on the torso from a depth sensor; null if no valid depth. Never estimated
    from box size and never taken from simulation ground truth.
  * detection_confidence: YOLO person score. color_confidence: color reliability score (heuristic, see
    color.color_confidence), not a calibrated probability.
  * track_id: tracker id, valid only while tracking holds; it says nothing about a person's identity.
No ROS / Isaac imports here.
"""
from __future__ import annotations

import math
import time

SCHEMA_VERSION = "1.0"


def relative_position(box, width: int, center_band: float = 0.2) -> str:
    cx = (box[0] + box[2]) / 2.0
    off = cx - width / 2.0
    if abs(off) < center_band * width:
        return "center"
    return "left" if off < 0 else "right"


def bearing_deg(box, width: int, fx: float | None, cx: float | None = None) -> float | None:
    """Pinhole bearing of the box center. cx = principal point [px]; None = image center."""
    if not fx:
        return None
    u = (box[0] + box[2]) / 2.0
    c = width / 2.0 if cx is None else cx
    return round(math.degrees(math.atan2(u - c, fx)), 1)


def arm_pose(kpts, kpt_conf: float = 0.5) -> str:
    """'arms_down' | 't_pose' | 'other' | 'unknown' from COCO keypoints (checks the T-pose fix in the sim)."""
    if kpts is None:
        return "unknown"
    k = [list(map(float, r)) for r in kpts]
    if len(k) < 11:
        return "unknown"
    ls, rs, lw, rw = k[5], k[6], k[9], k[10]
    if min(ls[2], rs[2], lw[2], rw[2]) < kpt_conf:
        return "unknown"
    sw = max(math.hypot(ls[0] - rs[0], ls[1] - rs[1]), 1.0)
    sy = (ls[1] + rs[1]) / 2
    if lw[1] > sy + 0.6 * sw and rw[1] > sy + 0.6 * sw:
        return "arms_down"
    if abs(lw[1] - sy) < 0.4 * sw and abs(rw[1] - sy) < 0.4 * sw and abs(lw[0] - rw[0]) > 2.0 * sw:
        return "t_pose"
    return "other"


def _garment_view(g: dict | None) -> dict | None:
    """Garment rules -> what the LLM may say. type 'top' = type not recognized."""
    if not g:
        return None
    return {"type": g.get("type", "top"), "sleeves": g.get("sleeves", "unknown"),
            "open_front": bool(g.get("open_front")), "garment_color": g.get("color"),
            "inner_color": g.get("inner_color")}


def build_perception(result: dict, source: str, cfg: dict | None = None, timestamp: float | None = None,
                     frame_stamp: float | None = None, frame_id: str = "", fps: float | None = None) -> dict:
    """Pipeline result (ShirtColorYOLO / compact) -> perception schema 1.0 dict."""
    pc = (cfg or {}).get("perception", {})
    band = pc.get("center_band", 0.2)
    w, h = result.get("image_size", [640, 400])
    s = w / float(pc.get("calib_width") or 640)          # intrinsics are given for calib_width
    fx = pc.get("fx", 306.4)
    fx = fx * s if fx else None
    cx = pc.get("cx")
    cx = cx * s if cx is not None else None
    target = result.get("target")
    kc = (cfg or {}).get("detection", {}).get("kpt_conf", 0.5)
    people = []
    for p in result.get("persons", []):
        ok = p.get("status") == "ok"
        color = p.get("upper_color") if ok else None
        people.append({
            "track_id": p.get("track_id"),
            "person_index": p.get("person"),
            "status": p.get("status"),                      # ok | skipped (reason says why)
            "reason": p.get("reason") or None,
            "shirt_color": color if color is not None else "unknown",
            "shirt_color_raw": p.get("raw_color"),
            "second_color": p.get("second_color") if ok else None,
            "upper_garment": _garment_view(p.get("garment")) if ok else None,
            "detection_confidence": round(float(p.get("conf", 0.0)), 3),
            "color_confidence": p.get("color_confidence") if ok else None,
            "distance_m": p.get("distance_m"),
            "distance_source": "depth" if p.get("distance_m") is not None else None,
            "relative_position": relative_position(p["box"], w, band),
            "bearing_deg": bearing_deg(p["box"], w, fx, cx),
            "bounding_box": [round(float(v), 1) for v in p["box"]],
            "facing_camera": bool(p.get("facing")),
            "arm_pose": arm_pose(p.get("kpts"), kc),
            "selected_target": p.get("person") == target,
        })
    tp = next((q for q in people if q["selected_target"]), None)
    return {
        "schema_version": SCHEMA_VERSION,
        "timestamp": round(time.time() if timestamp is None else timestamp, 3),
        "frame_stamp": frame_stamp,
        "source": source,
        "frame_id": frame_id,
        "image_size": [w, h],
        "units": {"distance": "m", "bearing": "deg, + = right of optical axis", "bounding_box": "px x1,y1,x2,y2"},
        "num_visible": len(people),
        "visible_people": people,
        "selected_target_id": None if tp is None else tp["track_id"],
        "selected_person_index": None if tp is None else tp["person_index"],
        "fps": None if fps is None else round(fps, 2),
        "timings_ms": result.get("timings_ms"),
    }


def age_s(perception: dict | None, now: float | None = None) -> float | None:
    if not perception:
        return None
    return max(0.0, (time.time() if now is None else now) - float(perception["timestamp"]))


def is_stale(perception: dict | None, max_age_s: float, now: float | None = None) -> bool:
    a = age_s(perception, now)
    return a is None or a > max_age_s


class ObservationMemory:
    """Remembers people seen earlier (by track id) so the LLM can tell 'now' from 'earlier'.

    Only people with status ok and a known color are remembered. Track ids may be reused by the tracker
    after a person leaves; the memory then simply updates that entry.
    """

    def __init__(self, history_s: float = 600.0):
        self.history_s = history_s
        self.tracks: dict = {}           # track_id -> {shirt_color, first_seen, last_seen, n}
        self.untracked_colors: dict = {} # color -> last_seen (no tracking available)

    def update(self, perception: dict) -> None:
        t = float(perception["timestamp"])
        for p in perception.get("visible_people", []):
            c = p.get("shirt_color")
            if p.get("status") != "ok" or not c or c == "unknown":
                continue
            if p.get("track_id") is None:
                self.untracked_colors[c] = t
                continue
            e = self.tracks.setdefault(p["track_id"], {"shirt_color": c, "first_seen": t, "last_seen": t, "n": 0})
            e.update(shirt_color=c, last_seen=t)
            e["n"] += 1
        self._forget(t)

    def _forget(self, now: float) -> None:
        for k in [k for k, e in self.tracks.items() if now - e["last_seen"] > self.history_s]:
            del self.tracks[k]
        for k in [k for k, ts in self.untracked_colors.items() if now - ts > self.history_s]:
            del self.untracked_colors[k]

    def summary(self, now: float | None = None, exclude_track_ids=()) -> dict:
        now = time.time() if now is None else now
        earlier = [{"track_id": k, "shirt_color": e["shirt_color"],
                    "last_seen_s_ago": round(now - e["last_seen"], 1)}
                   for k, e in sorted(self.tracks.items(), key=lambda kv: -kv[1]["last_seen"])
                   if k not in set(exclude_track_ids)]
        colors = sorted({e["shirt_color"] for e in self.tracks.values()} | set(self.untracked_colors))
        return {"previously_observed": earlier, "colors_observed_so_far": colors,
                "note": "track ids are tracker numbers, not identities; the same person may have had several"}
