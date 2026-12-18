import sys

try:
    import tkinter  # noqa: F401
except ImportError:
    print("Packman Launcher needs Tkinter. On Ubuntu:  sudo apt install python3-tk", file=sys.stderr)
    sys.exit(1)

from .app import main

sys.exit(main())
