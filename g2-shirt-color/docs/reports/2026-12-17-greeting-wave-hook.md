# Greeting → wave hook, prepared for the lab (2026-12-17)

## Goal
When the robot greets ("Nice to meet you …"), it should also wave. The wave itself was tested on the real robot in the lab, but that code exists only on the lab PC. This change prepares everything else, so the lab Claude only has to connect the wave code (plan `docs/plans/2026-12-18-lab-camera-plan.md`, Part E).

## Design
- `g2_shirt_color/gesture.py` (standard library only):
  - `check_gate()` is a pure function. A wave may start only if **all** of these hold:
    - the target person has a depth distance ≥ `min_distance_m` (1.5 m); no depth means no wave;
    - no wave is still running;
    - the cooldown has passed (15 s);
    - fewer than `max_per_session` waves (20) have run.
  - Backends:
    - `off` (default);
    - `dry-run`;
    - `command` (shell command, timeout 60 s, non-zero exit is an error);
    - `python` (`FILE.py:FUNCTION`, loaded by path);
    - `udp` (`play arm_wave right` to `g2-gestures/robot_omnihand_app.py`, port 47121, using the same JSON reply protocol as `gestures_core/net.py`).
  - `command` and `python` move the robot. `make_backend()` refuses them without `--gesture-confirm-estop`.
  - `GestureTrigger.on_greeting()` checks the gate, runs the backend in a daemon thread and returns a decision record. Exceptions are logged and never raised, and the busy flag is always cleared.
  - `is_greeting_answer()` is true only for the Llama bridge's fixed greeting rule (`meta.rule == "greeting"`, `ok`). Free LLM text never counts.
- `g2_app.py` (real robot):
  - new `--gesture*` options;
  - after a name trigger, the sentence is always the greeting, so the hook runs with `target_person(r)`;
  - the decision is stored as `gesture` in `results.jsonl`.
- `llm_bridge.py` (simulation):
  - `--gesture off|dry-run|udp`, with no robot-moving backend;
  - on a GREETING answer it calls the hook with no distance requirement.
- `g2_demo.sh` is **unchanged**: the lab script still never moves the robot.

## Validation
- `tests/test_gesture.py`: **17 passed**. It covers the gate cases, greeting detection, the estop confirmation, cooldown, a failing backend, the python, command and UDP backends (against a local UDP server speaking the gesture-app protocol), and no UDP app present.
- Full suite: **154 passed, 1 skipped**.
- `g2_app.py --source outputs/samples --mode on_demand --port 0 --gesture dry-run`, with "my name is Anna" typed in:
  - without depth: `skip (distance unknown (no depth) - not waving)`, recorded in `results.jsonl`;
  - with `--gesture-allow-no-depth`: `START (ok)`, then `dry run: the robot would wave now`;
  - with `--gesture command` and no `--gesture-confirm-estop`: it exits with the safety message.
- **Not tested:** the real robot, the real wave code, the Isaac Sim gesture app and ROS.

## Open points for the lab (plan Part E)
- Where the wave code is, and whether it needs its own GDK session. If so, use the `command` backend (separate process), because `g2_app.py` already holds `gdk_init()`.
- Whether 1.5 m is right for the G2 arm. Check the reach with the team member.
- Commit the lab wave code as `robot/lab_wave.*` (no secrets).
