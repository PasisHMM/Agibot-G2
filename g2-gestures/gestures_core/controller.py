"""Gesture controller: turns gestures, slider edits and the joint test into joint position targets.

Simulator independent (unit-tested with a fake articulation). gesture_app.py calls step(now, measured) once per
physics step and sends the returned targets with ArticulationAction. While FROZEN it returns nothing, so the
Physics Inspector (or any other tool) can move the joints without being overwritten; capture() then reads the
measured positions.
"""
from __future__ import annotations

from .jointtest import analyze_step, plan_joint_test, summarize
from .library import (Gesture, GestureError, Trajectory, clamp, gesture_from_pose, sequence_from_keyframes,
                      side_keyframes, validate)


class Part:
    """One controllable group: a hand side or an arm side, with its asset joint names."""

    def __init__(self, model, side: str, dof_names: list[str], runtime_limits: dict | None = None,
                 passive_mode: str = "auto", passive_has_mimic: bool = False):
        self.model, self.side = model, side
        self.kind = "hand" if model.name == "omnihand_pro_2025" else "arm"
        self.map, self.passive_map = {}, {}           # neutral -> asset dof name
        for d in dof_names:
            hit = model.split(d)
            if hit and hit[0] == side:
                if self.kind == "hand" and model.is_passive(hit[1]):
                    self.passive_map[hit[1]] = d
                else:
                    self.map[hit[1]] = d
        order = model.order if self.kind == "hand" else sorted(model.arms[side])
        self.joints = [n for n in order if n in self.map]
        self.missing = [n for n in order if n not in self.map]
        rl = runtime_limits or {}
        self.limits = {}
        for n in self.joints:
            lo, hi = model.limits(n, side)
            if self.map[n] in rl:                       # loaded articulation wins, intersected with the model
                lo, hi = max(lo, rl[self.map[n]][0]), min(hi, rl[self.map[n]][1])
            self.limits[n] = [lo, hi]
        # passive joints: driven from the URDF mimic multipliers only when the asset has no coupling of its own
        self.drive_passive = self.kind == "hand" and bool(self.passive_map) and (
            passive_mode == "coupled" or (passive_mode == "auto" and not passive_has_mimic))

    def velocity(self) -> dict:
        if self.kind == "hand":
            return {n: self.model.velocity(n) for n in self.joints}
        return {n: self.model.velocity(n, self.side) for n in self.joints}

    def measured(self, dof_positions: dict) -> dict:
        return {n: dof_positions[self.map[n]] for n in self.joints if self.map[n] in dof_positions}

    def to_dofs(self, neutral_targets: dict) -> dict:
        out = {self.map[n]: v for n, v in neutral_targets.items() if n in self.map}
        if self.drive_passive:
            for k, v in self.model.passive_targets(neutral_targets).items():
                if k in self.passive_map:
                    out[self.passive_map[k]] = v
        return out


