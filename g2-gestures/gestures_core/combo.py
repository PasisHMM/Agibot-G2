"""Combined gestures: several existing gestures played at the same time on named parts (arm / hand, left / right).

File (gestures/combo/*.json):
{"name": "combo_point_right", "model": "combo", "source": "experimental", "status": "unverified",
 "description": "...", "parts": [{"gesture": "arm_point", "side": "right"}, {"gesture": "pointing", "side": "right"}]}
or {"name": "combo_home", "model": "combo", "action": "reset"} (all parts back to the start configuration).
Only existing gesture files are referenced: no new joint values here.
"""
from __future__ import annotations

import json
from pathlib import Path

from .library import GESTURE_DIR, GestureError

COMBO_DIR = GESTURE_DIR / "combo"


def load_combos(directory=COMBO_DIR) -> tuple[dict, list[str]]:
    out, errors = {}, []
    for p in sorted(Path(directory).glob("*.json")) if Path(directory).is_dir() else []:
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            if d.get("model") != "combo" or not d.get("name"):
                raise GestureError("not a combo file (model must be 'combo')")
            if d.get("action") not in (None, "reset") or (not d.get("action") and not d.get("parts")):
                raise GestureError("needs 'parts' or action 'reset'")
            for part in d.get("parts", []):
                if part.get("side") not in ("left", "right") or not part.get("gesture"):
                    raise GestureError(f"bad part {part}")
            out[d["name"]] = d
        except (json.JSONDecodeError, GestureError) as e:
            errors.append(f"{p}: {e}")
    return out, errors


def check_combo(combo: dict, library: dict) -> list[str]:
    """Problems that make the combo unplayable (missing gestures, unsupported sides)."""
    issues = []
    for part in combo.get("parts", []):
        g = library.get(part["gesture"])
        if g is None:
            issues.append(f"gesture {part['gesture']} not found" + (f" ({part['hint']})" if part.get("hint") else ""))
        elif part["side"] not in g.hands:
            issues.append(f"gesture {g.name} is not defined for the {part['side']} side")
    return issues


def play_combo(ctl, combo: dict, library: dict, now: float) -> list[str]:
    if combo.get("action") == "reset":
        ctl.reset(now)
        return [f"{combo['name']}: reset all parts"]
    issues = check_combo(combo, library)
    if issues:
        raise GestureError(f"{combo['name']}: " + "; ".join(issues))
    msgs = []
    for part in combo["parts"]:      # each part on its own side; arm files' own hand_gesture is not used here
        msgs += ctl.play(library[part["gesture"]], now, None, side=part["side"])
    return msgs
