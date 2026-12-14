"""Isaac Sim scene for G2 Shirt Color: G2 robot + people with colored shirts + head camera -> ROS 2 / PNG.

Standalone script (our own; no AgiBot code changed). Run with Isaac Sim's Python inside the Genie Sim
container:  omni_python sim/spawn_people_publish.py [options]
(geniesim3: omni_python = Isaac Sim 5.1; geniesim4: Isaac Sim 6.2)

What it builds
  * ground + lights (or --background USD), the G2 robot USD at /genie (gravity 0 so it does not sag)
  * camera: the G2 head camera prim (--camera robot) or a virtual G2 head camera with the real
    intrinsics (640x400, fx~304) at --cam-height looking --cam-pitch down (--camera virtual)
  * people: Isaac Sim character USDs with recolored upper clothing (--people characters), or
    photo billboards (--people billboard --billboard a.jpg,b.jpg) as the agreed fallback
  * output: sensor_msgs/Image on /genie_sim/head_front_camera_rgb (+ depth with --depth) via the
    isaacsim.ros2.bridge Replicator writer, and/or PNG frames (--save-every N) for offline analysis
It also writes <out>/scene_inventory.json (materials / meshes of each character) to tune recoloring.

Added 2026-12-14 (Isaac Sim + YOLO + Llama demo, see docs/ISAAC_SIM_LLAMA_LAB_TUTORIAL.md):
  * --scene basic|extended|group|distance_eval|file.json  people from configs/scenes/ (sim/scenes.py),
    writes <out>/scene_config.json and <out>/ground_truth.json (evaluation only, never a perception input)
  * --lighting default|bright|dim|warm|side
  * --pose arms_down|original (default arms_down): static arms-down pose authored with plain UsdSkel
    (sim/armpose.py: one SkelAnimation per character, bound via skel:animationSource; no animation graph).
    Result is logged ("pose: ..."); if it fails the character keeps its original T-pose (degraded mode)
  * --cam-motion manual + camera control over UDP 127.0.0.1:--control-port (sim/camctl.py; used by
    camera_teleop.py, the dashboard and sim/camera_bridge.py for ROS 2), optional --sim-keys (arrow keys)
  * --camera mounted: a camera attached to a robot link (--mount-link, --mount-offset); it moves with the
    robot model. --camera virtual stays an independent virtual camera (not a real G2 joint)
  * robot inspection: cameras and links under /genie with world poses in scene_inventory.json
  * <out>/camera_state.jsonl: camera yaw/pitch/mode + people in view (ground truth) at 2 Hz

Facts used (see docs/ISAAC_SIM.md): robot USD /geniesim_assets/robot/G2_omnipicker/robot_fix.usda,
head camera prim /genie/head_link3/head_front_Camera (640x400), Kit token workaround from Genie Sim
app_launcher.py, character paths from the Isaac Sim 5.1 asset docs. Unconfirmed points are handled by
options and printed diagnostics instead of guesses.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import struct
import sys
import time
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import camctl  # noqa: E402  (standard library only)
import scenes  # noqa: E402

DEFAULT_PEOPLE = [
    # asset path(s) relative to <assets_root>/Isaac/People/Characters/, x, y, shirt RGB 0-1.
    # The virtual camera is at x=0.3 m, so x = 1.3 / 2.3 / 3.3 means 1 / 2 / 3 m in front of the camera.
    # Several candidates per person ("|"-separated): folder names differ between Isaac Sim 5.1 docs
    # ("origial_" typo is NVIDIA's) and the 6.2 asset listing; the first one that loads is used.
    ("original_male_adult_construction_03/male_adult_construction_03.usd|"
     "origial_male_adult_construction_03/male_adult_construction_03.usd|"
     "male_adult_construction_03/male_adult_construction_03.usd", 1.3, 0.25, (0.80, 0.05, 0.05)),   # red
    ("female_adult_police_02/female_adult_police_02.usd|"
     "original_female_adult_police_02/female_adult_police_02.usd", 2.3, -0.75, (0.05, 0.20, 0.75)),  # blue
    ("original_male_adult_medical_01/male_adult_medical_01.usd|"
     "origial_male_adult_medical_01/male_adult_medical_01.usd|"
     "M_Medical_01/M_Medical_01.usd", 3.3, 0.80, (0.10, 0.60, 0.15)),                                  # green
]
S3_ROOTS = {"5.1": "https://omniverse-content-production.s3-us-west-2.amazonaws.com/Assets/Isaac/5.1",
            "6.2": "https://omniverse-content-production.s3-us-west-2.amazonaws.com/Assets/Isaac/6.2"}


def parse_args():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--robot-usd", default="/geniesim_assets/robot/G2_omnipicker/robot_fix.usda")
    ap.add_argument("--no-robot", action="store_true")
    ap.add_argument("--background", default="", help="optional scene USD referenced at /World/Background")
    ap.add_argument("--camera", default="virtual", choices=["virtual", "robot", "mounted"],
                    help="virtual = independent virtual head camera; robot = G2 head camera prim of the USD "
                         "(pose depends on the joint state); mounted = camera attached to --mount-link")
    ap.add_argument("--mount-link", default="/genie/head_link3", help="mounted: robot link prim to attach to")
    ap.add_argument("--mount-offset", default="0.1,0,0", help="mounted: x,y,z offset [m] from the link origin (robot frame)")
    ap.add_argument("--camera-path", default="/genie/head_link3/head_front_Camera")
    ap.add_argument("--cam-height", type=float, default=1.45, help="virtual camera height [m]")
    ap.add_argument("--cam-x", type=float, default=0.3,
                    help="virtual camera x [m]; in front of the robot head (robot at origin) so the head mesh does not block it")
    ap.add_argument("--cam-pitch", type=float, default=None, help="virtual camera pitch down [deg] (default 12 or scene)")
    ap.add_argument("--people", default="characters", choices=["characters", "billboard", "none"])
    ap.add_argument("--people-json", default="", help="JSON list [[asset_rel, x, y, [r,g,b]], ...]")
    ap.add_argument("--billboard", default="", help="comma-separated photos for --people billboard")
    ap.add_argument("--assets-root", default="", help="Isaac assets root (default: Isaac setting / S3)")
    ap.add_argument("--char-forward", default="auto", help="character facing axis: auto|+x|-x|+y|-y")
    ap.add_argument("--recolor", default="solid", choices=["solid", "tint", "none"],
                    help="solid = bind a new plain material to shirt meshes, tint = change diffuse_tint")
    ap.add_argument("--shirt-regex", default=r"shirt|top|torso|jacket|coat|upper|vest|uniform|body|cloth|polo|sweater",
                    help="matched against material and mesh names (case-insensitive)")
    ap.add_argument("--exclude-regex", default=r"pant|trouser|short|leg|shoe|boot|hair|head|face|eye|skin|hand|glove|hat|helmet|belt|teeth|tongue|lash|brow",
                    help="names that are never recolored")
    ap.add_argument("--ros", dest="ros", action="store_true", default=True)
    ap.add_argument("--no-ros", dest="ros", action="store_false")
    ap.add_argument("--topic", default="head_front_camera_rgb")
    ap.add_argument("--namespace", default="genie_sim")
    ap.add_argument("--depth", action="store_true", help="also publish <namespace>/head_front_camera_depth")
    ap.add_argument("--save-every", type=int, default=0, help="save a PNG every N rendered frames (0 = off)")
    ap.add_argument("--frames", type=int, default=0, help="stop after N frames (0 = run until closed)")
    ap.add_argument("--max-fps", type=float, default=0.0,
                    help="limit the render loop to this rate (0 = unlimited); frees GPU time for YOLO / Llama")
    ap.add_argument("--warmup", type=int, default=60, help="frames rendered before saving starts")
    ap.add_argument("--out", default="outputs/sim")
    ap.add_argument("--kit-dir", default="", help="writable Kit token dir (geniesim3 needs /workspace/.kit)")
    ap.add_argument("--list-characters", action="store_true", help="print available character USDs and exit")
    ap.add_argument("--save-usd", default="", help="also save the built scene as a USD file (open it later in the Isaac Sim GUI)")
    ap.add_argument("--layout", default="front", choices=["front", "around"],
                    help="front = people in a row in front of the robot; around = people in a circle around it")
    ap.add_argument("--around-angles", default="0,120,240", help="around: angle of each person [deg, 0 = +x]")
    ap.add_argument("--around-radii", default="1.5,2.0,2.5", help="around: distance of each person from the robot [m]")
    ap.add_argument("--cam-motion", default=None, choices=["static", "manual", "sweep", "spin"],
                    help="sweep = turn the head camera (and robot) from person to person; spin = turn continuously; "
                         "manual = only control commands move it (default static, or the scene's mode)")
    ap.add_argument("--dwell", type=float, default=None, help="sweep: seconds the camera stays on each person (default 8)")
    ap.add_argument("--scene", default="", help="basic | extended | group | distance_eval | path/to/scene.json")
    ap.add_argument("--lighting", default=None, help="default | bright | dim | warm | side (default: scene's)")
    ap.add_argument("--pose", default="arms_down", choices=["arms_down", "original"],
                    help="arms_down = static pose with lowered arms (UsdSkel); original = the asset's T-pose")
    ap.add_argument("--arm-angle", type=float, default=12.0, help="arms_down: angle of the arms from vertical, outwards [deg]")
    ap.add_argument("--arm-joints", default="", help="arms_down: override joint names, e.g. 'L=L_Upperarm,R=R_Upperarm'")
    ap.add_argument("--animation", default=None, choices=["auto", "none"], help=argparse.SUPPRESS)  # old name
    ap.add_argument("--control-port", type=int, default=camctl.DEFAULT_PORT, help="UDP camera control port (0 = off)")
    ap.add_argument("--sim-keys", action="store_true", help="arrow keys in the Isaac Sim window turn/tilt the camera")
    ap.add_argument("--turn-speed", type=float, default=30.0, help="sweep/spin: turning speed [deg/s]")
    ap.add_argument("--no-rotate-robot", action="store_true", help="turn only the camera, not the robot model")
    # argparse would read "-x" / "-y" after --char-forward as a new option: join them first
    argv = sys.argv[1:]
    for k in range(len(argv) - 1):
        if argv[k] == "--char-forward" and argv[k + 1] in ("-x", "-y", "+x", "+y"):
            argv[k], argv[k + 1] = f"--char-forward={argv[k + 1]}", ""
    return ap.parse_known_args([a for a in argv if a != ""])[0]


ARGS = parse_args()
if ARGS.animation is not None:            # backward compatibility with the earlier option name
    ARGS.pose = "original" if ARGS.animation == "none" else "arms_down"
os.makedirs(ARGS.out, exist_ok=True)
SCENE = None
if ARGS.scene:
    SCENE = scenes.load_scene(ARGS.scene)   # raises SceneError with a clear message before Isaac Sim starts
    ARGS.layout = "around"
    ARGS.cam_motion = ARGS.cam_motion or SCENE["camera"]["mode"]
    ARGS.dwell = ARGS.dwell if ARGS.dwell is not None else SCENE["camera"]["dwell_s"]
    ARGS.cam_pitch = ARGS.cam_pitch if ARGS.cam_pitch is not None else SCENE["camera"]["pitch_down_deg"]
    ARGS.lighting = ARGS.lighting or SCENE["lighting"]
ARGS.cam_motion = ARGS.cam_motion or "static"
ARGS.dwell = 8.0 if ARGS.dwell is None else ARGS.dwell
ARGS.cam_pitch = 12.0 if ARGS.cam_pitch is None else ARGS.cam_pitch
ARGS.lighting = ARGS.lighting or "default"
if ARGS.lighting not in scenes.LIGHTING:
    sys.exit(f"--lighting must be one of {sorted(scenes.LIGHTING)}")

# ---------------------------------------------------------------------------------------------- app
from isaacsim import SimulationApp  # noqa: E402

extra = []
kit_dir = ARGS.kit_dir or ("/workspace/.kit" if os.path.isdir("/workspace") and os.access("/workspace", os.W_OK) else "")
if kit_dir:
    for tok, sub in [("data", "data"), ("cache", "cache"), ("logs", "logs"), ("documents", "documents"),
                     ("omni_data", "data"), ("omni_cache", "cache"), ("omni_logs", "logs")]:
        os.makedirs(f"{kit_dir}/{sub}", exist_ok=True)
        extra.append(f"--/app/tokens/{tok}={kit_dir}/{sub}")
    docs = os.path.join(os.path.dirname(kit_dir), "Documents")
    os.makedirs(f"{docs}/Kit/shared", exist_ok=True)
    extra += [f"--/app/tokens/omni_documents={docs}", f"--/app/tokens/shared_documents={docs}/Kit/shared"]
if ARGS.assets_root:
    extra.append(f"--/persistent/isaac/asset_root/default={ARGS.assets_root}")

app = SimulationApp({"headless": ARGS.headless, "width": 1280, "height": 720,
                     "renderer": "RaytracedLighting", "extra_args": extra})

import carb  # noqa: E402
import numpy as np  # noqa: E402
import omni.kit.app  # noqa: E402
import omni.timeline  # noqa: E402
import omni.usd  # noqa: E402
from pxr import Gf, Sdf, Usd, UsdGeom, UsdLux, UsdPhysics, UsdShade, UsdSkel  # noqa: E402

KIT_VERSION = omni.kit.app.get_app().get_build_version()
ext_mgr = omni.kit.app.get_app().get_extension_manager()
LOG: dict = {"kit": KIT_VERSION, "steps": []}


def log(msg: str) -> None:
    print(f"[g2sc-sim] {msg}", flush=True)
    LOG["steps"].append(msg)


def assets_root() -> str:
    if ARGS.assets_root:
        return ARGS.assets_root.rstrip("/")
    for mod, fn in [("isaacsim.storage.native", "get_assets_root_path"),
                    ("isaacsim.core.utils.nucleus", "get_assets_root_path"),
                    ("omni.isaac.core.utils.nucleus", "get_assets_root_path")]:
        try:
            m = __import__(mod, fromlist=[fn])
            root = getattr(m, fn)()
            if root:
                return root.rstrip("/")
        except Exception:
            continue
    s = carb.settings.get_settings().get("/persistent/isaac/asset_root/default")
    if s:
        return s.rstrip("/")
    ver = "6.2" if str(KIT_VERSION).startswith(("108", "109", "110", "111")) else "5.1"  # Isaac Sim 5.x = Kit 107, 6.2 = Kit 110 (seen)
    return S3_ROOTS[ver]


def list_characters(root: str) -> list[str]:
    import omni.client
    base = f"{root}/Isaac/People/Characters"
    found = []
    res, entries = omni.client.list(base)
    for e in entries if res == omni.client.Result.OK else []:
        res2, sub = omni.client.list(f"{base}/{e.relative_path}")
        for s in sub if res2 == omni.client.Result.OK else []:
            if s.relative_path.endswith((".usd", ".usda", ".usdc")):
                found.append(f"{e.relative_path}/{s.relative_path}")
    log(f"listing {base}: {res}, {len(found)} character USDs")
    return found


# ---------------------------------------------------------------------------------------------- helpers
def write_png(path: str, rgb: np.ndarray) -> None:
    """Minimal PNG writer (no PIL / OpenCV needed inside Isaac's Python)."""
    h, w = rgb.shape[:2]
    raw = b"".join(b"\x00" + rgb[y].tobytes() for y in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    data = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(data)


def make_preview_material(stage, path: str, rgb, texture: str | None = None):
    mat = UsdShade.Material.Define(stage, path)
    sh = UsdShade.Shader.Define(stage, path + "/Shader")
    sh.CreateIdAttr("UsdPreviewSurface")
    sh.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(0.8)
    sh.CreateInput("metallic", Sdf.ValueTypeNames.Float).Set(0.0)
    if texture:
        st = UsdShade.Shader.Define(stage, path + "/stReader")
        st.CreateIdAttr("UsdPrimvarReader_float2")
        st.CreateInput("varname", Sdf.ValueTypeNames.Token).Set("st")
        tex = UsdShade.Shader.Define(stage, path + "/Tex")
        tex.CreateIdAttr("UsdUVTexture")
        tex.CreateInput("file", Sdf.ValueTypeNames.Asset).Set(texture)
        tex.CreateInput("st", Sdf.ValueTypeNames.Float2).ConnectToSource(st.ConnectableAPI(), "result")
        tex.CreateOutput("rgb", Sdf.ValueTypeNames.Float3)
        sh.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).ConnectToSource(tex.ConnectableAPI(), "rgb")
    else:
        sh.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*rgb))
    mat.CreateSurfaceOutput().ConnectToSource(sh.ConnectableAPI(), "surface")
    return mat


