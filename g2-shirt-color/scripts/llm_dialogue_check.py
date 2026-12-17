#!/usr/bin/env python3
"""REAL Llama check of Packman's dialogue (needs a running Ollama; no camera, no ROS, no Isaac Sim).

Simulated YOLO detections (blue shirt, then a suit) + the real model. Runs
  1. the priority lab scenario (multi-turn, names, presets, general knowledge, visual question),
  2. paraphrases that are NOT in the rules or in the router prompt (semantic recognition by Llama),
  3. general-knowledge questions (relevance keywords, no clothing words, at most two sentences).
Prints every turn and a PASS/FAIL table; writes outputs/llm_dialogue_check_<time>.json.
Automatic checks are heuristics: read the printed answers too (accuracy, neutrality).

    python3 scripts/llm_dialogue_check.py                       # configs/llm.yaml (lab PC: llama3.3:70b)
    python3 scripts/llm_dialogue_check.py --model llama3.2:3b --host http://127.0.0.1:11434
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from g2_shirt_color.intents import DAY_PRESETS, GREETING_PRESETS, SUIT_PRESET  # noqa: E402
from g2_shirt_color.llm import LlmAgent, load_llm_config, make_backend  # noqa: E402

CLOTHING = re.compile(r"\b(shirt|t-shirt|jacket|suit|outfit|clothes|wearing|blue|gray|grey|garment)\b", re.I)


def perception(color, garment):
    return {"schema_version": "1.0", "timestamp": time.time(), "source": "simulated", "visible_people": [{
        "track_id": 1, "person_index": 1, "status": "ok", "shirt_color": color, "color_confidence": 0.9,
        "detection_confidence": 0.95, "distance_m": 1.4, "relative_position": "center", "bearing_deg": 0.0,
        "selected_target": True, "facing_camera": True,
        "upper_garment": {"type": garment, "sleeves": "long", "open_front": False, "garment_color": color,
                          "inner_color": None}}]}


def sentences(t: str) -> int:
    return len([s for s in re.split(r"(?<=[.!?])\s+", t.strip()) if s])


def greetings(name, color, garment):
    return {g.format(name=name, color=color, garment=garment) for g in GREETING_PRESETS}


def days(name):
    return {w.format(name=name) if name else wo for w, wo in DAY_PRESETS}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--model")
    ap.add_argument("--host")
    args = ap.parse_args()
    over = {}
    if args.model or args.host:
        over["ollama"] = {k: v for k, v in (("model", args.model), ("host", args.host)) if v}
    cfg = load_llm_config(args.config, over)
    be = make_backend(cfg)
    h = be.health()
    print(f"backend: {h}")
    if not h.get("ok"):
        print("Ollama / model not available: nothing was tested.")
        return 2

    a = LlmAgent(be, cfg)
    rows, turns = [], []

    def check(label, ok, detail=""):
        rows.append({"check": label, "ok": bool(ok), "detail": detail})

    def say(q):
        r = a.ask(q)
        turns.append({"user": q, "robot": r["text"], "intent": r.get("intent"), "visitor": r.get("visitor_name"),
                      "ok": r["ok"], "latency_ms": r["latency_ms"], "error": r.get("error")})
        print(f"\nVISITOR: {q}\nPACKMAN ({r.get('intent')}, {r['latency_ms']:.0f} ms, name={r.get('visitor_name')}):"
              f" {r['text']}" + (f"   [error {r.get('error')}]" if not r["ok"] else ""))
        return r

    def general_ok(label, r, keywords):
        t = r["text"]
        check(f"{label}: general intent", r.get("intent") == "general", r.get("intent"))
        check(f"{label}: relevant ({'/'.join(keywords)})", any(k.lower() in t.lower() for k in keywords), t)
        check(f"{label}: no clothing words", not CLOTHING.search(t), t)
        check(f"{label}: at most 2 sentences", sentences(t) <= 2, f"{sentences(t)} sentences")

    # ---- 1. priority lab scenario
    print("=" * 30, "priority lab scenario")
    a.update_perception(perception("blue", "shirt"))
    check("Anna greeting preset", say("Hi, my name is Anna.")["text"] in greetings("Anna", "blue", "shirt"))
    check("day paraphrase with Anna", say("How has your day been?")["text"] in days("Anna"))
    a.update_perception(perception("blue", "shirt"))
    general_ok("Trump #1", say("Who is Donald Trump?"), ["president", "politician", "businessman"])
    a.update_perception(perception("blue", "shirt"))
    r = say("What color is my shirt?")
    check("shirt color question mentions blue", r.get("intent") == "visual" and "blue" in r["text"].lower(), r["text"])
    r = say("Tell me a joke.")
    check("joke: no clothing", r.get("intent") == "general" and not CLOTHING.search(r["text"]), r["text"])
    a.update_perception(perception("dark gray", "suit"))
    check("Max suit preset", say("Hey, I'm Max.")["text"] == SUIT_PRESET.format(name="Max"))
    check("day with Max", say("How was your day?")["text"] in days("Max"))
    a.update_perception(perception("dark gray", "suit"))
    r = say("Who is Donald Trump?")
    general_ok("Trump #2 (suit visible)", r, ["president", "politician", "businessman"])
    check("Trump #2: visitor still Max", r.get("visitor_name") == "Max", r.get("visitor_name"))
    check("day still Max", say("How's your day going?")["text"] in days("Max"))

    # ---- 2. unseen paraphrases (not in the rules, not in the router prompt): Llama must route them
    print("\n" + "=" * 30, "unseen paraphrases (Llama routing)")
    a.update_perception(perception("blue", "shirt"))
    unseen = [("People around here know me as Sophie.", "intro", "Sophie"),
              ("Everyone knows me as Jonas, by the way.", "intro", "Jonas"),
              ("Has today treated you well?", "day", None),
              ("Was today a good one for you?", "day", None),
              ("Is the thing I have on today nice?", "visual", None),
              ("Would you say my top is green or blue?", "visual", None),
              ("What's the tallest mountain on Earth?", "general", None),
              ("My brother is called Felix, do you like that name?", "general", None)]
    for q, want, name in unseen:
        r = say(q)
        check(f"unseen '{q}' -> {want}", r.get("intent") == want and (name is None or r.get("visitor_name") == name),
              f"got {r.get('intent')} / {r.get('visitor_name')}")

    # ---- 3. more general knowledge
    print("\n" + "=" * 30, "general knowledge")
    for q, kw in [("What is the capital of Germany?", ["Berlin"]),
                  ("What is artificial intelligence?", ["intelligen", "computer", "machine"]),
                  ("Who wrote Romeo and Juliet?", ["Shakespeare"]),
                  ("How many legs does a spider have?", ["eight", "8"])]:
        a.update_perception(perception("blue", "shirt"))
        general_ok(q, say(q), kw)

    passed = sum(r["ok"] for r in rows)
    print("\n" + "=" * 30, f"RESULT {passed}/{len(rows)} checks passed (model {h.get('model')})")
    for r in rows:
        print(("PASS " if r["ok"] else "FAIL ") + r["check"] + ("" if r["ok"] else f"   ({r['detail']})"))
    out = ROOT / "outputs" / f"llm_dialogue_check_{time.strftime('%Y%m%d_%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"model": h.get("model"), "checks": rows, "turns": turns}, indent=1), encoding="utf-8")
    print(f"saved {out}")
    return 0 if passed == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
