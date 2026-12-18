#!/usr/bin/env python3
"""Standalone G2 Shirt Color app: camera -> YOLO + our module -> sentence -> speech / browser page.

Runs on the robot without a PC (source g2), and the same code runs on a laptop for testing
(source webcam / folder / video).

Triggers (all lead to a 5-frame burst and one spoken/printed sentence):
  * robot speech recognition (--asr gdk): any recognized text containing "my name is X" / "I'm X"
  * browser page http://<host>:5001 (text box or Trigger button)
  * terminal: type a line and press Enter

Examples
  robot:   python3 g2_app.py --source g2 --tts gdk --asr gdk --mode continuous --every 3
  robot (text only, no speech):   python3 g2_app.py --source g2 --tts print
  laptop:  python g2_app.py --source webcam
           python g2_app.py --source outputs/samples --mode on_demand
"""
from __future__ import annotations

import argparse
import json
import queue
import sys
import threading
import time
from pathlib import Path

import cv2
import numpy as np

from g2_shirt_color import ShirtColorYOLO, compact, load_config, parse_name, target_person
from g2_shirt_color.gesture import GateConfig, GestureTrigger, is_greeting_answer, make_backend
from g2_shirt_color.intents import extract_introduction
from g2_shirt_color.perception import build_perception
from g2_shirt_color.annotate import draw
from webview import WebView

EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


# --------------------------------------------------------------------------- frame sources
class OpenCVSource:
    def __init__(self, spec: str):
        idx = 0 if spec == "webcam" else int(spec) if spec.isdigit() else spec
        backend = cv2.CAP_DSHOW if sys.platform == "win32" and isinstance(idx, int) else cv2.CAP_ANY
        self.cap = cv2.VideoCapture(idx, backend)
        if not self.cap.isOpened():
            raise RuntimeError(f"cannot open {spec}")
        self.loop = not isinstance(idx, int)

    def read(self):
        ok, f = self.cap.read()
        if not ok and self.loop:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, f = self.cap.read()
        return (f if ok else None), None, time.time_ns()

    def close(self):
        self.cap.release()


class FolderSource:
    def __init__(self, folder: str, fps: float = 10.0):
        self.files = sorted(p for p in Path(folder).iterdir() if p.suffix.lower() in EXTS)
        if not self.files:
            raise RuntimeError(f"no images in {folder}")
        self.i, self.dt = 0, 1.0 / fps

    def read(self):
        time.sleep(self.dt)
        img = cv2.imread(str(self.files[self.i % len(self.files)]))
        self.i += 1
        return img, None, time.time_ns()

    def close(self):
        pass