def set_pose(prim, x, y, z=0.0, yaw_deg=0.0, scale=None):
    xf = UsdGeom.Xformable(prim)
    xf.ClearXformOpOrder()
    xf.AddTranslateOp().Set(Gf.Vec3d(x, y, z))
    xf.AddRotateZOp().Set(float(yaw_deg))
    if scale:
        xf.AddScaleOp().Set(Gf.Vec3f(scale, scale, scale))


def de_instance(root_prim):
    """Make instanced sub-prims editable (needed to override materials inside references)."""
    for _ in range(10):
        changed = False
        for p in Usd.PrimRange(root_prim):
            if p.IsInstance():
                p.SetInstanceable(False)
                changed = True
        if not changed:
            return


def world_bbox(stage, prim):
    cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), [UsdGeom.Tokens.default_, UsdGeom.Tokens.render])
    return cache.ComputeWorldBound(prim).ComputeAlignedRange()


# ---------------------------------------------------------------------------------------------- scene
ctx = omni.usd.get_context()
ctx.new_stage()
for _ in range(5):
    app.update()
stage = ctx.get_stage()
UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
UsdGeom.SetStageMetersPerUnit(stage, 1.0)
UsdGeom.Xform.Define(stage, "/World")
ROOT = assets_root()
log(f"kit {KIT_VERSION}, assets root {ROOT}")

