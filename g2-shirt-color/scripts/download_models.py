"""One-time model download with pinned SHA-256 hashes. Runtime never downloads.

Usage: python scripts/download_models.py [--all]
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = "https://github.com/ultralytics/assets/releases/download/v8.4.0/"
MODELS = {
    "yolov8n-pose.pt": "c6fa93dd1ee4a2c18c900a45c1d864a1c6f7aba75d84f91648a30b7fb641d212",
    "yolov8s-pose.pt": "234314cd8baf62616791aceb9ea6ad5c19f26cf6c0d8f3a1bfce1e23b186cfb3",
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true", help="also download yolov8s-pose.pt")
    ap.add_argument("--dir", default=str(ROOT / "models"))
    args = ap.parse_args()
    out = Path(args.dir)
    out.mkdir(parents=True, exist_ok=True)
    names = list(MODELS) if args.all else ["yolov8n-pose.pt"]
    bad = 0
    for name in names:
        path = out / name
        if not path.is_file():
            print(f"downloading {name} ...")
            urllib.request.urlretrieve(BASE + name, path)
        digest = sha256(path)
        if digest == MODELS[name]:
            print(f"OK   {name}  sha256={digest[:16]}...")
        else:
            print(f"FAIL {name}  sha256 mismatch: {digest} (expected {MODELS[name]})")
            bad += 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
