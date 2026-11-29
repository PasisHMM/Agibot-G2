#!/usr/bin/env python3
"""Read-only G2 check. Installs nothing, changes no settings (except with --speech, see below).

Reports: board (NVIDIA Jetson vs Huixi R1 vs other), OS, Python, torch/CUDA/TensorRT/ONNX Runtime/
Ultralytics/OpenCV/NumPy (system python and, if found, the grasp demo venv), free disk and RAM,
agibot_gdk import, one head-camera frame (saved as JPEG), and the Interaction API signatures.

  python3 robot/check_robot.py                       # safe checks
  python3 robot/check_robot.py --grasp-venv ~/G2-robot-grasp-demo/.venv
  python3 robot/check_robot.py --speech              # ALSO: turns audio on, sets volume 70 and speaks once

Run after:  source ~/app/env.sh && source ~/app/gdk/scripts/env.sh
Writes robot_check.md and robot_check.json next to this script (or --out DIR).
Uses only the Python standard library at top level.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

PROBE = r"""
import json, sys
out = {"python": sys.version.split()[0], "executable": sys.executable}
def ver(m):
    try:
        mod = __import__(m)
        return getattr(mod, "__version__", "installed")
    except Exception as e:
        return "missing (" + type(e).__name__ + ")"
for m in ["numpy", "cv2", "torch", "torchvision", "ultralytics", "onnxruntime", "tensorrt", "yaml", "lap", "flask"]:
    out[m] = ver(m)
try:
    import torch
    out["cuda_available"] = torch.cuda.is_available()
    out["cuda_version"] = torch.version.cuda
    if torch.cuda.is_available():
        out["cuda_device"] = torch.cuda.get_device_name(0)
except Exception as e:
    out["cuda_available"] = "n/a"
try:
    import onnxruntime as ort
    out["onnxruntime_providers"] = ort.get_available_providers()
except Exception:
    pass
