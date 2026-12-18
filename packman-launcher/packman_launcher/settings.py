"""Launcher settings: one record per demo, kept as JSON in the user's config folder."""
from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path

DEMO_KEYS = ("isaac_sim", "robot")
TITLES = {"isaac_sim": "Isaac Sim demo", "robot": "Physical AGIBOT G2"}


@dataclass(frozen=True)
class Demo:
    key: str
    repo_url: str = ""
    folder: str = ""   # local clone of the demo's repository
    entry: str = ""    # script to launch, relative to folder
    args: str = ""     # extra command-line arguments, shell syntax
    page_url: str = "" # web page the demo serves while it runs (opened with "Open in browser")


REPO_URL = "https://github.com/PasisHMM/Agibot-G2.git"


def repo_folder() -> str:
    """The clone this launcher belongs to; ~/Agibot-G2 if it was copied somewhere else."""
    clone = Path(__file__).resolve().parents[2]
    return str(clone if (clone / "g2-shirt-color").is_dir() else Path.home() / "Agibot-G2")


def _default_demos() -> dict[str, Demo]:
    folder = repo_folder()
    return {
        "isaac_sim": Demo("isaac_sim", REPO_URL, folder, "g2-shirt-color/sim/demo_full.sh", "--scene basic",
                          "http://localhost:8080"),     # dashboard of demo_full.sh
        "robot": Demo("robot", REPO_URL, folder, "g2-shirt-color/lab_g2/g2_demo.sh", "--wave",   # arm waves on greeting
                      "http://localhost:5001"),         # live camera + greeting page of g2_app.py
    }


_TEXT_FIELDS = [f.name for f in fields(Demo) if f.name != "key"]


@dataclass(frozen=True)
class Settings:
    demos: dict[str, Demo]

    @staticmethod
    def default() -> "Settings":
        return Settings(_default_demos())

    def with_demo(self, demo: Demo) -> "Settings":
        return Settings({**self.demos, demo.key: demo})


def settings_path() -> Path:
    override = os.environ.get("PACKMAN_LAUNCHER_CONFIG")
    if override:
        return Path(override)
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home()))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "packman-launcher" / "settings.json"


def _parse(raw: object) -> Settings:
    settings = Settings.default()
    demos = raw.get("demos", {}) if isinstance(raw, dict) else {}
    for key in DEMO_KEYS:
        record = demos.get(key) if isinstance(demos, dict) else None
        if isinstance(record, dict):
            values = {n: record[n] for n in _TEXT_FIELDS if isinstance(record.get(n), str)}
            if any(v.strip() for v in values.values()):   # a tab that was never filled in keeps the defaults
                # page_url is newer than the other fields: a file without it keeps the default page
                base = replace(Demo(key), page_url=settings.demos[key].page_url)
                settings = settings.with_demo(replace(base, **values))
    return settings


def load_settings(path: Path | None = None) -> tuple[Settings, str | None]:
    """Returns the settings and, if the file could not be read, a message (defaults are used then)."""
    path = path or settings_path()
    if not path.exists():
        return Settings.default(), None
    try:
        return _parse(json.loads(path.read_text(encoding="utf-8"))), None
    except (OSError, ValueError) as e:
        return Settings.default(), f"could not read {path} ({e}); using the default settings"


def save_settings(settings: Settings, path: Path | None = None) -> None:
    """Atomic write: a crash leaves either the old or the new file, never half of one."""
    path = path or settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"demos": {k: {n: v for n, v in asdict(d).items() if n != "key"} for k, d in settings.demos.items()}}
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)
