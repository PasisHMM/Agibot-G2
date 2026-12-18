"""Stand-in for the robot-only `agibot_gdk` module, for testing g2_adapter / g2_app / check_robot
on a PC. Mirrors the API used by the grasp demo and robotfaq G2 Python API docs. NOT the real SDK.

Head color frames are JPEG bytes of $FAKE_GDK_IMAGE (default: Ultralytics bus.jpg resized to 640x400),
depth is a constant 2000 mm. ASR returns the text in $FAKE_GDK_ASR_FILE when that file changes.
"""
import enum
import os
import time
from pathlib import Path

import cv2
import numpy as np

__version__ = "fake-0.1"


class GDKRes(enum.Enum):
    kSuccess = 0
    kFailed = 1


class CameraType(enum.Enum):
    kHeadColor = 1
    kHeadDepth = 2
    kHandLeftColor = 3
    kHandRightColor = 4


class Language(enum.Enum):
    kLanguageChinese = 0
    kLanguageEnglish = 1


def gdk_init():
    return GDKRes.kSuccess


def gdk_release():
    return GDKRes.kSuccess


class _Img:
    def __init__(self, data, w, h, enc):
        self.data, self.width, self.height, self.encoding = data, w, h, enc
        self.timestamp_ns = time.time_ns()


def _frame():
    p = os.environ.get("FAKE_GDK_IMAGE")
    if not p:
        import ultralytics
        p = str(Path(ultralytics.__file__).parent / "assets" / "bus.jpg")
    return cv2.resize(cv2.imread(p), (640, 400))


class CameraIntrinsic:
    def __init__(self, intrinsic, distortion):
        self.intrinsic, self.distortion = intrinsic, distortion
        self.high_intrinsic, self.high_distortion = [2 * v for v in intrinsic], distortion


class Camera:
    def __init__(self):
        self._jpg = cv2.imencode(".jpg", _frame())[1].tobytes()

    def get_latest_image(self, cam_type, timeout_ms):
        time.sleep(0.03)
        if cam_type == CameraType.kHeadDepth:
            return _Img(np.full((400, 640), 2000, np.uint16).tobytes(), 640, 400, "mono16")
        return _Img(self._jpg, 640, 400, "jpeg")

    def get_image_fps(self, cam_type):
        return 30.0

    def get_image_shape(self, cam_type):
        return (640, 400)

    def get_camera_intrinsic(self, cam_type):
        # values of the lab G2 head color camera (GDK 4.2.5, 2026-12-18)
        return CameraIntrinsic([306.3675, 306.4284, 322.0013, 198.7110],
                               [-0.02926, 0.03153, -0.00018, 0.00005, -0.01076, 0.0, 0.0, 0.0])

    def get_image_shape(self, cam_type):
        return (640, 400)

    def close_camera(self):
        pass


class Interaction:
    def __init__(self):
        self.spoken = []
        self._mtime = 0

    def set_language(self, lang):
        return GDKRes.kSuccess

    def set_volume(self, v):
        return GDKRes.kSuccess

    def set_audio_switch(self, on):
        return GDKRes.kSuccess

    def set_call_mode(self, on):
        return GDKRes.kSuccess

    def play_tts(self, text):
        """Fake: prints instead of speaking."""
        print(f"[fake play_tts] {text}", flush=True)
        self.spoken.append(text)
        return GDKRes.kSuccess

    def get_func_status(self):
        return "VoiceFuncStatus(fake)"

    def get_asr_text(self):
        """Fake: returns the content of $FAKE_GDK_ASR_FILE once after each change."""
        f = os.environ.get("FAKE_GDK_ASR_FILE")
        if f and Path(f).exists() and Path(f).stat().st_mtime != self._mtime:
            self._mtime = Path(f).stat().st_mtime
            return Path(f).read_text().strip()
        return ""