print(json.dumps(out))
"""


def sh(cmd: str, timeout: int = 10) -> str:
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
        return (r.stdout + r.stderr).strip()
    except Exception as e:
        return f"error: {e}"


def read(path: str) -> str:
    try:
        return Path(path).read_text(errors="replace").replace("\x00", "").strip()
    except OSError:
        return ""


def board() -> dict:
    info = {
        "machine": platform.machine(),
        "device_tree_model": read("/proc/device-tree/model"),
        "nv_tegra_release": read("/etc/nv_tegra_release").splitlines()[0] if read("/etc/nv_tegra_release") else "",
        "jetpack (nvidia-l4t-core)": sh("dpkg-query -W -f='${Version}' nvidia-l4t-core 2>/dev/null"),
        "nvidia_smi": sh("nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader 2>/dev/null"),
        "tegrastats": bool(shutil.which("tegrastats")),
        "cpu": sh("lscpu | grep -E 'Model name|^CPU\\(s\\)' | tr -s ' '"),
        "npu_devices": sh("ls /dev 2>/dev/null | grep -iE 'npu|rknpu|mlu|apu|huixi|hx' | head"),
    }
    text = " ".join(str(v) for v in info.values()).lower()
    if "thor" in text:
        guess = "NVIDIA Jetson Thor (Premium board, e.g. T5000)"
    elif info["nv_tegra_release"] or "jetson" in text or "orin" in text or info["tegrastats"]:
        guess = "NVIDIA Jetson (Premium board)"
    elif info["npu_devices"] or "huixi" in text:
        guess = "possibly Huixi R1 (Basic board) - NPU device found"
    else:
        guess = "unknown (no NVIDIA Jetson markers found -> likely Basic board / Huixi R1)"
    info["guess"] = guess
    return info


def system() -> dict:
    st = os.statvfs(str(Path.home()))
    mem = {l.split(":")[0]: l.split(":")[1].strip() for l in read("/proc/meminfo").splitlines() if ":" in l}
    return {
        "os": (sh(". /etc/os-release && echo $PRETTY_NAME")),
        "kernel": platform.release(),
        "user": os.environ.get("USER", ""),
        "home_free_gb": round(st.f_bavail * st.f_frsize / 1e9, 1),
        "ram_total": mem.get("MemTotal", ""),
        "ram_available": mem.get("MemAvailable", ""),
        "systemd_user": sh("systemctl --user is-system-running 2>&1 | head -1"),
        "linger": sh("loginctl show-user $USER -p Linger 2>/dev/null"),
        "port_5001_in_use": sh("ss -ltn 2>/dev/null | grep -c ':5001 '"),
        "port_5000_in_use (grasp demo panel)": sh("ss -ltn 2>/dev/null | grep -c ':5000 '"),
        "internet": sh("timeout 4 python3 -c \"import socket;socket.create_connection(('1.1.1.1',53),3);print('yes')\" 2>/dev/null || echo no"),
    }


def probe(python: str) -> dict:
    try:
        r = subprocess.run([python, "-c", PROBE], capture_output=True, text=True, timeout=180)
        return json.loads(r.stdout.strip().splitlines()[-1])
    except Exception as e:
        return {"error": repr(e), "stderr": locals().get("r").stderr[-500:] if locals().get("r") else ""}


def gdk_checks(out_dir: Path, speech: bool) -> dict:
    res: dict = {}
    try:
        import agibot_gdk as gdk
    except Exception as e:
        return {"import": f"FAILED: {e!r} (did you source ~/app/env.sh and ~/app/gdk/scripts/env.sh?)"}
    res["import"] = f"ok ({getattr(gdk, '__file__', '')})"
    res["version"] = getattr(gdk, "__version__", "unknown")
    try:
        r = gdk.gdk_init()
        res["gdk_init"] = str(r)
        if r != gdk.GDKRes.kSuccess:
            return res
    except Exception as e:
        res["gdk_init"] = f"FAILED: {e!r}"
        return res
    try:
        cam = gdk.Camera()
        time.sleep(2)
        for name in ("kHeadColor", "kHeadDepth"):
            t0 = time.perf_counter()
            try:
                img = cam.get_latest_image(getattr(gdk.CameraType, name), 1000.0)
                ms = (time.perf_counter() - t0) * 1000
                data = bytes(img.data)
                res[name] = {"width": img.width, "height": img.height, "encoding": str(img.encoding),
                             "bytes": len(data), "jpeg": data[:2] == b"\xff\xd8", "get_ms": round(ms, 1)}
                if name == "kHeadColor":
                    (out_dir / "head_color_test.jpg").write_bytes(data) if data[:2] == b"\xff\xd8" else None
                for attr in ("get_image_fps", "get_image_shape"):
                    try:
                        res[name][attr] = str(getattr(cam, attr)(getattr(gdk.CameraType, name)))
                    except Exception as e:
                        res[name][attr] = f"error {e!r}"
            except Exception as e:
                res[name] = f"FAILED: {e!r}"
        cam.close_camera()
    except Exception as e:
        res["camera"] = f"FAILED: {e!r}"
    try:
        it = gdk.Interaction()
        time.sleep(1)
        res["interaction_methods"] = [m for m in dir(it) if not m.startswith("_")]
        res["interaction_doc"] = {m: (getattr(getattr(it, m), "__doc__", "") or "").strip()[:400]
                                  for m in ("get_asr_text", "register_callback", "set_call_mode",
                                            "play_tts", "get_func_status", "set_wakeup_switch")
                                  if hasattr(it, m)}
        try:
            res["func_status"] = str(it.get_func_status())
        except Exception as e:
            res["func_status"] = f"error {e!r}"
        if speech:
            steps = {}
            for label, call in [("set_audio_switch(True)", lambda: it.set_audio_switch(True)),
                                ("set_volume(70)", lambda: it.set_volume(70)),
                                ("set_language(English)", lambda: it.set_language(gdk.Language.kLanguageEnglish)),
                                ("play_tts", lambda: it.play_tts("Hello! This is the shirt color speech test."))]:
                try:
                    steps[label] = str(call())
                except Exception as e:
                    steps[label] = f"FAILED: {e!r}"
            time.sleep(5)
            try:
                steps["func_status_after"] = str(it.get_func_status())
            except Exception as e:
                steps["func_status_after"] = f"error {e!r}"
            res["speech_test"] = steps
            res["speech_note"] = "Did you HEAR the sentence? Write yes/no into the report."
    except Exception as e:
        res["interaction"] = f"FAILED: {e!r}"
    try:
        gdk.gdk_release()
    except Exception:
        pass
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--grasp-venv", default="", help="path to the grasp demo .venv (read only)")
    ap.add_argument("--speech", action="store_true", help="also test speech output (changes volume/audio switch)")
    ap.add_argument("--no-gdk", action="store_true")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    report = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "board": board(), "system": system(),
              "system_python": probe(sys.executable)}
    candidates = [args.grasp_venv] if args.grasp_venv else [
        str(p) for p in Path.home().glob("*/.venv") if "grasp" in str(p).lower()]
    for v in candidates:
        py = Path(v).expanduser() / "bin" / "python3"
        if py.exists():
            report[f"venv {v}"] = probe(str(py))
    if not args.no_gdk:
        report["gdk"] = gdk_checks(out, args.speech)

    (out / "robot_check.json").write_text(json.dumps(report, indent=2))
    lines = [f"# G2 robot check ({report['time']})", ""]
    for sec, val in report.items():
        if isinstance(val, dict):
            lines += [f"## {sec}", "", "| key | value |", "|---|---|"]
            lines += [f"| {k} | {str(v).replace('|', '/')[:300]} |" for k, v in val.items()]
            lines.append("")
    (out / "robot_check.md").write_text("\n".join(lines))
    print("\n".join(lines))
    print(f"\nwritten: {out / 'robot_check.md'} and robot_check.json")


if __name__ == "__main__":
    main()
