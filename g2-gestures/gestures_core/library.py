"""Gesture files, validation against joint limits, smooth trajectories and keyframe sequences (stdlib only).

Gesture file (JSON):
{
  "name": "fist", "description": "...", "model": "omnihand_pro_2025" | "g2_arm",
  "hands": ["right", "left"],            # sides it may be played on
  "convention": "right",                 # hand gestures: joint values in right-hand convention (mirrored for left)
  "source": "experimental" | "official_solver" | "custom" | "adapted:<origin>",
  "status": "unverified" | "verified_in_sim" | ...,
  "units": "rad" | "deg",
  "keyframes": [ {"joints": {"index_mcp": 1.2, ...}, "duration_s": 1.0, "hold_s": 0.5}, ... ]
}
A static gesture is one keyframe. Joints not listed in a keyframe keep their current target.
"""
from __future__ import annotations

import json
import math
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

GESTURE_DIR = Path(__file__).resolve().parent.parent / "gestures"
_NAME_RE = re.compile(r"^[A-Za-z0-9_\-]{1,64}$")


class GestureError(ValueError):
    pass


@dataclass
class Keyframe:
    joints: dict
    duration_s: float = 1.0
    hold_s: float = 0.0


@dataclass
class Gesture:
    name: str
    model: str
    keyframes: list
    description: str = ""
    hands: list = field(default_factory=lambda: ["right", "left"])
    convention: str = "right"
    source: str = "experimental"
    status: str = "unverified"
    units: str = "rad"
    hand_gesture: str = ""          # robot gestures: hand gesture to play at the same time (if a hand exists)
    path: str = ""

    @property
    def dynamic(self) -> bool:
        return len(self.keyframes) > 1

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("path")
        d["keyframes"] = [asdict(k) if isinstance(k, Keyframe) else k for k in self.keyframes]
        return d


def parse_gesture(d: dict, path: str = "") -> Gesture:
    for k in ("name", "model", "keyframes"):
        if k not in d:
            raise GestureError(f"{path or 'gesture'}: missing '{k}'")
    if not _NAME_RE.match(str(d["name"])):
        raise GestureError(f"{path}: bad gesture name {d['name']!r} (letters, digits, _ and - only)")
    units = d.get("units", "rad")
    if units not in ("rad", "deg"):
        raise GestureError(f"{path}: units must be rad or deg")
    f = math.radians if units == "deg" else float
    kfs = []
    for i, k in enumerate(d["keyframes"]):
        if not isinstance(k.get("joints"), dict) or not k["joints"]:
            raise GestureError(f"{path}: keyframe {i} has no joints")
        dur, hold = float(k.get("duration_s", 1.0)), float(k.get("hold_s", 0.0))
        if dur <= 0 or hold < 0:
            raise GestureError(f"{path}: keyframe {i}: duration_s must be > 0 and hold_s >= 0")
        kfs.append(Keyframe({str(n): f(v) for n, v in k["joints"].items()}, dur, hold))
    if not kfs:
        raise GestureError(f"{path}: no keyframes")
    hands = list(d.get("hands", ["right", "left"]))
    if not hands or any(h not in ("right", "left") for h in hands):
        raise GestureError(f"{path}: hands must be a non-empty subset of [right, left]")
    return Gesture(name=d["name"], model=d["model"], keyframes=kfs, description=d.get("description", ""),
                   hands=hands, convention=d.get("convention", "right"), source=d.get("source", "experimental"),
                   status=d.get("status", "unverified"), units="rad", hand_gesture=d.get("hand_gesture", ""),
                   path=path)


def load_gesture(path: str | Path) -> Gesture:
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise GestureError(f"{path}: invalid JSON ({e})") from e
    return parse_gesture(d, str(path))


def load_library(dirs=None) -> tuple[dict, list[str]]:
    """{name: Gesture} from all *.json under the dirs (default: gestures/hand, gestures/robot, gestures/custom).
    Returns (library, errors); a broken file is reported, not fatal. Later dirs override earlier names."""
    dirs = dirs or [GESTURE_DIR / "hand", GESTURE_DIR / "robot", GESTURE_DIR / "custom"]
    lib, errors = {}, []
    for d in dirs:
        for p in sorted(Path(d).glob("*.json")) if Path(d).is_dir() else []:
            try:
                g = load_gesture(p)
                lib[g.name] = g
            except GestureError as e:
                errors.append(str(e))
    return lib, errors


def save_gesture(g: Gesture, directory: str | Path = GESTURE_DIR / "custom", overwrite: bool = False) -> Path:
    if not _NAME_RE.match(g.name):
        raise GestureError(f"bad gesture name {g.name!r} (letters, digits, _ and - only)")
    p = Path(directory) / f"{g.name}.json"
    if p.exists() and not overwrite:
        raise GestureError(f"{p} exists (choose another name)")
    Path(directory).mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(g.to_dict(), indent=1), encoding="utf-8")
    return p


