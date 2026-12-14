#!/usr/bin/env python3
"""Write environment.json: versions, GPU, git commit (what was actually installed, not assumed).

    python3 scripts/collect_env.py OUT_DIR [--python PATH_OF_VENV_PYTHON]
Standard library only; every probe is optional and records its error instead of failing.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path


def run(cmd: list[str], timeout: float = 20.0) -> dict:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return {"rc": r.returncode, "out": r.stdout.strip()[-4000:], "err": r.stderr.strip()[-1000:]}
    except Exception as e:
        return {"rc": None, "error": repr(e)}


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    py = sys.argv[sys.argv.index("--python") + 1] if "--python" in sys.argv else sys.executable
    root = Path(__file__).resolve().parent.parent
    env: dict = {
        "time": time.strftime("%Y-%m-%d %H:%M:%S %z"),
        "host": platform.node(), "platform": platform.platform(),
        "in_container": os.path.isdir("/isaac-sim"),
        "git": {"commit": run(["git", "-C", str(root), "rev-parse", "HEAD"]).get("out"),
                "branch": run(["git", "-C", str(root), "rev-parse", "--abbrev-ref", "HEAD"]).get("out"),
                "dirty": run(["git", "-C", str(root), "status", "--porcelain"]).get("out", "") != ""},
        "env": {k: os.environ.get(k) for k in ("ROS_DISTRO", "RMW_IMPLEMENTATION", "ROS_DOMAIN_ID", "DISPLAY",
                                              "CUDA_VISIBLE_DEVICES", "OLLAMA_HOST")},
    }
    if shutil.which("nvidia-smi"):
        q = run(["nvidia-smi", "--query-gpu=name,memory.total,memory.used,driver_version",
                 "--format=csv,noheader"])
        env["gpu"] = {"query": q.get("out"), "error": q.get("err") or q.get("error")}
        env["gpu"]["cuda_version_line"] = next((ln for ln in run(["nvidia-smi"]).get("out", "").splitlines()
                                                if "CUDA Version" in ln), None)
    else:
        env["gpu"] = {"error": "nvidia-smi not found in this environment"}
    probe = ("import json,sys;d={'python':sys.version.split()[0]}\n"
             "for m in ('torch','ultralytics','cv2','numpy','rclpy','yaml'):\n"
             "  try:\n    mod=__import__(m);d[m]=getattr(mod,'__version__','present')\n"
             "  except Exception as e: d[m]='MISSING: '+repr(e)[:120]\n"
             "try:\n  import torch;d['cuda_available']=torch.cuda.is_available();"
             "d['cuda_device']=torch.cuda.get_device_name(0) if torch.cuda.is_available() else None;"
             "d['torch_cuda']=torch.version.cuda\nexcept Exception as e: d['cuda_error']=repr(e)[:200]\n"
             "print(json.dumps(d))")
    r = run([py, "-c", probe], timeout=60)
    try:
        env["python_env"] = json.loads(r.get("out", "").splitlines()[-1])
    except Exception:
        env["python_env"] = {"error": r}
    env["python_env"]["interpreter"] = py
    env["isaac_sim_version"] = run(["bash", "-c", "cat /isaac-sim/VERSION 2>/dev/null || ls /isaac-sim 2>/dev/null | head -3"]).get("out")
    env["ros2"] = run(["bash", "-c", "ls /opt/ros 2>/dev/null"]).get("out")
    out.mkdir(parents=True, exist_ok=True)
    (out / "environment.json").write_text(json.dumps(env, indent=1), encoding="utf-8")
    g = env["gpu"]
    pe = env["python_env"]
    print(f"[env] GPU: {g.get('query') or g.get('error')} | {g.get('cuda_version_line') or ''}".strip())
    print(f"[env] python {pe.get('python')} torch {pe.get('torch')} cuda_available={pe.get('cuda_available')} "
          f"device={pe.get('cuda_device')} ultralytics {pe.get('ultralytics')}")
    print(f"[env] git {env['git']['branch']} {str(env['git']['commit'])[:10]} dirty={env['git']['dirty']}")


if __name__ == "__main__":
    main()
