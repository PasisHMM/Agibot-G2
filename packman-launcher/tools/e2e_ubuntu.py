#!/usr/bin/env python3
# Ubuntu end-to-end check (needs a display, bash, git). Run from the project folder:  python3 tools/e2e_ubuntu.py
import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
"""Ubuntu end-to-end: real window, real pty, TTY-needing script, Stop -> trap cleanup, settings persist."""
import os, subprocess, sys, time, tkinter as tk
from pathlib import Path
os.environ["PACKMAN_LAUNCHER_CONFIG"] = "/tmp/pl-e2e/cfg/settings.json"
from packman_launcher.app import LauncherApp
w = Path("/tmp/pl-e2e"); subprocess.run(["rm", "-rf", str(w)]); (w / "demo").mkdir(parents=True)
(w / "demo" / "sim.sh").write_text('''#!/usr/bin/env bash
if [ -t 0 ] && [ -t 1 ]; then echo "TTY ok"; else echo "NO TTY"; exit 9; fi
trap 'echo "cleanup: stopping children"; kill $CHILD; exit 130' INT
sleep 300 & CHILD=$!
echo "child $CHILD running"; printf "\\033[1;32mcolored\\033[0m line\\n"
wait
''')
subprocess.run("cd /tmp/pl-e2e/demo && git init -q -b main && git add . && git -c user.name=t -c user.email=t@t commit -qm init", shell=True, check=True)
root = tk.Tk(); app = LauncherApp(root); p = app.panels["isaac_sim"]
def pump(cond, t=20):
    end = time.time() + t
    while time.time() < end and not cond(): root.update(); time.sleep(0.02)
for k, v in dict(folder="/tmp/pl-e2e/demo", entry="sim.sh", args="--scene basic").items(): p.vars[k].set(v)
pump(lambda: "main @" in p.repo_state.get())
print("repo state:", p.repo_state.get())
print("preview:", p.preview.get())
p.launch(); pump(lambda: "running" in p.log.get("1.0", "end"))
child = int(p.log.get("1.0", "end").split("child ")[1].split()[0])
p.stop(); pump(lambda: "exit code" in p.status.get())
log = p.log.get("1.0", "end")
print("---- log ----"); print(log.strip())
print("status:", p.status.get())
time.sleep(0.3)
try: os.kill(child, 0); print("CHILD STILL ALIVE")
except ProcessLookupError: print("child gone: OK")
print("colour codes stripped:", "\x1b" not in log)
app.save(); app.destroy()
print("saved:", Path(os.environ["PACKMAN_LAUNCHER_CONFIG"]).read_text())
