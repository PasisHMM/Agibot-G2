#!/usr/bin/env python3
"""Read-only check of the robot side of the GDK, from the lab PC (no GDK needed, standard library only).

1. Robot programs registered in the robot's service registry (etcd, http://10.42.1.101:2379, v3 JSON gateway),
   and who uses / offers the /gdk/* services. Our PC's GDK shows up as exe "python3.10" with ip 10.42.1.50.
2. GDK version the robot ships now (server_installer.tar.gz on port 8849) vs. the one installed in g2dev
   (pass its .pkg_version path with --pc-pkg-version, e.g. a copy made with `docker cp`).

Background (2026-12-18): every arm move from the PC timed out on mc_impl_config.json. The robot had been updated
on 2026-12-17 (robot GDK 4.2.5, PC 4.1.5). Reinstalling the GDK from the robot fixed it.

  python3 robot/gdk_robot_check.py                 # registry summary + robot GDK version (downloads ~220 MB)
  python3 robot/gdk_robot_check.py --no-version    # registry only
"""
import argparse
import base64
import collections
import io
import json
import re
import tarfile
import urllib.request

ROBOT = "10.42.1.101"


def etcd_all(host: str) -> list[tuple[str, dict]]:
    body = json.dumps({"key": "AA==", "range_end": "AA==", "limit": 10000}).encode()
    req = urllib.request.Request(f"http://{host}:2379/v3/kv/range", data=body, method="POST")
    d = json.load(urllib.request.urlopen(req, timeout=10))
    out = []
    for kv in d.get("kvs", []):
        key = base64.b64decode(kv["key"]).decode("utf-8", "replace")
        try:
            val = json.loads(base64.b64decode(kv.get("value", "")))
        except Exception:
            continue
        out.append((key, val))
    return out


def robot_gdk_version(host: str) -> str:
    raw = urllib.request.urlopen(f"http://{host}:8849/server_installer.tar.gz", timeout=120).read()
    with tarfile.open(fileobj=io.BytesIO(raw)) as tf:
        for m in tf.getmembers():
            if m.name.endswith(".pkg_version"):
                txt = tf.extractfile(m).read().decode()
                hit = re.search(r"\[agibot_gdk/([^\]@]+)", txt)
                return hit.group(1) if hit else "?"
    return "?"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host", default=ROBOT)
    ap.add_argument("--no-version", action="store_true", help="skip the installer download")
    ap.add_argument("--pc-pkg-version", help="path to the PC GDK's .pkg_version, to compare")
    a = ap.parse_args()

    kvs = etcd_all(a.host)
    nodes = sorted({v.get("exe_name") for k, v in kvs if k.startswith("/nodes/")})
    print(f"robot programs ({len(nodes)}):", ", ".join(map(str, nodes)))
    gdk = collections.defaultdict(set)
    for k, v in kvs:
        t = str(v.get("topic", ""))
        if t.startswith("/gdk"):
            gdk[t].add(f"{v.get('exe_name')}@{str(v.get('ip', '')).split(';')[0]}/{k.split('/')[1]}")
    print("/gdk/* entries:")
    for t, who in sorted(gdk.items()):
        print("  ", t, sorted(who))
    if not a.no_version:
        print("robot GDK (installer on port 8849):", robot_gdk_version(a.host))
    if a.pc_pkg_version:
        txt = open(a.pc_pkg_version, encoding="utf-8").read()
        hit = re.search(r"\[agibot_gdk/([^\]@]+)", txt)
        print("PC GDK:", hit.group(1) if hit else "?")


if __name__ == "__main__":
    main()
