"""Camera control for the simulated G2 head camera (standard library only: runs inside omni_python too).

Modes
  static  camera holds its pose
  manual  only commands move it (yaw / tilt steps, continuous rotation rate, look-at)
  sweep   automatic: hold `dwell` s on each person, then turn at `turn_speed` to the next
  spin    continuous 360 deg rotation at `turn_speed`
All of this moves ONLY the simulated (virtual) camera, or the simulated robot model as a whole.
It is not a model of the real G2 head joints.

Commands (dicts, or text lines parsed by parse_command):
  left / right [deg]      yaw +/- step            up / down [deg]   tilt step
  rotate <deg/s>          continuous yaw rate     stop              rate 0
  reset                   initial yaw / pitch     pause / resume / toggle   (sweep / spin)
  mode static|manual|sweep|spin                   speed <deg/s>     step <deg>
  look <person index>     turn to that person     set <yaw> [pitch]
Yaw: degrees, 0 = +x (robot front), counter-clockwise positive (left). Pitch: degrees DOWN from horizontal.

UDP: the sim listens on 127.0.0.1:<port> (default 47110). Each datagram = one command (text or JSON);
the reply is the current state as JSON. Send "state" to only read it.
"""
from __future__ import annotations

import json
import math
import socket
import time

MODES = ("static", "manual", "sweep", "spin")
DEFAULT_PORT = 47110


def wrap180(a: float) -> float:
    return (a + 180.0) % 360.0 - 180.0


def parse_command(text: str | dict) -> dict:
    """'left 10' -> {'cmd': 'yaw', 'delta': 10}. Raises ValueError for unknown commands."""
    if isinstance(text, dict):
        return text
    text = text.strip()
    if text.startswith("{"):
        return json.loads(text)
    parts = text.lower().split()
    if not parts:
        raise ValueError("empty command")
    c, args = parts[0], parts[1:]
    num = (lambda i, d=None: float(args[i]) if len(args) > i else d)
    if c in ("left", "a"):
        return {"cmd": "yaw", "delta": num(0)}
    if c in ("right", "d"):
        return {"cmd": "yaw", "delta": -num(0) if args else None, "dir": -1}
    if c in ("up", "w"):
        return {"cmd": "tilt", "delta": -num(0) if args else None, "dir": -1}
    if c in ("down", "s"):
        return {"cmd": "tilt", "delta": num(0)}
    if c in ("reset", "r"):
        return {"cmd": "reset"}
    if c in ("pause", "resume", "toggle", "stop", "state"):
        return {"cmd": c}
    if c == "rotate":
        return {"cmd": "rotate", "rate": num(0, 30.0)}
    if c == "mode" and args and args[0] in MODES:
        return {"cmd": "mode", "value": args[0]}
    if c in MODES:
        return {"cmd": "mode", "value": c}
    if c in ("speed", "step") and args:
        return {"cmd": c, "value": num(0)}
    if c in ("look", "lookat", "look_at") and args:
        return {"cmd": "look_at", "person": int(args[0])}
    if c == "set" and args:
        return {"cmd": "set", "yaw": num(0), "pitch": num(1)}
    raise ValueError(f"unknown camera command {text!r}")


