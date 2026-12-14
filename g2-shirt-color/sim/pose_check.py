"""Minimal check of the static arms-down pose: ONE character, no YOLO, no ROS 2, no Ollama, no robot.

Inside the Genie Sim container (renders two PNGs, original pose and arms down):
    cd $G2SC && bash sim/omni_run.sh sim/pose_check.py --headless --out outputs/pose_check
    -> outputs/pose_check/pose_original.png, pose_arms_down.png, pose_check.json (joints found, rotation, check)

Without Isaac Sim, on any local USD file with a UsdSkel character (needs `pip install usd-core`):
    python sim/pose_check.py --usd-only --usd path/to/character.usd
    -> prints the joint list, the upper-arm joints found and the computed pose check (no rendering)

Options: --asset REL (character under <assets>/Isaac/People/Characters/, '|' = candidates), --arm-angle 12,
         --arm-joints 'L=L_Upperarm,R=R_Upperarm', --char-forward=-y, --frames 60, --kit-dir /workspace/.kit
"""
from __future__ import annotations

import argparse
import json
import math
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scenes  # noqa: E402

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--usd-only", action="store_true")
ap.add_argument("--usd", default="", help="character USD path/URL (default: first basic-scene asset on the asset server)")
ap.add_argument("--asset", default=scenes.DEFAULT_ASSETS[0])
ap.add_argument("--arm-angle", type=float, default=12.0)
ap.add_argument("--arm-joints", default="")
ap.add_argument("--headless", action="store_true")
ap.add_argument("--frames", type=int, default=60)
ap.add_argument("--out", default="outputs/pose_check")
ap.add_argument("--kit-dir", default="")
ap.add_argument("--assets-root", default="")
ap.add_argument("--char-forward", default="-y")
argv = sys.argv[1:]
for k in range(len(argv) - 1):
    if argv[k] == "--char-forward" and argv[k + 1] in ("-x", "-y", "+x", "+y"):
        argv[k], argv[k + 1] = f"--char-forward={argv[k + 1]}", ""
A = ap.parse_args([a for a in argv if a])
OVERRIDE = dict(kv.split("=", 1) for kv in A.arm_joints.split(",") if "=" in kv) or None
os.makedirs(A.out, exist_ok=True)


def report(res: dict) -> bool:
    ok = False
    for sk in res.get("skeletons", []):
        print(f"skeleton {sk.get('skeleton')}: {sk.get('n_joints')} joints, arms found {sk.get('joints_found')}")
        for c in sk.get("changed", []):
            print(f"  {c['side']}: {c['joint']} was {c['was_deg_from_down']} deg from down, rotated {c['rotation_deg']} deg")
        for m in sk.get("skipped", []):
            print(f"  skipped: {m}")
        if sk.get("error"):
            print(f"  ERROR: {sk['error']}")
            if sk.get("joint_names"):
                print("  joint names:", ", ".join(j.split("/")[-1] for j in sk["joint_names"]))
        if sk.get("check"):
            print(f"  USD check: {sk['check']}")
        ok = ok or bool(sk.get("applied") and sk.get("check", {}).get("ok"))
    print("RESULT:", "arms_down applied and checked in the USD data" if ok else "NOT applied (character keeps its pose)")
    return ok


if A.usd_only:
    from pxr import Usd, UsdSkel
    import armpose
    if not A.usd:
        sys.exit("--usd-only needs --usd <file>")
    stage = Usd.Stage.Open(A.usd)
    roots = [p for p in stage.Traverse() if p.IsA(UsdSkel.Root)]
    if not roots:
        sys.exit("no SkelRoot in this file")
    res = armpose.apply_arms_down(stage, roots[0], "/PoseCheck_arms_down", A.arm_angle, OVERRIDE)
    ok = report(res)
    json.dump(res, open(os.path.join(A.out, "pose_check_usd_only.json"), "w"), indent=1, default=str)
    sys.exit(0 if ok else 1)

# ------------------------------------------------------------------------------------------ Isaac Sim
from isaacsim import SimulationApp  # noqa: E402

extra = []
kit_dir = A.kit_dir or ("/workspace/.kit" if os.path.isdir("/workspace") and os.access("/workspace", os.W_OK) else "")
if kit_dir:  # same Kit token workaround as spawn_people_publish.py (empty camera buffers in geniesim3 otherwise)
    for tok, sub in [("data", "data"), ("cache", "cache"), ("logs", "logs"), ("documents", "documents"),
                     ("omni_data", "data"), ("omni_cache", "cache"), ("omni_logs", "logs")]:
        os.makedirs(f"{kit_dir}/{sub}", exist_ok=True)
        extra.append(f"--/app/tokens/{tok}={kit_dir}/{sub}")
if A.assets_root:
    extra.append(f"--/persistent/isaac/asset_root/default={A.assets_root}")
app = SimulationApp({"headless": A.headless, "width": 1280, "height": 720, "renderer": "RaytracedLighting",
                     "extra_args": extra})

import carb  # noqa: E402
import numpy as np  # noqa: E402
import omni.replicator.core as rep  # noqa: E402
import omni.usd  # noqa: E402
from pxr import Gf, Usd, UsdGeom, UsdLux, UsdSkel  # noqa: E402

