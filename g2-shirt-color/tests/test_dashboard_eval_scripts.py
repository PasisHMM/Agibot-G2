"""Dashboard state/HTTP (no ROS), offline evaluation, script syntax and argument handling."""
import json
import os
import shutil
import subprocess
import sys
import threading
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import dashboard  # noqa: E402
import evaluate_sim  # noqa: E402


def test_dashboard_state_status_and_conversation():
    s = dashboard.DashboardState(stale_s=3.0)
    snap = s.snapshot(now=100.0)
    assert snap["status"] == {"camera": False, "yolo": False, "sim": False, "llm": None}
    s.set_frame(b"jpg"); s.set_perception({"visible_people": []})
    s.add_llm_response({"ok": True, "text": "I see a red shirt.", "latency_ms": 812.0})
    s.add_llm_response({"ok": False, "text": "fallback", "error": "LLMError: down"})
    snap = s.snapshot()
    assert snap["status"]["camera"] and snap["status"]["yolo"]
    assert [m["cls"] for m in snap["conversation"]] == ["r", "f", "e"]
    s.set_llm_status({"backend": {"ok": False, "backend": "ollama", "model": "m", "host": "h", "error": "x"}, "last": {}})
    assert s.snapshot()["status"]["llm"] is False and "NOT available" in s.snapshot()["llm_status_text"]


def test_dashboard_http_endpoints():
    s = dashboard.DashboardState()
    asked, cams = [], []
    srv = dashboard.make_server(s, "127.0.0.1", 0, asked.append, lambda c: (cams.append(c), {"mode": "manual"})[1])
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        assert b"Ask the robot" in urllib.request.urlopen(base + "/").read()
        post = lambda p, d: json.loads(urllib.request.urlopen(urllib.request.Request(base + p, json.dumps(d).encode(), method="POST")).read())
        assert post("/api/ask", {"text": "How many people can you see?"})["ok"]
        assert post("/api/camera", {"cmd": "left"})["mode"] == "manual"
        st = json.loads(urllib.request.urlopen(base + "/api/state").read())
        assert asked == ["How many people can you see?"] and cams == ["left"]
        assert st["conversation"][0]["who"] == "you" and st["camera"]["mode"] == "manual"
    finally:
        srv.shutdown()


def _write_run(tmp: Path):
    (tmp / "sim").mkdir()
    (tmp / "sim" / "ground_truth.json").write_text(json.dumps({"scene": "basic", "lighting": "default", "people": []}))
    cams = [{"time": 10.0, "moving": False, "yaw_deg": 0, "in_view_ground_truth": [
                {"person": 0, "label": "red", "bearing_deg": 0.0, "distance_m": 1.2}]},
            {"time": 20.0, "moving": True, "yaw_deg": 60, "in_view_ground_truth": []},
            {"time": 30.0, "moving": False, "yaw_deg": 120, "in_view_ground_truth": [
                {"person": 1, "label": "blue", "bearing_deg": -2.0, "distance_m": 1.7},
                {"person": 2, "label": "green", "bearing_deg": 30.0, "distance_m": 2.0}]}]
    (tmp / "sim" / "camera_state.jsonl").write_text("\n".join(json.dumps(c) for c in cams))
    p = lambda t, ppl: json.dumps({"timestamp": t, "visible_people": ppl, "fps": 9.0, "timings_ms": {"yolo": 20, "total": 30}})
    pp = lambda col, b: {"shirt_color": col, "bearing_deg": b, "status": "ok", "color_confidence": 0.9, "detection_confidence": 0.9}
    lines = [p(10.1, [pp("dark red", 1.0)]), p(20.0, [pp("blue", 0.0)]),   # second: camera moving -> skipped
             p(30.2, [pp("blue", -1.0), pp("unknown", 50.0)]), p(30.3, [pp("purple", -3.0)])]
    (tmp / "perception.jsonl").write_text("\n".join(lines))
    (tmp / "conversations.jsonl").write_text(json.dumps({"ok": True, "latency_ms": 900}))


def test_evaluate_sim_matching_and_metrics(tmp_path):
    _write_run(tmp_path)
    ev = evaluate_sim.evaluate(tmp_path)
    s = ev["summary"]
    assert s["frames_used"] == 3 and s["frames_skipped_camera_moving_or_no_state"] == 1
    assert s["counts"] == {"correct": 2, "wrong": 1}
    assert s["missed_detections_in_view"] == {"green": 2, "blue": 0} or s["missed_detections_in_view"]["green"] == 2
    assert s["confusion_matrix"]["rows_expected_cols_predicted"]["blue"]["purple"] == 1
    assert s["llm_latency_ms"]["mean"] == 900
    evaluate_sim.write(tmp_path, ev)
    assert (tmp_path / "evaluation_report.md").read_text().startswith("# Evaluation")
    assert (tmp_path / "confusion_matrix.csv").is_file()


def _bash():
    for cand in (r"C:\Program Files\Git\bin\bash.exe", shutil.which("bash")):
        if cand and os.path.isfile(cand) and "System32" not in cand:
            return cand
    return None


BASH = _bash()
SCRIPTS = sorted((ROOT / "sim").glob("*.sh")) + [ROOT / "lab_g2" / "g2_demo.sh"]


@pytest.mark.skipif(BASH is None, reason="bash not available")
@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: p.name)
def test_shell_syntax(script):
    r = subprocess.run([BASH, "-n", str(script)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


@pytest.mark.skipif(BASH is None, reason="bash not available")
def test_demo_full_arguments():
    run = lambda *a: subprocess.run([BASH, str(ROOT / "sim" / "demo_full.sh"), *a], capture_output=True, text=True, timeout=30)
    h = run("--help")
    assert h.returncode == 0 and "--scene" in h.stdout and "--no-llm" in h.stdout and "--camera-mode" in h.stdout
    assert run("--camera-mode", "orbit").returncode == 2
    assert run("--bogus").returncode == 2
    assert run("--record-every", "x").returncode == 2
    assert run("--pose", "dance").returncode == 2
    assert run("--scene").returncode == 2            # missing value: error, not an endless loop
    for opt in ("--pose", "--sim-only", "--camera-path", "--mount-offset", "--arm-angle"):
        assert opt in h.stdout