if ARGS.list_characters:
    for c in list_characters(ROOT):
        print(c)
    app.close()
    sys.exit(0)

scene = UsdPhysics.Scene.Define(stage, "/physicsScene")
scene.CreateGravityMagnitudeAttr(0.0)  # nothing should move or sag; we only render

if ARGS.background:
    bg = stage.DefinePrim("/World/Background", "Xform")
    bg.GetReferences().AddReference(ARGS.background)
    log(f"background {ARGS.background}")
else:
    ground = UsdGeom.Mesh.Define(stage, "/World/Ground")
    s = 20.0
    ground.CreatePointsAttr([(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)])
    ground.CreateFaceVertexCountsAttr([4])
    ground.CreateFaceVertexIndicesAttr([0, 1, 2, 3])
    UsdShade.MaterialBindingAPI.Apply(ground.GetPrim()).Bind(
        make_preview_material(stage, "/World/Looks/Ground", (0.45, 0.45, 0.42)))
    # a light back wall 6 m away so the background is not empty
    wall = UsdGeom.Mesh.Define(stage, "/World/Wall")
    wall.CreatePointsAttr([(6, -8, 0), (6, 8, 0), (6, 8, 4), (6, -8, 4)])
    wall.CreateFaceVertexCountsAttr([4])
    wall.CreateFaceVertexIndicesAttr([0, 1, 2, 3])
    UsdShade.MaterialBindingAPI.Apply(wall.GetPrim()).Bind(
        make_preview_material(stage, "/World/Looks/Wall", (0.75, 0.74, 0.70)))
    if ARGS.layout == "around":  # a closed room so every viewing direction has a background
        for k, pts in enumerate([[(-6, -8, 0), (-6, 8, 0), (-6, 8, 4), (-6, -8, 4)],
                                 [(-8, 6, 0), (8, 6, 0), (8, 6, 4), (-8, 6, 4)],
                                 [(-8, -6, 0), (8, -6, 0), (8, -6, 4), (-8, -6, 4)]]):
            w = UsdGeom.Mesh.Define(stage, f"/World/Wall{k + 1}")
            w.CreatePointsAttr(pts)
            w.CreateFaceVertexCountsAttr([4])
            w.CreateFaceVertexIndicesAttr([0, 1, 2, 3])
            w.CreateDoubleSidedAttr(True)
            UsdShade.MaterialBindingAPI.Apply(w.GetPrim()).Bind(
                make_preview_material(stage, "/World/Looks/Wall", (0.75, 0.74, 0.70)))
