# Packman Launcher set up for the simulation and the robot (2026-12-18)

**Result:** the launcher is now part of this repository (`packman-launcher/`), and both tabs are filled in. No demo script was changed.

| Tab | Starts |
|---|---|
| Isaac Sim demo | `g2-shirt-color/sim/demo_full.sh --scene basic` |
| Physical AGIBOT G2 | `g2-shirt-color/lab_g2/g2_demo.sh`, after a safety confirmation |

## Start it on the lab PC

`main` on the lab PC must first be updated once, as described in `2026-12-18-merge-packman-dialogue-to-main.md`. Then:

```bash
cd ~/Agibot-G2 && git switch main && git pull --ff-only
sudo apt install python3-tk
bash packman-launcher/install.sh
```

Open **Packman Launcher** from the app menu. If uncommitted files block `git switch`, stop and look at them first.

## What changed in the launcher

- **Default entries.** A tab that was never filled in gets the values above. Settings you already saved are kept. The folder is the clone that contains the launcher.
- **Answer field.** `g2_demo.sh` asks for the PC password, the safety check and names, and the old window had no way to answer. The field at the bottom sends your text to the script. Passwords are shown as `*` and do not appear in the output.
- **Emoji are replaced by `*`.** The robot script prints 👤, and color emoji can crash the window toolkit on Ubuntu 22.04. This is a precaution; the crash was not reproduced.
- **Branch line fixed.** A slow answer about an earlier folder could overwrite the current one.

## Checks

- Ubuntu (WSL): 72 tests passed. Windows: 72 tests, of which 3 are skipped because they need Linux.
- Both real scripts were started from the launcher window on Ubuntu, with stand-ins for `docker` and `sudo`. The robot script took the password, then stopped correctly when the safety question was answered "n". The simulation script stopped at "geniesim CLI not found", as expected on this laptop.
- **Not tested:** the real robot, the real simulation, and the lab PC's desktop. Test Stop with the simulation there, then check that `docker exec geniesim3 pgrep -af spawn_people` prints nothing.

## Good to know

- **The robot tab does not wave.** `g2_demo.sh` promises never to move the robot. The wave needs the separate `g2_app.py --gesture command …` command from the lab report, step 4.3. A launcher entry for it would need its own script and safety confirmation.
- The robot script downloads its code inside `g2dev` from `main`, whatever branch the launcher shows.
- The simulation script runs `git pull` by itself. Add `--no-pull` to the arguments to prevent it.
- The older copy next to this repository (`Smart Factory/packman-launcher`) was left as it is. Use the one in the repository from now on.
