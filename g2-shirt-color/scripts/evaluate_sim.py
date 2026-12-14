#!/usr/bin/env python3
"""Evaluate a recorded Isaac Sim run against the scene ground truth (offline; no ROS / Isaac needed).

    python scripts/evaluate_sim.py outputs/full_demo_YYYYMMDD_HHMMSS [--bearing-tol 10]

Reads   <run>/perception.jsonl          perception records (schema 1.0) written by ros2_node.py
        <run>/sim/camera_state.jsonl    camera yaw + people in view (ground truth) written by the sim, 2 Hz
        <run>/sim/ground_truth.json     scene people (color, distance, angle)
        <run>/conversations.jsonl       optional, Llama latency
Writes  <run>/evaluation_summary.json, evaluation_rows.csv, confusion_matrix.csv, evaluation_report.md

Matching: a perception record is used only when the camera was NOT moving (nearest camera state within
--max-dt s). Each detected person is matched to the ground-truth person in view with the closest
horizontal bearing (within --bearing-tol deg). Ground truth is used here only, never as a model input.
"""
from __future__ import annotations

import argparse
import bisect
import csv
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path


def read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return out


def base_color(label: str | None) -> str:
    label = (label or "unknown").lower()
    if "pattern" in label or "multicolor" in label:
        return "pattern"
    parts = label.split()
    return parts[-1] if parts and parts[0] in ("dark", "light") else label


def match(people: list[dict], in_view: list[dict], tol: float) -> list[tuple[dict, dict]]:
    pairs = sorted(((abs((p.get("bearing_deg") or 0) - g["bearing_deg"]), i, j)
                    for i, p in enumerate(people) if p.get("bearing_deg") is not None
                    for j, g in enumerate(in_view)), key=lambda t: t[0])
    used_p, used_g, out = set(), set(), []
    for d, i, j in pairs:
        if d <= tol and i not in used_p and j not in used_g:
            used_p.add(i)
            used_g.add(j)
            out.append((people[i], in_view[j]))
    return out


def stats(vals: list[float]) -> dict | None:
    vals = [v for v in vals if v is not None]
    if not vals:
        return None
    vals = sorted(vals)
    return {"n": len(vals), "mean": round(statistics.mean(vals), 2), "median": round(statistics.median(vals), 2),
            "p95": round(vals[min(len(vals) - 1, int(0.95 * len(vals)))], 2)}


def evaluate(run: Path, tol: float = 10.0, max_dt: float = 0.6) -> dict:
    perc = read_jsonl(run / "perception.jsonl")
    cams = read_jsonl(run / "sim" / "camera_state.jsonl")
    gt_file = run / "sim" / "ground_truth.json"
    gt = json.loads(gt_file.read_text()) if gt_file.is_file() else {}
    convs = read_jsonl(run / "conversations.jsonl")
    cam_t = [c["time"] for c in cams]

    rows, frames_used, frames_skipped = [], 0, 0
    missed = Counter()
    for rec in perc:
        if rec.get("trigger"):
            continue
        i = bisect.bisect_left(cam_t, rec["timestamp"])
        near = [c for c in (cams[i - 1] if i > 0 else None, cams[i] if i < len(cams) else None) if c]
        cam = min(near, key=lambda c: abs(c["time"] - rec["timestamp"])) if near else None
        if cam is None or abs(cam["time"] - rec["timestamp"]) > max_dt or cam.get("moving"):
            frames_skipped += 1
            continue
        frames_used += 1
        in_view = cam.get("in_view_ground_truth", [])
        pairs = match(rec.get("visible_people", []), in_view, tol)
        matched_gt = {g["person"] for _, g in pairs}
        for g in in_view:
            if g["person"] not in matched_gt:
                missed[g.get("label")] += 1
        for p, g in pairs:
            pred = base_color(p.get("shirt_color"))
            exp = (g.get("label") or "").lower()
            rows.append({
                "time": rec["timestamp"], "person": g["person"], "expected": exp, "predicted": pred,
                "predicted_label": p.get("shirt_color"),
                "result": "unknown" if pred == "unknown" else ("correct" if pred == exp else "wrong"),
                "gt_distance_m": g.get("distance_m"), "measured_distance_m": p.get("distance_m"),
                "detection_confidence": p.get("detection_confidence"), "color_confidence": p.get("color_confidence"),
                "status": p.get("status"), "arm_pose": p.get("arm_pose"), "camera_yaw": cam.get("yaw_deg"),
                "lighting": gt.get("lighting"), "yolo_ms": (rec.get("timings_ms") or {}).get("yolo"),
                "total_ms": (rec.get("timings_ms") or {}).get("total"), "fps": rec.get("fps"),
            })

    n = len(rows)
    res = Counter(r["result"] for r in rows)
    decided = res["correct"] + res["wrong"]
    labels = sorted({r["expected"] for r in rows} | {r["predicted"] for r in rows})
    conf = {e: {p: 0 for p in labels} for e in labels}
    for r in rows:
        conf[r["expected"]][r["predicted"]] += 1
    per_color = {}
    for c in sorted({r["expected"] for r in rows}):
        rs = [r for r in rows if r["expected"] == c]
        cc = Counter(r["result"] for r in rs)
        per_color[c] = {"n": len(rs), "accuracy": round(cc["correct"] / len(rs), 3),
                        "unknown_rate": round(cc["unknown"] / len(rs), 3), "missed_detections": missed.get(c, 0)}
    per_dist = defaultdict(list)
    for r in rows:
        per_dist[f"{r['gt_distance_m']:.1f}" if r["gt_distance_m"] is not None else "?"].append(r)
    per_distance = {d: {"n": len(rs), "accuracy": round(sum(r["result"] == "correct" for r in rs) / len(rs), 3),
                        "unknown_rate": round(sum(r["result"] == "unknown" for r in rs) / len(rs), 3)}
                    for d, rs in sorted(per_dist.items())}
    llm_lat = [c.get("latency_ms") for c in convs if c.get("ok")]
    summary = {
        "run": str(run), "scene": gt.get("scene"), "lighting": gt.get("lighting"),
        "frames_used": frames_used, "frames_skipped_camera_moving_or_no_state": frames_skipped,
        "person_observations": n,
        "accuracy_all": round(res["correct"] / n, 3) if n else None,
        "accuracy_decided": round(res["correct"] / decided, 3) if decided else None,
        "unknown_rate": round(res["unknown"] / n, 3) if n else None,
        "counts": dict(res), "missed_detections_in_view": dict(missed),
        "per_color": per_color, "per_gt_distance_m": per_distance,
        "confusion_matrix": {"labels": labels, "rows_expected_cols_predicted": conf},
        "yolo_ms": stats([r["yolo_ms"] for r in rows]), "total_ms": stats([r["total_ms"] for r in rows]),
        "fps": stats([p.get("fps") for p in perc if p.get("fps")]),
        "arm_pose": dict(Counter(r["arm_pose"] for r in rows)),
        "llm_latency_ms": stats(llm_lat), "llm_questions": len(convs),
        "llm_failures": sum(1 for c in convs if not c.get("ok")),
        "note": "accuracy_all counts unknown as not correct; accuracy_decided excludes unknown",
    }
    return {"summary": summary, "rows": rows, "labels": labels, "conf": conf}


