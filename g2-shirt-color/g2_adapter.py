"""AgiBot G2 adapter (runs on the robot only): head camera frames and voice via `agibot_gdk`.

Camera access follows the official grasp demo (github.com/superb-b/G2-robot-grasp-demo,
robot_control.py): gdk_init() -> Camera() -> get_latest_image(CameraType.kHeadColor, timeout_ms),
color arrives as JPEG bytes, depth (kHeadDepth) as uint16 millimeters. Color and depth are not
time-synchronized on the G2.

Voice uses agibot_gdk.Interaction (robotfaq.vercel.app/docs/G2-python-api): set_language, play_tts,
set_call_mode + get_asr_text. Their exact runtime behavior is not documented; this wrapper is defensive
and robot/check_robot.py --speech tests it first.

Before running: source ~/app/env.sh && source ~/app/gdk/scripts/env.sh
"""
from __future__ import annotations

import time

import cv2
import numpy as np


class G2Session:
    """Owns gdk_init()/gdk_release(). Use as a context manager."""

    def __init__(self):
        import agibot_gdk as gdk  # only available on the robot
        self.gdk = gdk
        res = gdk.gdk_init()
        if res != gdk.GDKRes.kSuccess:
            raise RuntimeError(f"gdk_init failed: {res}")
        self.camera: G2Camera | None = None
        self.voice: G2Voice | None = None

    def open_camera(self, **kw) -> "G2Camera":
        self.camera = G2Camera(self.gdk, **kw)
        return self.camera

    def open_voice(self, **kw) -> "G2Voice":
        self.voice = G2Voice(self.gdk, **kw)
        return self.voice

    def close(self) -> None:
        for part in (self.voice, self.camera):
            try:
                if part:
                    part.close()
            except Exception as e:  # never block the release
                print(f"[g2] close failed: {e!r}")
        self.gdk.gdk_release()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def decode_color(img) -> np.ndarray | None:
    """GDK Image -> BGR. Handles JPEG/PNG bytes (the G2 head color camera sends JPEG) and raw pixels.

    Genie-02 GDK v2.1.0 manual, 5.2.4: Image.encoding is "UNCOMPRESSED" | "JPEG" | "PNG" and
    Image.color_format is "RGB" | "BGR" | "GRAY8"; older/newer GDKs may use ROS-style "rgb8"/"bgr8".
    """
    data = bytes(img.data)
    enc = str(getattr(img, "encoding", "")).lower()
    fmt = str(getattr(img, "color_format", "")).lower()
    if data[:2] == b"\xff\xd8" or data[:4] == b"\x89PNG" or enc in ("jpeg", "jpg", "png") \
            or "jpeg" in enc or "jpg" in enc:
        return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    h, w = int(img.height), int(img.width)
    arr = np.frombuffer(data, np.uint8)
    if arr.size == h * w * 3:
        arr = arr.reshape(h, w, 3)
        is_rgb = fmt == "rgb" or (not fmt and "rgb" in enc)
        return cv2.cvtColor(arr, cv2.COLOR_RGB2BGR) if is_rgb else arr.copy()
    if arr.size == h * w:
        return cv2.cvtColor(arr.reshape(h, w), cv2.COLOR_GRAY2BGR)
    return cv2.imdecode(arr, cv2.IMREAD_COLOR)  # last resort: some other compressed format


def decode_depth_m(img) -> np.ndarray:
    """GDK depth Image (uint16 mm, as in the grasp demo) -> float32 meters.

    The head depth arrives already registered to the color picture (lab 2026-12-18: depth and color outlines
    0 px apart; scale within 0.4 % up to 2.5 m on the floor), so it is used pixel for pixel with color and
    no scale correction. docs/reports/2026-12-18-lab-camera-calibration.md
    """
    d = np.frombuffer(bytes(img.data), np.uint16).reshape(int(img.height), int(img.width))
    return d.astype(np.float32) * 0.001


class G2Camera:
    def __init__(self, gdk, depth: bool = True, timeout_ms: float = 500.0, warmup_s: float = 3.0):
        self.gdk, self.use_depth, self.timeout = gdk, depth, float(timeout_ms)
        self.cam = gdk.Camera()
        time.sleep(warmup_s)  # GDK manual 5.2.4: wait ~3 s after creating Camera()

    def read(self) -> tuple[np.ndarray | None, np.ndarray | None, int]:
        """(bgr, depth_m or None, timestamp_ns). bgr is None if no frame arrived in time."""
        try:
            img = self.cam.get_latest_image(self.gdk.CameraType.kHeadColor, self.timeout)
        except RuntimeError:
            return None, None, 0
        if img is None:
            return None, None, 0
        bgr = decode_color(img)
        depth = None
        if self.use_depth:
            try:
                d = self.cam.get_latest_image(self.gdk.CameraType.kHeadDepth, self.timeout)
                depth = decode_depth_m(d) if d is not None else None
            except (RuntimeError, ValueError):
                depth = None
        return bgr, depth, int(getattr(img, "timestamp_ns", 0))

    def intrinsics(self) -> dict | None:
        """Head color camera calibration from the robot: {fx, fy, cx, cy, width, distortion}, or None.

        GDK 4.2.5+ Camera.get_camera_intrinsic(kHeadColor): intrinsic = [fx, fy, cx, cy] for the 640x400
        stream. Read-only; older GDKs without it return None.
        """
        fn = getattr(self.cam, "get_camera_intrinsic", None)
        if fn is None:
            return None
        try:
            k = fn(self.gdk.CameraType.kHeadColor)
            fx, fy, cx, cy = (float(v) for v in list(k.intrinsic)[:4])
            w = 640
            try:
                shape = self.cam.get_image_shape(self.gdk.CameraType.kHeadColor)
                w = int(shape[0])
            except Exception:
                pass
        except Exception as e:
            print(f"[g2] camera intrinsics not available: {e!r}")
            return None
        if not (100 < fx < 2000 and 0 < cx < 2 * w):
            print(f"[g2] camera intrinsics implausible, ignored: fx={fx} cx={cx}")
            return None
        return {"fx": fx, "fy": fy, "cx": cx, "cy": cy, "width": w,
                "distortion": [float(v) for v in list(getattr(k, "distortion", []))[:5]]}

    def close(self) -> None:
        self.cam.close_camera()


class G2Voice:
    def __init__(self, gdk, english: bool = True, volume: int | None = None, listen: bool = False):
        self.gdk = gdk
        self.it = gdk.Interaction()
        time.sleep(1.0)
        if english:
            self.it.set_language(gdk.Language.kLanguageEnglish)
        if volume is not None:
            self.it.set_volume(int(volume))
        self.listening = False
        self._last = None
        if listen:
            self.it.set_call_mode(True)  # continuous listening, no wake word needed (per API table)
            self.listening = True

    def say(self, text: str) -> None:
        self.it.play_tts(text)

    def poll(self) -> str | None:
        """New recognized text since the last call, or None."""
        try:
            raw = self.it.get_asr_text()
        except RuntimeError:
            return None
        text = raw if isinstance(raw, str) else getattr(raw, "text", None) or (str(raw) if raw else None)
        text = (text or "").strip()
        if not text or text == self._last:
            return None
        self._last = text
        return text

    def status(self) -> str:
        try:
            return str(self.it.get_func_status())
        except RuntimeError as e:
            return f"error: {e}"

    def close(self) -> None:
        if self.listening:
            self.it.set_call_mode(False)