LIGHT = scenes.LIGHTING[ARGS.lighting]
dome = UsdLux.DomeLight.Define(stage, "/World/DomeLight")
dome.CreateIntensityAttr(LIGHT["dome"])
dome.CreateColorAttr(Gf.Vec3f(*LIGHT["color"]))
sun = UsdLux.DistantLight.Define(stage, "/World/Sun")
sun.CreateIntensityAttr(LIGHT["sun"])
sun.CreateAngleAttr(1.0)
sun.CreateColorAttr(Gf.Vec3f(*LIGHT["color"]))
UsdGeom.Xformable(sun.GetPrim()).AddRotateXYZOp().Set(Gf.Vec3f(*LIGHT["sun_rot"]))
LOG["lighting"] = dict(LIGHT, preset=ARGS.lighting)
log(f"lighting preset {ARGS.lighting}")

if not ARGS.no_robot:
    if os.path.exists(ARGS.robot_usd) or "://" in ARGS.robot_usd:
        robot = stage.DefinePrim("/genie", "Xform")
        robot.GetReferences().AddReference(ARGS.robot_usd)
        log(f"robot {ARGS.robot_usd} at /genie")
    else:
        log(f"robot USD not found: {ARGS.robot_usd} (continuing without robot)")
for _ in range(10):
    app.update()
if stage.GetPrimAtPath("/genie"):
    rb = world_bbox(stage, stage.GetPrimAtPath("/genie"))
    if not rb.IsEmpty():
        LOG["robot_bbox"] = {"min": list(rb.GetMin()), "max": list(rb.GetMax())}
        log(f"robot bbox min {tuple(round(v, 2) for v in rb.GetMin())} max {tuple(round(v, 2) for v in rb.GetMax())}")
for sp in stage.Traverse():  # the robot USD may bring its own physics scene: no gravity there either
    if sp.IsA(UsdPhysics.Scene):
        UsdPhysics.Scene(sp).CreateGravityMagnitudeAttr(0.0)

# ---------------------------------------------------------------------------------------------- robot inspection
def inspect_robot(max_links: int = 300) -> dict:
    """Cameras and links under /genie with world position / optical axis (to choose a camera mount)."""
    out = {"cameras": [], "links": []}
    root = stage.GetPrimAtPath("/genie")
    if not root:
        return out
    for q in Usd.PrimRange(root):
        try:
            m = UsdGeom.Xformable(q).ComputeLocalToWorldTransform(Usd.TimeCode.Default()) if q.IsA(UsdGeom.Xformable) else None
        except Exception:
            m = None
        if m is None:
            continue
        t = [round(v, 3) for v in m.ExtractTranslation()]
        if q.IsA(UsdGeom.Camera):
            c = UsdGeom.Camera(q)
            fwd = [round(v, 3) for v in m.TransformDir(Gf.Vec3d(0, 0, -1))]
            out["cameras"].append({"path": q.GetPath().pathString, "position": t, "forward": fwd,
                                   "focal_length": c.GetFocalLengthAttr().Get(),
                                   "h_aperture": c.GetHorizontalApertureAttr().Get()})
        elif "link" in q.GetName().lower() and len(out["links"]) < max_links:
            out["links"].append({"path": q.GetPath().pathString, "position": t})
    return out


if stage.GetPrimAtPath("/genie"):
    LOG["robot_inspection"] = inspect_robot()
    for c in LOG["robot_inspection"]["cameras"]:
        log(f"robot camera prim {c['path']} at {tuple(c['position'])} looking {tuple(c['forward'])}")
    heads = [l for l in LOG["robot_inspection"]["links"] if "head" in l["path"].lower()]
    for l in heads[:6]:
        log(f"robot link {l['path']} at {tuple(l['position'])}")

CONTROL = ARGS.control_port > 0
MOVING = ARGS.cam_motion != "static" or CONTROL or ARGS.sim_keys
robot_yaw_op = None
if (MOVING or ARGS.camera == "mounted") and not ARGS.no_rotate_robot and stage.GetPrimAtPath("/genie"):
    # A turning robot must not be driven by physics (PhysX would hold the links in place): unload the
    # robot's physics payload so it is a plain visual model, then turn it with an outermost rotateZ op.
    unloaded = []
    for pr in list(Usd.PrimRange(stage.GetPrimAtPath("/genie"))):
        for spec in pr.GetPrimStack():
            lo = spec.payloadList
            items = list(lo.explicitItems) + list(lo.prependedItems) + list(lo.appendedItems) + list(lo.addedItems)
            if any("physics" in it.assetPath.lower() for it in items):
                unloaded.append(pr.GetPath())
                break
    for pth in unloaded:
        stage.Unload(pth)
    for _ in range(5):
        app.update()
    rxf = UsdGeom.Xformable(stage.GetPrimAtPath("/genie"))
    existing = rxf.GetOrderedXformOps()
    robot_yaw_op = rxf.AddRotateZOp(opSuffix="g2scYaw")
    rxf.SetXformOpOrder([robot_yaw_op] + list(existing))
    log(f"robot turns with the camera (physics payload unloaded: {[str(p) for p in unloaded] or 'none found'})")

# ---------------------------------------------------------------------------------------------- camera
def look_matrix(yaw_deg: float, pitch_deg: float, pos):
    """Camera pose looking in direction yaw (0 = +x), pitched down; USD cameras look along local -Z."""
    p, a = math.radians(pitch_deg), math.radians(yaw_deg)
    f = (math.cos(p) * math.cos(a), math.cos(p) * math.sin(a), -math.sin(p))   # forward
    r = (math.sin(a), -math.cos(a), 0.0)                                         # right
    u = (math.sin(p) * math.cos(a), math.sin(p) * math.sin(a), math.cos(p))     # up
    return Gf.Matrix4d(r[0], r[1], r[2], 0, u[0], u[1], u[2], 0, -f[0], -f[1], -f[2], 0, pos[0], pos[1], pos[2], 1)


def cam_matrix(yaw_deg: float, pitch_deg: float | None = None):
    """Virtual G2 head camera: on a circle of radius --cam-x around the robot axis, looking outwards
    in direction yaw (0 = +x), pitched --cam-pitch down."""
    a = math.radians(yaw_deg)
    return look_matrix(yaw_deg, ARGS.cam_pitch if pitch_deg is None else pitch_deg,
                       (ARGS.cam_x * math.cos(a), ARGS.cam_x * math.sin(a), ARGS.cam_height))


def set_intrinsics(cam):
    focal = 10.0  # G2 head RGB: 640x400, fx 304.3, fy 304.2 (grasp demo sensor files)
    cam.CreateFocalLengthAttr(focal)
    cam.CreateHorizontalApertureAttr(focal * 640 / 304.3)
    cam.CreateVerticalApertureAttr(focal * 400 / 304.2)
    cam.CreateClippingRangeAttr(Gf.Vec2f(0.05, 100.0))


