#!/usr/bin/env python3
"""Why did a person get this color? Save torso ROI, mask, HSV distributions and votes per person.

    python scripts/color_diagnostics.py IMAGE_OR_FOLDER [--out outputs/color_diag] [--config ...]

Per image and person it writes <stem>_p<N>.png (crop with torso polygon | torso mask | pixels as used |
hue histogram of chromatic pixels | S and V histograms | label shares) and one diagnostics.json with
median HSV, Lab lightness/chroma/hue of the torso, white-balance gains, and the label under several
variants (no white balance, no trimming, no arm mask, no dark-chroma rule) to see which step decides.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import cv2
import numpy as np

from g2_shirt_color import ShirtColorYOLO, load_config
from g2_shirt_color.color import NAMES, apply_gains, classify_pixels, exposure_gain, label_pixels, wb_gains
from g2_shirt_color.torso import arm_mask, polygon_mask, torso_polygon

EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
SWATCH = {"black": (20, 20, 20), "gray": (128, 128, 128), "white": (245, 245, 245), "red": (40, 40, 220),
          "orange": (0, 140, 255), "yellow": (0, 220, 240), "green": (40, 180, 40), "cyan": (210, 200, 60),
          "blue": (200, 70, 20), "purple": (150, 40, 130), "pink": (180, 120, 250), "brown": (30, 60, 120),
          "beige": (150, 190, 215)}


def torso_pixels(frame, det, cfg, gains, exclude_arms=True):
    k = np.asarray(det["kpts"], np.float32)
    h, w = frame.shape[:2]
    t = torso_polygon(k, det["box"], cfg["torso"], cfg["detection"]["kpt_conf"], (h, w))
    if t.polygon is None:
        return None, None, None, t
    x0, y0 = np.floor(t.polygon.min(axis=0)).astype(int)
    x1, y1 = np.ceil(t.polygon.max(axis=0)).astype(int) + 1
    mask = polygon_mask(t.polygon - (x0, y0), (y1 - y0, x1 - x0))
    if exclude_arms and cfg["torso"].get("exclude_arms"):
        arms = arm_mask(k, mask.shape, cfg["detection"]["kpt_conf"], cfg["torso"].get("arm_width_ratio", 0.22),
                        (x0, y0), t.polygon)
        if arms is not None:
            kept = (mask > 0) & (arms == 0)
            if kept.sum() >= max(cfg["filters"]["min_pixels"], 0.3 * (mask > 0).sum()):
                mask = np.where(kept, 255, 0).astype(np.uint8)
    crop = frame[y0:y1, x0:x1]
    return apply_gains(crop[mask > 0], gains), crop, mask, t


def lab_stats(px_bgr):
    lab = cv2.cvtColor(px_bgr.reshape(-1, 1, 3), cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32)
    L, a, b = lab[:, 0] * 100 / 255, lab[:, 1] - 128, lab[:, 2] - 128
    ma, mb = float(np.median(a)), float(np.median(b))
    return {"L_median": round(float(np.median(L)), 1), "a_median": round(ma, 1), "b_median": round(mb, 1),
            "chroma_of_medians": round(float(np.hypot(ma, mb)), 1),
            "hue_deg_of_medians": round(float(np.degrees(np.arctan2(mb, ma)) % 360), 1)}


def hist_img(values, bins, rng, w=240, h=90, color=(200, 200, 200), title=""):
    img = np.full((h, w, 3), 30, np.uint8)
    if len(values):
        hist, _ = np.histogram(values, bins=bins, range=rng)
        hist = hist / max(hist.max(), 1)
        bw = w / bins
        for i, v in enumerate(hist):
            cv2.rectangle(img, (int(i * bw), h - 14), (int((i + 1) * bw) - 1, h - 14 - int(v * (h - 28))), color, -1)
    cv2.putText(img, title, (4, 12), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (255, 255, 255), 1, cv2.LINE_AA)
    return img


def panel(crop, mask, px, col, poly, x0y0):
    H = 180
    c = crop.copy()
    cv2.polylines(c, [np.round(poly - x0y0).astype(np.int32)], True, (0, 255, 255), 1)
    s = H / max(c.shape[0], 1)
    c = cv2.resize(c, (max(1, int(c.shape[1] * s)), H))
    m = cv2.resize(cv2.cvtColor(mask, cv2.COLOR_GRAY2BGR), (c.shape[1], H), interpolation=cv2.INTER_NEAREST)
    side = int(np.ceil(np.sqrt(len(px))))
    tile = np.zeros((side * side, 3), np.uint8)
    tile[:len(px)] = px
    tile = cv2.resize(tile.reshape(side, side, 3), (H, H), interpolation=cv2.INTER_NEAREST)
    lab, hsv = label_pixels(px, load_config()["color"])
    chrom = np.isin(lab, [NAMES.index(n) for n in ("red", "orange", "yellow", "green", "cyan", "blue", "purple", "pink", "brown", "beige")])
    hh = hist_img(hsv[chrom, 0] * 2.0, 36, (0, 360), title=f"hue of chromatic px ({chrom.mean() * 100:.0f}%)")
    sh = hist_img(hsv[:, 1], 32, (0, 256), color=(120, 200, 255), title="S (0-255)")
    vh = hist_img(hsv[:, 2], 32, (0, 256), color=(255, 255, 255), title="V (0-255)")
    bars = np.full((H - 2 * 90 + 90, 240, 3), 30, np.uint8)
    y = 14
    for name, share in list(col["shares"].items())[:5]:
        cv2.rectangle(bars, (60, y - 9), (60 + int(share * 170), y), SWATCH.get(name, (200, 200, 200)), -1)
        cv2.putText(bars, f"{name}", (2, y), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (255, 255, 255), 1, cv2.LINE_AA)
        y += 16
    right = np.vstack([hh, sh, vh])[:H]
    right2 = np.vstack([bars, np.full((max(0, H - bars.shape[0]), 240, 3), 30, np.uint8)])[:H]
    out = np.hstack([c, m, tile, right, right2])
    cv2.putText(out, f"{col['upper_color']}  conf {col['color_confidence']}", (4, H - 6),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1, cv2.LINE_AA)
    return out


def variant(px_wb, px_raw, cfg, **over):
    c = dict(cfg["color"], **{k: v for k, v in over.items() if k in cfg["color"]})
    px = px_raw if over.get("no_wb") else px_wb
    r = classify_pixels(px, c, cfg["filters"]["min_pixels"])
    return None if r is None else f"{r['upper_color']} ({r['color_confidence']})"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input")
    ap.add_argument("--out", default="outputs/color_diag")
    ap.add_argument("--config")
    a = ap.parse_args()
    cfg = load_config(a.config)
    sc = ShirtColorYOLO(cfg)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    src = Path(a.input)
    files = [src] if src.is_file() else sorted(p for p in src.iterdir() if p.suffix.lower() in EXTS)
    report = {}
    for f in files:
        img = cv2.imread(str(f))
        if img is None:
            continue
        dets = sc.detect(img)
        h, w = img.shape[:2]
        bg = np.full((h, w), 255, np.uint8)
        for d in dets:
            x1, y1, x2, y2 = (int(round(v)) for v in d["box"])
            bg[max(0, y1):y2, max(0, x1):x2] = 0
        gains = wb_gains(img, cfg["filters"]["wb_max_gain"], bg if bg[::4, ::4].mean() > 255 * 0.05 else None) \
            if cfg["filters"]["white_balance"] and dets else None
        wb_only = gains
        eg = exposure_gain(img, cfg["filters"].get("exposure_target_v", 140), cfg["filters"].get("exposure_max_gain", 4.0)) \
            if cfg["filters"].get("exposure_norm") and dets else 1.0
        if eg > 1.0:
            gains = (np.ones(3) if gains is None else np.asarray(gains)) * eg
        res = sc.analyze_detections(img, dets)
        rows = []
        for n, (d, p) in enumerate(zip(sorted(dets, key=lambda q: -(q["box"][2] - q["box"][0]) * (q["box"][3] - q["box"][1])),
                                       res["persons"]), start=1):
            px, crop, mask, t = torso_pixels(img, d, cfg, gains)
            if px is None:
                rows.append({"person": n, "status": t.reason})
                continue
            px_raw, _, _, _ = torso_pixels(img, d, cfg, None)
            px_noarm, _, _, _ = torso_pixels(img, d, cfg, gains, exclude_arms=False)
            px_noexp, _, _, _ = torso_pixels(img, d, cfg, wb_only)
            col = classify_pixels(px, cfg["color"], cfg["filters"]["min_pixels"])
            _, hsv = label_pixels(px, cfg["color"])
            x0y0 = np.floor(t.polygon.min(axis=0)).astype(int)
            cv2.imwrite(str(out / f"{f.stem}_p{n}.png"), panel(crop, mask, px, col, t.polygon, x0y0))
            rows.append({
                "person": n, "target": p["person"] == res["target"], "pipeline_label": p.get("upper_color"),
                "n_pixels": int(len(px)), "exposure_gain": round(eg, 3), "wb_gains_bgr": None if gains is None else [round(float(g), 3) for g in gains],
                "median_hsv": [int(np.median(hsv[:, 0])) * 2, int(np.median(hsv[:, 1])), int(np.median(hsv[:, 2]))],
                "mean_bgr_raw": [int(v) for v in px_raw.mean(axis=0)], "lab_raw": lab_stats(px_raw), "lab_wb": lab_stats(px),
                "shares": col["shares"],
                "variants": {"as_configured": f"{col['upper_color']} ({col['color_confidence']})",
                             "no_white_balance_no_exposure": variant(px, px_raw, cfg, no_wb=True),
                             "no_exposure_norm": variant(px_noexp, px_noexp, cfg),
                             "no_trim": variant(px, px_raw, cfg, trim_v_percent=0),
                             "no_arm_mask": f"{classify_pixels(px_noarm, cfg['color'], cfg['filters']['min_pixels'])['upper_color']}",
                             "no_dark_chroma_rule": variant(px, px_raw, cfg, dark_chroma_min=1e9)},
            })
        report[f.name] = rows
        print(f.name, [(r.get("pipeline_label"), r.get("variants", {}).get("no_exposure_norm"), r.get("lab_raw")) for r in rows])
    (out / "diagnostics.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(f"wrote {out}/diagnostics.json and per-person panels")


if __name__ == "__main__":
    main()
