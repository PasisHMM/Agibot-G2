"""Minimal URDF joint reader (standard library only; works in omni_python and plain Python)."""
from __future__ import annotations

import xml.etree.ElementTree as ET


def read_urdf_joints(path: str) -> list[dict]:
    """Joints in file order: name, type, parent, child, axis, limits [rad], velocity, effort, mimic."""
    root = ET.parse(path).getroot()
    out = []
    for j in root.findall("joint"):
        ax = j.find("axis")
        lim = j.find("limit")
        mim = j.find("mimic")
        out.append({
            "name": j.get("name"),
            "type": j.get("type"),
            "parent": j.find("parent").get("link") if j.find("parent") is not None else None,
            "child": j.find("child").get("link") if j.find("child") is not None else None,
            "axis": [float(v) for v in ax.get("xyz").split()] if ax is not None and ax.get("xyz") else None,
            "lower": float(lim.get("lower")) if lim is not None and lim.get("lower") is not None else None,
            "upper": float(lim.get("upper")) if lim is not None and lim.get("upper") is not None else None,
            "velocity": float(lim.get("velocity")) if lim is not None and lim.get("velocity") is not None else None,
            "effort": float(lim.get("effort")) if lim is not None and lim.get("effort") is not None else None,
            "mimic": None if mim is None else {"joint": mim.get("joint"),
                                               "multiplier": float(mim.get("multiplier", 1.0)),
                                               "offset": float(mim.get("offset", 0.0))},
        })
    return out


def resolve_package_uris(src: str, dst: str) -> int:
    """Copy a URDF replacing package://<any>/ with the absolute path of the description folder (the folder that
    contains urdf/ and meshes/), so the Isaac Sim URDF importer finds the meshes without a ROS workspace.
    Returns the number of replaced URIs."""
    import os
    import re
    root = os.path.dirname(os.path.dirname(os.path.abspath(src)))
    text = open(src, encoding="utf-8").read()
    new, n = re.subn(r"package://[^/\"']+/", root.replace("\\", "/") + "/", text)
    with open(dst, "w", encoding="utf-8") as fh:
        fh.write(new)
    return n
