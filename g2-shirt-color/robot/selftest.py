"""Quick self-test after install: model loads offline, device, timing on an empty 640x400 frame
and on Ultralytics' bundled bus.jpg (if present)."""
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import cv2  # noqa: E402
import numpy as np  # noqa: E402

from g2_shirt_color import ShirtColorYOLO  # noqa: E402

sc = ShirtColorYOLO()
import torch  # noqa: E402

dev = f"cuda ({torch.cuda.get_device_name(0)})" if torch.cuda.is_available() else "cpu"
blank = np.zeros((400, 640, 3), np.uint8)
sc(blank)
t = [sc(blank)["timings_ms"]["total"] for _ in range(5)]
print(f"self-test: device={dev}, imgsz={sc.cfg['model']['imgsz']}, empty frame median {statistics.median(t):.1f} ms")
import ultralytics  # noqa: E402

bus = Path(ultralytics.__file__).parent / "assets" / "bus.jpg"
if bus.exists():
    img = cv2.resize(cv2.imread(str(bus)), (640, 400))
    r = sc(img)
    t = [sc(img)["timings_ms"] for _ in range(5)]
    print(f"self-test: bus.jpg -> {len(r['persons'])} persons, sentence: {r['sentence']}")
    print("timings ms (median): " + ", ".join(
        f"{k} {statistics.median(x[k] for x in t):.1f}" for k in t[0]))
print("self-test ok")
