"""URDF reader / package resolver, USD inspection (real OpenUSD if `pxr` is installed), launcher arguments."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from gestures_core.model import ArmModel, HandModel
from gestures_core.urdf import read_urdf_joints, resolve_package_uris

ROOT = Path(__file__).resolve().parent.parent
URDF = """<robot name="t">
 <link name="base_link"/><link name="R_palm"/><link name="a"/><link name="b"/>
 <joint name="R_palm_joint" type="fixed"><parent link="base_link"/><child link="R_palm"/></joint>
 <joint name="R_index_pip_joint" type="revolute"><parent link="R_palm"/><child link="a"/><axis xyz="0 1 0"/>
  <limit effort="0.2" lower="0" upper="1.48" velocity="2.49"/></joint>
 <joint name="R_index_dip_joint" type="revolute"><parent link="a"/><child link="b"/><axis xyz="0 1 0"/>
  <limit effort="0.2" lower="0" upper="1.31" velocity="2.85"/><mimic joint="R_index_pip_joint" multiplier="1.0362" offset="0"/></joint>
 <link name="m"><visual><geometry><mesh filename="package://omnihand_pro_2025_description/meshes/r_palm.STL"/></geometry></visual></link>
</robot>"""


def test_read_urdf_and_resolve(tmp_path):
    d = tmp_path / "desc" / "urdf"
    d.mkdir(parents=True)
    src = d / "h.urdf"
    src.write_text(URDF)
    j = {x["name"]: x for x in read_urdf_joints(str(src))}
    assert j["R_index_dip_joint"]["mimic"] == {"joint": "R_index_pip_joint", "multiplier": 1.0362, "offset": 0.0}
    assert j["R_index_pip_joint"]["upper"] == 1.48 and j["R_palm_joint"]["type"] == "fixed"
    dst = tmp_path / "out.urdf"
    assert resolve_package_uris(str(src), str(dst)) == 1
    assert (str((tmp_path / "desc").resolve()).replace("\\", "/") + "/meshes/r_palm.STL") in dst.read_text()


def test_inspector_cli_on_urdf(tmp_path):
    d = tmp_path / "urdf"
    d.mkdir()
    (d / "h.urdf").write_text(URDF)
    import sys
    r = subprocess.run([sys.executable, str(ROOT / "inspect_joints.py"), "--asset", str(d / "h.urdf"), "--out",
                        str(tmp_path / "i.json")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert "1 active and 1 passive OmniHand joints" in r.stdout
    r = subprocess.run([sys.executable, str(ROOT / "inspect_joints.py"), "--asset", str(tmp_path / "missing.usd")],
                       capture_output=True, text=True)
    assert r.returncode == 3 and "not found" in r.stdout


def test_usd_inspection_with_openusd():
    pytest.importorskip("pxr")
    from pxr import Gf, Usd, UsdGeom, UsdPhysics

    from gestures_core.usd_inspect import classify, inspect_stage, verdict
    st = Usd.Stage.CreateInMemory()
    UsdGeom.Xform.Define(st, "/Hand")
    UsdPhysics.ArticulationRootAPI.Apply(st.GetPrimAtPath("/Hand"))
    for b in ("palm", "l1", "l2"):
        UsdPhysics.RigidBodyAPI.Apply(UsdGeom.Xform.Define(st, f"/Hand/{b}").GetPrim())
    j = UsdPhysics.RevoluteJoint.Define(st, "/Hand/R_index_pip_joint")
    j.CreateBody0Rel().SetTargets(["/Hand/palm"]); j.CreateBody1Rel().SetTargets(["/Hand/l1"])
    j.CreateAxisAttr("Y"); j.CreateLowerLimitAttr(0.0); j.CreateUpperLimitAttr(84.8)
    d = UsdPhysics.DriveAPI.Apply(j.GetPrim(), "angular")
    d.CreateStiffnessAttr(5.0); d.CreateDampingAttr(0.1)
    UsdPhysics.RevoluteJoint.Define(st, "/Hand/R_index_dip_joint")       # passive, no drive, no mimic
    UsdPhysics.FixedJoint.Define(st, "/Hand/fix").CreateBody1Rel().SetTargets(["/Hand/palm"])
    rep = inspect_stage(st)
    assert rep["articulation_roots"] == ["/Hand"] and len(rep["rigid_bodies"]) == 3
    pip = next(x for x in rep["joints"] if x["name"] == "R_index_pip_joint")
    assert pip["drive"]["stiffness"] == 5.0 and pip["upper_rad"] == pytest.approx(1.48, abs=1e-3)
    assert rep["fixed_to_world"] == ["/Hand/fix"]
    cls = classify(rep, HandModel(), ArmModel())
    assert cls["hands_found"] == ["right"] and "right:index_pip" in cls["hand_active"]
    msgs = verdict(rep, cls, HandModel())
    assert any("active joints missing" in m for m in msgs)
    assert any("right:index_dip: passive joint without a mimic" in m for m in msgs)
    empty = inspect_stage(Usd.Stage.CreateInMemory())
    assert any("visual-only" in m for m in verdict(empty, classify(empty, HandModel()), HandModel()))


def _bash():
    for c in (r"C:\Program Files\Git\bin\bash.exe", shutil.which("bash")):
        if c and os.path.isfile(c) and "System32" not in c:
            return c
    return None


BASH = _bash()


@pytest.mark.skipif(BASH is None, reason="bash not available")
def test_launcher_arguments():
    run = lambda *a: subprocess.run([BASH, str(ROOT / "demo_gestures.sh"), *a], capture_output=True, text=True, timeout=30)
    assert subprocess.run([BASH, "-n", str(ROOT / "demo_gestures.sh")]).returncode == 0
    h = run("--help")
    assert h.returncode == 0 and "--check" in h.stdout and "--mode robot" in h.stdout and "--asset" in h.stdout
    for bad in (("--mode", "car"), ("--hand", "middle"), ("--passive", "x"), ("--bogus",), ("--asset",),
                ("--gesture", "rm -rf")):
        assert run(*bad).returncode == 2, bad