# --------------------------------------------------------------------------- validation
def side_keyframes(g: Gesture, model, side: str) -> list[Keyframe]:
    """Keyframes in the joint convention of `side` (hand gestures are mirrored for the left hand)."""
    if side not in g.hands:
        raise GestureError(f"gesture {g.name} is not defined for the {side} side (hands={g.hands})")
    if g.model == "omnihand_pro_2025" and g.convention == "right":
        return [Keyframe(model.to_side(k.joints, side), k.duration_s, k.hold_s) for k in g.keyframes]
    if g.model == "omnihand_pro_2025" and g.convention == "left":
        return [Keyframe(model.to_side(model.to_right(k.joints, "left"), side), k.duration_s, k.hold_s)
                for k in g.keyframes]
    return list(g.keyframes)


def validate(g: Gesture, model, side: str, runtime_limits: dict | None = None, require_all: bool = False) -> list[str]:
    """Problems (empty list = OK). runtime_limits: {neutral: [lo, hi]} of the LOADED articulation (rad) win over the
    model limits. Passive joints in a gesture are an error (they follow their active joint)."""
    issues = []
    if g.model != model.name:
        return [f"gesture {g.name} is for model {g.model}, not {model.name}"]
    try:
        kfs = side_keyframes(g, model, side)
    except GestureError as e:
        return [str(e)]
    known = set(getattr(model, "active", {}) or {}) or set(model.arms.get(side, {}))
    for i, k in enumerate(kfs):
        for n, v in k.joints.items():
            if hasattr(model, "passive") and n in model.passive:
                issues.append(f"keyframe {i}: {n} is a passive (mimic) joint and cannot be commanded")
                continue
            if n not in known:
                issues.append(f"keyframe {i}: unknown joint {n!r}")
                continue
            lo, hi = (runtime_limits or {}).get(n) or model.limits(n, side)
            if not (lo - 1e-6 <= v <= hi + 1e-6):
                issues.append(f"keyframe {i}: {n} = {v:.3f} rad outside [{lo:.3f}, {hi:.3f}] ({side})")
        if require_all and i == 0:
            missing = sorted(known - set(k.joints))
            if missing:
                issues.append(f"keyframe 0 does not set {missing}")
    return issues


# --------------------------------------------------------------------------- motion
def smoothstep(u: float) -> float:
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


@dataclass
class Segment:
    start: dict
    end: dict
    t0: float
    move_s: float
    hold_s: float


class Trajectory:
    """Joint-space trajectory through keyframes. Each move uses smoothstep interpolation (zero start/end speed);
    its duration is stretched so that no joint exceeds speed_factor x its velocity limit (peak speed of smoothstep
    = 1.5 x distance / duration)."""

    def __init__(self, start: dict, keyframes: list, velocity: dict, speed_factor: float = 0.5,
                 time_scale: float = 1.0):
        if not 0 < speed_factor <= 1:
            raise GestureError("speed_factor must be in (0, 1]")
        self.segments: list[Segment] = []
        cur, t = dict(start), 0.0
        for k in keyframes:
            end = dict(cur)
            end.update(k.joints)
            need = max([1.5 * abs(end[n] - cur.get(n, end[n])) / (speed_factor * velocity.get(n, 1.0))
                        for n in k.joints] + [0.0])
            move = max(k.duration_s * time_scale, need, 1e-3)
            self.segments.append(Segment(dict(cur), end, t, move, k.hold_s * time_scale))
            t += move + k.hold_s * time_scale
            cur = end
        self.duration = t
        self.final = cur

    def sample(self, t: float) -> dict:
        if not self.segments:
            return {}
        for s in self.segments:
            if t < s.t0 + s.move_s + s.hold_s:
                a = smoothstep((t - s.t0) / s.move_s)
                return {n: s.start.get(n, s.end[n]) + a * (s.end[n] - s.start.get(n, s.end[n])) for n in s.end}
        return dict(self.final)

    def done(self, t: float) -> bool:
        return t >= self.duration


def clamp(values: dict, limits: dict) -> dict:
    return {n: min(max(v, limits[n][0]), limits[n][1]) if n in limits else v for n, v in values.items()}


def gesture_from_pose(name: str, side_values: dict, side: str, model, description: str = "",
                      duration_s: float = 1.0, source: str = "custom") -> Gesture:
    """A captured pose (side convention) -> static gesture stored in the right-hand convention."""
    if model.name == "omnihand_pro_2025":
        joints = model.to_right({k: v for k, v in side_values.items() if k in model.active}, side)
        hands, conv = ["right", "left"], "right"
    else:
        joints, hands, conv = dict(side_values), [side], side
    return Gesture(name=name, model=model.name, keyframes=[Keyframe({k: round(v, 5) for k, v in joints.items()}, duration_s, 0.0)],
                   description=description or f"captured {time.strftime('%Y-%m-%d %H:%M:%S')} from the {side} side",
                   hands=hands, convention=conv, source=source, status="captured_in_sim")


def sequence_from_keyframes(name: str, poses: list, side: str, model, durations: list, holds=None,
                            description: str = "") -> Gesture:
    holds = holds or [0.0] * len(poses)
    if not poses or len(durations) != len(poses) or len(holds) != len(poses):
        raise GestureError("need one duration (and hold) per keyframe")
    g = gesture_from_pose(name, poses[0], side, model, description)
    g.keyframes = [gesture_from_pose(name, p, side, model).keyframes[0] for p in poses]
    for k, d, h in zip(g.keyframes, durations, holds):
        k.duration_s, k.hold_s = float(d), float(h)
    return g
