"""ShirtColorYOLO: Ultralytics YOLO-pose + our torso/color module.

Camera independent: no ROS, Isaac Sim or robot imports.
"""
from __future__ import annotations

import time
from collections import Counter

import cv2
import numpy as np

from .garment import analyze_garment, vote_garment
from .color import PATTERN, UNKNOWN, apply_gains, classify_pixels, exposure_gain, filter_pixels, wb_gains
from .config import load_config, resolve_path
from .dialogue import make_sentence
from .selection import select_target
from .smoothing import TrackVoter, majority
from .torso import L_HIP, L_SHOULDER, R_HIP, R_SHOULDER, arm_mask, is_facing, polygon_mask, torso_polygon


def _force_offline() -> None:
    """Also covers the case where ultralytics was imported before this package set YOLO_OFFLINE."""
    import os
    if os.environ.get("G2SC_ALLOW_ONLINE") == "1":
        return
    import ultralytics.utils as uu
    import ultralytics.utils.checks as uc
    for mod in (uu, uc):
        for flag in ("ONLINE", "AUTOINSTALL"):
            if hasattr(mod, flag):
                setattr(mod, flag, False)


def face_exposure_gain(frame_bgr: np.ndarray, k: np.ndarray, kpt_conf: float, target_v: float,
                       max_gain: float, min_kpts: int = 2) -> float | None:
    """Exposure gain from the person's own face (YOLO nose/eye/ear keypoints), for backlit people.

    The frame-wide exposure_gain() stays 1.0 when the background is bright (window, lamps) although the
    person in front is dark: seen on the real G2 on 2026-12-16 (every frame gain 1.0, gray shirts read as
    RGB ~48 -> "black"). The face is lit like the torso, so its median brightness (V) is a local reference.
    Returns None when not enough face keypoints are visible (person turned away), else a gain in
    [1, max_gain]. Never darkens. Skin brightness differs between people: max_gain caps over-correction.
    """
    face = k[:5]
    vis = face[face[:, 2] >= kpt_conf]
    if len(vis) < min_kpts:
        return None
    if min(k[L_SHOULDER, 2], k[R_SHOULDER, 2]) >= kpt_conf:
        half = 0.25 * float(np.hypot(*(k[L_SHOULDER, :2] - k[R_SHOULDER, :2])))
    else:
        half = 0.6 * float(np.ptp(vis[:, 0])) if len(vis) > 1 else 0.0
    half = max(half, 4.0)
    cx, cy = vis[:, :2].mean(axis=0)
    h, w = frame_bgr.shape[:2]
    x0, x1 = int(max(0, cx - half)), int(min(w, cx + half))
    y0, y1 = int(max(0, cy - half)), int(min(h, cy + half))
    if x1 - x0 < 2 or y1 - y0 < 2:
        return None
    ref = float(np.median(frame_bgr[y0:y1, x0:x1].max(axis=2)))
    if ref <= 1.0:
        return None
    return float(np.clip(target_v / ref, 1.0, max_gain))


def _ms(t0: float) -> float:
    return round((time.perf_counter() - t0) * 1000.0, 2)