# --------------------------------------------------------------------------- app
class App:
    def __init__(self, args):
        self.args = args
        over = {"model": {}, "depth": {"scale": 1.0}}  # G2 adapter delivers depth in meters
        if args.imgsz:
            over["model"]["imgsz"] = args.imgsz
        if args.model:
            over["model"]["path"] = args.model
        self.cfg = load_config(args.config, over)
        self.burst_n = self.cfg["smoothing"]["burst_frames"]
        self.sc = ShirtColorYOLO(self.cfg)
        self.triggers: queue.Queue = queue.Queue()
        self.speaking_until = 0.0
        self.out = Path(args.save_dir)
        self.out.mkdir(parents=True, exist_ok=True)
        self.log = open(self.out / "results.jsonl", "a", encoding="utf-8")
        self.log_lock = threading.Lock()
        self.session = None
        self.voice = None

        if args.source == "g2":
            from g2_adapter import G2Session
            self.session = G2Session()
            self.source = self.session.open_camera(depth=not args.no_depth)
            if not args.no_robot_intrinsics:
                k = self.source.intrinsics()
                pc = self.cfg.setdefault("perception", {})
                if k:
                    old = (pc.get("fx"), pc.get("cx"))
                    pc.update(fx=round(k["fx"], 2), cx=round(k["cx"], 2), calib_width=k["width"])
                    print(f"[camera] intrinsics from the robot: fx={k['fx']:.2f} cx={k['cx']:.2f} "
                          f"(width {k['width']}); config had fx={old[0]} cx={old[1]}")
                else:
                    print(f"[camera] robot intrinsics not available, using config fx={pc.get('fx')} cx={pc.get('cx')}")
            if args.tts == "gdk" or args.asr == "gdk":
                self.voice = self.session.open_voice(volume=args.volume, listen=args.asr == "gdk")
        elif Path(args.source).is_dir():
            self.source = FolderSource(args.source)
        else:
            self.source = OpenCVSource(args.source)

        # greeting -> wave (off by default; see g2_shirt_color/gesture.py and docs/plans/2026-12-18-lab-camera-plan.md)
        backend = make_backend(args.gesture, args.gesture_cmd, args.gesture_python, args.gesture_udp_port,
                               args.gesture_confirm_estop)
        self.gesture = None
        if backend:
            gate = GateConfig(min_distance_m=args.gesture_min_distance, require_distance=not args.gesture_allow_no_depth,
                              cooldown_s=args.gesture_cooldown)
            self.gesture = GestureTrigger(backend, gate, log=lambda m: print(m, flush=True))
            print(f"[gesture] wave after greetings: backend={backend.name} min_distance={gate.min_distance_m} m "
                  f"cooldown={gate.cooldown_s} s" + ("  ** MOVES THE ROBOT **" if backend.moves_robot else ""),
                  flush=True)

        # Packman dialogue with the local Llama (--dialogue llama). Ollama runs on the lab PC host; the g2dev
        # container uses --network host, so 127.0.0.1:11434 reaches it. Presets work even when Llama is down.
        self.agent = self.asker = None
        self.pending: dict = {}
        if args.dialogue == "llama":
            from g2_shirt_color.llm import AsyncAsker, LlmAgent, load_llm_config
            from g2_shirt_color.llm import make_backend as make_llm_backend
            over: dict = {}
            if args.llm_backend:
                over["backend"] = args.llm_backend
            if args.llm_model or args.llm_host:
                over["ollama"] = {k: v for k, v in (("model", args.llm_model), ("host", args.llm_host)) if v}
            lcfg = load_llm_config(args.llm_config, over)
            self.agent = LlmAgent(make_llm_backend(lcfg), lcfg, log_path=self.out / "conversations.jsonl")
            h = self.agent.backend.health()
            print(f"[llama] dialogue: backend={h.get('backend')} model={h.get('model')} ok={h.get('ok')}"
                  + ("" if h.get("ok") else f" ({h.get('error')}) -> greetings/small talk still work, other "
                     "questions get a short fallback"), flush=True)
            self.asker = AsyncAsker(self.agent, self.on_llm_answer, int(lcfg["queue_size"]))
            if h.get("ok"):  # load the model now, not at the first question (70b: up to ~1-2 min)
                threading.Thread(target=self._warm_up, daemon=True).start()

        self.web = None
        if args.port:
            self.web = WebView(args.port, on_trigger=lambda t: self.triggers.put(("web", t))).start()
            print(f"browser page: http://<this-host>:{args.port}")

    # ------------------------------------------------------------------ inputs
    def stdin_loop(self):
        for line in sys.stdin:
            self.triggers.put(("terminal", line.strip()))

    def asr_loop(self):
        while True:
            text = self.voice.poll()
            if text and time.time() > self.speaking_until:  # ignore our own speech
                self.triggers.put(("asr", text))
            time.sleep(0.25)

    # ------------------------------------------------------------------ outputs
    def say(self, sentence: str):
        print(f"ROBOT: {sentence}", flush=True)
        if self.args.tts == "gdk" and self.voice:
            self.speaking_until = time.time() + 1.0 + 0.08 * len(sentence)

            def run():
                try:
                    self.voice.say(sentence)
                except Exception as e:
                    print(f"[tts] failed: {e!r} (text output only)", flush=True)
            threading.Thread(target=run, daemon=True).start()

    def _warm_up(self):
        try:
            self.agent.backend.chat([{"role": "user", "content": "Say OK."}])
            print("[llama] model loaded", flush=True)
        except Exception as e:
            print(f"[llama] warm-up failed: {e!r}", flush=True)

    def write_result(self, rec: dict) -> None:
        with self.log_lock:
            self.log.write(json.dumps(rec) + "\n")
            self.log.flush()

    def on_llm_answer(self, a: dict) -> None:
        """Llama / preset answer (AsyncAsker thread): speak, log, web page, wave after a greeting."""
        base, r = self.pending.pop(a.get("request_id"), ({}, None))
        self.say(a["text"] or "Sorry, I can't answer that right now.")
        meta = a.get("meta") or {}
        rec = dict(base, sentence=a["text"], name=a.get("visitor_name") or base.get("name"),
                   dialogue={"intent": a.get("intent"), "ok": a["ok"], "fallback": a.get("fallback"),
                             "latency_ms": a.get("latency_ms"), "preset": meta.get("preset"),
                             "intent_source": meta.get("intent_source"), "error": a.get("error")})
        if self.gesture and r is not None and is_greeting_answer(a):
            rec["gesture"] = self.gesture.on_greeting(target_person(r), a.get("visitor_name"))
        self.write_result(rec)
        if self.web:
            self.web.update(result=rec, sentence=a["text"])

    def show(self, frame, result, lines=()):
        view = draw(frame, result, self.cfg["detection"]["kpt_conf"], lines) if result else frame
        if self.web:
            ok, jpg = cv2.imencode(".jpg", view, [cv2.IMWRITE_JPEG_QUALITY, 80])
            if ok:
                self.web.update(jpeg=jpg.tobytes())
        return view

    # ------------------------------------------------------------------ main loop
    def run(self):
        threading.Thread(target=self.stdin_loop, daemon=True).start()
        if self.args.asr == "gdk" and self.voice:
            threading.Thread(target=self.asr_loop, daemon=True).start()
        print("ready. Type 'my name is Anna' + Enter, use the browser page, or speak to the robot.", flush=True)

        burst, burst_name, burst_src, burst_text = None, None, None, ""
        rids = iter(range(1, 10 ** 9))
        last_trigger, n, last_result = 0.0, 0, None
        fps_t, fps = time.perf_counter(), 0.0
        while True:
            frame, depth, _ = self.source.read()
            if frame is None:
                time.sleep(0.05)
                continue
            n += 1
            # --- new trigger?
            try:
                if burst is not None:     # one question at a time; the next waits in the queue (never dropped)
                    raise queue.Empty
                src, text = self.triggers.get_nowait()
                name = extract_introduction(text)[0] if self.agent else parse_name(text)
                if not (text or "").strip():
                    pass
                elif src == "asr" and name is None and not self.args.any_utterance and not self.agent:
                    print(f"[asr] {text!r} (no name -> ignored)", flush=True)
                elif burst is None and (self.agent or time.time() - last_trigger > self.args.cooldown):
                    # Llama dialogue: every utterance is answered; the burst gives Llama a fresh observation
                    burst, burst_name, burst_src, burst_text = [], name, src, text
                    print(f"[{src}] {text!r} -> name {name}", flush=True)
            except queue.Empty:
                pass

            if burst is not None:
                burst.append((frame, depth))
                if len(burst) >= self.burst_n:
                    frames = [f for f, _ in burst]
                    depths = [d for _, d in burst]
                    r = self.sc.analyze_burst(frames, depths if all(d is not None for d in depths) else None,
                                              name=burst_name)
                    rec = dict(compact(r), source=burst_src, time=time.strftime("%Y-%m-%d %H:%M:%S"),
                               user=burst_text)
                    if self.agent:   # Packman dialogue: the answer comes from on_llm_answer()
                        self.agent.update_perception(build_perception(r, "g2_head_camera", self.cfg))
                        rid = f"{burst_src}-{next(rids)}"
                        self.pending[rid] = (rec, r)
                        if not self.asker.submit(burst_text, rid):
                            self.pending.pop(rid, None)
                            self.say("I'm still answering earlier questions, please wait.")
                    else:
                        self.say(r["sentence"])
                        if self.gesture and burst_name:  # a name -> the sentence is the greeting
                            rec["gesture"] = self.gesture.on_greeting(target_person(r), burst_name)
                        self.write_result(rec)
                    view = self.show(frame, r, [f"total {r['timings_ms']['total']:.0f} ms"])
                    stamp = time.strftime("%Y%m%d_%H%M%S")
                    cv2.imwrite(str(self.out / f"{stamp}_trigger.jpg"), view)
                    if self.args.save_raw:  # unannotated camera frame (+ depth): for offline color calibration
                        cv2.imwrite(str(self.out / f"{stamp}_raw.png"), frame)
                        if depth is not None:
                            np.save(self.out / f"{stamp}_depth.npy", np.asarray(depth, np.float32))
                    if self.web and not self.agent:
                        self.web.update(result=rec, sentence=r["sentence"])
                    last_result, last_trigger = r, time.time()
                    burst = None
                continue

            if self.args.mode == "continuous" and n % self.args.every == 0:
                r = self.sc(frame, depth, track=True)
                if self.agent:   # keep Llama's observation fresh between questions
                    self.agent.update_perception(build_perception(r, "g2_head_camera", self.cfg))
                now = time.perf_counter()
                fps = 0.9 * fps + 0.1 * (1.0 / max(now - fps_t, 1e-3)) if fps else 1.0 / max(now - fps_t, 1e-3)
                fps_t = now
                t = r["timings_ms"]
                self.show(frame, dict(r, sentence=""),
                          [f"{fps:.1f} results/s | yolo {t['yolo']:.0f} ms color {t['color']:.1f} ms total {t['total']:.0f} ms"])
                if self.web and last_result is None:
                    self.web.update(result=compact(r))
            elif self.args.mode == "on_demand" and n % 3 == 0:
                self.show(frame, None)

    def close(self):
        if self.asker:
            self.asker.stop()
        with self.log_lock:
            self.log.close()
        if self.web:
            self.web.stop()
        if self.session:
            self.session.close()
        else:
            self.source.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", default="g2", help="g2 | webcam | camera index | video file | image folder")
    ap.add_argument("--mode", default="continuous", choices=["continuous", "on_demand"])
    ap.add_argument("--every", type=int, default=3, help="continuous: process every k-th frame")
    ap.add_argument("--tts", default="print", choices=["print", "gdk"], help="gdk = robot speaks (play_tts)")
    ap.add_argument("--asr", default="none", choices=["none", "gdk"], help="gdk = listen via call mode")
    ap.add_argument("--any-utterance", action="store_true", help="react to speech without a name too")
    ap.add_argument("--volume", type=int, default=None)
    ap.add_argument("--no-depth", action="store_true")
    ap.add_argument("--cooldown", type=float, default=3.0, help="seconds between triggers")
    ap.add_argument("--port", type=int, default=5001, help="browser page port (0 = off)")
    ap.add_argument("--config")
    ap.add_argument("--no-robot-intrinsics", action="store_true",
                    help="use perception.fx/cx from the config instead of the robot's camera calibration")
    ap.add_argument("--imgsz", type=int)
    ap.add_argument("--model")
    ap.add_argument("--save-dir", default="outputs/app")
    d = ap.add_argument_group("dialogue")
    d.add_argument("--dialogue", default="template", choices=["template", "llama"],
                   help="template = fixed sentence after a name (as before); llama = Packman dialogue with the "
                        "local Llama: greeting / small-talk presets, questions answered by Llama")
    d.add_argument("--llm-config", help="LLM config (default configs/llm.yaml)")
    d.add_argument("--llm-model", help="Ollama model, e.g. llama3.3:70b")
    d.add_argument("--llm-host", help="Ollama URL (default http://127.0.0.1:11434)")
    d.add_argument("--llm-backend", choices=["ollama", "openai_compat", "mock"], help="tests: mock")
    g = ap.add_argument_group("greeting gesture (off by default; the command/python backends MOVE THE ROBOT)")
    g.add_argument("--gesture", default="off", choices=["off", "dry-run", "command", "python", "udp"],
                   help="what to do after a greeting: dry-run = only log; command/python = the lab's wave code; "
                        "udp = g2-gestures simulation app")
    g.add_argument("--gesture-cmd", default="", help="command backend: shell command that performs one wave")
    g.add_argument("--gesture-python", default="", help="python backend: FILE.py:FUNCTION that performs one wave")
    g.add_argument("--gesture-udp-port", type=int, default=47121)
    g.add_argument("--gesture-min-distance", type=float, default=1.5,
                   help="wave only if the target person is at least this far (meters, from depth)")
    g.add_argument("--gesture-cooldown", type=float, default=15.0, help="seconds between two waves")
    g.add_argument("--gesture-allow-no-depth", action="store_true",
                   help="also wave when the distance is unknown (simulation / tests only)")
    g.add_argument("--gesture-confirm-estop", action="store_true",
                   help="required for command/python: a person stands at the emergency stop, nobody within reach")
    ap.add_argument("--save-raw", action="store_true",
                    help="on each answer also save the raw frame (<time>_raw.png) and depth in meters (<time>_depth.npy)")
    args = ap.parse_args()

    app = App(args)
    try:
        app.run()
    except KeyboardInterrupt:
        pass
    finally:
        app.close()


if __name__ == "__main__":
    main()
