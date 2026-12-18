#!/usr/bin/env bash
# cc from the calibration guide (section 3): runs camera_check.py inside g2dev, results in /root/calib
docker exec g2dev bash -c 'source ~/.cache/agibot/app/env.sh "" >/dev/null; export LD_PRELOAD=/usr/lib/x86_64-linux-gnu/libexpat.so.1; export PYTHONPATH=/root/g2_code/Agibot-G2/g2-shirt-color:$PYTHONPATH; mkdir -p /root/calib; cd /root/calib; python3 -u /root/camera_check.py "$@"' _ "$@"