import armpose  # noqa: E402


def write_png(path, rgb):
    h, w = rgb.shape[:2]
    raw = b"".join(b"\x00" + rgb[y].tobytes() for y in range(h))
    ch = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                           + ch(b"IDAT", zlib.compress(raw, 6)) + ch(b"IEND", b""))


root = A.assets_root.rstrip("/")
if not root:
    for mod in ("isaacsim.storage.native", "isaacsim.core.utils.nucleus"):
        try:
            root = __import__(mod, fromlist=["get_assets_root_path"]).get_assets_root_path() or ""
            if root:
                break
        except Exception:
            continue
root = root or (carb.settings.get_settings().get("/persistent/isaac/asset_root/default") or "").rstrip("/")
if not root:
    root = "https://omniverse-content-production.s3-us-west-2.amazonaws.com/Assets/Isaac/5.1"

ctx = omni.usd.get_context()
ctx.new_stage()
for _ in range(5):
    app.update()
stage = ctx.get_stage()
UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
UsdGeom.SetStageMetersPerUnit(stage, 1.0)
UsdGeom.Xform.Define(stage, "/World")
UsdLux.DomeLight.Define(stage, "/World/Dome").CreateIntensityAttr(1000.0)
ground = UsdGeom.Mesh.Define(stage, "/World/Ground")
ground.CreatePointsAttr([(-5, -5, 0), (5, -5, 0), (5, 5, 0), (-5, 5, 0)])
ground.CreateFaceVertexCountsAttr([4])
ground.CreateFaceVertexIndicesAttr([0, 1, 2, 3])

prim = None
for rel in ([A.usd] if A.usd else A.asset.split("|")):
    url = rel if ("://" in rel or rel.startswith("/")) else f"{root}/Isaac/People/Characters/{rel}"
    prim = stage.DefinePrim("/World/Person0", "Xform")
    prim.GetReferences().AddReference(url)
    for _ in range(3):
        app.update()
    if prim.GetChildren():
        print(f"[pose_check] loaded {url}")
        break
    stage.RemovePrim("/World/Person0")
    prim = None
if prim is None:
    print("[pose_check] could not load the character (internet / asset path?)")
    app.close()
    sys.exit(2)
for _ in range(10):
    for p in Usd.PrimRange(prim):
        if p.IsInstance():
            p.SetInstanceable(False)
cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), [UsdGeom.Tokens.default_, UsdGeom.Tokens.render])
h = cache.ComputeWorldBound(prim).ComputeAlignedRange().GetSize()[2]
xf = UsdGeom.Xformable(prim)
xf.ClearXformOpOrder()
xf.AddTranslateOp().Set(Gf.Vec3d(0, 0, 0))
fwd_yaw = {"+x": 0.0, "+y": 90.0, "-x": 180.0, "-y": -90.0}[A.char_forward]
xf.AddRotateZOp().Set(0.0 - fwd_yaw)                # asset forward axis -> +x (towards the camera)
if h > 10:
    xf.AddScaleOp().Set(Gf.Vec3f(0.01, 0.01, 0.01))

cam = UsdGeom.Camera.Define(stage, "/World/Cam")
cam.CreateFocalLengthAttr(10.0)
cam.CreateHorizontalApertureAttr(10.0 * 640 / 304.3)
cam.CreateVerticalApertureAttr(10.0 * 400 / 304.2)
# camera 2.6 m in front (+x), 1.2 m high, looking back at the character (-x): USD cameras look along -Z
UsdGeom.Xformable(cam.GetPrim()).AddTransformOp().Set(
    Gf.Matrix4d(0, 1, 0, 0, 0, 0, 1, 0, 1, 0, 0, 0, 2.6, 0, 1.0, 1))
rp = rep.create.render_product("/World/Cam", (640, 400))
annot = rep.AnnotatorRegistry.get_annotator("rgb")
annot.attach([rp.path if hasattr(rp, "path") else str(rp)])


def snap(name):
    for _ in range(A.frames):
        app.update()
    d = annot.get_data()
    img = np.asarray(d["data"] if isinstance(d, dict) else d)
    if img.size and img.ndim == 3:
        write_png(os.path.join(A.out, name), np.ascontiguousarray(img[..., :3]))
        print(f"[pose_check] saved {A.out}/{name} (mean brightness {img[..., :3].mean():.1f})")
    else:
        print(f"[pose_check] {name}: empty image buffer (renderer / Kit token problem)")


import omni.timeline  # noqa: E402
omni.timeline.get_timeline_interface().play()
snap("pose_original.png")
roots = [p for p in Usd.PrimRange(prim) if p.IsA(UsdSkel.Root)]
res = {"skeletons": [], "error": "no SkelRoot in the character"} if not roots else \
    armpose.apply_arms_down(stage, roots[0], "/World/Poses/Person0_arms_down", A.arm_angle, OVERRIDE)
ok = report(res)
snap("pose_arms_down.png")
json.dump(res, open(os.path.join(A.out, "pose_check.json"), "w"), indent=1, default=str)
print(f"[pose_check] compare the two PNGs in {A.out}: arms must hang beside the body, torso uncovered")
app.close()
sys.exit(0 if ok else 1)
