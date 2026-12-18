# Packman Launcher

A small desktop window for the lab's Ubuntu PC. It updates and starts the two demos of this repository. Both tabs are already filled in:

| Tab | Starts | Arguments |
|---|---|---|
| **Isaac Sim demo** | `g2-shirt-color/sim/demo_full.sh` | `--scene basic` |
| **Physical AGIBOT G2** | `g2-shirt-color/lab_g2/g2_demo.sh` (asks for confirmation first) | `--wave` |

The folder is the clone that contains this launcher. You can change every field; changes are saved. The robot script reads the camera and shows the answers as text. With `--wave` (the default in the robot tab) the robot's right arm waves once after a greeting when the person stands at least 1.5 m away; the script asks for the emergency-stop person first. Remove `--wave` from Arguments and the robot never moves.

It needs only `python3` and `python3-tk`, plus `git` for Download/Update. It does not need Isaac Sim, ROS 2, GDK, YOLO or Ollama.

## Set up on the lab PC

Close any running demo, open a normal terminal (Ctrl+Alt+T) and paste:

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/PasisHMM/Agibot-G2/main/packman-launcher/lab_setup.sh)
```

It updates `~/Agibot-G2` to the current `main`, installs `python3-tk` if needed (asks for the PC password), and adds **Packman Launcher** to the app menu and desktop. At the end it lists whether Docker, Genie Sim and Llama are there. It starts no demo, and your uncommitted changes are kept. If it prints `STOPPED`, do what the line says and run it again.

If the code is already up to date, `bash install.sh` in this folder only adds the menu entry, and `./packman-launcher.sh` starts the window.

## First start

1. Open **Packman Launcher**. Both tabs show `main @ ...` as the branch.
2. Press **Check** in both tabs. Every line should say `OK`.
3. **Simulation:** press **Launch**. Isaac Sim and the dashboard (`http://localhost:8080`) open. Press **Stop** to end it.
4. **Robot:** switch the robot on, keep one person at the emergency stop and put the cable in the Debug port. Press **Launch**, confirm, then type the answers in the field at the bottom: the PC password, `y` for the safety check, Enter for "done", names, and `q` to finish.

To remove it, run `bash install.sh --uninstall`. Settings stay in `~/.config/packman-launcher/settings.json`; set `PACKMAN_LAUNCHER_CONFIG` to use a different settings file.

## What the buttons do

- **Download**: `git clone <URL> <folder>`, only into an empty or new folder.
- **Update**: fetch, then fast-forward the current branch. It refuses if there are uncommitted changes, a detached HEAD, no upstream branch, or diverged history. It never switches branch.
- **Refresh**: shows the branch, the commit, and `[uncommitted changes]` when there are any.
- **Check**: validates the fields and checks that `bash`/`python3` is on PATH.
- **Launch**: runs the script in its folder. `.sh` files run with `bash` and `.py` files with `python3`; other files run directly. The script gets a pseudo-terminal, so scripts that use `docker exec -it` work. Output appears live.
- **Stop**: sends Ctrl+C, the same as in a terminal, so the script's own cleanup runs. After 30 s it sends SIGTERM and then SIGKILL, but only to the process group the launcher started.
- **Answer the script**: type what the script asks for (`y`, a name, `q`) and press Enter. An empty Enter works too. At the `sudo` password prompt the text is shown as `*` and is never written to the output.
- **Open in browser** (row "Web page"): opens the demo's page in the browser: `http://localhost:8080` (simulation
  dashboard) or `http://localhost:5001` (robot camera and greeting page). The page loads only while the demo runs.
  The address can be changed and is saved.
- **Copy**: copies the command shown in the preview.
- **Open folder**: opens the repository folder in the file manager.

Closing the window while a script runs asks first, then stops the script before quitting.

## Tests

```bash
python3 -m unittest            # 76 tests; the GUI tests need a display
python3 tools/e2e_ubuntu.py    # end-to-end: window + pty + Ctrl+C cleanup + settings
```