cam_xf_op = None
cam_path = None
CAM_KIND = ARGS.camera
mounted_local = None
if ARGS.camera == "mounted":
    link = stage.GetPrimAtPath(ARGS.mount_link)
    if not (link and link.IsValid()):
        log(f"mount link {ARGS.mount_link} not found (see robot links in scene_inventory.json); using the virtual camera")
    elif robot_yaw_op is None and MOVING:
        log("mounted camera needs the robot model to turn (do not use --no-rotate-robot); using the virtual camera")
    else:
        try:
            link_world = UsdGeom.Xformable(link).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
            off = [float(v) for v in ARGS.mount_offset.split(",")]
            lt = link_world.ExtractTranslation()
            mpos = (lt[0] + off[0], lt[1] + off[1], lt[2] + off[2])
            link_inv = link_world.GetInverse()

            def mounted_local(pitch_deg):
                # world = local * parent_world (USD row vectors) -> local = desired_world * parent_world^-1
                return look_matrix(0.0, pitch_deg, mpos) * link_inv

            cam_path = ARGS.mount_link + "/g2sc_mounted_cam"
            mcam = UsdGeom.Camera.Define(stage, cam_path)
            cam_xf_op = UsdGeom.Xformable(mcam.GetPrim()).AddTransformOp()
            cam_xf_op.Set(mounted_local(ARGS.cam_pitch))
            set_intrinsics(mcam)
            LOG["mounted_camera"] = {"link": ARGS.mount_link, "position": list(mpos), "pitch_down_deg": ARGS.cam_pitch}
            log(f"mounted camera on {ARGS.mount_link} at {tuple(round(v, 3) for v in mpos)}, attached to the robot model "
                f"(turning = the whole robot model turns; tilt = camera only)")
        except Exception as e:
            log(f"mounted camera failed ({e!r}); using the virtual camera")
            cam_path, cam_xf_op, mounted_local = None, None, None
    if cam_path is None:
        CAM_KIND = "virtual"
if ARGS.camera == "robot":
    p = stage.GetPrimAtPath(ARGS.camera_path)
    if p and p.IsValid() and p.IsA(UsdGeom.Camera):
        cam_path = ARGS.camera_path
    else:
        cams = [q.GetPath().pathString for q in stage.Traverse()
                if q.IsA(UsdGeom.Camera) and q.GetPath().pathString.startswith("/genie")]
        log(f"camera prim {ARGS.camera_path} not found; cameras under /genie: {cams}")
        head = [c for c in cams if "head" in c.lower()]
        cam_path = head[0] if head else None
    if cam_path:
        m = UsdGeom.Xformable(stage.GetPrimAtPath(cam_path)).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
        t = m.ExtractTranslation()
        fwd = m.TransformDir(Gf.Vec3d(0, 0, -1))
        LOG["robot_camera"] = {"path": cam_path, "position": list(t), "forward": list(fwd)}
        log(f"robot camera {cam_path} at {tuple(round(v, 3) for v in t)} looking {tuple(round(v, 3) for v in fwd)}")
if cam_path is None:
    if ARGS.camera == "robot":
        log("falling back to the virtual G2 head camera")
    cam_path = "/World/G2HeadCam"
    CAM_KIND = "virtual"
    cam = UsdGeom.Camera.Define(stage, cam_path)
    cam_xf_op = UsdGeom.Xformable(cam.GetPrim()).AddTransformOp()
    cam_xf_op.Set(cam_matrix(0.0))
    set_intrinsics(cam)
    LOG["virtual_camera"] = {"x": ARGS.cam_x, "height": ARGS.cam_height, "pitch_down_deg": ARGS.cam_pitch}
    log(f"virtual G2 head camera at x={ARGS.cam_x} z={ARGS.cam_height} m, pitch {ARGS.cam_pitch} deg down, 640x400")

cam_world = UsdGeom.Xformable(stage.GetPrimAtPath(cam_path)).ComputeLocalToWorldTransform(
    Usd.TimeCode.Default()).ExtractTranslation()

# ---------------------------------------------------------------------------------------------- people
FORWARD_YAW = {"+x": 0.0, "+y": 90.0, "-x": 180.0, "-y": -90.0}


def yaw_to_face(x, y, forward_axis):
    """Yaw so that the asset's forward axis points from (x, y) towards the camera
    (layout around: towards the robot axis, because the camera turns around it)."""
    tx, ty = (0.0, 0.0) if ARGS.layout == "around" else (cam_world[0], cam_world[1])
    want = math.degrees(math.atan2(ty - y, tx - x))
    return want - FORWARD_YAW[forward_axis]


COLOR_NAMES = ["red", "blue", "green"]


def around_spots(n: int):
    """(x, y) of n people on the circle given by --around-angles / --around-radii."""
    angs = [float(v) for v in ARGS.around_angles.split(",")]
    rads = [float(v) for v in ARGS.around_radii.split(",")]
    return [(round(rads[k % len(rads)] * math.cos(math.radians(angs[k % len(angs)])), 3),
             round(rads[k % len(rads)] * math.sin(math.radians(angs[k % len(angs)])), 3)) for k in range(n)]


def guess_forward(prim) -> str:
    """Facing axis of the character asset. Not documented for 5.1; measured on 6.2 (see ISAAC_SIM.md).
    If people show their back in the saved PNGs, pass --char-forward with another axis."""
    return CHAR_FORWARD_DEFAULT


CHAR_FORWARD_DEFAULT = "-y"  # confirmed on Isaac Sim 5.1 (lab computer, 2026-11-30): faces the camera