class CameraController:
    """Yaw / pitch state machine. `targets`: list of (index, yaw_deg, label, distance_m)."""

    def __init__(self, targets=(), mode: str = "static", dwell_s: float = 8.0, turn_speed: float = 30.0,
                 step_deg: float = 5.0, pitch_deg: float = 12.0, pitch_limits=(-30.0, 45.0),
                 yaw_deg: float | None = None, now: float | None = None):
        if mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        self.targets = list(targets)
        self.mode, self.dwell, self.turn_speed, self.step_deg = mode, dwell_s, turn_speed, step_deg
        self.pitch_limits = pitch_limits
        t0 = time.time() if now is None else now
        self.init_yaw = yaw_deg if yaw_deg is not None else (self.targets[0][1] if self.targets and mode == "sweep" else 0.0)
        self.init_pitch = pitch_deg
        self.yaw, self.pitch = self.init_yaw % 360.0, self._clip_pitch(pitch_deg)
        self.rate = 0.0                  # manual continuous rotation [deg/s]
        self.paused = False
        self.k = 0                       # sweep: current target
        self.phase, self.phase_t = "hold", t0
        self.from_yaw = self.to_yaw = self.yaw
        self.last_t = t0
        self.events: list[str] = []      # "arrived k" messages for the sim log

    def _clip_pitch(self, p: float) -> float:
        return max(self.pitch_limits[0], min(self.pitch_limits[1], p))

    # ---------------------------------------------------------------- commands
    def command(self, cmd, now: float | None = None) -> dict:
        now = time.time() if now is None else now
        c = parse_command(cmd)
        k = c.get("cmd")
        if k == "yaw":
            d = c.get("delta")
            d = (self.step_deg * c.get("dir", 1)) if d is None else d
            self._to_manual()
            self.yaw = (self.yaw + d) % 360.0
        elif k == "tilt":
            d = c.get("delta")
            d = (self.step_deg * c.get("dir", 1)) if d is None else d
            self.pitch = self._clip_pitch(self.pitch + d)
        elif k == "rotate":
            self._to_manual()
            self.rate = float(c.get("rate", 30.0))
        elif k == "stop":
            self.rate = 0.0
        elif k == "reset":
            self.yaw, self.pitch, self.rate = self.init_yaw % 360.0, self._clip_pitch(self.init_pitch), 0.0
            self.phase, self.phase_t, self.k = "hold", now, 0
        elif k == "pause":
            self.paused = True
        elif k == "resume":
            self.paused = False
            self.phase_t = now
        elif k == "toggle":
            self.paused = not self.paused
            self.phase_t = now
        elif k == "mode":
            v = c["value"]
            if v not in MODES:
                raise ValueError(f"mode must be one of {MODES}")
            self.mode, self.rate, self.paused = v, 0.0, False
            self.phase, self.phase_t = "hold", now
            if v == "sweep" and self.targets:
                self.k = self._nearest_target()
        elif k == "speed":
            self.turn_speed = max(1.0, float(c["value"]))
        elif k == "step":
            self.step_deg = max(0.5, float(c["value"]))
        elif k == "look_at":
            idx = int(c["person"])
            t = next((t for t in self.targets if t[0] == idx), None)
            if t is None:
                raise ValueError(f"no person {idx}; known: {[t[0] for t in self.targets]}")
            self._to_manual()
            self.yaw = t[1] % 360.0
        elif k == "set":
            self._to_manual()
            if c.get("yaw") is not None:
                self.yaw = float(c["yaw"]) % 360.0
            if c.get("pitch") is not None:
                self.pitch = self._clip_pitch(float(c["pitch"]))
        elif k == "state":
            pass
        else:
            raise ValueError(f"unknown command {c}")
        return self.state(now)

    def _to_manual(self):
        if self.mode in ("sweep", "spin", "static"):
            self.mode = "manual"
        self.rate = 0.0 if self.mode != "manual" else self.rate

    def _nearest_target(self) -> int:
        return min(range(len(self.targets)), key=lambda i: abs(wrap180(self.targets[i][1] - self.yaw)))

    # ---------------------------------------------------------------- time step
    def step(self, now: float | None = None) -> tuple[float, float]:
        now = time.time() if now is None else now
        dt = max(0.0, now - self.last_t)
        self.last_t = now
        if self.mode == "manual" and self.rate:
            self.yaw = (self.yaw + self.rate * dt) % 360.0
        elif self.mode == "spin" and not self.paused:
            self.yaw = (self.yaw + self.turn_speed * dt) % 360.0
        elif self.mode == "sweep" and not self.paused and self.targets:
            if self.phase == "hold":
                if now - self.phase_t >= self.dwell and len(self.targets) > 1:
                    self.k = (self.k + 1) % len(self.targets)
                    delta = (self.targets[self.k][1] - self.yaw) % 360.0   # always turn the same way round
                    self.phase, self.phase_t = "turn", now
                    self.from_yaw, self.to_yaw = self.yaw, self.yaw + delta
            else:
                dur = max((self.to_yaw - self.from_yaw) / max(self.turn_speed, 1e-3), 1e-3)
                a = min((now - self.phase_t) / dur, 1.0)
                self.yaw = (self.from_yaw + a * (self.to_yaw - self.from_yaw)) % 360.0
                if a >= 1.0:
                    self.yaw = self.targets[self.k][1] % 360.0
                    self.phase, self.phase_t = "hold", now
                    t = self.targets[self.k]
                    self.events.append(f"looking at person {t[0]} ({t[2]}) at {t[3]} m")
        return self.yaw, self.pitch

    def moving(self) -> bool:
        return ((self.mode == "manual" and bool(self.rate)) or (self.mode == "spin" and not self.paused)
                or (self.mode == "sweep" and self.phase == "turn" and not self.paused))

    def state(self, now: float | None = None) -> dict:
        return {"time": round(time.time() if now is None else now, 3), "mode": self.mode,
                "yaw_deg": round(self.yaw % 360.0, 2), "pitch_down_deg": round(self.pitch, 2),
                "paused": self.paused, "moving": self.moving(), "rate_deg_s": self.rate,
                "turn_speed": self.turn_speed, "step_deg": self.step_deg, "dwell_s": self.dwell,
                "sweep_target": self.targets[self.k][0] if self.targets and self.mode == "sweep" else None,
                "targets": [{"person": t[0], "yaw_deg": round(t[1], 1), "label": t[2], "distance_m": t[3]}
                            for t in self.targets]}


