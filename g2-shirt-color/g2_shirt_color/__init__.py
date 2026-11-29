"""G2 Shirt Color: upper-body clothing color of people seen by a camera.

Core package. No ROS, Isaac Sim or robot imports.
"""
import os

# Runtime must work without internet: stop Ultralytics from auto-installing packages,
# checking for updates or downloading files. Set G2SC_ALLOW_ONLINE=1 to disable this.
if os.environ.get("G2SC_ALLOW_ONLINE") != "1":
    os.environ.setdefault("YOLO_OFFLINE", "1")
    os.environ.setdefault("YOLO_AUTOINSTALL", "false")

from .color import NAMES, PATTERN, classify_pixels  # noqa: E402
from .config import load_config
from .dialogue import make_sentence, parse_name
from .pipeline import ShirtColorYOLO, compact, target_person

__all__ = ["ShirtColorYOLO", "load_config", "classify_pixels", "make_sentence", "parse_name",
           "compact", "target_person", "NAMES", "PATTERN"]
__version__ = "0.1.0"