inventory = {}
if ARGS.people == "characters":
    people = DEFAULT_PEOPLE
    if SCENE is not None:
        people = [(p["asset"], p["x"], p["y"], tuple(p["shirt_rgb"])) for p in SCENE["people"]]
    elif ARGS.people_json:
        people = [tuple(p) for p in json.load(open(ARGS.people_json))]
    elif ARGS.layout == "around":
        people = [(rels, sx, sy, rgb) for (rels, _, _, rgb), (sx, sy) in zip(people, around_spots(len(people)))]
    shirt_re = re.compile(ARGS.shirt_regex, re.I)
    excl_re = re.compile(ARGS.exclude_regex, re.I)
    for i, (rels, x, y, rgb) in enumerate(people):
        path = f"/World/Person{i}"
        prim, url, rel = None, "", ""
        for rel in rels.split("|"):
            url = rel if "://" in rel or rel.startswith("/") else f"{ROOT}/Isaac/People/Characters/{rel}"
            prim = stage.DefinePrim(path, "Xform")
            prim.GetReferences().AddReference(url)
            for _ in range(3):
                app.update()
            if prim.GetChildren():
                break
            stage.RemovePrim(path)
            prim = None
        if prim is None:
            log(f"person {i}: could not load any of {rels} (no internet / wrong path? try --list-characters)")
            continue
        de_instance(prim)
        rng = world_bbox(stage, prim)
        height = rng.GetSize()[2] if not rng.IsEmpty() else 0
        scale = None
        if height > 10:      # authored in cm without unit correction
            scale = 0.01
        elif 0 < height < 0.5:
            scale = 100.0
        fwd = ARGS.char_forward if ARGS.char_forward != "auto" else guess_forward(prim)
        if SCENE is not None:
            yaw = scenes.facing_yaw(SCENE["people"][i], (cam_world[0], cam_world[1])) - FORWARD_YAW[fwd]
        else:
            yaw = yaw_to_face(x, y, fwd)
        set_pose(prim, x, y, 0.0, yaw, scale)
        mats, meshes, changed = [], [], []
        for p in Usd.PrimRange(prim):
            name = p.GetPath().pathString
            if p.IsA(UsdShade.Material):
                mats.append(name)
            elif p.IsA(UsdGeom.Mesh):
                bound = UsdShade.MaterialBindingAPI(p).ComputeBoundMaterial()[0]
                meshes.append({"mesh": name, "material": bound.GetPath().pathString if bound else ""})
        if ARGS.recolor != "none":
            solid = make_preview_material(stage, f"/World/Looks/Shirt{i}", rgb)
            for m in meshes:
                key = m["mesh"].split("/")[-1] + " " + m["material"].split("/")[-1]
                if shirt_re.search(key) and not excl_re.search(key):
                    if ARGS.recolor == "solid":
                        mp = stage.GetPrimAtPath(m["mesh"])
                        UsdShade.MaterialBindingAPI.Apply(mp).Bind(
                            solid, UsdShade.Tokens.strongerThanDescendants)
                        changed.append(m["mesh"])
                    elif m["material"]:
                        for sh in Usd.PrimRange(stage.GetPrimAtPath(m["material"])):
                            if sh.IsA(UsdShade.Shader):
                                s = UsdShade.Shader(sh)
                                for inp in ("diffuse_tint", "diffuse_color_constant"):
                                    s.CreateInput(inp, Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*rgb))
                        changed.append(m["material"])
        inventory[path] = {"asset": url, "position": [x, y], "index": i,
                           "color": SCENE["people"][i]["color"] if SCENE is not None else None, "height_m_before_scale": round(height, 3),
                           "scale": scale, "forward_axis": fwd, "shirt_rgb": list(rgb), "materials": mats,
                           "meshes": meshes, "recolored": sorted(set(changed))}
        log(f"person {i}: {rel.split('/')[-1]} at ({x}, {y}), height {height:.2f} m, "
            f"recolored {len(set(changed))} of {len(meshes)} meshes")
        if ARGS.recolor != "none" and not changed:
            log(f"person {i}: NOTHING matched --shirt-regex; see scene_inventory.json for mesh/material names")
elif ARGS.people == "billboard":
    photos = [p for p in ARGS.billboard.split(",") if p]
    spots = around_spots(3) if ARGS.layout == "around" else [(1.3, 0.25), (2.3, -0.75), (3.3, 0.8)]
    for i, photo in enumerate(photos[:len(spots)]):
        photo = os.path.abspath(photo)
        try:
            with open(photo, "rb") as fh:
                head = fh.read(32)
            if head[:8] == b"\x89PNG\r\n\x1a\n":
                w_px, h_px = struct.unpack(">II", head[16:24])
            else:
                w_px, h_px = 3, 4  # unknown (JPEG): assume portrait 3:4
        except OSError:
            log(f"billboard photo not found: {photo}")
            continue
        h_m = 1.8
        w_m = h_m * w_px / h_px
        x, y = spots[i]
        bb = UsdGeom.Mesh.Define(stage, f"/World/Billboard{i}")
        bb.CreatePointsAttr([(0, -w_m / 2, 0), (0, w_m / 2, 0), (0, w_m / 2, h_m), (0, -w_m / 2, h_m)])
        bb.CreateFaceVertexCountsAttr([4])
        bb.CreateFaceVertexIndicesAttr([0, 1, 2, 3])
        bb.CreateDoubleSidedAttr(True)
        st = UsdGeom.PrimvarsAPI(bb).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray,
                                                    UsdGeom.Tokens.faceVarying)
        st.Set([(0, 0), (1, 0), (1, 1), (0, 1)])
        UsdShade.MaterialBindingAPI.Apply(bb.GetPrim()).Bind(
            make_preview_material(stage, f"/World/Looks/Billboard{i}", (1, 1, 1), texture=photo))
        set_pose(bb.GetPrim(), x, y, 0.0, yaw_to_face(x, y, "+x"))
        inventory[f"/World/Billboard{i}"] = {"photo": photo, "position": [x, y], "size_m": [w_m, h_m]}
        log(f"billboard {i}: {os.path.basename(photo)} at ({x}, {y}), {w_m:.2f} x {h_m:.2f} m")

LOG["people"] = inventory


# ---------------------------------------------------------------------------------------------- static pose
def apply_pose() -> dict:
    """Arms-down pose for every character (sim/armpose.py). Any failure leaves that character unchanged."""
    info = {"requested": ARGS.pose, "arm_angle_deg": ARGS.arm_angle, "characters": {}}
    person_paths = [pth for pth in inventory if pth.startswith("/World/Person")]
    if ARGS.pose == "original" or not person_paths:
        info["status"] = "original pose (requested)" if ARGS.pose == "original" else "no characters"
        return info
    override = dict(kv.split("=", 1) for kv in ARGS.arm_joints.split(",") if "=" in kv) or None
    try:
        import armpose
    except Exception as e:
        info["status"] = f"FAILED: cannot import sim/armpose.py ({e!r})"
        return info
    n_ok = 0
    for pth in person_paths:
        roots = [q for q in Usd.PrimRange(stage.GetPrimAtPath(pth)) if q.IsA(UsdSkel.Root)]
        if not roots:
            info["characters"][pth] = {"error": "no SkelRoot"}
            continue
        res = []
        for k, r in enumerate(roots):
            try:
                res.append(armpose.apply_arms_down(stage, r, f"/World/Poses/{pth.split('/')[-1]}_arms_down_{k}",
                                                   ARGS.arm_angle, override))
            except Exception as e:
                res.append({"skelroot": str(r.GetPath()), "error": repr(e)})
        info["characters"][pth] = res
        ok = any(sk.get("applied") and sk.get("check", {}).get("ok") for x in res for sk in x.get("skeletons", []))
        n_ok += ok
        detail = "; ".join(f"{sk.get('joints_found')} changed={[c['side'] for c in sk.get('changed', [])]} "
                           f"check={sk.get('check', {})} {sk.get('error', '')}"
                           for x in res for sk in x.get("skeletons", [])) or str(res)
        log(f"pose {pth}: {'arms_down OK' if ok else 'NOT applied'} | {detail[:400]}")
    info["status"] = f"arms_down applied to {n_ok} of {len(person_paths)} characters"
    info["n_ok"], info["n"] = n_ok, len(person_paths)
    return info


