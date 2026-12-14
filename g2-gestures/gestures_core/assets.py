"""Find G2 / OmniHand Pro 2025 assets on disk and load the assembly configuration (standard library only).

Nothing is guessed: only files that exist are reported. Classification is by FILE NAME; the app later inspects the
chosen files (joints, articulation roots) before using them.
"""
from __future__ import annotations

import copy
import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "configs" / "robot_omnihand.json"
USD_EXT = (".usd", ".usda", ".usdc")
SEARCH_DIRS = ["/geniesim_assets", "/workspace", "/isaac-sim/assets", str(ROOT / "assets"), "~/.local/share/ov/pkg"]
_LEFT = re.compile(r"(^|[^a-z])(left|l)([^a-z]|$)", re.I)
_RIGHT = re.compile(r"(^|[^a-z])(right|r)([^a-z]|$)", re.I)


class ConfigError(ValueError):
    pass


def _norm(path: str) -> str:
    return path.replace("\\", "/").lower()


def classify(path: str) -> dict | None:
    """'hand' (OmniHand PRO only) / 'complete' (G2 with OmniHand) / 'robot' (G2) + side + format, or None."""
    p = _norm(path)
    name = p.rsplit("/", 1)[-1]
    ext = os.path.splitext(name)[1]
    if ext not in USD_EXT + (".urdf",):
        return None
    fmt = "urdf" if ext == ".urdf" else "usd"
    is_omnihand = "omnihand" in p or "omni_hand" in p
    is_pro = is_omnihand and ("pro" in name or "_pro" in p or "o12" in p)
    is_g2 = re.search(r"(^|[^a-z0-9])g2([^a-z0-9]|$)", p) is not None or "genie" in name
    if is_pro and is_g2 and ("robot" in name or "g2" in name):
        return {"kind": "complete", "format": fmt}
    if is_pro:
        stem = os.path.splitext(name)[0]
        side = "left" if _LEFT.search(stem) else "right" if _RIGHT.search(stem) else None
        return {"kind": "hand", "side": side, "format": fmt}
    if is_omnihand:
        return {"kind": "other_hand", "format": fmt}     # OmniHand 2025 (O10) etc.: never used as a substitute
    if is_g2 and fmt == "usd":
        return {"kind": "robot", "format": fmt}
    return None


def discover(dirs=None, max_depth: int = 8, limit: int = 2000) -> dict:
    dirs = dirs or SEARCH_DIRS
    out = {"dirs": [], "complete": [], "hand": {"left": [], "right": [], "unknown_side": []}, "robot": [],
           "other_hand": []}
    for d in dirs:
        d = os.path.expanduser(d)
        if not os.path.isdir(d):
            continue
        out["dirs"].append(d)
        base = d.rstrip("/\\").count(os.sep)
        n = 0
        for root, subdirs, files in os.walk(d):
            if root.count(os.sep) - base >= max_depth:
                subdirs[:] = []
            subdirs[:] = [s for s in subdirs if not s.startswith(".") and s not in ("outputs", "__pycache__", ".git")]
            for f in files:
                c = classify(os.path.join(root, f))
                if not c:
                    continue
                n += 1
                full = os.path.join(root, f)
                if c["kind"] == "hand":
                    out["hand"][c["side"] or "unknown_side"].append({"path": full, "format": c["format"]})
                elif c["kind"] in ("complete", "robot", "other_hand"):
                    out[c["kind"]].append({"path": full, "format": c["format"]})
                if n >= limit:
                    break
    return out


def pick(found: list, prefer: str = "usd") -> str:
    """USD before URDF; shorter paths (less nested copies) first. Empty string if nothing."""
    if not found:
        return ""
    return sorted(found, key=lambda x: (x["format"] != prefer, len(x["path"]), x["path"]))[0]["path"]


def load_config(path: str | Path | None = None, overrides: dict | None = None) -> dict:
    cfg = json.loads(Path(path or DEFAULT_CONFIG).read_text(encoding="utf-8"))
    for k, v in (overrides or {}).items():
        if v in (None, ""):
            continue
        if k in ("left_asset", "right_asset"):
            cfg["hands"][k.split("_")[0]]["asset"] = v
        elif k in ("left_wrist", "right_wrist"):
            cfg["hands"][k.split("_")[0]]["wrist_link"] = v
        else:
            cfg[k] = v
    validate_config(cfg)
    return cfg


def validate_config(cfg: dict) -> None:
    if cfg.get("articulation", "single") not in ("single", "multi"):
        raise ConfigError("articulation must be 'single' or 'multi'")
    for side in ("left", "right"):
        h = cfg.get("hands", {}).get(side)
        if h is None:
            raise ConfigError(f"hands.{side} missing")
        for key, n in (("translation", 3), ("rotation_rpy_deg", 3)):
            v = h.get(key)
            if not (isinstance(v, list) and len(v) == n and all(isinstance(x, (int, float)) for x in v)):
                raise ConfigError(f"hands.{side}.{key} must be a list of {n} numbers")
        if abs(h["translation"][0]) > 0.5 or abs(h["translation"][1]) > 0.5 or abs(h["translation"][2]) > 0.5:
            raise ConfigError(f"hands.{side}.translation larger than 0.5 m: units are metres")


def save_config(cfg: dict, path: str | Path) -> Path:
    validate_config(cfg)
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    return p


def resolve_assets(cfg: dict, found: dict | None = None) -> dict:
    """Selected assets (explicit config/CLI paths first, then discovered ones) + list of problems."""
    sel = copy.deepcopy({"complete": cfg.get("complete_asset", ""), "robot": cfg.get("robot_asset", ""),
                         "left": cfg["hands"]["left"].get("asset", ""), "right": cfg["hands"]["right"].get("asset", "")})
    found = found or {"complete": [], "hand": {"left": [], "right": []}, "robot": []}
    origin = {k: ("config" if v else "") for k, v in sel.items()}
    for side in ("left", "right"):
        if not sel[side]:
            sel[side] = pick(found["hand"].get(side, []))
            origin[side] = "discovered" if sel[side] else ""
    if not sel["complete"] and found.get("complete"):
        sel["complete"] = pick(found["complete"])
        origin["complete"] = "discovered"
    problems = []
    for k, v in sel.items():
        if v and "://" not in v and not os.path.exists(v):
            problems.append(f"{k}: file not found: {v}")
    if not sel["complete"]:
        for side in ("left", "right"):
            if not sel[side]:
                problems.append(f"{side} OmniHand Pro 2025 asset not found (pass --{side}-hand-asset or run "
                                f"demo_gestures.sh --get-assets)")
        if not sel["robot"]:
            problems.append("G2 robot asset not set (--robot-asset)")
    return {"selected": sel, "origin": origin, "problems": problems,
            "mode": "complete" if sel["complete"] else "assemble"}