def write(run: Path, ev: dict) -> None:
    s = ev["summary"]
    (run / "evaluation_summary.json").write_text(json.dumps(s, indent=1), encoding="utf-8")
    if ev["rows"]:
        with open(run / "evaluation_rows.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(ev["rows"][0]))
            w.writeheader()
            w.writerows(ev["rows"])
    with open(run / "confusion_matrix.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["expected \\ predicted"] + ev["labels"])
        for e in ev["labels"]:
            w.writerow([e] + [ev["conf"][e][p] for p in ev["labels"]])
    lines = [f"# Evaluation {run.name}", "",
             f"Scene `{s['scene']}`, lighting `{s['lighting']}`. Frames used {s['frames_used']} "
             f"(skipped {s['frames_skipped_camera_moving_or_no_state']}), person observations {s['person_observations']}.", "",
             f"- accuracy (unknown = not correct): **{s['accuracy_all']}**",
             f"- accuracy of decided answers: **{s['accuracy_decided']}**",
             f"- unknown rate: {s['unknown_rate']}",
             f"- missed detections of people in view: {s['missed_detections_in_view']}",
             f"- YOLO ms: {s['yolo_ms']}; total ms: {s['total_ms']}; FPS: {s['fps']}",
             f"- arm pose seen by YOLO: {s['arm_pose']}",
             f"- Llama latency ms: {s['llm_latency_ms']} ({s['llm_questions']} questions, {s['llm_failures']} failures)", "",
             "| color | n | accuracy | unknown | missed |", "|---|---|---|---|---|"]
    lines += [f"| {c} | {v['n']} | {v['accuracy']} | {v['unknown_rate']} | {v['missed_detections']} |"
              for c, v in s["per_color"].items()]
    lines += ["", "| GT distance m | n | accuracy | unknown |", "|---|---|---|---|"]
    lines += [f"| {d} | {v['n']} | {v['accuracy']} | {v['unknown_rate']} |" for d, v in s["per_gt_distance_m"].items()]
    lines += ["", "Confusion matrix (rows expected, columns predicted):", "",
              "| | " + " | ".join(ev["labels"]) + " |", "|---" * (len(ev["labels"]) + 1) + "|"]
    lines += [f"| {e} | " + " | ".join(str(ev["conf"][e][p]) for p in ev["labels"]) + " |" for e in ev["labels"]]
    (run / "evaluation_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run")
    ap.add_argument("--bearing-tol", type=float, default=10.0)
    ap.add_argument("--max-dt", type=float, default=0.6)
    a = ap.parse_args()
    run = Path(a.run)
    ev = evaluate(run, a.bearing_tol, a.max_dt)
    write(run, ev)
    print(json.dumps({k: ev["summary"][k] for k in ("scene", "frames_used", "person_observations",
                                                     "accuracy_all", "accuracy_decided", "unknown_rate")}, indent=1))
    print(f"wrote {run}/evaluation_summary.json, evaluation_report.md, confusion_matrix.csv")


if __name__ == "__main__":
    main()
