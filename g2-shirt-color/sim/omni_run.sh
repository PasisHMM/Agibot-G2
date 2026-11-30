#!/usr/bin/env bash
# INSIDE the Genie Sim container: run a script with Isaac Sim's Python (omni_python) and work around
# the geniesim3 numpy problem seen on the lab computer (2026-11-30):
#   "Importing the numpy C-extensions failed ... libgfortran-040039e1.so.5.0.0: cannot open shared object file"
# Kit's prebundled numpy (omni.kit.pip_archive/pip_prebundle) cannot find its libgfortran; the same
# library ships with numpy 1.26.4 wheels in a `numpy.libs` folder. We look for it and add its folder
# to LD_LIBRARY_PATH (omni_python keeps that variable, it only strips /opt/ros entries).
#   bash sim/omni_run.sh sim/spawn_people_publish.py --headless ...
LIB=$(find /isaac-sim /usr/local/lib /usr/lib -name 'libgfortran-040039e1.so*' 2>/dev/null | head -1)
if [ -n "$LIB" ]; then
  export LD_LIBRARY_PATH="$(dirname "$LIB")${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
  echo "[omni_run] libgfortran for numpy: $LIB" >&2
else
  echo "[omni_run] WARNING: libgfortran-040039e1.so not found; numpy errors may follow" >&2
fi
exec omni_python "$@"