class GestureController:
    def __init__(self, parts: list[Part], speed_factor: float = 0.5):
        self.parts = {f"{p.kind}:{p.side}": p for p in parts if p.joints}
        self.speed = speed_factor
        self.targets: dict = {}          # part key -> {neutral: value}
        self.traj: dict = {}             # part key -> (Trajectory, t0)
        self.frozen = False
        self.keyframes: list = []        # captured poses of the active part
        self.test = None
        self.log: list[str] = []
        self.initial: dict = {}

    # ------------------------------------------------------------ helpers
    def part(self, kind: str, side: str | None = None) -> Part | None:
        """First part of that kind, or exactly kind:side (robot with two hands / two arms)."""
        if side:
            return self.parts.get(f"{kind}:{side}")
        return next((p for k, p in self.parts.items() if k.startswith(kind)), None)

    def init_from(self, dof_positions: dict) -> None:
        """Hold the current pose (also all uncontrolled joints of a robot keep their targets elsewhere)."""
        for k, p in self.parts.items():
            m = p.measured(dof_positions)
            self.targets[k] = clamp(m, p.limits)
            self.initial[k] = dict(self.targets[k])

    # ------------------------------------------------------------ commands
    def play(self, g: Gesture, now: float, extra_hand: Gesture | None = None, side: str | None = None) -> list[str]:
        kind = "hand" if g.model == "omnihand_pro_2025" else "arm"
        p = self.part(kind, side)
        if p is None:
            where = f"{kind}:{side}" if side else kind
            raise GestureError(f"no {where} joints of model {g.model} in the loaded asset: gesture {g.name} unsupported")
        limits = {n: p.limits[n] for n in p.joints}
        issues = validate(g, p.model, p.side, limits)
        unsupported = [n for k in side_keyframes(g, p.model, p.side) for n in k.joints if n in p.missing]
        if unsupported:
            raise GestureError(f"{g.name}: joints not in the asset: {sorted(set(unsupported))}")
        if issues:
            raise GestureError(f"{g.name}: " + "; ".join(issues))
        key = f"{p.kind}:{p.side}"
        self.frozen = False
        self.traj[key] = (Trajectory(self.targets[key], side_keyframes(g, p.model, p.side), p.velocity(), self.speed), now)
        msgs = [f"playing {g.name} on {key} ({self.traj[key][0].duration:.1f} s, source {g.source}, status {g.status})"]
        if extra_hand is not None and self.part("hand", p.side if side else None) is not None:
            msgs += self.play(extra_hand, now, side=p.side if side else None)
        elif g.hand_gesture and self.part("hand") is None:
            msgs.append(f"(hand gesture {g.hand_gesture} skipped: no OmniHand joints in this asset)")
        self.log += msgs
        return msgs

    def stop(self) -> None:
        self.traj.clear()
        self.test = None

    def set_joint(self, neutral: str, value: float, kind: str = "hand", side: str | None = None) -> float:
        p = self.part(kind, side)
        if p is None or neutral not in p.limits:
            raise GestureError(f"unknown {kind} joint {neutral!r}")
        key = f"{p.kind}:{p.side}"
        self.traj.pop(key, None)
        lo, hi = p.limits[neutral]
        v = min(max(float(value), lo), hi)
        self.targets[key][neutral] = v
        return v

    def reset(self, now: float) -> None:
        for key, p in self.parts.items():
            start = {n: 0.0 for n in p.joints} if p.kind == "hand" else self.initial.get(key, {})
            from .library import Keyframe
            self.traj[key] = (Trajectory(self.targets[key], [Keyframe(clamp(start, p.limits), 1.0)], p.velocity(),
                                         self.speed), now)
        self.frozen = False

    def capture(self, dof_positions: dict, kind: str = "hand", side: str | None = None) -> dict:
        p = self.part(kind, side)
        if p is None:
            raise GestureError(f"no {kind} in this asset")
        return clamp(p.measured(dof_positions), p.limits)

    def capture_gesture(self, name: str, dof_positions: dict, kind: str = "hand", description: str = "",
                        side: str | None = None) -> Gesture:
        p = self.part(kind, side)
        if p is None:
            raise GestureError(f"no {kind} {side or ''} in this asset")
        return gesture_from_pose(name, self.capture(dof_positions, kind, side), p.side, p.model, description)

    def add_keyframe(self, dof_positions: dict, kind: str = "hand", side: str | None = None) -> int:
        self.keyframes.append(self.capture(dof_positions, kind, side))
        return len(self.keyframes)

    def keyframe_gesture(self, name: str, duration_s: float, kind: str = "hand", hold_s: float = 0.0,
                         side: str | None = None) -> Gesture:
        if len(self.keyframes) < 1:
            raise GestureError("no keyframes captured")
        p = self.part(kind, side)
        n = len(self.keyframes)
        return sequence_from_keyframes(name, self.keyframes, p.side, p.model, [duration_s] * n, [hold_s] * n)

    # ------------------------------------------------------------ joint test
    def start_test(self, dof_positions: dict, now: float, fraction: float = 0.25, kind: str = "hand",
                   side: str | None = None) -> list[dict]:
        p = self.part(kind, side)
        if p is None:
            raise GestureError(f"no {kind} joints to test")
        key = f"{p.kind}:{p.side}"
        self.traj.pop(key, None)
        self.frozen = False
        init = p.measured(dof_positions)
        steps = plan_joint_test(p.joints, p.limits, init, fraction)
        coupling = {}
        if p.kind == "hand":
            for k, ps in p.model.passive.items():
                if k in p.passive_map:
                    coupling[p.passive_map[k]] = (p.map.get(ps["mimic_of"]), ps["multiplier"])
        self.test = {"key": key, "part": p, "init": dict(self.targets[key]), "steps": steps, "i": 0,
                     "phase": "move", "t": now, "before": None, "results": [], "coupling": coupling}
        return steps

    def _test_step(self, now: float, dof_positions: dict, settle_tol: float = 0.01, timeout: float = 2.5):
        t = self.test
        p, key = t["part"], t["key"]
        if t["i"] >= len(t["steps"]):
            t["summary"] = summarize(t["results"])
            t["done"] = True
            self.targets[key] = dict(t["init"])
            return
        s = t["steps"][t["i"]]
        if "skip" in s:
            t["results"].append(s)
            t["i"] += 1
            return
        n = s["joint"]
        if t["phase"] == "move":
            if t["before"] is None:
                t["before"] = dict(dof_positions)
                t["t"] = now
                self.targets[key] = dict(t["init"], **{n: s["target"]})
            meas = dof_positions.get(p.map[n], 0.0)
            if abs(meas - s["target"]) < settle_tol or now - t["t"] > timeout:
                if now - t["t"] > 0.3:     # give the drive a moment even if it starts inside the tolerance
                    r = analyze_step(p.map[n], t["before"], dof_positions, s["commanded_delta"], t["coupling"])
                    r.update(neutral=n, settle_s=round(now - t["t"], 2), timed_out=now - t["t"] > timeout)
                    t["results"].append(r)
                    self.targets[key] = dict(t["init"])
                    t["phase"], t["t"] = "return", now
        else:
            meas = dof_positions.get(p.map[n], 0.0)
            if abs(meas - t["init"].get(n, meas)) < settle_tol or now - t["t"] > timeout:
                t["phase"], t["before"] = "move", None
                t["i"] += 1

    # ------------------------------------------------------------ per physics step
    def step(self, now: float, dof_positions: dict) -> dict:
        """Asset dof name -> target for this step ({} when frozen)."""
        if self.frozen:
            return {}
        if self.test and not self.test.get("done"):
            self._test_step(now, dof_positions)
        for key, (tr, t0) in list(self.traj.items()):
            self.targets[key].update(tr.sample(now - t0))
            if tr.done(now - t0):
                del self.traj[key]
        out = {}
        for key, p in self.parts.items():
            out.update(p.to_dofs(self.targets.get(key, {})))
        return out

    def busy(self) -> bool:
        return bool(self.traj) or bool(self.test and not self.test.get("done"))
