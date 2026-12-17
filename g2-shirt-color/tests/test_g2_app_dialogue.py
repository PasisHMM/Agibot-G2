"""Robot app (g2_app.py) with the Packman dialogue: image folder as camera, MOCK Llama (no robot, no Ollama)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "models" / "yolov8n-pose.pt"


@pytest.mark.skipif(not MODEL.is_file(), reason="needs models/yolov8n-pose.pt")
def test_g2_app_llama_dialogue_with_mock(tmp_path):
    lines = ["Hi, my name is Anna.", "How was your day?", "Who is Donald Trump?", "What color is my shirt?",
             "Hey, I'm Max.", "How's your day going?"]
    script = ("import subprocess, sys, time\n"
              f"p = subprocess.Popen({[sys.executable, 'g2_app.py', '--source', 'outputs/samples', '--mode', 'on_demand', '--port', '0', '--save-dir', str(tmp_path), '--dialogue', 'llama', '--llm-backend', 'mock']!r}, "
              "stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=sys.argv[1])\n"
              "time.sleep(10)\n"
              f"for l in {lines!r}:\n    p.stdin.write(l + '\\n'); p.stdin.flush()\n"
              "time.sleep(8); p.kill(); print(p.stdout.read())\n")
    out = subprocess.run([sys.executable, "-c", script, str(ROOT)], capture_output=True, text=True, timeout=90).stdout
    said = [l[len("ROBOT: "):] for l in out.splitlines() if l.startswith("ROBOT: ")]
    assert len(said) == len(lines), out
    recs = [json.loads(l) for l in (tmp_path / "results.jsonl").read_text().splitlines()]
    assert [r["user"] for r in recs] == lines
    assert [r["dialogue"]["intent"] for r in recs] == ["intro", "day", "general", "visual", "intro", "day"]
    assert recs[0]["sentence"].startswith("Hello, Anna, nice to meet you! My name is Packman!")
    assert recs[1]["sentence"].startswith(("It was nice, Anna", "Thank you for asking, Anna"))
    assert recs[4]["name"] == "Max" and "Max" in recs[5]["sentence"]
    assert (tmp_path / "conversations.jsonl").is_file()