POSE = apply_pose()
LOG["pose"] = POSE
for _ in range(3):
    app.update()
if POSE.get("n") and POSE.get("n_ok") == POSE["n"]:
    log(f"pose: {POSE['status']} (USD data checked: elbows below shoulders); verify in the view / arm_pose column")
elif ARGS.pose == "arms_down":
    log(f"pose: {POSE['status']} -> DEGRADED MODE for the others: original T-pose (see scene_inventory.json 'pose')")
else:
    log(f"pose: {POSE['status']}")

if SCENE is not None:
    loaded = {info.get("index") for info in inventory.values()}
    gt = scenes.ground_truth(SCENE)
    gt["people"] = [dict(p, loaded=p["person"] in loaded) for p in gt["people"]]
    gt["pose"] = {"requested": ARGS.pose, "status": POSE.get("status"), "arm_angle_deg": ARGS.arm_angle}
    gt["camera"] = {"kind": CAM_KIND, "virtual_x": ARGS.cam_x, "height": ARGS.cam_height, "hfov_deg": round(camctl.hfov_deg(), 2)}
    with open(os.path.join(ARGS.out, "ground_truth.json"), "w") as fh:
        json.dump(gt, fh, indent=1)
    with open(os.path.join(ARGS.out, "scene_config.json"), "w") as fh:
        json.dump({k: v for k, v in SCENE.items()}, fh, indent=1, default=str)
    log(f"scene {SCENE['name']}: {len(loaded)} of {len(SCENE['people'])} people loaded; ground truth in {ARGS.out}/ground_truth.json")
if ARGS.save_usd:
    stage.GetRootLayer().Export(ARGS.save_usd)
    log(f"scene saved as {ARGS.save_usd} (open it in Isaac Sim: File > Open)")
with open(os.path.join(ARGS.out, "scene_inventory.json"), "w") as fh:
    json.dump(LOG, fh, indent=1, default=str)

# ---------------------------------------------------------------------------------------------- outputs
import omni.replicator.core as rep  # noqa: E402

rp = rep.create.render_product(cam_path, (640, 400))
rp_path = rp.path if hasattr(rp, "path") else str(rp)
annot = None
if ARGS.save_every:
    annot = rep.AnnotatorRegistry.get_annotator("rgb")
    annot.attach([rp_path])

if ARGS.ros:
    try:
        ext_mgr.set_extension_enabled_immediate("isaacsim.ros2.bridge", True)
        for _ in range(5):
            app.update()
        import omni.graph.core as og
        import omni.syntheticdata
        import omni.syntheticdata._syntheticdata as sd

        def ros_writer(sensor, topic):
            rv = omni.syntheticdata.SyntheticData.convert_sensor_type_to_rendervar(sensor)
            w = rep.writers.get(rv + "ROS2PublishImage")
            w.initialize(frameId="head_front_camera", nodeNamespace=ARGS.namespace, queueSize=1, topicName=topic)
            w.attach([rp_path])
            try:
                gate = omni.syntheticdata.SyntheticData._get_node_path(rv + "IsaacSimulationGate", rp_path)
                og.Controller.attribute(gate + ".inputs:step").set(2)  # ~30 Hz at 60 render fps
            except Exception as e:
                log(f"gate step not set ({e!r}); publishing every frame")
            log(f"ROS 2: publishing /{ARGS.namespace}/{topic} ({sensor})")

        ros_writer(sd.SensorType.Rgb.name, ARGS.topic)
        if ARGS.depth:
            ros_writer(sd.SensorType.DistanceToImagePlane.name, "head_front_camera_depth")
    except Exception as e:
        log(f"ROS 2 publishing FAILED: {e!r}. Use --no-ros --save-every N and run_images.py instead.")

# ---------------------------------------------------------------------------------------------- camera motion
TARGETS = []  # (index, yaw_deg, label, distance_m) of each placed person / billboard, seen from the robot axis
for k, (pth, info) in enumerate(inventory.items()):
    px, py = info["position"]
    if SCENE is not None and info.get("index") is not None:
        label = SCENE["people"][info["index"]]["color"]
    else:
        label = COLOR_NAMES[k] if k < len(COLOR_NAMES) and not ARGS.people_json else f"person {k}"
    TARGETS.append((info.get("index", k), math.degrees(math.atan2(py, px)), label, round(math.hypot(px, py), 2)))
if MOVING and cam_xf_op is None and robot_yaw_op is None:
    log("camera motion needs the virtual or mounted camera (or a turnable robot); keeping the camera static")
    MOVING = False
if ARGS.cam_motion == "sweep" and not TARGETS:
    log("sweep: no people placed; spinning instead")
    ARGS.cam_motion = "spin"
if ARGS.camera == "robot" and cam_xf_op is None:
    log("note: with --camera robot only the robot model turns; tilt is not available")

INIT_YAW = SCENE["camera"].get("yaw_deg") if SCENE is not None else None
CTRL = camctl.CameraController(TARGETS, mode=ARGS.cam_motion, dwell_s=ARGS.dwell, turn_speed=ARGS.turn_speed,
                               pitch_deg=ARGS.cam_pitch, yaw_deg=INIT_YAW)
HFOV = camctl.hfov_deg()
GT_XY = [{"person": info.get("index", k), "x": info["position"][0], "y": info["position"][1],
          "label": TARGETS[k][2]} for k, info in enumerate(inventory.values())]


CAM_PRIM = stage.GetPrimAtPath(cam_path)
LAST_CAM_WORLD = None  # camera world matrix this script wrote last (to notice viewport drags)


def cam_world_matrix():
    return UsdGeom.Xformable(CAM_PRIM).ComputeLocalToWorldTransform(Usd.TimeCode.Default())


def apply_camera(yaw, pitch):
    global LAST_CAM_WORLD
    if CAM_KIND == "mounted" and mounted_local is not None:
        cam_xf_op.Set(mounted_local(pitch))
    elif cam_xf_op is not None:
        cam_xf_op.Set(cam_matrix(yaw, pitch))
    if robot_yaw_op is not None:
        robot_yaw_op.Set(float(yaw))
    if CAM_KIND == "virtual" and cam_xf_op is not None:
        LAST_CAM_WORLD = cam_world_matrix()


