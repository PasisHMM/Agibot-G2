#!/usr/bin/env python3
"""Pack everything the robot needs into one archive (run on the PC, any OS):

    python robot/make_bundle.py            -> outputs/g2-shirt-color-robot.tar.gz

Contents: code, configs, models (*.pt), robot/ (incl. robot/wheelhouse if present).
Not included: .venv, outputs, data (photos), tests.
Copy to the robot:  scp outputs/g2-shirt-color-robot.tar.gz agi@10.42.1.101:~/
On the robot:       tar xzf g2-shirt-color-robot.tar.gz        (creates ~/g2-shirt-color)
"""
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INCLUDE = ["g2_shirt_color", "configs", "models", "robot", "g2_app.py", "g2_adapter.py", "webview.py",
           "run_images.py", "eval_accuracy.py", "README.md", "requirements.txt"]
SKIP = {"__pycache__", "robot_check.json", "robot_check.md", "python.conf", "robot.env",
        "head_color_test.jpg"}


def filt(ti: tarfile.TarInfo):
    name = Path(ti.name).name
    if name in SKIP or name.endswith((".pyc", ".engine", ".onnx")):
        return None
    if name.endswith((".sh", ".py")):
        ti.mode = 0o755
    return ti


def main() -> None:
    out = ROOT / "outputs" / "g2-shirt-color-robot.tar.gz"
    out.parent.mkdir(exist_ok=True)
    with tarfile.open(out, "w:gz") as tar:
        for item in INCLUDE:
            p = ROOT / item
            if p.exists():
                tar.add(p, arcname=f"g2-shirt-color/{item}", filter=filt)
    print(f"{out}  ({out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
