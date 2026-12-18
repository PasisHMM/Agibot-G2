"""Turns a demo's settings into the command the launcher runs (pure: no process is started here)."""
from __future__ import annotations

import os
import shlex
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from .settings import Demo

INTERPRETERS = {".sh": "bash", ".py": "python3"}


@dataclass(frozen=True)
class Launch:
    argv: list[str] | None
    cwd: str
    problems: list[str] = field(default_factory=list)
    script: str = ""

    @property
    def preview(self) -> str:
        if self.argv is None:
            return ""
        return f"cd {shlex.quote(self.cwd)} && {shlex.join(self.argv)}"


def _field_problems(demo: Demo) -> list[str]:
    problems = []
    if not demo.folder.strip():
        problems.append("repository folder is empty")
    elif not Path(demo.folder).expanduser().is_dir():
        problems.append(f"repository folder does not exist: {Path(demo.folder).expanduser()}")
    if not demo.entry.strip():
        problems.append("launch script is empty")
    try:
        shlex.split(demo.args)
    except ValueError as e:
        problems.append(f"arguments: {e}")
    return problems


def _script_problem(root: Path, script: Path, entry: str) -> str | None:
    if not script.is_relative_to(root):
        return f"launch script must be inside the repository folder: {entry}"
    if not script.is_file():
        return f"launch script not found: {script}"
    return None


def build_command(demo: Demo) -> Launch:
    problems = _field_problems(demo)
    if problems:
        return Launch(None, demo.folder, problems)
    root = Path(demo.folder).expanduser().resolve()
    script = (root / Path(demo.entry).expanduser()).resolve()
    problem = _script_problem(root, script, demo.entry)
    if problem:
        return Launch(None, str(root), [problem])
    extra = shlex.split(demo.args)
    interpreter = INTERPRETERS.get(script.suffix)
    argv = ([interpreter] if interpreter else []) + [str(script), *extra]
    return Launch(argv, str(root), script=str(script))


def check_environment(demo: Demo, which=shutil.which) -> list[tuple[bool, str]]:
    """(ok, message) lines for the Check button: settings valid, and the program to run exists."""
    launch = build_command(demo)
    if launch.argv is None:
        return [(False, p) for p in launch.problems]
    lines = [(True, f"launch script {launch.script}")]
    program = launch.argv[0]
    found = which(program) if os.sep not in program else program
    lines.append((True, f"{program}: {found}") if found else (False, f"{program} not found on PATH"))
    return lines
