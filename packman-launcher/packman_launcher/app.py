"""Packman Launcher window (Tkinter). Thin layer: every decision lives in settings / command / gitrepo / runner.
Slow work (git, the launched script) runs in threads and reports through queues polled every 100 ms,
so the window never freezes."""
from __future__ import annotations

import os
import queue
import re
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from dataclasses import replace
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from . import gitrepo
from .command import build_command, check_environment
from .runner import ProcessRunner
from .settings import DEMO_KEYS, TITLES, Demo, load_settings, save_settings

MAX_LOG_LINES = 5000
POLL_MS = 100
_EMOJI = re.compile("[\u2600-\u27bf\U00010000-\U0010ffff]\ufe0f?")   # colour emoji can crash Tk on Ubuntu 22.04
CONFIRM = {
    "robot": "This starts the PHYSICAL robot script.\n\nWith --wave the robot's RIGHT ARM waves after a "
             "greeting (person at least 1.5 m away).\n\nMake sure nobody is within 1.5 m of the robot and a "
             "person stays at the emergency stop.\n\nLaunch now?",
}


def page_problem(url: str) -> str | None:
    """None if url can be opened in the browser, else why not."""
    if not url:
        return "No web page set for this tab."
    if not re.match(r"^https?://[^\s/]+", url):
        return f"Not a web address: {url!r} (it must start with http:// or https://)."
    return None


