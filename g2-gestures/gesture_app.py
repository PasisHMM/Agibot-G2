"""OmniHand Pro 2025 / AGIBOT G2 gesture demo in Isaac Sim 5.1 (SIMULATION ONLY; never talks to a real robot).

Run with Isaac Sim's Python inside the Genie Sim container (normally through demo_gestures.sh):
    omni_python gesture_app.py --mode hand --hand right --asset /path/omnihand_pro_right.urdf
    omni_python gesture_app.py --mode robot --asset /geniesim_assets/robot/G2_omnipicker/robot_fix.usda

Separate stage with ACTIVE physics: the articulation keeps its drives and collisions; the base (palm or robot) is
fixed to the world; every joint is moved with position targets (ArticulationAction), interpolated smoothly and
limited to speed x the official velocity limits. Passive (mimic) finger joints are never commanded on their own:
they follow PhysX mimic joints if the asset has them, otherwise (--passive auto) the app drives them with the
official URDF mimic multipliers ("coupling emulation").

Control: the "G2 Gestures" window (omni.ui) and/or UDP commands (python3 gesture_cli.py ...).
Outputs: outputs/<time>/ app.log, inspection.json, gestures.jsonl (commanded vs measured), joint_test.json/.csv,
screenshots, custom gestures in gestures/custom/.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--mode", choices=["hand", "robot"], default="hand")
ap.add_argument("--hand", choices=["right", "left"], default="right")
ap.add_argument("--asset", required=True, help="USD (.usd/.usda/.usdc) or URDF of the hand / robot")
ap.add_argument("--gesture", default="", help="play this gesture once after start")
ap.add_argument("--joint-test", action="store_true", help="run the automated joint test after start")
ap.add_argument("--speed", type=float, default=0.5, help="fraction of the official velocity limits (0-1]")
ap.add_argument("--passive", choices=["auto", "coupled", "ignore"], default="auto")
ap.add_argument("--no-gravity", action="store_true", help="robot mode: switch gravity off (only if it sags)")
ap.add_argument("--headless", action="store_true")
ap.add_argument("--no-ui", action="store_true")
ap.add_argument("--port", type=int, default=47120, help="UDP command port (0 = off)")
ap.add_argument("--out", default="")
ap.add_argument("--kit-dir", default="")
ap.add_argument("--exit-after", type=float, default=0.0, help="quit after N s (scripted runs)")
A = ap.parse_args()
OUT = A.out or os.path.join(HERE, "outputs", time.strftime("gestures_%Y%m%d_%H%M%S"))
os.makedirs(OUT, exist_ok=True)
LOGF = open(os.path.join(OUT, "app.log"), "a")


def log(msg: str) -> None:
    line = f"[g2-gestures] {msg}"
    print(line, flush=True)
    LOGF.write(line + "\n")
    LOGF.flush()


if not os.path.exists(A.asset) and "://" not in A.asset:
    log(f"asset not found: {A.asset}")
    sys.exit(2)

from isaacsim import SimulationApp  # noqa: E402

extra = []
kit_dir = A.kit_dir or ("/workspace/.kit" if os.path.isdir("/workspace") and os.access("/workspace", os.W_OK) else "")
if kit_dir:  # writable Kit token dirs (same workaround as g2-shirt-color/sim/spawn_people_publish.py)
    for tok, sub in [("data", "data"), ("cache", "cache"), ("logs", "logs"), ("documents", "documents"),
                     ("omni_data", "data"), ("omni_cache", "cache"), ("omni_logs", "logs")]:
        os.makedirs(f"{kit_dir}/{sub}", exist_ok=True)
        extra.append(f"--/app/tokens/{tok}={kit_dir}/{sub}")
app = SimulationApp({"headless": A.headless, "width": 1280, "height": 720, "extra_args": extra})

import numpy as np  # noqa: E402
from isaacsim.core.api.world import World  # noqa: E402
from pxr import UsdPhysics  # noqa: E402

from gestures_core import isaac_rig  # noqa: E402
from gestures_core.controller import GestureController, Part  # noqa: E402
from gestures_core.jointtest import write_csv  # noqa: E402
from gestures_core.library import GestureError, load_library, save_gesture  # noqa: E402
from gestures_core.model import ArmModel, HandModel  # noqa: E402
from gestures_core.net import UdpServer  # noqa: E402
from gestures_core.usd_inspect import classify, inspect_stage, verdict  # noqa: E402

world = World(stage_units_in_meters=1.0, physics_dt=1.0 / 120.0, rendering_dt=1.0 / 60.0)
stage = isaac_rig.stage()
if A.mode == "robot":
    world.scene.add_default_ground_plane()
if A.no_gravity:
    for p in stage.Traverse():
        if p.IsA(UsdPhysics.Scene):
            UsdPhysics.Scene(p).CreateGravityMagnitudeAttr(0.0)

# ------------------------------------------------------------------------------------------ asset
base = "/World/Hand" if A.mode == "hand" else "/World/G2"
try:
    if A.asset.lower().endswith(".urdf"):
        root = isaac_rig.import_urdf(A.asset, fix_base=True)
        log(f"URDF imported: articulation root {root}")
    else:
        isaac_rig.reference_usd(A.asset, base)
        for _ in range(10):
            app.update()
        roots = isaac_rig.articulation_roots(base)
        root = roots[0] if roots else ""
        log(f"USD referenced at {base}; articulation roots: {roots}")
except Exception as e:
    log(f"loading the asset failed: {e!r}")
    app.close()
    sys.exit(3)

hand_model, arm_model = HandModel(), ArmModel()
rep = inspect_stage(stage, base if not A.asset.lower().endswith(".urdf") else "/")
cls = classify(rep, hand_model, arm_model)
problems = verdict(rep, cls, hand_model)
json.dump({"asset": A.asset, "mode": A.mode, "usd": rep, "classified": cls, "findings": problems},
          open(os.path.join(OUT, "inspection.json"), "w"), indent=1, default=str)
for m in problems:
    log(f"inspection: {m}")
if not root:
    log("no articulation in this asset -> nothing can move. See GESTURE_TUTORIAL.md section 13 (import the URDF).")
    app.close()
    sys.exit(4)
log(f"base: {isaac_rig.ensure_fixed_base(root)}")

rig = isaac_rig.Rig(world, root, "g2g")
world.reset()
rig.post_reset()
rt_limits = rig.limits()
usd_lim = isaac_rig.usd_joint_limits_rad()
log(f"{len(rig.names)} DOFs: {rig.names}")
for n in rig.names:
    a, b = rt_limits.get(n), usd_lim.get(n)
    if a and b and (abs(a[0] - b[0]) > 1e-3 or abs(a[1] - b[1]) > 1e-3):
        log(f"limit check {n}: runtime {a} vs USD {b} rad (runtime is used)")

has_mimic = any("mimic" in j for j in rep["joints"])
parts = []
if A.mode == "hand" or cls["hands_found"]:
    side = A.hand if A.hand in cls["hands_found"] or not cls["hands_found"] else cls["hands_found"][0]
    if A.mode == "hand" and cls["hands_found"] and A.hand not in cls["hands_found"]:
        log(f"--hand {A.hand} requested but this asset has the {cls['hands_found']} hand; using {side}")
    parts.append(Part(hand_model, side, rig.names, rt_limits, A.passive, has_mimic))
if A.mode == "robot":
    for s in ("right", "left"):
        parts.append(Part(arm_model, s, rig.names, rt_limits))
ctl = GestureController(parts, A.speed)
for k, p in ctl.parts.items():
    log(f"controllable {k}: {len(p.joints)} joints; missing {p.missing or 'none'}"
        + (f"; passive joints driven by URDF mimic multipliers" if p.kind == "hand" and p.drive_passive else ""))
if not ctl.parts:
    log("no OmniHand Pro 2025 or G2 arm joints recognised in this articulation: gestures unsupported "
        "(joint names in inspection.json)")
pos0 = rig.positions()
ctl.init_from(pos0)
HOLD_ALL = dict(pos0)          # robot: every other joint keeps its start position (no collapse)

LIB, errs = load_library()
for e in errs:
    log(f"gesture file problem: {e}")
log(f"{len(LIB)} gestures: {sorted(LIB)}")

if A.mode == "hand":
    isaac_rig.close_up_camera(root, distance=0.45, height=0.05)
else:
    isaac_rig.close_up_camera(root, distance=2.6, height=0.3)

REC = open(os.path.join(OUT, "gestures.jsonl"), "a")
state = {"playing": "", "last_rec": 0.0, "test_saved": False}


def play(name: str) -> str:
    g = LIB.get(name)
    if g is None:
        return f"unknown gesture {name!r}"
    extra_hand = LIB.get(g.hand_gesture) if g.hand_gesture else None
    try:
        msgs = ctl.play(g, time.time(), extra_hand)
    except GestureError as e:
        log(f"cannot play {name}: {e}")
        return str(e)
    state["playing"] = name
    for m in msgs:
        log(m)
    return "; ".join(msgs)


def save_custom(name: str, desc: str = "") -> str:
    kind = "hand" if ctl.part("hand") else "arm"
    g = ctl.capture_gesture(name, rig.positions(), kind, desc)
    p = save_gesture(g)
    LIB[g.name] = g
    log(f"saved {p}")
    return str(p)


def screenshot() -> str:
    path = os.path.join(OUT, time.strftime("shot_%H%M%S.png"))
    try:
        from omni.kit.viewport.utility import capture_viewport_to_file, get_active_viewport
        capture_viewport_to_file(get_active_viewport(), path)
        return path
    except Exception as e:
        return f"screenshot failed ({e!r}); use the Isaac Sim menu or a screen capture tool"


def handle(cmd: str) -> dict:
    """Text commands (UDP and UI): play NAME | stop | reset | freeze on|off | set JOINT VALUE | capture NAME [desc] |
    key add | key clear | key save NAME [duration] | key play | test | screenshot | speed X | list | state"""
    parts = cmd.split()
    if not parts:
        return {"ok": False, "error": "empty"}
    c, args = parts[0].lower(), parts[1:]
    try:
        if c == "play" and args:
            return {"ok": args[0] in LIB, "msg": play(args[0])}
        if c == "stop":
            ctl.stop()
            return {"ok": True}
        if c == "reset":
            ctl.reset(time.time())
            return {"ok": True}
        if c == "freeze":
            ctl.frozen = (args[0].lower() in ("on", "1", "true")) if args else not ctl.frozen
            log(f"controller {'FROZEN (Physics Inspector may move joints)' if ctl.frozen else 'active'}")
            return {"ok": True, "frozen": ctl.frozen}
        if c == "set" and len(args) == 2:
            kind = "hand" if ctl.part("hand") and args[0] in ctl.part("hand").limits else "arm"
            return {"ok": True, "value": ctl.set_joint(args[0], float(args[1]), kind)}
        if c == "capture" and args:
            return {"ok": True, "path": save_custom(args[0], " ".join(args[1:]))}
        if c == "key" and args:
            kind = "hand" if ctl.part("hand") else "arm"
            if args[0] == "add":
                return {"ok": True, "keyframes": ctl.add_keyframe(rig.positions(), kind)}
            if args[0] == "clear":
                ctl.keyframes.clear()
                return {"ok": True, "keyframes": 0}
            if args[0] in ("save", "play") :
                name = args[1] if args[0] == "save" and len(args) > 1 else "_preview"
                dur = float(args[2]) if args[0] == "save" and len(args) > 2 else (float(args[1]) if args[0] == "play" and len(args) > 1 else 1.0)
                g = ctl.keyframe_gesture(name, dur, kind)
                if args[0] == "save":
                    p = save_gesture(g)
                    LIB[g.name] = g
                    log(f"saved sequence {p} ({len(g.keyframes)} keyframes)")
                    return {"ok": True, "path": str(p)}
                LIB[g.name] = g
                return {"ok": True, "msg": play(g.name)}
        if c == "test":
            steps = ctl.start_test(rig.positions(), time.time(), kind="hand" if ctl.part("hand") else "arm")
            state["test_saved"] = False
            log(f"joint test started: {len(steps)} joints")
            return {"ok": True, "steps": len(steps)}
        if c == "screenshot":
            return {"ok": True, "path": screenshot()}
        if c == "speed" and args:
            ctl.speed = min(1.0, max(0.05, float(args[0])))
            return {"ok": True, "speed": ctl.speed}
        if c == "list":
            return {"ok": True, "gestures": {k: {"model": g.model, "source": g.source, "status": g.status,
                                                  "dynamic": g.dynamic} for k, g in sorted(LIB.items())}}
        if c == "state":
            pos = rig.positions()
            return {"ok": True, "frozen": ctl.frozen, "busy": ctl.busy(), "playing": state["playing"],
                    "parts": {k: {"targets": ctl.targets.get(k), "measured": p.measured(pos), "limits": p.limits,
                                  "missing": p.missing} for k, p in ctl.parts.items()},
                    "keyframes": len(ctl.keyframes), "out": OUT}
        return {"ok": False, "error": f"unknown command {cmd!r}"}
    except (GestureError, ValueError) as e:
        return {"ok": False, "error": str(e)}


# ------------------------------------------------------------------------------------------ UI (omni.ui)
UI = {}
if not A.headless and not A.no_ui:
    try:
        import omni.ui as ui
        win = ui.Window("G2 Gestures (simulation)", width=430, height=760)
        names = sorted(LIB)
        with win.frame:
            with ui.ScrollingFrame():
                with ui.VStack(spacing=4):
                    ui.Label(f"mode {A.mode}  |  parts {list(ctl.parts)}  |  simulation only", height=18)
                    with ui.HStack(height=24):
                        combo = ui.ComboBox(0, *names) if names else None
                        ui.Button("Play", clicked_fn=lambda: names and log(play(names[combo.model.get_item_value_model().as_int])))
                        ui.Button("Stop", clicked_fn=ctl.stop)
                        ui.Button("Reset", clicked_fn=lambda: ctl.reset(time.time()))
                    with ui.HStack(height=24):
                        ui.Label("Freeze (Physics Inspector)", width=190)
                        frz = ui.CheckBox()
                        frz.model.add_value_changed_fn(lambda m: handle("freeze " + ("on" if m.as_bool else "off")))
                    with ui.HStack(height=24):
                        name_f = ui.StringField()
                        name_f.model.set_value("my_gesture")
                        ui.Button("Save pose", clicked_fn=lambda: log(str(handle("capture " + name_f.model.as_string))))
                    with ui.HStack(height=24):
                        ui.Button("Add keyframe", clicked_fn=lambda: log(str(handle("key add"))))
                        dur_f = ui.FloatField()
                        dur_f.model.set_value(1.0)
                        ui.Button("Preview", clicked_fn=lambda: log(str(handle(f"key play {dur_f.model.as_float}"))))
                        ui.Button("Save seq", clicked_fn=lambda: log(str(handle(
                            f"key save {name_f.model.as_string} {dur_f.model.as_float}"))))
                        ui.Button("Clear", clicked_fn=lambda: log(str(handle("key clear"))))
                    with ui.HStack(height=24):
                        ui.Button("Run joint test", clicked_fn=lambda: log(str(handle("test"))))
                        ui.Button("Screenshot", clicked_fn=lambda: log(str(handle("screenshot"))))
                    UI["rows"] = {}
                    for key, p in ctl.parts.items():
                        ui.Label(f"{key} joints (slider = target, rad; text = measured / target)", height=18)
                        for n in p.joints:
                            lo, hi = p.limits[n]
                            with ui.HStack(height=20):
                                ui.Label(n, width=110)
                                s = ui.FloatSlider(min=lo, max=hi)
                                s.model.set_value(ctl.targets[key].get(n, 0.0))
                                kind = p.kind
                                s.model.add_value_changed_fn(
                                    lambda m, n=n, kind=kind: UI.get("syncing") or ctl.set_joint(n, m.as_float, kind))
                                lab = ui.Label("", width=110)
                                UI["rows"][(key, n)] = (s, lab)
        log("UI window 'G2 Gestures (simulation)' ready")
    except Exception as e:
        log(f"omni.ui window not available ({e!r}); use gesture_cli.py")

UDP = None
if A.port:
    try:
        UDP = UdpServer(A.port)
        log(f"commands: udp 127.0.0.1:{UDP.port}  (python3 gesture_cli.py list | play fist | freeze on | capture NAME ...)")
    except OSError as e:
        log(f"UDP port {A.port} not available ({e}); UI only")

if A.gesture:
    state["start_gesture"] = A.gesture
if A.joint_test:
    state["start_test"] = True

# ------------------------------------------------------------------------------------------ loop
t_start, frame = time.time(), 0
log("running (Ctrl+C or close the window to stop)")
try:
    while app.is_running():
        now = time.time()
        pos = rig.positions()
        if now - t_start > 1.0 and state.pop("start_gesture", None):  # wait 1 s, then play once
            log(play(A.gesture))
        if state.pop("start_test", None):
            handle("test")
        if UDP is not None:
            for text, addr in UDP.poll():
                UDP.reply(addr, handle(text))
        targets = ctl.step(now, pos)
        if targets:
            if A.mode == "robot":
                targets = dict(HOLD_ALL, **targets)
            rig.command(targets)
        if ctl.test and ctl.test.get("done") and not state["test_saved"]:
            res = {"summary": ctl.test["summary"], "results": ctl.test["results"], "steps": ctl.test["steps"]}
            json.dump(res, open(os.path.join(OUT, "joint_test.json"), "w"), indent=1, default=str)
            write_csv(ctl.test["results"], os.path.join(OUT, "joint_test.csv"))
            log(f"joint test done: {json.dumps(ctl.test['summary'], default=str)[:600]}  -> {OUT}/joint_test.json")
            state["test_saved"] = True
        if ctl.busy() and now - state["last_rec"] > 0.1:
            state["last_rec"] = now
            REC.write(json.dumps({"t": round(now, 3), "gesture": state["playing"],
                                  "commanded": {k: round(v, 4) for k, v in targets.items()},
                                  "measured": {k: round(pos[k], 4) for k in targets if k in pos}}) + "\n")
        if UI.get("rows") and frame % 15 == 0:
            UI["syncing"] = True
            for (key, n), (s, lab) in UI["rows"].items():
                p = ctl.parts[key]
                tv = ctl.targets[key].get(n, 0.0)
                mv = pos.get(p.map[n], float("nan"))
                if ctl.busy():
                    s.model.set_value(tv)
                lab.text = f"{mv:+.3f} / {tv:+.3f}"
            UI["syncing"] = False
        world.step(render=True)
        frame += 1
        if A.exit_after and now - t_start > A.exit_after:
            break
except KeyboardInterrupt:
    pass
log(f"stopped; results in {OUT}")
REC.close()
if UDP is not None:
    UDP.close()
app.close()
