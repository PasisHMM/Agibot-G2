"""Live laptop webcam with overlay, FPS and per-stage timings.

Usage: python run_webcam.py [--camera 0] [--imgsz 640] [--every 1] [--config ...]

Keys in the video window: q = quit, t = trigger (5-frame burst, no name), s = save frame.
Type a sentence in the terminal and press Enter (e.g. "Hi Genie, my name is Anna") to
simulate the voice trigger: the name is parsed and a burst analysis answers.
"""
from __future__ import annotations

import argparse
import json
import queue
import sys
import threading
import time
from collections import deque
from pathlib import Path

import cv2

from g2_shirt_color import ShirtColorYOLO, compact, load_config, parse_name
from g2_shirt_color.annotate import draw


def _stdin_reader(q: queue.Queue) -> None:
    for line in sys.stdin:
        q.put(line.strip())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--config")
    ap.add_argument("--imgsz", type=int)
    ap.add_argument("--model")
    ap.add_argument("--every", type=int, default=1, help="process every k-th frame")
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=720)
    ap.add_argument("--out", default="outputs/webcam")
    args = ap.parse_args()

    over = {"model": {}}
    if args.imgsz:
        over["model"]["imgsz"] = args.imgsz
    if args.model:
        over["model"]["path"] = args.model
    cfg = load_config(args.config, over)
    sc = ShirtColorYOLO(cfg)
    burst_n = cfg["smoothing"]["burst_frames"]

    backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
    cap = cv2.VideoCapture(args.camera, backend)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, args.width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, args.height)
    if not cap.isOpened():
        sys.exit(f"cannot open camera {args.camera}")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    utter: queue.Queue = queue.Queue()
    threading.Thread(target=_stdin_reader, args=(utter,), daemon=True).start()
    print("Type e.g. 'my name is Anna' + Enter to trigger. Window keys: q quit, t trigger, s save.")

    frame_i, fps_hist = 0, deque(maxlen=30)
    last, last_t = None, time.perf_counter()
    burst, burst_name, answer = None, None, ""
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frame_i += 1
        try:
            text = utter.get_nowait()
            burst, burst_name = [], parse_name(text)
            print(f"heard: {text!r} -> name: {burst_name}")
        except queue.Empty:
            pass

        if burst is not None:  # trigger active: collect frames, then answer
            burst.append(frame.copy())
            if len(burst) >= burst_n:
                r = sc.analyze_burst(burst, name=burst_name)
                answer = r["sentence"]
                print(f"ROBOT: {answer}   votes={r['burst']['votes']}  ({r['timings_ms']['total']:.0f} ms)")
                print(json.dumps(compact(r)["persons"])[:600])
                burst, burst_name = None, None

        if frame_i % args.every == 0:
            last = sc(frame, track=True)
            now = time.perf_counter()
            fps_hist.append(now - last_t)
            last_t = now
        if last is None:
            continue
        fps = len(fps_hist) / sum(fps_hist) if fps_hist else 0.0
        t = last["timings_ms"]
        lines = [f"FPS {fps:.1f} | yolo {t['yolo']:.0f} ms  torso {t['torso']:.1f}  color {t['color']:.1f}  "
                 f"total {t['total']:.0f} ms | imgsz {cfg['model']['imgsz']}"]
        if answer:
            lines.append(f"ROBOT: {answer}")
        view = draw(frame, dict(last, sentence=""), cfg["detection"]["kpt_conf"], lines)
        cv2.imshow("G2 Shirt Color", view)
        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            break
        if key == ord("t"):
            burst, burst_name = [], None
        if key == ord("s"):
            stamp = time.strftime("%Y%m%d_%H%M%S")
            cv2.imwrite(str(out / f"{stamp}_raw.jpg"), frame)
            cv2.imwrite(str(out / f"{stamp}_annotated.jpg"), view)
            print(f"saved {stamp}")
    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