class ShirtColorYOLO:
    """`ShirtColorYOLO(cfg)(frame_bgr)` -> result dict with one entry per person."""

    def __init__(self, cfg: dict | None = None, load_model: bool = True):
        self.cfg = cfg or load_config()
        m = self.cfg["model"]
        self.device = None if str(m["device"]) == "auto" else m["device"]
        self.voter = TrackVoter(self.cfg["smoothing"]["window"], self.cfg["smoothing"]["max_age"])
        self.model = None
        self.can_track = True
        if load_model:
            path = resolve_path(m["path"])
            if not path.is_file():
                raise FileNotFoundError(
                    f"Model file not found: {path}. Run: python scripts/download_models.py")
            from ultralytics import YOLO  # imported lazily so the color logic works without it
            _force_offline()
            self.model = YOLO(str(path))

    def device_info(self) -> str:
        """Device the model actually runs on (valid after the first inference)."""
        try:  # the predictor holds the copy that actually runs (with device=auto it is moved to the GPU)
            pred = getattr(self.model, "predictor", None)
            if pred is not None and getattr(pred, "device", None) is not None:
                return str(pred.device)
            return str(next(self.model.model.parameters()).device)
        except Exception:
            return "unknown"

    # ---------------------------------------------------------------- detection
    def detect(self, frame_bgr: np.ndarray, track: bool = False) -> list[dict]:
        """YOLO-pose pass -> list of {box, conf, kpts (17x3), track_id}."""
        m, d = self.cfg["model"], self.cfg["detection"]
        kw = dict(imgsz=m["imgsz"], conf=d["person_conf"], device=self.device,
                  verbose=False, max_det=d["max_persons"], classes=[0])
        if m["half"]:
            kw["half"] = True
        if track and self.can_track:
            try:
                res = self.model.track(frame_bgr, persist=True, **kw)[0]
            except (ImportError, ModuleNotFoundError) as e:  # tracker needs `lap`; offline -> no auto-install
                self.can_track = False
                print(f"[g2_shirt_color] tracking disabled ({e}); continuing without smoothing")
                res = self.model.predict(frame_bgr, **kw)[0]
        else:
            res = self.model.predict(frame_bgr, **kw)[0]
        if res.boxes is None or len(res.boxes) == 0:
            return []
        boxes = res.boxes.xyxy.cpu().numpy()
        confs = res.boxes.conf.cpu().numpy()
        ids = res.boxes.id.cpu().numpy().astype(int) if res.boxes.id is not None else [None] * len(boxes)
        kpts = res.keypoints.data.cpu().numpy() if res.keypoints is not None else np.zeros((len(boxes), 17, 3))
        return [{"box": boxes[i].tolist(), "conf": float(confs[i]), "kpts": kpts[i],
                 "track_id": None if ids[i] is None else int(ids[i])} for i in range(len(boxes))]

    # ---------------------------------------------------------------- our module
    def analyze_detections(self, frame_bgr: np.ndarray, dets: list[dict], depth=None,
                           name: str | None = None, smooth: bool = False) -> dict:
        """Torso + color + selection + sentence for given detections (no YOLO here)."""
        cfg = self.cfg
        t_torso = t_color = 0.0
        h, w = frame_bgr.shape[:2]
        dets = sorted(dets, key=lambda p: -(p["box"][2] - p["box"][0]) * (p["box"][3] - p["box"][1]))

        t0 = time.perf_counter()
        gains = None
        if cfg["filters"]["white_balance"] and dets:
            bg = np.full((h, w), 255, np.uint8)
            for p in dets:
                x1, y1, x2, y2 = (int(round(v)) for v in p["box"])
                bg[max(0, y1):y2, max(0, x1):x2] = 0
            use_bg = bg[::4, ::4].mean() > 255 * 0.05
            gains = wb_gains(frame_bgr, cfg["filters"]["wb_max_gain"], bg if use_bg else None)
        exp_gain = 1.0
        f = cfg["filters"]
        face_ref = f.get("exposure_norm") and f.get("exposure_ref", "frame") == "face"
        if f.get("exposure_norm") and not face_ref and dets:
            exp_gain = exposure_gain(frame_bgr, cfg["filters"].get("exposure_target_v", 140),
                                     cfg["filters"].get("exposure_max_gain", 4.0))
            if exp_gain > 1.0:
                gains = (np.ones(3) if gains is None else np.asarray(gains)) * exp_gain
        t_color += time.perf_counter() - t0

        if depth is not None and depth.shape[:2] != (h, w):
            depth = cv2.resize(depth, (w, h), interpolation=cv2.INTER_NEAREST)

        persons = []
        for n, p in enumerate(dets, start=1):
            k = np.asarray(p["kpts"], dtype=np.float32)
            t0 = time.perf_counter()
            torso = torso_polygon(k, p["box"], cfg["torso"], cfg["detection"]["kpt_conf"], (h, w))
            t_torso += time.perf_counter() - t0
            person = {
                "person": n,
                "track_id": p.get("track_id"),
                "box": [round(float(v), 1) for v in p["box"]],
                "conf": round(p["conf"], 3),
                "kpt_conf": {"shoulders": round(float(min(k[L_SHOULDER, 2], k[R_SHOULDER, 2])), 3),
                             "hips": round(float(min(k[L_HIP, 2], k[R_HIP, 2])), 3)},
                "facing": is_facing(k, cfg["selection"]["facing_kpt_conf"]),
                "kpts": np.round(k, 2).tolist(),
                "torso": None if torso.polygon is None else np.round(torso.polygon, 1).tolist(),
                "torso_method": torso.method,
                "distance_m": None,
                "status": "ok",
                "reason": "",
                "upper_color": None,
            }
            if torso.polygon is None:
                person.update(status="skipped", reason=torso.reason)
                persons.append(person)
                continue
            t0 = time.perf_counter()
            # work on the polygon's bounding rectangle only (fast on large frames)
            x0, y0 = np.floor(torso.polygon.min(axis=0)).astype(int)
            x1, y1 = np.ceil(torso.polygon.max(axis=0)).astype(int) + 1
            mask = polygon_mask(torso.polygon - (x0, y0), (y1 - y0, x1 - x0))
            if cfg["torso"].get("exclude_arms"):
                arms = arm_mask(k, mask.shape, cfg["detection"]["kpt_conf"],
                                cfg["torso"].get("arm_width_ratio", 0.22), (x0, y0), torso.polygon)
                if arms is not None:
                    kept = (mask > 0) & (arms == 0)
                    # keep the arm-free mask only if enough torso is left (arms folded over the chest)
                    if kept.sum() >= max(cfg["filters"]["min_pixels"], 0.3 * (mask > 0).sum()):
                        person["arms_masked_px"] = int((mask > 0).sum() - kept.sum())
                        mask = np.where(kept, 255, 0).astype(np.uint8)
            crop = frame_bgr[y0:y1, x0:x1]
            if depth is not None:
                dvals = depth[y0:y1, x0:x1][mask > 0]
                dvals = dvals[np.isfinite(dvals) & (dvals > 0)]
                if len(dvals):
                    dist = float(np.median(dvals)) * cfg["depth"]["scale"]
                    person["distance_m"] = round(dist, 2)
                    if dist > cfg["depth"]["max_distance_m"]:
                        person.update(status="skipped", reason=f"too far ({dist:.1f} m)")
                        persons.append(person)
                        t_color += time.perf_counter() - t0
                        continue
            p_gains = gains
            if face_ref:
                fg = face_exposure_gain(frame_bgr, k, cfg["detection"]["kpt_conf"],
                                        f.get("face_target_v", 150), f.get("face_max_gain", 2.5))
                person["exposure_gain"] = None if fg is None else round(fg, 3)
                if fg is not None and fg > 1.0:
                    p_gains = (np.ones(3) if gains is None else np.asarray(gains)) * fg
            pixels = filter_pixels(apply_gains(crop[mask > 0], p_gains), cfg["filters"])
            col = classify_pixels(pixels, cfg["color"], cfg["filters"]["min_pixels"])
            if col is not None and (cfg.get("garment") or {}).get("enabled") and not col.get("unknown") \
                    and col["upper_color"] != UNKNOWN:
                col = dict(col, pattern=col.get("pattern") or col["upper_color"] == PATTERN)
                person["garment"] = analyze_garment(frame_bgr, k, torso.polygon, pixels, col, cfg,
                                                    cfg["detection"]["kpt_conf"], p_gains)
            t_color += time.perf_counter() - t0
            if col is None:
                person.update(status="skipped", reason="no torso pixels")
            else:
                person.update(col)
                if smooth and person["track_id"] is not None:
                    # "unknown" frames do not vote: they neither confirm nor change the track's color
                    label = None if col["upper_color"] == UNKNOWN else col["upper_color"]
                    winner, count, total = self.voter.vote(person["track_id"], label)
                    person["raw_color"] = col["upper_color"]
                    person["upper_color"] = winner if winner is not None else UNKNOWN
                    person["pattern"] = winner == PATTERN
                    person["unknown"] = winner is None
                    person["vote_share"] = round(count / total, 3) if total else 0.0
                    person["votes"] = f"{count}/{total}"
            persons.append(person)

        target = select_target(persons, w, cfg["selection"]["tie_ratio"])
        return {
            "persons": persons,
            "target": None if target is None else persons[target]["person"],
            "name": name,
            "sentence": make_sentence(None if target is None else persons[target], name),
            "image_size": [w, h],
            "timings_ms": {"torso": round(t_torso * 1000, 2), "color": round(t_color * 1000, 2)},
            "exposure_gain": round(exp_gain, 3),
        }

    # ---------------------------------------------------------------- public API
    def __call__(self, frame_bgr: np.ndarray, depth=None, name: str | None = None,
                 track: bool = False) -> dict:
        t0 = time.perf_counter()
        t_yolo = time.perf_counter()
        dets = self.detect(frame_bgr, track=track)
        yolo_ms = _ms(t_yolo)
        if track:
            self.voter.step()
        result = self.analyze_detections(frame_bgr, dets, depth, name, smooth=track)
        result["timings_ms"] = {"yolo": yolo_ms, **result["timings_ms"], "total": _ms(t0)}
        return result

    analyze = __call__

    def analyze_burst(self, frames: list[np.ndarray], depths: list | None = None,
                      name: str | None = None) -> dict:
        """On-demand trigger: analyze several frames and vote on the target's color."""
        t0 = time.perf_counter()
        results = [self(f, None if depths is None else depths[i], name) for i, f in enumerate(frames)]
        target_of = [next((p for p in r["persons"] if p["person"] == r["target"]), None) for r in results]
        votes = [p["upper_color"] if p else None for p in target_of]
        winner, _ = majority(votes)
        chosen = results[-1]
        for r, p in zip(results, target_of):
            if p and p["upper_color"] == winner:
                chosen = r
        chosen = dict(chosen)
        chosen["burst"] = {"frames": len(frames), "votes": dict(Counter(v for v in votes if v))}
        chosen["persons"] = [dict(p) for p in chosen["persons"]]
        tp = next((p for p in chosen["persons"] if p["person"] == chosen["target"]), None)
        if tp is not None and "garment" in tp:  # the garment type is voted over the burst as well
            g = vote_garment([p.get("garment") for p in target_of if p])
            if g is not None:
                tp["garment"] = g
                chosen["burst"]["garment_votes"] = dict(Counter(p["garment"]["type"] for p in target_of
                                                                if p and p.get("garment")))
        chosen["sentence"] = make_sentence(tp, name)
        chosen["timings_ms"] = dict(chosen["timings_ms"], total=_ms(t0))
        return chosen


def target_person(result: dict) -> dict | None:
    return next((p for p in result["persons"] if p["person"] == result["target"]), None)


def compact(result: dict) -> dict:
    """JSON-friendly summary without keypoint arrays."""
    keep = ("person", "track_id", "box", "conf", "kpt_conf", "facing", "distance_m", "status",
            "reason", "upper_color", "share", "second_color", "second_share", "mean_rgb", "sure",
            "torso_method", "votes", "color_confidence", "unknown", "raw_color", "vote_share",
            "base_color", "n_pixels", "garment", "exposure_gain")
    return {
        "persons": [{k: p[k] for k in keep if k in p} for p in result["persons"]],
        **{k: v for k, v in result.items() if k != "persons"},
    }