def adopt_viewport_drag() -> bool:
    """Manual / static mode, virtual camera: if the camera prim was moved from outside this script (mouse drag in
    the Isaac Sim viewport while looking through the head camera), take over its direction as the new yaw / pitch
    instead of snapping it back. The camera stays on the robot head circle; only its direction is kept."""
    if CAM_KIND != "virtual" or cam_xf_op is None or LAST_CAM_WORLD is None or CTRL.mode not in ("manual", "static"):
        return False
    m = cam_world_matrix()
    if max(abs(m[i][j] - LAST_CAM_WORLD[i][j]) for i in range(4) for j in range(4)) < 1e-4:
        return False
    f = m.TransformDir(Gf.Vec3d(0, 0, -1)).GetNormalized()
    yaw = math.degrees(math.atan2(f[1], f[0]))
    pitch = -math.degrees(math.asin(max(-1.0, min(1.0, f[2]))))
    mode = CTRL.mode
    CTRL.command({"cmd": "set", "yaw": yaw, "pitch": pitch})
    CTRL.mode = mode  # a drag in static mode keeps it static
    UsdGeom.Xformable(CAM_PRIM).SetXformOpOrder([cam_xf_op])  # drop ops the viewport may have added
    return True


def camera_xy(yaw):
    if CAM_KIND == "virtual":
        return (ARGS.cam_x * math.cos(math.radians(yaw)), ARGS.cam_x * math.sin(math.radians(yaw)))
    return (cam_world[0], cam_world[1])  # mounted / robot: position at start (turning about the robot axis)


def camera_state():
    st = CTRL.state()
    try:  # actual camera prim pose in the world (what the render product sees)
        m = UsdGeom.Xformable(stage.GetPrimAtPath(cam_path)).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
        st["camera_world"] = {"prim": cam_path, "position_m": [round(v, 3) for v in m.ExtractTranslation()],
                              "forward": [round(v, 3) for v in m.TransformDir(Gf.Vec3d(0, 0, -1)).GetNormalized()]}
    except Exception as e:
        st["camera_world"] = {"prim": cam_path, "error": repr(e)}
    st.update(camera_kind=CAM_KIND, attached_to_robot=CAM_KIND in ("mounted", "robot"),
              robot_turns=robot_yaw_op is not None,
              yaw_supported=cam_xf_op is not None or robot_yaw_op is not None,
              tilt_supported=cam_xf_op is not None,
              in_view_ground_truth=camctl.visible_people(GT_XY, camera_xy(st["yaw_deg"]), st["yaw_deg"], HFOV))
    return st


UDP = None
if CONTROL:
    try:
        UDP = camctl.UdpCommandServer(ARGS.control_port)
        log(f"camera control: udp 127.0.0.1:{UDP.port} (python3 camera_teleop.py, dashboard, ROS 2 /g2sc/camera/cmd)")
    except OSError as e:
        log(f"camera control port {ARGS.control_port} not available ({e}); control disabled")

KEYS = []
if ARGS.sim_keys and not ARGS.headless:
    try:
        import carb.input
        import omni.appwindow
        _inp = carb.input.acquire_input_interface()
        _kb = omni.appwindow.get_default_app_window().get_keyboard()
        _map = {carb.input.KeyboardInput.LEFT: "left", carb.input.KeyboardInput.RIGHT: "right",
                carb.input.KeyboardInput.UP: "up", carb.input.KeyboardInput.DOWN: "down",
                carb.input.KeyboardInput.HOME: "reset", carb.input.KeyboardInput.END: "toggle"}

        def _on_key(e, *a):
            if e.type in (carb.input.KeyboardEventType.KEY_PRESS, carb.input.KeyboardEventType.KEY_REPEAT) \
                    and e.input in _map:
                KEYS.append(_map[e.input])
            return True
        _kb_sub = _inp.subscribe_to_keyboard_events(_kb, _on_key)
        log("Isaac Sim window keys: arrows = turn / tilt, Home = reset, End = pause/resume")
    except Exception as e:
        log(f"--sim-keys not available ({e!r}); use camera_teleop.py or the dashboard")

timeline = omni.timeline.get_timeline_interface()
timeline.play()
log(f"running (frames={ARGS.frames or 'until closed'}, save_every={ARGS.save_every}, out={ARGS.out}, "
    f"layout={ARGS.layout}, camera={CAM_KIND}, camera motion={ARGS.cam_motion})")
apply_camera(CTRL.yaw, CTRL.pitch)
if ARGS.cam_motion == "sweep" and TARGETS:
    k0 = TARGETS[CTRL.k]
    log(f"looking at person {k0[0]} ({k0[2]}) at {k0[3]} m")
state_fh = open(os.path.join(ARGS.out, "camera_state.jsonl"), "a")
last_state_t = 0.0

n, saved, t0 = 0, 0, time.time()
LAST_DRAG_LOG_T = 0.0
next_t = time.perf_counter()
try:
    while app.is_running():
        if UDP is not None:
            for text, addr in UDP.poll():
                try:
                    UDP.reply(addr, dict(camera_state(), ok=True) if text.strip() == "state"
                              else dict(CTRL.command(text), ok=True))
                    if text.strip() != "state":
                        log(f"camera command {text.strip()!r} -> yaw {CTRL.yaw:.1f} pitch {CTRL.pitch:.1f} mode {CTRL.mode}")
                except Exception as e:
                    UDP.reply(addr, {"ok": False, "error": str(e)})
        while KEYS:
            CTRL.command(KEYS.pop(0))
        if adopt_viewport_drag():
            now_t = time.time()
            if now_t - LAST_DRAG_LOG_T > 1.0:
                LAST_DRAG_LOG_T = now_t
                log(f"camera moved in the viewport -> yaw {CTRL.yaw:.1f} pitch {CTRL.pitch:.1f} (kept)")
        if MOVING or CAM_KIND == "virtual":
            yaw, pitch = CTRL.step()
            apply_camera(yaw, pitch)
            for ev in CTRL.events:
                log(ev)
            CTRL.events.clear()
        if time.time() - last_state_t >= 0.5:
            last_state_t = time.time()
            state_fh.write(json.dumps(camera_state()) + "\n")
            state_fh.flush()
        app.update()
        n += 1
        if ARGS.max_fps > 0:  # render no faster than needed: the GPU is shared with YOLO and Llama
            next_t = max(next_t + 1.0 / ARGS.max_fps, time.perf_counter())
            time.sleep(max(0.0, next_t - time.perf_counter()))
        if annot is not None and n > ARGS.warmup and n % ARGS.save_every == 0:
            data = annot.get_data()
            img = np.asarray(data["data"] if isinstance(data, dict) else data)
            if img.size and img.ndim == 3:
                write_png(os.path.join(ARGS.out, f"sim_{n:06d}.png"), np.ascontiguousarray(img[..., :3]))
                saved += 1
            else:
                log(f"frame {n}: empty annotator buffer (Kit token / renderer problem?)")
        if n % 300 == 0:
            log(f"{n} frames, {n / (time.time() - t0):.1f} fps, {saved} PNGs saved")
        if ARGS.frames and n >= ARGS.frames:
            break
except KeyboardInterrupt:
    pass
log(f"done: {n} frames, {saved} PNGs in {ARGS.out}")
state_fh.close()
if UDP is not None:
    UDP.close()
with open(os.path.join(ARGS.out, "scene_inventory.json"), "w") as fh:
    json.dump(LOG, fh, indent=1, default=str)
timeline.stop()
app.close()
