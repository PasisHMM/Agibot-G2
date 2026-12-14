"""AGIBOT G2 with two OmniHand Pro 2025 hands in Isaac Sim 5.1 — SIMULATION ONLY (normally via demo_robot_omnihand.sh).

    omni_python robot_omnihand_app.py [--config configs/robot_omnihand.json] [--robot-asset X] [--left-hand-asset L]
        [--right-hand-asset R] [--complete-asset C] [--articulation single|multi] [--assemble-only] [--check]
        [--gesture NAME [--side right|left|both]] [--headless] [--no-ui] [--port 47121] [--out DIR]

Steps: discover / select assets -> (complete model, or) compose robot + hands in a NEW stage (gestures_core/assembly.py:
gripper removed by override, hands fixed to the wrist links with fixed joints, one articulation by default) -> static
checks -> save USD -> (unless --assemble-only) physics with ACTIVE articulation: all joints hold their start pose,
arm and finger gestures via position targets (gestures_core/controller.py). Every result is logged in --out.
Nothing claims success that was not measured: "verify" compares the wrist-hand pose before and after motion.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from gestures_core import assets as A_  # noqa: E402

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--config", default=str(A_.DEFAULT_CONFIG))
ap.add_argument("--robot-asset", default="")
ap.add_argument("--left-hand-asset", default="")
ap.add_argument("--right-hand-asset", default="")
ap.add_argument("--complete-asset", default="")
ap.add_argument("--articulation", choices=["single", "multi"], default=None)
ap.add_argument("--search", nargs="*", default=None, help="folders to search (default: Genie Sim / workspace / assets)")
ap.add_argument("--no-discovery", action="store_true", help="use only explicit paths")
ap.add_argument("--assemble-only", action="store_true", help="build and show the robot, no physics stepping")
ap.add_argument("--check", action="store_true", help="assets + assembly checks, save reports, exit")
ap.add_argument("--gesture", default="", help="gesture or combo to play after start")
ap.add_argument("--side", choices=["right", "left", "both"], default="right")
ap.add_argument("--speed", type=float, default=0.4)
ap.add_argument("--passive", choices=["auto", "coupled", "ignore"], default="auto")
ap.add_argument("--headless", action="store_true")
ap.add_argument("--no-ui", action="store_true")
ap.add_argument("--port", type=int, default=47121)
ap.add_argument("--out", default="")
ap.add_argument("--save-usd", default="", help="default <out>/g2_omnihand_pro.usda")
ap.add_argument("--kit-dir", default="")
ap.add_argument("--exit-after", type=float, default=0.0)
A = ap.parse_args()
OUT = A.out or os.path.join(HERE, "outputs", time.strftime("robot_omnihand_%Y%m%d_%H%M%S"))
os.makedirs(OUT, exist_ok=True)
LOGF = open(os.path.join(OUT, "app.log"), "a")


def log(msg: str) -> None:
    print(f"[g2-omnihand] {msg}", flush=True)
    LOGF.write(f"[g2-omnihand] {msg}\n")
    LOGF.flush()


def dump(name: str, obj) -> None:
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=1, default=str)


# ------------------------------------------------------------------------------------------ assets (no Isaac yet)
CFG = A_.load_config(A.config, {"robot_asset": A.robot_asset, "complete_asset": A.complete_asset,
                                "left_asset": A.left_hand_asset, "right_asset": A.right_hand_asset,
                                "articulation": A.articulation})
FOUND = None if A.no_discovery else A_.discover(A.search or None)
SEL = A_.resolve_assets(CFG, FOUND)
dump("assets.json", {"discovered": FOUND, "selection": SEL, "config": CFG})
log(f"selected: {json.dumps(SEL['selected'])} (origin {SEL['origin']}); mode {SEL['mode']}")
for p in SEL["problems"]:
    log(f"ASSET PROBLEM: {p}")
if FOUND and FOUND.get("other_hand"):
    log(f"note: {len(FOUND['other_hand'])} non-Pro OmniHand file(s) found and ignored (never used as a substitute)")
if SEL["problems"]:
    log("cannot build G2 + OmniHand Pro 2025 with these assets. The standalone hand demo and the standard robot demo "
        "(demo_gestures.sh) are not affected. See ROBOT_OMNIHAND_TUTORIAL.md section 3.")
    sys.exit(2)

from isaacsim import SimulationApp  # noqa: E402

extra = []
kit_dir = A.kit_dir or ("/workspace/.kit" if os.path.isdir("/workspace") and os.access("/workspace", os.W_OK) else "")
if kit_dir:
    for tok, sub in [("data", "data"), ("cache", "cache"), ("logs", "logs"), ("documents", "documents"),
                     ("omni_data", "data"), ("omni_cache", "cache"), ("omni_logs", "logs")]:
        os.makedirs(f"{kit_dir}/{sub}", exist_ok=True)
        extra.append(f"--/app/tokens/{tok}={kit_dir}/{sub}")
app = SimulationApp({"headless": A.headless or A.check, "width": 1600, "height": 900, "extra_args": extra})

from isaacsim.core.api.world import World  # noqa: E402
from pxr import Usd, UsdGeom, UsdPhysics  # noqa: E402

from gestures_core import assembly, isaac_rig  # noqa: E402
from gestures_core.combo import check_combo, load_combos, play_combo  # noqa: E402
from gestures_core.controller import GestureController, Part  # noqa: E402
from gestures_core.jointtest import write_csv  # noqa: E402
from gestures_core.library import GestureError, load_library, save_gesture  # noqa: E402
from gestures_core.model import ArmModel, HandModel  # noqa: E402
from gestures_core.multirig import MultiRig  # noqa: E402
from gestures_core.net import UdpServer  # noqa: E402
from gestures_core.usd_inspect import classify, inspect_stage, verdict  # noqa: E402

world = World(stage_units_in_meters=1.0, physics_dt=1.0 / 120.0, rendering_dt=1.0 / 60.0)
world.scene.add_default_ground_plane()
stage = isaac_rig.stage()
UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
sel = SEL["selected"]
REP = {"mode": SEL["mode"], "status": ""}
try:
    if SEL["mode"] == "complete":
        isaac_rig.reference_usd(sel["complete"], "/World/G2")
        REP["status"] = "COMPLETE MODEL LOADED (no assembly) — physics not yet verified"
        log(f"complete G2 + OmniHand model referenced: {sel['complete']}")
    else:
        hand_assets, hand_prims = {}, {}
        for side in ("left", "right"):
            if sel[side].lower().endswith(".urdf"):
                hand_prims[side] = isaac_rig.import_urdf(sel[side], fix_base=True)
                log(f"{side} hand URDF imported at {hand_prims[side]}")
            else:
                hand_assets[side] = sel[side]
        for _ in range(5):
            app.update()
        REP = assembly.compose(stage, CFG, sel["robot"], hand_assets, hand_prims)
        for _ in range(10):
            app.update()
        REP["static_check"] = assembly.check_assembly(stage, REP)
        for side, h in REP["hands"].items():
            log(f"{side}: wrist {h.get('wrist_link')} | hand {h.get('hand_prim')} base {h.get('hand_base_body')} | "
                f"gripper removed {h.get('gripper_removed')} | {h.get('status')}")
        for m in REP["static_check"] + REP.get("warnings", []):
            log(f"assembly check: {m}")
        log(f"ASSEMBLY STATUS: {REP['status']}")
except Exception as e:
    import traceback
    log(f"assembly failed: {e!r}\n{traceback.format_exc()}")
    REP["status"] = f"FAILED: {e!r}"
dump("assembly.json", REP)

INS = inspect_stage(stage, "/World")
HM, AM = HandModel(), ArmModel()
CLS = classify(INS, HM, AM)
dump("inspection.json", {"usd": INS, "classified": CLS, "findings": verdict(INS, CLS, HM)})
log(f"joints found: hands {CLS['hands_found']}, {len(CLS['hand_active'])} active / {len(CLS['hand_passive'])} passive "
    f"hand joints, {len(CLS['arm'])} G2 arm joints; articulation roots {INS['articulation_roots']}")
if set(CLS["hands_found"]) != {"left", "right"}:
    log("WARNING: not both OmniHand Pro 2025 hands are present in the stage")

save_usd = A.save_usd or os.path.join(OUT, "g2_omnihand_pro.usda")
try:
    if os.path.abspath(save_usd) in {os.path.abspath(v) for v in sel.values() if v}:
        raise RuntimeError("refusing to overwrite an input asset")
    if not stage.GetDefaultPrim():
        stage.SetDefaultPrim(stage.GetPrimAtPath("/World"))      # so the file can be referenced (--complete-asset)
    stage.GetRootLayer().Export(save_usd)
    log(f"assembled stage saved: {save_usd} (it REFERENCES the original robot / hand files by path; URDF-imported "
        f"hands are stored inside it)")
except Exception as e:
    log(f"saving the USD failed: {e!r}")

if A.check or REP["status"].startswith("FAILED"):
    log(f"{'check finished' if A.check else 'stopping'}; reports in {OUT}")
    app.close()
    sys.exit(0 if A.check and not REP["status"].startswith("FAILED") else 3)

# ------------------------------------------------------------------------------------------ cameras
CAMS = {"full": isaac_rig.close_up_camera("/World/G2", 3.2, 0.2, "/World/G2O_Cam_Full")}
for side in ("left", "right"):
    hp = REP.get("hands", {}).get(side, {}).get("hand_prim")
    if hp and stage.GetPrimAtPath(hp):
        CAMS[side] = isaac_rig.close_up_camera(hp, 0.5, 0.05, f"/World/G2O_Cam_{side.capitalize()}")


def use_camera(name: str) -> str:
    try:
        from omni.kit.viewport.utility import get_active_viewport
        get_active_viewport().camera_path = CAMS[name]
        return CAMS[name]
    except Exception as e:
        return f"camera switch failed ({e!r}): viewport camera menu -> Cameras -> {CAMS.get(name)}"


log(f"cameras: {CAMS}; full view: {use_camera('full')}")


# ------------------------------------------------------------------------------------------ physics
STATE = {"physics": False, "playing": "", "last_rec": 0.0, "test_saved": False, "attach0": {}}
RIG = CTL = None
HOLD = {}


def rel_attach() -> dict:
    """Wrist -> hand base relative pose per side, from the current world transforms."""
    out = {}
    for side, h in REP.get("hands", {}).items():
        if not h.get("attach_joint"):
            continue
        try:
            from isaacsim.core.prims import SingleXFormPrim
            pw, qw = SingleXFormPrim(h["wrist_link"]).get_world_pose()
            ph, qh = SingleXFormPrim(h["hand_base_body"]).get_world_pose()
            import numpy as np
            out[side] = {"distance_m": float(np.linalg.norm(np.asarray(ph) - np.asarray(pw))),
                         "wrist_pos": [float(v) for v in pw], "hand_pos": [float(v) for v in ph]}
        except Exception as e:
            w = assembly.world(stage.GetPrimAtPath(h["wrist_link"])).ExtractTranslation()
            b = assembly.world(stage.GetPrimAtPath(h["hand_base_body"])).ExtractTranslation()
            out[side] = {"distance_m": float((b - w).GetLength()), "source": f"USD ({e!r})"}
    return out


if not A.assemble_only:
    roots = isaac_rig.articulation_roots("/World")
    log(f"articulation roots for control: {roots}")
    if not roots:
        log("no articulation root: robot cannot be driven -> " + assembly.VISUAL_ONLY)
    else:
        if CFG["articulation"] == "single" and len(roots) > 1:
            log(f"WARNING: {len(roots)} roots in single mode (expected 1); each is driven separately")
        rigs = [isaac_rig.Rig(world, r, f"g2o{i}") for i, r in enumerate(roots)]
        world.reset()
        RIG = MultiRig(rigs)
        RIG.post_reset()
        if RIG.duplicates:
            log(f"duplicate joint names across articulations {RIG.duplicates}: using '<articulation>|<joint>' ids")
        lim = RIG.limits()
        has_mimic = any("mimic" in j for j in INS["joints"])
        parts = [Part(HM, s, RIG.names, lim, A.passive, has_mimic) for s in ("left", "right")] + \
                [Part(AM, s, RIG.names, lim) for s in ("left", "right")]
        CTL = GestureController(parts, A.speed)
        for k, p in CTL.parts.items():
            log(f"controllable {k}: {len(p.joints)} joints, missing {p.missing or 'none'}")
        pos0 = RIG.positions()
        CTL.init_from(pos0)
        HOLD = dict(pos0)
        dump("joint_map.json", {"dofs": RIG.names, "limits": lim,
                                "parts": {k: {"map": p.map, "passive": p.passive_map, "limits": p.limits}
                                          for k, p in CTL.parts.items()}})
        STATE["physics"] = True
        for _ in range(30):
            world.step(render=True)
        STATE["attach0"] = rel_attach()
        log(f"attachment at start: {json.dumps(STATE['attach0'])}")

LIB, errs = load_library()
COMBOS, cerrs = load_combos()
for e in errs + cerrs:
    log(f"gesture file problem: {e}")
log(f"{len(LIB)} gestures, {len(COMBOS)} combos")
REC = open(os.path.join(OUT, "joints.jsonl"), "a")


def play(name: str, side: str = "right") -> str:
    if CTL is None:
        return "physics is not running (--assemble-only or no articulation)"
    now = time.time()
    try:
        if name in COMBOS:
            msgs = play_combo(CTL, COMBOS[name], LIB, now)
        elif name in LIB:
            sides = ["left", "right"] if side == "both" else [side]
            msgs = []
            for s in sides:
                msgs += CTL.play(LIB[name], now, None, side=s)
        else:
            return f"unknown gesture / combo {name!r}"
    except GestureError as e:
        log(f"cannot play {name}: {e}")
        return str(e)
    STATE["playing"] = name
    for m in msgs:
        log(m)
    return "; ".join(msgs)


def verify() -> dict:
    now = rel_attach()
    res = {}
    for side, v in now.items():
        d0 = STATE["attach0"].get(side, {}).get("distance_m")
        drift = None if d0 is None else abs(v["distance_m"] - d0)
        res[side] = {"distance_m": round(v["distance_m"], 4), "drift_m": None if drift is None else round(drift, 4),
                     "verdict": "unknown" if drift is None else ("attached (drift < 5 mm)" if drift < 0.005
                                                                  else "DETACHING / FLOATING")}
    log(f"attachment check: {json.dumps(res)}")
    return res


def handle(cmd: str) -> dict:
    """play NAME [left|right|both] | combo NAME | stop | reset | set PART SIDE JOINT VALUE | capture NAME PART SIDE |
    key add PART SIDE | key clear | key save NAME DUR PART SIDE | key play DUR PART SIDE | test PART SIDE | verify |
    camera full|left|right | calib SIDE tx ty tz roll pitch yaw (assemble-only) | save_config PATH | save_usd [PATH] |
    screenshot | speed X | list | state      (PART = hand | arm, SIDE = left | right)"""
    p = cmd.split()
    if not p:
        return {"ok": False, "error": "empty"}
    c, a = p[0].lower(), p[1:]
    try:
        if c in ("play", "combo") and a:
            return {"ok": True, "msg": play(a[0], a[1] if len(a) > 1 else A.side)}
        if c == "stop" and CTL:
            CTL.stop()
            return {"ok": True}
        if c == "reset" and CTL:
            CTL.reset(time.time())
            return {"ok": True}
        if c == "set" and len(a) == 4 and CTL:
            return {"ok": True, "value": CTL.set_joint(a[2], float(a[3]), a[0], a[1])}
        if c == "capture" and len(a) >= 3 and CTL:
            g = CTL.capture_gesture(a[0], RIG.positions(), a[1], "", a[2])
            path = save_gesture(g)
            LIB[g.name] = g
            return {"ok": True, "path": str(path)}
        if c == "key" and a and CTL:
            if a[0] == "add" and len(a) == 3:
                return {"ok": True, "keyframes": CTL.add_keyframe(RIG.positions(), a[1], a[2])}
            if a[0] == "clear":
                CTL.keyframes.clear()
                return {"ok": True}
            if a[0] == "save" and len(a) == 5:
                g = CTL.keyframe_gesture(a[1], float(a[2]), a[3], side=a[4])
                path = save_gesture(g)
                LIB[g.name] = g
                return {"ok": True, "path": str(path)}
            if a[0] == "play" and len(a) == 4:
                g = CTL.keyframe_gesture("_preview", float(a[1]), a[2], side=a[3])
                LIB[g.name] = g
                return {"ok": True, "msg": play("_preview", a[3])}
        if c == "test" and len(a) == 2 and CTL:
            steps = CTL.start_test(RIG.positions(), time.time(), kind=a[0], side=a[1])
            STATE["test_saved"] = False
            return {"ok": True, "steps": len(steps)}
        if c == "verify":
            return {"ok": True, "attachment": verify()}
        if c == "camera" and a:
            return {"ok": True, "camera": use_camera(a[0])}
        if c == "calib" and len(a) == 7:
            if STATE["physics"]:
                return {"ok": False, "error": "calibration only with --assemble-only (no physics running)"}
            h = assembly.recalibrate(stage, REP, a[0], [float(v) for v in a[1:4]], [float(v) for v in a[4:7]])
            CFG["hands"][a[0]].update(translation=h["config"]["translation"], rotation_rpy_deg=h["config"]["rotation_rpy_deg"])
            dump("assembly.json", REP)
            return {"ok": True, "hand": h}
        if c == "save_config" and a:
            return {"ok": True, "path": str(A_.save_config(CFG, a[0]))}
        if c == "save_usd":
            path = a[0] if a else save_usd
            stage.GetRootLayer().Export(path)
            return {"ok": True, "path": path}
        if c == "screenshot":
            path = os.path.join(OUT, time.strftime("shot_%H%M%S.png"))
            from omni.kit.viewport.utility import capture_viewport_to_file, get_active_viewport
            capture_viewport_to_file(get_active_viewport(), path)
            return {"ok": True, "path": path}
        if c == "speed" and a and CTL:
            CTL.speed = min(1.0, max(0.05, float(a[0])))
            return {"ok": True}
        if c == "list":
            return {"ok": True, "gestures": sorted(LIB), "combos": {k: check_combo(v, LIB) or "ok" for k, v in COMBOS.items()}}
        if c == "state":
            pos = RIG.positions() if RIG else {}
            return {"ok": True, "status": REP.get("status"), "physics": STATE["physics"], "playing": STATE["playing"],
                    "parts": {k: {"measured": p.measured(pos), "targets": CTL.targets.get(k), "limits": p.limits,
                                  "missing": p.missing} for k, p in (CTL.parts.items() if CTL else [])},
                    "out": OUT}
        return {"ok": False, "error": f"unknown or not available now: {cmd!r}"}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


# ------------------------------------------------------------------------------------------ UI
UI = {"rows": {}}
if not A.headless and not A.no_ui:
    try:
        import omni.ui as ui
        win = ui.Window("G2 + OmniHand Pro 2025 (simulation)", width=520, height=900)
        gnames = sorted(LIB) + sorted(COMBOS)
        sides = ["right", "left", "both"]
        with win.frame:
            with ui.ScrollingFrame():
                with ui.VStack(spacing=4):
                    ui.Label(f"{REP.get('status')}", height=20, word_wrap=True)
                    with ui.HStack(height=24):
                        gcombo = ui.ComboBox(0, *gnames)
                        scombo = ui.ComboBox(0, *sides)
                        ui.Button("Play", clicked_fn=lambda: log(play(gnames[gcombo.model.get_item_value_model().as_int],
                                                                       sides[scombo.model.get_item_value_model().as_int])))
                        ui.Button("Stop", clicked_fn=lambda: handle("stop"))
                        ui.Button("Reset", clicked_fn=lambda: handle("reset"))
                    with ui.HStack(height=24):
                        for cam in CAMS:
                            ui.Button(f"View {cam}", clicked_fn=lambda cam=cam: log(use_camera(cam)))
                        ui.Button("Verify attachment", clicked_fn=lambda: verify())
                        ui.Button("Screenshot", clicked_fn=lambda: log(str(handle("screenshot"))))
                    with ui.HStack(height=24):
                        nm = ui.StringField()
                        nm.model.set_value("my_pose")
                        pcombo = ui.ComboBox(0, "hand right", "hand left", "arm right", "arm left")
                        part_of = lambda: ["hand right", "hand left", "arm right", "arm left"][pcombo.model.get_item_value_model().as_int]
                        ui.Button("Save pose", clicked_fn=lambda: log(str(handle(f"capture {nm.model.as_string} {part_of()}"))))
                    with ui.HStack(height=24):
                        dur = ui.FloatField()
                        dur.model.set_value(1.0)
                        ui.Button("Add keyframe", clicked_fn=lambda: log(str(handle(f"key add {part_of()}"))))
                        ui.Button("Preview", clicked_fn=lambda: log(str(handle(f"key play {dur.model.as_float} {part_of()}"))))
                        ui.Button("Save seq", clicked_fn=lambda: log(str(handle(f"key save {nm.model.as_string} {dur.model.as_float} {part_of()}"))))
                        ui.Button("Clear", clicked_fn=lambda: handle("key clear"))
                        ui.Button("Joint test", clicked_fn=lambda: log(str(handle(f"test {part_of()}"))))
                    if CTL:
                        for key in ("arm:left", "hand:left", "arm:right", "hand:right"):
                            p = CTL.parts.get(key)
                            if p is None:
                                ui.Label(f"{key}: not available in this model", height=18)
                                continue
                            title = {"arm": "arm (joint1-5) + wrist (joint6-7, roles unverified)", "hand": "OmniHand Pro 2025"}[p.kind]
                            with ui.CollapsableFrame(f"{p.side.upper()} {title}", collapsed=False):
                                with ui.VStack():
                                    for n in p.joints:
                                        lo, hi = p.limits[n]
                                        with ui.HStack(height=20):
                                            ui.Label(n, width=110)
                                            s = ui.FloatSlider(min=lo, max=hi)
                                            s.model.set_value(CTL.targets[key].get(n, 0.0))
                                            s.model.add_value_changed_fn(lambda m, n=n, p=p: UI.get("sync") or
                                                                         CTL.set_joint(n, m.as_float, p.kind, p.side))
                                            lab = ui.Label("", width=120)
                                            UI["rows"][(key, n)] = (s, lab)
                    else:
                        ui.Label("assemble-only: calibrate with  G2G_PORT=47121 python3 gesture_cli.py calib right 0 0 0.01 0 0 90",
                                 height=40, word_wrap=True)
        log("UI window ready")
    except Exception as e:
        log(f"omni.ui window not available ({e!r}); use G2G_PORT={A.port} python3 gesture_cli.py ...")

UDP = None
if A.port:
    try:
        UDP = UdpServer(A.port)
        log(f"commands: G2G_PORT={UDP.port} python3 gesture_cli.py <command>   (help: see handle() doc / tutorial)")
    except OSError as e:
        log(f"UDP port {A.port} busy ({e})")

if A.gesture:
    STATE["start_gesture"] = A.gesture
t0, frame = time.time(), 0
log("running (Ctrl+C or close the window to stop; the container keeps running)")
try:
    while app.is_running():
        now = time.time()
        if UDP:
            for text, addr in UDP.poll():
                UDP.reply(addr, handle(text))
        if STATE["physics"]:
            pos = RIG.positions()
            if STATE.get("start_gesture") and now - t0 > 2.0:
                log(play(STATE.pop("start_gesture"), A.side))
            targets = CTL.step(now, pos)
            if targets:
                RIG.command(dict(HOLD, **targets))
            if CTL.test and CTL.test.get("done") and not STATE["test_saved"]:
                dump("joint_test.json", {"summary": CTL.test["summary"], "results": CTL.test["results"]})
                write_csv(CTL.test["results"], os.path.join(OUT, "joint_test.csv"))
                log(f"joint test done: {json.dumps(CTL.test['summary'], default=str)[:500]}")
                STATE["test_saved"] = True
            if CTL.busy() and now - STATE["last_rec"] > 0.1:
                STATE["last_rec"] = now
                REC.write(json.dumps({"t": round(now, 3), "playing": STATE["playing"],
                                      "commanded": {k: round(v, 4) for k, v in targets.items()},
                                      "measured": {k: round(pos[k], 4) for k in targets if k in pos}}) + "\n")
            if UI["rows"] and frame % 15 == 0:
                UI["sync"] = True
                for (key, n), (s, lab) in UI["rows"].items():
                    p = CTL.parts[key]
                    tv = CTL.targets[key].get(n, 0.0)
                    if CTL.busy():
                        s.model.set_value(tv)
                    lab.text = f"{pos.get(p.map[n], float('nan')):+.3f} / {tv:+.3f}"
                UI["sync"] = False
            world.step(render=True)
        else:
            app.update()
        frame += 1
        if A.exit_after and now - t0 > A.exit_after:
            break
except KeyboardInterrupt:
    pass
if STATE["physics"]:
    verify()
dump("assembly.json", REP)
log(f"stopped; results in {OUT}")
REC.close()
if UDP:
    UDP.close()
app.close()
