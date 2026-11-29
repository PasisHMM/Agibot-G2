"""Folder of images -> annotated images + results.json + results.csv.

Usage: python run_images.py INPUT_DIR [--out outputs/images] [--config configs/default.yaml]
       [--imgsz 640] [--name Anna]
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import cv2

from g2_shirt_color import ShirtColorYOLO, compact, load_config
from g2_shirt_color.annotate import draw

EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("--out", default="outputs/images")
    ap.add_argument("--config")
    ap.add_argument("--imgsz", type=int)
    ap.add_argument("--model")
    ap.add_argument("--name", help="name to use in the sentence")
    args = ap.parse_args()

    over = {"model": {}}
    if args.imgsz:
        over["model"]["imgsz"] = args.imgsz
    if args.model:
        over["model"]["path"] = args.model
    cfg = load_config(args.config, over)
    sc = ShirtColorYOLO(cfg)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    files = sorted(p for p in Path(args.input).iterdir() if p.suffix.lower() in EXTS)
    all_results, rows = {}, []
    for i, f in enumerate(files):
        img = cv2.imread(str(f))
        if img is None:
            print(f"skip unreadable {f.name}")
            continue
        r = sc(img, name=args.name)
        if i == 0:  # first call includes CUDA warm-up; run again for honest timings
            r = sc(img, name=args.name)
        cv2.imwrite(str(out / f"{f.stem}_annotated.jpg"), draw(img, r, cfg["detection"]["kpt_conf"]))
        all_results[f.name] = compact(r)
        for p in r["persons"]:
            rows.append({
                "file": f.name, "person": p["person"], "target": p["person"] == r["target"],
                "status": p["status"], "reason": p["reason"], "upper_color": p.get("upper_color"),
                "share": p.get("share"), "second_color": p.get("second_color"),
                "mean_rgb": p.get("mean_rgb"), "box_conf": p["conf"], "facing": p["facing"],
                "torso_method": p["torso_method"], **{f"{k}_ms": v for k, v in r["timings_ms"].items()},
            })
        t = r["timings_ms"]
        print(f"{f.name}: {len(r['persons'])} person(s), {t['total']:.0f} ms  ->  {r['sentence']}")

    (out / "results.json").write_text(json.dumps(all_results, indent=2), encoding="utf-8")
    if rows:
        with open(out / "results.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    print(f"wrote {len(files)} annotated image(s), results.json, results.csv to {out}")


if __name__ == "__main__":
    main()
