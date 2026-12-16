# Real G2 robot runs, 2026-12-16 (lab PC)

These are the text logs of the `g2_demo.sh` runs with the real G2 robot, copied from `~/g2_lab_results/` on the lab PC.
The camera pictures (`*_trigger.jpg`) are **not** here: they show people's faces, and this repository is public. They
stay on the lab PC in the `G2_results_<time>.tar.gz` archives.

File names use the run start time on the lab clock (CET). Times inside `results.jsonl` and the picture names are UTC,
one hour behind.

| File | What's in it |
|---|---|
| `summary_<run>.txt` | which parts passed (P3 network, P5 robot software, P6 camera, P8 demo) |
| `run_<run>.log` | the full script output (with terminal color codes) |
| `camera_test_<run>.txt` | the P6.1 camera test |
| `colors_<run>.csv` | robot's sentence, "correct?" and the real shirt color, per answer; `asked_from` = `script` or `web` |
| `app/app_<run>.log` | the shirt-color program's log: every question (`[web] ...`) and answer (`ROBOT: ...`) |
| `app/results.jsonl` | all 21 answers of the day, with every detected person (box, distance, color, confidence) and timings |

## Runs

| Run (CET) | Result |
|---|---|
| 12:58 | stopped at P6.1 (camera-test bug, fixed in `f10c6e8`) |
| 13:17 | all OK; 4 answers (Sindiso, Dishank, Katerina, Anna); 1 real color recorded |
| 13:40 | all OK; 4 web answers with real colors (Sindiso: robot "dark brown", real beige; Kiran: 2× "black", real gray / dark green; Kiran: "gray", correct) |
| 13:48 | stopped at P1.2 (cable link) |
| 13:55, 14:03, 14:05 | all OK; 10 web answers (8 + 1 + 1), but no real colors saved: they were asked while the script waited at P8.3 (fixed in `9eeb63e`) |
| 14:07 | camera OK; ended at P9.1 (3 web answers from Kiran) |
| 14:13 | ended at the first question (P0), robot not connected; its archive collected all files of the day |

Over the day the robot answered 21 times in about 0.1 s each. Doubtful colors: Sindiso's beige jacket is
"dark brown", "brown", "black" or "gray" depending on pose and light. Kiran's shirt is "black" or "gray".
