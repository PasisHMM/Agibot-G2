"""g2_adapter with the fake agibot_gdk (tests/fake_gdk) - the real SDK exists only on the robot."""
import sys
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).parent / "fake_gdk"))

from g2_adapter import G2Session, decode_color, decode_depth_m  # noqa: E402


def test_decode_jpeg_raw_and_depth():
    bgr = np.zeros((40, 64, 3), np.uint8)
    bgr[..., 2] = 200
    jpg = cv2.imencode(".jpg", bgr)[1].tobytes()
    out = decode_color(SimpleNamespace(data=jpg, width=64, height=40, encoding="jpeg"))
    assert out.shape == (40, 64, 3) and out[..., 2].mean() > 190
    rgb = bgr[..., ::-1].copy()
    out = decode_color(SimpleNamespace(data=rgb.tobytes(), width=64, height=40, encoding="rgb8"))
    assert np.array_equal(out, bgr)
    # GDK v2.1.0 style: encoding UNCOMPRESSED + color_format RGB / BGR, and PNG bytes
    raw = SimpleNamespace(data=rgb.tobytes(), width=64, height=40, encoding="UNCOMPRESSED", color_format="RGB")
    assert np.array_equal(decode_color(raw), bgr)
    raw = SimpleNamespace(data=bgr.tobytes(), width=64, height=40, encoding="UNCOMPRESSED", color_format="BGR")
    assert np.array_equal(decode_color(raw), bgr)
    png = cv2.imencode(".png", bgr)[1].tobytes()
    assert np.array_equal(decode_color(SimpleNamespace(data=png, width=64, height=40, encoding="PNG")), bgr)
    d = decode_depth_m(SimpleNamespace(data=np.full((4, 5), 1500, np.uint16).tobytes(), width=5, height=4))
    assert np.allclose(d, 1.5)


def test_session_camera_voice(tmp_path, monkeypatch):
    asr = tmp_path / "asr.txt"
    monkeypatch.setenv("FAKE_GDK_ASR_FILE", str(asr))
    with G2Session() as s:
        cam = s.open_camera(warmup_s=0)
        bgr, depth, ts = cam.read()
        assert bgr.shape == (400, 640, 3) and np.allclose(depth, 2.0) and ts > 0
        v = s.open_voice(listen=True)
        assert v.poll() is None
        asr.write_text("my name is Anna")
        assert v.poll() == "my name is Anna"
        assert v.poll() is None  # same text is not repeated
        v.say("hello")
        assert v.it.spoken == ["hello"]


def test_camera_intrinsics_from_robot():
    with G2Session() as s:
        k = s.open_camera(warmup_s=0).intrinsics()
    assert round(k["fx"], 1) == 306.4 and round(k["cx"], 1) == 322.0 and k["width"] == 640 and len(k["distortion"]) == 5
