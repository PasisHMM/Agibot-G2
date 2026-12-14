"""Isaac Sim 5.1 helpers (import ONLY after SimulationApp was created): load the asset, fix its base, wrap the
articulation. API names follow the Isaac Sim 5.1 articulation-controller docs:
  from isaacsim.core.prims import SingleArticulation, Articulation
  from isaacsim.core.utils.types import ArticulationAction
  SingleArticulation.initialize() / apply_action(ArticulationAction(joint_positions=..., joint_indices=...))
  Articulation.get_joint_positions(), get_dof_limits(), dof_names
The URDF importer commands (URDFCreateImportConfig / URDFParseAndImportFile) were NOT found in the 5.1 docs (the
docs describe File > Import); they are tried and, if missing, the GUI procedure is printed.
"""
from __future__ import annotations

import math
import os

import numpy as np
import omni.kit.app
import omni.usd
from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics


def stage():
    return omni.usd.get_context().get_stage()


def import_urdf(path: str, fix_base: bool = True) -> str:
    """Import a URDF with the Isaac Sim URDF importer. Returns the articulation root prim path."""
    ext = omni.kit.app.get_app().get_extension_manager()
    for name in ("isaacsim.asset.importer.urdf", "omni.importer.urdf"):
        try:
            if ext.set_extension_enabled_immediate(name, True):
                break
        except Exception:
            continue
    import omni.kit.commands
    ok, cfg = omni.kit.commands.execute("URDFCreateImportConfig")
    if not ok or cfg is None:
        raise RuntimeError("URDFCreateImportConfig not available in this Isaac Sim. Import the URDF in the GUI "
                           "(File > Import, Fix Base Link on, keep mimic joints), save it as USD, pass --asset file.usd")
    for k, v in (("merge_fixed_joints", False), ("fix_base", fix_base), ("make_default_prim", False),
                 ("import_inertia_tensor", True), ("distance_scale", 1.0), ("self_collision", False)):
        try:
            setattr(cfg, k, v)
        except Exception:
            pass
    ok, prim_path = omni.kit.commands.execute("URDFParseAndImportFile", urdf_path=os.path.abspath(path),
                                              import_config=cfg, get_articulation_root=True)
    if not ok or not prim_path:
        raise RuntimeError(f"URDF import failed for {path}")
    return str(prim_path)


def reference_usd(path: str, prim_path: str) -> str:
    p = stage().DefinePrim(prim_path, "Xform")
    p.GetReferences().AddReference(path)
    return prim_path


def articulation_roots(under: str = "/") -> list[str]:
    top = stage().GetPrimAtPath(under)
    return [str(p.GetPath()) for p in Usd.PrimRange(top, Usd.TraverseInstanceProxies())
            if p.HasAPI(UsdPhysics.ArticulationRootAPI)] if top else []


def ensure_fixed_base(root_path: str) -> str:
    """Keep the base (palm / robot base) still: if no fixed joint connects the articulation to the world, author one
    to the first rigid body under the articulation root. Returns what was done."""
    st = stage()
    root = st.GetPrimAtPath(root_path)
    bodies = [p for p in Usd.PrimRange(root) if p.HasAPI(UsdPhysics.RigidBodyAPI)]
    for p in Usd.PrimRange(root):
        if p.IsA(UsdPhysics.FixedJoint):
            j = UsdPhysics.FixedJoint(p)
            if not j.GetBody0Rel().GetTargets() or not j.GetBody1Rel().GetTargets():
                return f"already fixed to the world by {p.GetPath()}"
    if root.HasAPI(UsdPhysics.RigidBodyAPI):
        bodies.insert(0, root)
    if not bodies:
        return "no rigid body found: cannot fix the base (asset visual-only?)"
    j = UsdPhysics.FixedJoint.Define(st, Sdf.Path(f"{root_path}/g2g_fix_to_world") if not root.IsInstanceProxy()
                                     else Sdf.Path("/World/g2g_fix_to_world"))
    j.CreateBody1Rel().SetTargets([bodies[0].GetPath()])
    return f"added fixed joint {j.GetPath()} world -> {bodies[0].GetPath()}"


def usd_joint_limits_rad() -> dict:
    """{joint prim name: [lo, hi] rad} of revolute joints authored in USD (degrees in USD)."""
    out = {}
    for p in stage().Traverse():
        if p.IsA(UsdPhysics.RevoluteJoint):
            j = UsdPhysics.RevoluteJoint(p)
            lo, hi = j.GetLowerLimitAttr().Get(), j.GetUpperLimitAttr().Get()
            if lo is not None and hi is not None and abs(lo) < 1e6:
                out[p.GetName()] = [math.radians(lo), math.radians(hi)]
    return out


def close_up_camera(target_prim: str, distance: float, height: float = 0.0, name: str = "/World/G2G_CloseCam") -> str:
    """Camera looking at the bounding-box centre of target_prim from +X; made the active viewport camera if possible."""
    st = stage()
    cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), [UsdGeom.Tokens.default_, UsdGeom.Tokens.render])
    rng = cache.ComputeWorldBound(st.GetPrimAtPath(target_prim)).ComputeAlignedRange()
    c = rng.GetMidpoint() if not rng.IsEmpty() else Gf.Vec3d(0, 0, 0)
    cam = UsdGeom.Camera.Define(st, name)
    cam.CreateFocalLengthAttr(18.0)
    eye = Gf.Vec3d(c[0] + distance, c[1], c[2] + height)
    # look along -X towards the target, +Z up (USD camera looks along its local -Z)
    m = Gf.Matrix4d(0, 1, 0, 0, 0, 0, 1, 0, 1, 0, 0, 0, eye[0], eye[1], eye[2], 1)
    UsdGeom.Xformable(cam.GetPrim()).AddTransformOp().Set(m)
    try:
        from omni.kit.viewport.utility import get_active_viewport
        vp = get_active_viewport()
        if vp is not None:
            vp.camera_path = name
    except Exception:
        pass
    return name


class Rig:
    """Articulation wrapper by joint NAME. Commands only the joints it is given (position targets)."""

    def __init__(self, world, root_path: str, name: str):
        from isaacsim.core.prims import Articulation, SingleArticulation
        self.root = root_path
        self.single = world.scene.add(SingleArticulation(prim_path=root_path, name=name))
        self.view = Articulation(prim_paths_expr=root_path, name=name + "_view")
        world.scene.add(self.view)
        self.names: list[str] = []
        self.index: dict = {}

    def post_reset(self) -> None:
        self.names = list(self.single.dof_names)
        self.index = {n: i for i, n in enumerate(self.names)}

    def limits(self) -> dict:
        try:
            lim = np.asarray(self.view.get_dof_limits())
            lim = lim.reshape(-1, len(self.names), 2)[0]
            return {n: [float(lim[i, 0]), float(lim[i, 1])] for i, n in enumerate(self.names)}
        except Exception:
            return {}

    def positions(self) -> dict:
        q = np.asarray(self.single.get_joint_positions()).reshape(-1)
        return {n: float(q[i]) for i, n in enumerate(self.names)}

    def command(self, targets: dict) -> None:
        from isaacsim.core.utils.types import ArticulationAction
        idx = [self.index[n] for n in targets if n in self.index]
        if not idx:
            return
        vals = [float(targets[n]) for n in targets if n in self.index]
        self.single.apply_action(ArticulationAction(joint_positions=np.array(vals, dtype=np.float32),
                                                    joint_indices=np.array(idx, dtype=np.int32)))