class DemoPanel(ttk.Frame):
    def __init__(self, master, app: "LauncherApp", demo: Demo):
        super().__init__(master, padding=8)
        self.app, self.key = app, demo.key
        self.events: queue.Queue = queue.Queue()
        self.runner = ProcessRunner(self.events)
        self.vars = {name: tk.StringVar(value=getattr(demo, name))
                     for name in ("repo_url", "folder", "entry", "args", "page_url")}
        self.preview = tk.StringVar()
        self.repo_state = tk.StringVar(value="-")
        self.status = tk.StringVar(value="idle")
        self._git_busy = False
        self._build()
        self._refresh_pending = None
        for v in self.vars.values():
            v.trace_add("write", lambda *_: self._changed())
        self.vars["folder"].trace_add("write", lambda *_: self._refresh_soon())
        self._changed(save=False)
        self.refresh_repo()

    # ------------------------------------------------------------------ layout
    def _build(self):
        self.columnconfigure(1, weight=1)
        repo = ttk.LabelFrame(self, text="Repository", padding=6)
        repo.grid(row=0, column=0, columnspan=2, sticky="ew")
        repo.columnconfigure(1, weight=1)
        self._row(repo, 0, "Repository URL", self.vars["repo_url"])
        self._row(repo, 1, "Local folder", self.vars["folder"], ("Browse...", self.browse_folder))
        ttk.Label(repo, text="Branch / commit").grid(row=2, column=0, sticky="w")
        ttk.Label(repo, textvariable=self.repo_state).grid(row=2, column=1, sticky="w")
        bar = ttk.Frame(repo)
        bar.grid(row=3, column=0, columnspan=3, sticky="w", pady=(4, 0))
        self.git_buttons = [ttk.Button(bar, text=t, command=c) for t, c in
                            (("Download", self.download), ("Update", self.update_repo), ("Refresh", self.refresh_repo))]
        for b in self.git_buttons:
            b.pack(side="left", padx=(0, 4))

        run = ttk.LabelFrame(self, text="Launch", padding=6)
        run.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        run.columnconfigure(1, weight=1)
        self._row(run, 0, "Launch script", self.vars["entry"], ("Browse...", self.browse_script))
        self._row(run, 1, "Arguments", self.vars["args"])
        self._row(run, 2, "Web page", self.vars["page_url"], ("Open in browser", self.open_page))
        ttk.Label(run, text="Command").grid(row=3, column=0, sticky="w")
        ttk.Entry(run, textvariable=self.preview, state="readonly").grid(row=3, column=1, sticky="ew", padx=4)
        ttk.Button(run, text="Copy", command=self.copy_command).grid(row=3, column=2)
        bar = ttk.Frame(run)
        bar.grid(row=4, column=0, columnspan=3, sticky="w", pady=(4, 0))
        self.launch_btn = ttk.Button(bar, text="Launch", command=self.launch)
        self.stop_btn = ttk.Button(bar, text="Stop", command=self.stop, state="disabled")
        for b in (ttk.Button(bar, text="Check", command=self.check), self.launch_btn, self.stop_btn,
                  ttk.Button(bar, text="Open folder", command=self.open_folder),
                  ttk.Button(bar, text="Clear output", command=lambda: self._log_set(""))):
            b.pack(side="left", padx=(0, 4))
        ttk.Label(bar, text="Status:").pack(side="left", padx=(12, 2))
        ttk.Label(bar, textvariable=self.status).pack(side="left")

        self.log = ScrolledText(self, height=18, wrap="char", state="disabled", font=("TkFixedFont", 9))
        self.log.grid(row=2, column=0, columnspan=2, sticky="nsew", pady=(8, 0))
        self.rowconfigure(2, weight=1)

        bar = ttk.Frame(self)
        bar.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        bar.columnconfigure(1, weight=1)
        ttk.Label(bar, text="Answer the script").grid(row=0, column=0, sticky="w")
        self.answer = tk.StringVar()
        self.answer_entry = ttk.Entry(bar, textvariable=self.answer, state="disabled")
        self.answer_entry.grid(row=0, column=1, sticky="ew", padx=4)
        self.answer_entry.bind("<Return>", lambda _e: self.send_answer())
        self.answer_btn = ttk.Button(bar, text="Send (Enter)", command=self.send_answer, state="disabled")
        self.answer_btn.grid(row=0, column=2)

    @staticmethod
    def _row(parent, row, label, var, button=None):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w")
        ttk.Entry(parent, textvariable=var).grid(row=row, column=1, sticky="ew", padx=4, pady=1)
        if button:
            ttk.Button(parent, text=button[0], command=button[1]).grid(row=row, column=2)

    # ------------------------------------------------------------------ state
    def demo(self) -> Demo:
        return Demo(self.key, **{k: v.get() for k, v in self.vars.items()})

    def _changed(self, save=True):
        launch = build_command(self.demo())
        self.preview.set(launch.preview or "; ".join(launch.problems))
        if save:
            self.app.demo_changed(self.demo())

    def _set_running(self, running: bool):
        self.launch_btn.configure(state="disabled" if running else "normal")
        for w in (self.stop_btn, self.answer_entry, self.answer_btn):
            w.configure(state="normal" if running else "disabled")
        self.answer.set("")
        if running:
            self.answer_entry.focus_set()

    def write(self, text: str):
        self.log.configure(state="normal")
        self.log.insert("end", _EMOJI.sub("*", text))
        extra = int(self.log.index("end-1c").split(".")[0]) - MAX_LOG_LINES
        if extra > 0:
            self.log.delete("1.0", f"{extra + 1}.0")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _log_set(self, text: str):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self.write(text)

    def poll(self):
        self.answer_entry.configure(show="*" if self.runner.hides_input else "")
        handlers = {"output": self.write, "exit": self._on_exit, "git": self._on_git, "repo": self._on_repo}
        while True:
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                return
            handlers[kind](value)

    def _on_exit(self, code: int):
        self.status.set(f"finished, exit code {code}")
        self.write(f"\n[launcher] process finished with exit code {code}\n")
        self._set_running(False)

    def _on_repo(self, value):
        folder, text = value
        if folder == self.vars["folder"].get():   # a slow answer about an earlier folder is ignored
            self.repo_state.set(text)

    def _on_git(self, value):
        ok, label, output = value
        self.write(f"[{label}] {'OK' if ok else 'FAILED'}\n" + (f"{output}\n" if output else ""))
        self._git_busy = False
        for b in self.git_buttons:
            b.configure(state="normal")
        self.refresh_repo()

    # ------------------------------------------------------------------ repository
    def browse_folder(self):
        start = self.vars["folder"].get() or str(Path.home())
        chosen = filedialog.askdirectory(parent=self, initialdir=start if os.path.isdir(start) else str(Path.home()),
                                         title="Repository folder (existing clone or download destination)")
        if chosen:
            self.vars["folder"].set(chosen)
            self.refresh_repo()

    def _git_job(self, label, fn, *args):
        if self._git_busy:
            return
        self._git_busy = True
        for b in self.git_buttons:
            b.configure(state="disabled")
        self.write(f"[{label}] running ...\n")

        def work():
            result = fn(*args)
            self.events.put(("git", (result.ok, label, result.output)))

        threading.Thread(target=work, daemon=True).start()

    def download(self):
        d = self.demo()
        if not d.repo_url.strip() or not d.folder.strip():
            messagebox.showwarning("Download", "Enter the repository URL and the local folder first.", parent=self)
            return
        if messagebox.askokcancel("Download", f"Clone\n{d.repo_url}\ninto\n{d.folder} ?", parent=self):
            self._git_job("download", gitrepo.clone, d.repo_url, d.folder)

    def update_repo(self):
        folder = self.vars["folder"].get()
        state = gitrepo.info(folder) if os.path.isdir(folder) else None
        if state is None or state.error:
            messagebox.showwarning("Update", f"{folder or 'Folder'} is not a git repository.", parent=self)
            return
        if messagebox.askokcancel("Update", f"Fetch and fast-forward branch '{state.branch}'?\n"
                                  "(Never with uncommitted changes, never switches branch.)", parent=self):
            self._git_job("update", gitrepo.update, folder)

    def _refresh_soon(self):
        if self._refresh_pending:
            self.after_cancel(self._refresh_pending)
        self._refresh_pending = self.after(400, self.refresh_repo)

    def refresh_repo(self):
        if self._refresh_pending:   # a direct call replaces a scheduled one
            self.after_cancel(self._refresh_pending)
        self._refresh_pending = None
        folder = self.vars["folder"].get()

        def work():
            if not folder or not os.path.isdir(folder):
                text = "folder not found" if folder else "-"
            else:
                i = gitrepo.info(folder)
                text = i.error or f"{i.branch} @ {i.commit} {i.subject}" + ("   [uncommitted changes]" if i.dirty else "")
            self.events.put(("repo", (folder, text)))

        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------------ launch
    def browse_script(self):
        folder = self.vars["folder"].get()
        chosen = filedialog.askopenfilename(parent=self, initialdir=folder if os.path.isdir(folder) else str(Path.home()),
                                            title="Launch script")
        if chosen:
            try:
                chosen = str(Path(chosen).resolve().relative_to(Path(folder).resolve()))
            except ValueError:
                pass   # outside the folder: build_command reports it
            self.vars["entry"].set(chosen)

    def copy_command(self):
        self.clipboard_clear()
        self.clipboard_append(self.preview.get())

    def check(self):
        self.write("[check]\n" + "".join(f"  {'OK  ' if ok else 'FAIL'} {msg}\n" for ok, msg in check_environment(self.demo())))

    def launch(self):
        launch = build_command(self.demo())
        if launch.argv is None:
            messagebox.showerror("Launch", "\n".join(launch.problems), parent=self)
            return
        if self.key in CONFIRM and not messagebox.askokcancel("Launch", CONFIRM[self.key], icon="warning", parent=self):
            return
        self.write(f"\n[launcher] $ {launch.preview}\n")
        try:
            self.runner.start(launch.argv, launch.cwd)
        except RuntimeError as e:
            messagebox.showerror("Launch", str(e), parent=self)
            return
        if self.runner.running:
            self.status.set("running")
            self._set_running(True)

    def stop(self):
        if self.runner.running:
            self.status.set("stopping ...")
            self.runner.stop()

    def send_answer(self):
        """An empty answer is valid: many prompts only wait for Enter."""
        if self.runner.send_line(self.answer.get()):
            self.answer.set("")

    def open_page(self):
        url = self.vars["page_url"].get().strip()
        problem = page_problem(url)
        if problem:
            messagebox.showwarning("Open in browser", problem, parent=self)
            return
        if self.status.get() != "running":
            self.write(f"[launcher] {url} works only while the demo runs; press Launch first if it does not load.\n")
        webbrowser.open(url, new=2)

    def open_folder(self):
        folder = self.vars["folder"].get()
        if not os.path.isdir(folder):
            messagebox.showwarning("Open folder", "The folder does not exist yet.", parent=self)
        elif sys.platform == "win32":
            os.startfile(folder)  # noqa: S606 - opens the file manager
        else:
            subprocess.Popen(["xdg-open", folder], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class LauncherApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("Packman Launcher")
        root.geometry("980x720")
        root.minsize(720, 520)
        self.settings, problem = load_settings()
        self._save_pending = None
        self.closed = False
        notebook = ttk.Notebook(root)
        notebook.pack(fill="both", expand=True, padx=6, pady=6)
        self.panels = {}
        for key in DEMO_KEYS:
            panel = DemoPanel(notebook, self, self.settings.demos[key])
            notebook.add(panel, text=TITLES[key])
            self.panels[key] = panel
        if problem:
            self.panels[DEMO_KEYS[0]].write(f"[settings] {problem}\n")
        root.protocol("WM_DELETE_WINDOW", self.close)
        self._poll_id = root.after(POLL_MS, self._poll)

    def demo_changed(self, demo: Demo):
        self.settings = self.settings.with_demo(demo)
        if self._save_pending:
            self.root.after_cancel(self._save_pending)
        self._save_pending = self.root.after(500, self.save)

    def save(self):
        if self._save_pending:      # a direct call replaces a scheduled one
            self.root.after_cancel(self._save_pending)
        self._save_pending = None
        try:
            save_settings(self.settings)
        except OSError as e:
            self.panels[DEMO_KEYS[0]].write(f"[settings] could not save: {e}\n")

    def _poll(self):
        for panel in self.panels.values():
            panel.poll()
        self._poll_id = self.root.after(POLL_MS, self._poll)

    def close(self):
        running = [TITLES[k] for k, p in self.panels.items() if p.runner.running]
        if running and not messagebox.askokcancel(
                "Quit", f"Still running: {', '.join(running)}.\nStop it (Ctrl+C) and quit?", parent=self.root):
            return
        for p in self.panels.values():
            p.stop()
        self.save()
        self._wait_and_quit(deadline=60)

    def _wait_and_quit(self, deadline: int):
        """Leave the window open while launched scripts clean up (the runner escalates on its own)."""
        if deadline > 0 and any(p.runner.running for p in self.panels.values()):
            for p in self.panels.values():
                p.poll()
            self.root.after(1000, self._wait_and_quit, deadline - 1)
        else:
            self.destroy()

    def destroy(self):
        """Idempotent: closing twice (window manager + code) is harmless."""
        if self.closed:
            return
        self.closed = True
        for timer in (self._poll_id, self._save_pending):
            if timer:
                self.root.after_cancel(timer)
        for panel in self.panels.values():
            if panel._refresh_pending:
                panel.after_cancel(panel._refresh_pending)
        self._poll_id = self._save_pending = None
        self.root.destroy()


def main() -> int:
    try:
        root = tk.Tk()
    except tk.TclError as e:
        print(f"Packman Launcher needs a display: {e}", file=sys.stderr)
        return 1
    LauncherApp(root)
    root.mainloop()
    return 0
