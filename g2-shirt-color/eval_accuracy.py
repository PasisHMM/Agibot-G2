"""Accuracy test on labeled photos.

data/eval/labels.csv columns: filename,upper_color,lighting,notes
(upper_color = base name with optional dark/light prefix; label = person closest to the camera)

Usage: python eval_accuracy.py [--data data/eval] [--out outputs/eval] [--config ...] [--imgsz 640]
Writes eval_report.md, eval_results.json and annotated images to --out.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

import cv2

from g2_shirt_color import PATTERN, ShirtColorYOLO, load_config, target_person
from g2_shirt_color.annotate import draw
from g2_shirt_color.color import NAMES


def split(label: str) -> tuple[str, str]:
    """'dark blue' -> ('dark', 'blue'); 'multicolor / pattern' -> ('', 'pattern')."""
    label = (label or "").strip().lower()
    if label in ("pattern", "multicolor", PATTERN):
        return "", "pattern"
    parts = label.split()
    if len(parts) == 2 and parts[0] in ("dark", "light"):
        return parts[0], parts[1]
    return "", label


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/eval")
    ap.add_argument("--out", default="outputs/eval")
    ap.add_argument("--config")
    ap.add_argument("--imgsz", type=int)
    ap.add_argument("--model")
    args = ap.parse_args()

    over = {"model": {}}
    if args.imgsz:
        over["model"]["imgsz"] = args.imgsz
    if args.model:
        over["model"]["path"] = args.model
    cfg = load_config(args.config, over)
    sc = ShirtColorYOLO(cfg)
    data, out = Path(args.data), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    with open(data / "labels.csv", newline="", encoding="utf-8-sig") as fh:
        labels = list(csv.DictReader(fh))
    for bad in [r for r in labels if split(r["upper_color"])[1] not in NAMES + ["pattern"]]:
        print(f"warning: unknown label {bad['upper_color']!r} in {bad['filename']}")

    rows, warm = [], False
    for lab in labels:
        img = cv2.imread(str(data / lab["filename"]))
        if img is None:
            print(f"missing {lab['filename']}")
            continue
        if not warm:
            sc(img)
            warm = True
        r = sc(img)
        p = target_person(r)
        pred = p["upper_color"] if p else "no person"
        tp, tb = split(lab["upper_color"])
        pp, pb = split(pred) if p else ("", "none")
        if p and p.get("pattern"):
            pb = "pattern"
        rows.append({
            "file": lab["filename"], "lighting": lab.get("lighting", ""), "label": lab["upper_color"],
            "pred": pred, "share": p.get("share") if p else None, "second": p.get("second_color") if p else None,
            "base_ok": tb == pb, "full_ok": tb == pb and tp == pp,
            "timings_ms": r["timings_ms"], "persons": len(r["persons"]),
        })
        cv2.imwrite(str(out / f"{Path(lab['filename']).stem}_annotated.jpg"), draw(img, r))
        mark = "OK " if rows[-1]["base_ok"] else "ERR"
        print(f"{mark} {lab['filename']}: label={lab['upper_color']!r} pred={pred!r}")

    n = len(rows)
    if not n:
        print("no images evaluated")
        return
    base_acc = sum(r["base_ok"] for r in rows) / n
    full_acc = sum(r["full_ok"] for r in rows) / n
    confusion = Counter((split(r["label"])[1], "pattern" if r["pred"] == PATTERN else split(r["pred"])[1])
                        for r in rows)
    per_color = defaultdict(lambda: [0, 0])
    per_light = defaultdict(lambda: [0, 0])
    for r in rows:
        per_color[split(r["label"])[1]][0] += r["base_ok"]
        per_color[split(r["label"])[1]][1] += 1
        per_light[r["lighting"] or "-"][0] += r["base_ok"]
        per_light[r["lighting"] or "-"][1] += 1
    stages = {k: [r["timings_ms"][k] for r in rows] for k in rows[0]["timings_ms"]}

    md = [f"# Accuracy test ({n} images)", "",
          f"- model: `{cfg['model']['path']}`, imgsz {cfg['model']['imgsz']}",
          f"- base-color accuracy: **{base_acc:.1%}** ({sum(r['base_ok'] for r in rows)}/{n})",
          f"- full label accuracy (with dark/light): **{full_acc:.1%}**", "",
          "## Per color", "", "| label | correct | total |", "|---|---|---|"]
    md += [f"| {c} | {a} | {t} |" for c, (a, t) in sorted(per_color.items())]
    md += ["", "## Per lighting", "", "| lighting | correct | total |", "|---|---|---|"]
    md += [f"| {c} | {a} | {t} |" for c, (a, t) in sorted(per_light.items())]
    md += ["", "## Errors (label -> prediction)", "", "| label | prediction | count |", "|---|---|---|"]
    md += [f"| {a} | {b} | {c} |" for (a, b), c in confusion.most_common() if a != b]
    md += ["", "## Timings (ms, after warm-up)", "", "| stage | median | max |", "|---|---|---|"]
    md += [f"| {k} | {statistics.median(v):.1f} | {max(v):.1f} |" for k, v in stages.items()]
    md += ["", "## Per image", "", "| file | lighting | label | prediction | share | ok |", "|---|---|---|---|---|---|"]
    md += [f"| {r['file']} | {r['lighting']} | {r['label']} | {r['pred']} | {r['share']} | "
           f"{'yes' if r['base_ok'] else 'NO'} |" for r in rows]
    (out / "eval_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (out / "eval_results.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(f"base accuracy {base_acc:.1%}, full {full_acc:.1%} -> {out / 'eval_report.md'}")


if __name__ == "__main__":
    main()
