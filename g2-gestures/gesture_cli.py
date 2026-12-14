#!/usr/bin/env python3
"""Script interface to a running gesture_app.py (UDP 127.0.0.1:47120). Standard library only.

    python3 gesture_cli.py list                     # gestures and their source / status
    python3 gesture_cli.py play peace               # play a gesture
    python3 gesture_cli.py stop | reset | state
    python3 gesture_cli.py set index_mcp 0.8        # one joint target (rad, side-neutral name)
    python3 gesture_cli.py freeze on                # controller stops sending targets (Physics Inspector)
    python3 gesture_cli.py capture my_pose "description"   # save the MEASURED pose -> gestures/custom/my_pose.json
    python3 gesture_cli.py key add | key clear | key play 1.0 | key save my_seq 1.0
    python3 gesture_cli.py test                     # automated joint test -> outputs/<run>/joint_test.json
    python3 gesture_cli.py screenshot | speed 0.3
Moves only the simulation.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gestures_core.net import DEFAULT_PORT, send  # noqa: E402

if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
    print(__doc__)
    sys.exit(0)
r = send(" ".join(sys.argv[1:]), int(os.environ.get("G2G_PORT", DEFAULT_PORT)))
print(json.dumps(r, indent=1))
sys.exit(0 if r.get("ok") else 1)
