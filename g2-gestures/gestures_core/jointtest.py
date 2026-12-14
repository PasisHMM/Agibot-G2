"""Automated joint test: plan small conservative moves and analyze the measured response (pure Python).

The simulator side (gesture_app.py) moves ONE active joint at a time to its planned target, waits until it settles,
records all measured joint positions, returns to the initial pose, and hands the numbers to analyze_step().
"""
from __future__ import annotations

import csv
from pathlib import Path


def plan_joint_test(joints: list[str], limits: dict, init: dict, fraction: float = 0.25,
                    min_delta: float = 0.05) -> list[dict]:
    """One step per joint: a move of `fraction` x range, towards the inside of the range. Skips joints whose range
    is too small or unknown."""
    steps = []
    for n in joints:
        if n not in limits:
            steps.append({"joint": n, "skip": "no limits known"})
            continue
        lo, hi = limits[n]
        span = hi - lo
        if span < min_delta:
            steps.append({"joint": n, "skip": f"range {span:.3f} rad too small"})
            continue
        q0 = min(max(init.get(n, 0.0), lo), hi)
        d = max(fraction * span, min_delta)
        target = q0 + d if q0 + d <= hi else q0 - d
        target = min(max(target, lo), hi)
        steps.append({"joint": n, "start": q0, "target": round(target, 5), "commanded_delta": round(target - q0, 5)})
    return steps


def analyze_step(joint: str, before: dict, after: dict, commanded_delta: float, coupling: dict | None = None,
                 response_min: float = 0.5, move_tol: float = 0.03) -> dict:
    """before/after: measured positions of ALL joints (rad). coupling: {passive: (source, multiplier)}.
    responded = moved at least response_min x commanded; unexpected = another joint moved > move_tol rad without
    being coupled to this one; expected couplings are compared with multiplier x measured motion."""
    coupling = coupling or {}
    md = after.get(joint, 0.0) - before.get(joint, 0.0)
    ratio = md / commanded_delta if commanded_delta else 0.0
    res = {"joint": joint, "commanded_delta": commanded_delta, "measured_delta": round(md, 5),
           "ratio": round(ratio, 3), "responded": ratio >= response_min,
           "unexpected_motion": [], "coupled": []}
    for n in after:
        if n == joint:
            continue
        dn = after[n] - before.get(n, after[n])
        if n in coupling and coupling[n][0] == joint:
            exp = coupling[n][1] * md
            res["coupled"].append({"joint": n, "expected": round(exp, 4), "measured": round(dn, 4),
                                   "ok": abs(dn - exp) <= max(move_tol, 0.25 * abs(exp))})
        elif abs(dn) > move_tol:
            res["unexpected_motion"].append({"joint": n, "measured": round(dn, 4)})
    return res


def summarize(results: list[dict]) -> dict:
    tested = [r for r in results if "skip" not in r and "error" not in r]
    return {"tested": len(tested),
            "responded": [r["joint"] for r in tested if r["responded"]],
            "not_responding": [r["joint"] for r in tested if not r["responded"]],
            "unexpected_coupling": {r["joint"]: r["unexpected_motion"] for r in tested if r["unexpected_motion"]},
            "coupling_mismatch": {r["joint"]: [c for c in r["coupled"] if not c["ok"]]
                                  for r in tested if any(not c["ok"] for c in r["coupled"])},
            "skipped_or_failed": [{"joint": r["joint"], "why": r.get("skip") or r.get("error")}
                                  for r in results if "skip" in r or "error" in r]}


def write_csv(results: list[dict], path: str | Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["joint", "commanded_delta", "measured_delta", "ratio", "responded", "unexpected_motion",
                    "coupled", "skip_or_error"])
        for r in results:
            w.writerow([r["joint"], r.get("commanded_delta"), r.get("measured_delta"), r.get("ratio"),
                        r.get("responded"), r.get("unexpected_motion"), r.get("coupled"),
                        r.get("skip") or r.get("error") or ""])
