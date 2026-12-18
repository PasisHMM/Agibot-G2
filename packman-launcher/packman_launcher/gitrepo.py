"""Git operations for a demo repository. Safe by construction: clone only into an empty folder,
update only by fast-forward of the current branch, never with uncommitted changes, never switching branch."""
from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

TIMEOUT_S = 600


@dataclass(frozen=True)
class Result:
    ok: bool
    output: str


@dataclass(frozen=True)
class RepoInfo:
    branch: str = ""
    commit: str = ""
    subject: str = ""
    dirty: bool = False
    error: str | None = None


def _git(cwd: str | None, *args: str) -> Result:
    try:
        p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=TIMEOUT_S,
                           stdin=subprocess.DEVNULL, env=_env())
    except FileNotFoundError:
        return Result(False, "git is not installed (Ubuntu: sudo apt install git)")
    except (OSError, subprocess.TimeoutExpired) as e:
        return Result(False, f"git {args[0]} failed: {e}")
    return Result(p.returncode == 0, (p.stdout + p.stderr).strip())


def _env() -> dict:
    return {**os.environ, "GIT_TERMINAL_PROMPT": "0"}  # never hang on a password prompt


def clone(url: str, dest: str) -> Result:
    if not url.strip():
        return Result(False, "repository URL is empty")
    target = Path(dest).expanduser()
    if target.exists() and any(target.iterdir()):
        return Result(False, f"{target} is not empty; choose an empty or new folder")
    target.parent.mkdir(parents=True, exist_ok=True)
    return _git(None, "clone", "--", url.strip(), str(target))


def info(folder: str) -> RepoInfo:
    top = _git(folder, "rev-parse", "--show-toplevel")
    if not top.ok:
        return RepoInfo(error="not a git repository" if "not a git" in top.output else top.output)
    branch = _git(folder, "rev-parse", "--abbrev-ref", "HEAD").output
    log = _git(folder, "log", "-1", "--format=%h%x00%s")
    commit, _, subject = log.output.partition("\0") if log.ok else ("", "", "")
    status = _git(folder, "status", "--porcelain", "--untracked-files=no")
    return RepoInfo(branch="(detached)" if branch == "HEAD" else branch, commit=commit, subject=subject,
                    dirty=bool(status.output))


def update(folder: str) -> Result:
    state = info(folder)
    if state.error:
        return Result(False, state.error)
    if state.dirty:
        return Result(False, "the repository has uncommitted changes; commit or stash them first (nothing was changed)")
    if state.branch == "(detached)":
        return Result(False, "no branch is checked out (detached HEAD); nothing was changed")
    upstream = _git(folder, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    if not upstream.ok:
        return Result(False, f"branch {state.branch} has no upstream branch; nothing was changed")
    fetched = _git(folder, "fetch", "--prune")
    if not fetched.ok:
        return fetched
    pulled = _git(folder, "merge", "--ff-only", "@{u}")
    if not pulled.ok:
        return Result(False, f"cannot fast-forward {state.branch} (local commits differ from {upstream.output}); "
                             f"nothing was changed\n{pulled.output}")
    return Result(True, "\n".join(x for x in (fetched.output, pulled.output) if x))
