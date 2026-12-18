"""Compare color settings on labelled lab pictures (same target person, offline, no robot)."""
import glob, json, sys
import cv2, numpy as np
sys.path.insert(0, "/root/g2_code/Agibot-G2/g2-shirt-color")
from g2_shirt_color import ShirtColorYOLO, load_config

APP = "/root/g2_code/Agibot-G2/g2-shirt-color/outputs/app"
REAL = {"20261218_145159": "light brown", "20261218_145319": "red", "20261218_145356": "dark red",
        "20261218_145434": "dark red", "20261218_145508": "gray"}
rec = {}
for l in open(APP + "/results.jsonl"):
    d = json.loads(l); k = d["time"].replace("-", "").replace(" ", "_").replace(":", "")
    if k in REAL: rec[k] = d["persons"][d["target"] - 1]["box"]
items = [(k, cv2.imread(f"{APP}/{k}_raw.png"), None, REAL[k], rec[k]) for k in REAL]
for f in sorted(glob.glob("/root/calib/d150_0*.png"))[::4]:            # this spot: 5 of the 20 frames
    items.append((f.split("/")[-1][:-4], cv2.imread(f), np.load(f[:-4] + ".npy"), "gray", [249, 47, 387, 335]))

def iou(a, b):
    x0, y0, x1, y1 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    i = max(0, x1 - x0) * max(0, y1 - y0)
    return i / ((a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1]) - i)

def base(c): return c.split()[-1] if c else c
VARIANTS = {
    "default (now)":            {},
    "face exposure":            {"filters": {"exposure_ref": "face"}},
    "no white balance":         {"filters": {"white_balance": False}},
    "exposure target 120":      {"filters": {"exposure_target_v": 120}},
    "exposure target 160":      {"filters": {"exposure_target_v": 160}},
    "exposure target 180":      {"filters": {"exposure_target_v": 180}},
    "face + target 160":        {"filters": {"exposure_ref": "face", "exposure_target_v": 160}},
}
for name, over in VARIANTS.items():
    sc = ShirtColorYOLO(load_config("/root/g2_code/Agibot-G2/g2-shirt-color/configs/default.yaml", over))
    ok_base = ok_full = 0; out = []
    for k, im, dep, real, box in items:
        r = sc(im)
        ps = r.get("persons", [])
        p = max(ps, key=lambda q: iou(q["box"], box)) if ps else None
        got = None if p is None else p.get("upper_color")
        ok_base += base(got) == base(real); ok_full += got == real
        out.append(f"{k[-6:]}:{got}({p and p.get('exposure_gain')})")
    print(f"{name:22s} base {ok_base}/{len(items)}  exact {ok_full}/{len(items)} | " + "  ".join(out), flush=True)