def visible_people(people_xy, cam_xy, cam_yaw_deg: float, hfov_deg: float) -> list[dict]:
    """Ground truth (evaluation only): people inside the horizontal field of view.

    people_xy: list of dicts with person, x, y, label. Returns bearing (+ = right in the image) and distance.
    """
    out = []
    for p in people_xy:
        dx, dy = p["x"] - cam_xy[0], p["y"] - cam_xy[1]
        ang = math.degrees(math.atan2(dy, dx))
        rel = wrap180(ang - cam_yaw_deg)          # + = left of the optical axis (ccw)
        if abs(rel) <= hfov_deg / 2:
            out.append({"person": p["person"], "label": p.get("label"), "bearing_deg": round(-rel, 1),
                        "distance_m": round(math.hypot(dx, dy), 2)})
    return out


def hfov_deg(width_px: int = 640, fx: float = 304.3) -> float:
    return math.degrees(2 * math.atan(width_px / 2 / fx))


class UdpCommandServer:
    """Non-blocking UDP command endpoint (127.0.0.1 only). poll() -> list of (command_text, addr)."""

    def __init__(self, port: int = DEFAULT_PORT, host: str = "127.0.0.1"):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((host, port))
        self.sock.setblocking(False)
        self.port = self.sock.getsockname()[1]

    def poll(self, max_n: int = 20) -> list:
        out = []
        for _ in range(max_n):
            try:
                data, addr = self.sock.recvfrom(4096)
            except (BlockingIOError, OSError):
                break
            out.append((data.decode("utf-8", "replace"), addr))
        return out

    def reply(self, addr, obj: dict) -> None:
        try:
            self.sock.sendto(json.dumps(obj).encode(), addr)
        except OSError:
            pass

    def close(self):
        self.sock.close()


def send_command(cmd: str | dict, port: int = DEFAULT_PORT, host: str = "127.0.0.1", timeout: float = 1.0) -> dict:
    """Client side: send one command, return the sim's reply (state or error)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout)
    try:
        s.sendto((json.dumps(cmd) if isinstance(cmd, dict) else str(cmd)).encode(), (host, port))
        data, _ = s.recvfrom(65536)
        return json.loads(data.decode())
    except (socket.timeout, OSError) as e:
        return {"error": f"no answer from the simulation on udp {host}:{port} ({e})"}
    finally:
        s.close()
