#!/usr/bin/env python3
"""ROS 2 Jazzy node for G2 Shirt Color.

Subscribes:  <image_topic> (sensor_msgs/Image), optional <depth_topic> (sensor_msgs/Image),
             /shirt_color/utterance (std_msgs/String, e.g. "Hi Genie, my name is Anna")
Publishes:   /shirt_color/result (std_msgs/String, JSON; key "perception" = schema 1.0, see
             g2_shirt_color/perception.py), /shirt_color/sentence (std_msgs/String),
             /shirt_color/annotated (sensor_msgs/Image, bgr8)
Service:     /shirt_color/trigger (std_srvs/Trigger) -> burst analysis, sentence in the response

Modes: continuous (every k-th frame, tracking + smoothing) or on_demand (only utterance / service).
Triggers always answer from a burst of `burst_frames` new frames.

Run:  python3 ros2_node.py --ros-args -p image_topic:=/genie_sim/head_front_camera_rgb -p mode:=continuous

Extra parameters (2026-12-14, all optional):
  source (isaac_sim)          perception "source" field
  device ("")                 YOLO device override: cpu | 0 (empty = config model.device)
  respond_to_utterance (true) false when llm_bridge.py answers /shirt_color/utterance (no double answers)
  raw_dir / raw_every         also save raw camera frames (every N processed frames)
  perception_log              append every published perception record (JSONL)
  metrics_csv                 per-frame timings / FPS / people count (CSV)
  max_saved_frames (2000)     storage limit for saved raw + annotated frames
"""
from __future__ import annotations

import csv
import json
import os
import sys
import threading
import time
from pathlib import Path

import cv2
import numpy as np
import rclpy
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup, ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image
from std_msgs.msg import String
from std_srvs.srv import Trigger

from g2_shirt_color import ShirtColorYOLO, compact, load_config, parse_name
from g2_shirt_color.perception import build_perception
from g2_shirt_color.annotate import draw
from ros_image import bgr_to_fields, depth_to_meters, image_to_bgr


class ShirtColorNode(Node):
    def __init__(self) -> None:
        super().__init__("shirt_color")
        p = self.declare_parameter
        self.image_topic = p("image_topic", "/genie_sim/head_front_camera_rgb").value
        self.depth_topic = p("depth_topic", "").value
        config = p("config", "").value
        self.mode = p("mode", "continuous").value
        self.every_k = max(1, int(p("every_k", 1).value))
        imgsz = int(p("imgsz", 0).value)
        model = p("model", "").value
        self.publish_annotated = bool(p("publish_annotated", True).value)
        self.save_dir = p("save_dir", "").value
        self.save_every = int(p("save_every", 0).value)
        burst = int(p("burst_frames", 0).value)
        self.trigger_timeout = float(p("trigger_timeout_s", 5.0).value)
        self.requires_name = bool(p("utterance_requires_name", True).value)
        self.source = p("source", "isaac_sim").value
        device = p("device", "").value
        self.respond_utt = bool(p("respond_to_utterance", True).value)
        self.raw_dir = p("raw_dir", "").value
        self.raw_every = int(p("raw_every", 0).value)
        perception_log = p("perception_log", "").value
        metrics_csv = p("metrics_csv", "").value
        self.max_saved = int(p("max_saved_frames", 2000).value)
        self.stall_s = float(p("stall_resubscribe_s", 5.0).value)  # 0 = no camera watchdog
        self.max_resub = int(p("stall_restart_after", 2).value)   # failed re-subscribes before a process restart
        # no FIRST frame this long although the camera topic has a publisher -> same recovery (0 = off)
        self.first_frame_s = float(p("first_frame_timeout_s", 20.0).value)
        self.n_saved = 0
        if self.mode not in ("continuous", "on_demand"):
            raise ValueError("mode must be 'continuous' or 'on_demand'")

        over = {"model": {}, "depth": {"scale": 1.0}}  # depth is converted to meters here
        if imgsz:
            over["model"]["imgsz"] = imgsz
        if model:
            over["model"]["path"] = model
        if device:
            over["model"]["device"] = device
        self.cfg = load_config(config or None, over)
        self.burst_n = burst or self.cfg["smoothing"]["burst_frames"]
        self.sc = ShirtColorYOLO(self.cfg)
        self.sc(np.zeros((400, 640, 3), np.uint8))  # warm-up so the first trigger is not slow
        for d in (self.save_dir, self.raw_dir):
            if d:
                Path(d).mkdir(parents=True, exist_ok=True)
        self.plog = open(perception_log, "a", encoding="utf-8") if perception_log else None
        self.mcsv, self.mwriter = None, None
        if metrics_csv:
            new = not Path(metrics_csv).exists()
            self.mcsv = open(metrics_csv, "a", newline="", encoding="utf-8")
            self.mwriter = csv.writer(self.mcsv)
            if new:
                self.mwriter.writerow(["time", "n", "trigger", "people", "ok_people", "target_color",
                                       "yolo_ms", "torso_ms", "color_ms", "total_ms", "fps"])
        self.fps, self.last_t = 0.0, None
        self.get_logger().info(f"YOLO device: {self.sc.device_info()} (config model.device="
                               f"{self.cfg['model']['device']})")

        self.cv = threading.Condition()
        self.latest = None        # (bgr, depth, stamp, seq)
        self.latest_depth = None
        self.seq = 0
        self.burst = None         # dict(name, frames, depths, done Event, result)
        self.n_processed = 0

        sensor_cb = MutuallyExclusiveCallbackGroup()
        self.sensor_cb = sensor_cb
        self.sub_image = self.create_subscription(Image, self.image_topic, self.on_image, qos_profile_sensor_data,
                                                  callback_group=sensor_cb)
        self.last_frame_t = time.monotonic()
        self.n_resub = 0
        if self.depth_topic:
            self.create_subscription(Image, self.depth_topic, self.on_depth, qos_profile_sensor_data,
                                     callback_group=sensor_cb)
        trig_cb = ReentrantCallbackGroup()
        self.create_subscription(String, "/shirt_color/utterance", self.on_utterance, 10, callback_group=trig_cb)
        self.create_service(Trigger, "/shirt_color/trigger", self.on_trigger, callback_group=trig_cb)
        self.pub_result = self.create_publisher(String, "/shirt_color/result", 10)
        self.pub_sentence = self.create_publisher(String, "/shirt_color/sentence", 10)
        self.pub_annot = self.create_publisher(Image, "/shirt_color/annotated", 2)

        self.running = True
        self.worker = threading.Thread(target=self.work, daemon=True)
        self.worker.start()
        self.get_logger().info(
            f"ready: image={self.image_topic} depth={self.depth_topic or '-'} mode={self.mode} "
            f"every_k={self.every_k} imgsz={self.cfg['model']['imgsz']} model={self.cfg['model']['path']}")

    # ------------------------------------------------------------ inputs
    def on_image(self, msg: Image) -> None:
        try:
            bgr = image_to_bgr(msg)
        except ValueError as e:
            self.get_logger().error(str(e), throttle_duration_sec=5.0)
            return
        with self.cv:
            self.seq += 1
            self.n_resub = 0
            self.last_frame_t = time.monotonic()
            self.latest = (bgr, self.latest_depth, msg.header, self.seq)
            self.cv.notify_all()
        if self.seq == 1:  # proves which camera / encoding / size reaches YOLO, and catches black frames
            mean = float(bgr.mean())
            self.get_logger().info(f"first frame: {msg.width}x{msg.height} encoding={msg.encoding} "
                                   f"frame_id={msg.header.frame_id!r} mean brightness {mean:.1f}")
            if mean < 3.0:
                self.get_logger().warn("BLACK FRAME: the first camera image is (almost) black")

    def on_depth(self, msg: Image) -> None:
        try:
            self.latest_depth = depth_to_meters(msg)
        except ValueError as e:
            self.get_logger().error(str(e), throttle_duration_sec=5.0)

    def camera_stalled(self) -> bool:
        """True when the watchdog should act: frames stopped for stall_s, or the first frame never came within
        first_frame_timeout_s while the camera topic has a publisher (seen 2026-12-16: the topic ran at 40 Hz,
        a fresh process received it, this node got nothing from its start)."""
        if self.stall_s <= 0:
            return False
        waited = time.monotonic() - self.last_frame_t
        if self.seq > 0:
            return waited > self.stall_s
        if self.first_frame_s <= 0:
            return False
        if self.count_publishers(self.image_topic) == 0:
            self.last_frame_t = time.monotonic()  # the simulation is not publishing yet: nothing to recover
            return False
        return waited > (self.first_frame_s if self.n_resub == 0 else self.stall_s)

    def resubscribe(self) -> None:
        """Camera watchdog: frames were arriving and then stopped. Seen in Isaac Sim runs: the topic keeps
        publishing (a new process receives it) but this process's DDS reader gets nothing. First recreate the
        image subscription; if that does not bring frames back, restart this process (fresh DDS participant)."""
        if self.max_resub > 0 and self.n_resub >= self.max_resub:
            self.restart_process()
        self.n_resub += 1
        if self.seq > 0:
            self.get_logger().warn(f"no camera frame for {self.stall_s:.0f} s on {self.image_topic} after "
                                   f"{self.seq} frames -> re-subscribing (#{self.n_resub})")
        else:
            self.get_logger().warn(f"no first camera frame on {self.image_topic} although it has a publisher "
                                   f"-> re-subscribing (#{self.n_resub})")
        try:
            self.destroy_subscription(self.sub_image)
        except Exception as e:
            self.get_logger().error(f"could not drop the old image subscription: {e!r}")
        self.sub_image = self.create_subscription(Image, self.image_topic, self.on_image, qos_profile_sensor_data,
                                                  callback_group=self.sensor_cb)

    def restart_process(self) -> None:
        """Replace this process with a fresh copy (same pid, arguments, log files): new rclpy context and DDS
        participant. Output files are opened in append mode, so the run's logs simply continue."""
        self.get_logger().error(f"camera frames did not come back after {self.n_resub} re-subscribes "
                                f"-> restarting the YOLO node (fresh ROS 2 connection)")
        for fh in (self.plog, self.mcsv):
            try:
                if fh:
                    fh.flush()
            except Exception:
                pass
        sys.stdout.flush()
        sys.stderr.flush()
        os.execv(sys.executable, [sys.executable] + sys.argv)

    def start_burst(self, name: str | None) -> dict:
        b = {"name": name, "frames": [], "depths": [], "done": threading.Event(), "result": None}
        with self.cv:
            self.burst = b
            self.cv.notify_all()
        return b

    def on_utterance(self, msg: String) -> None:
        name = parse_name(msg.data)
        self.get_logger().info(f"utterance {msg.data!r} -> name {name}")
        if not self.respond_utt:
            return  # llm_bridge.py answers utterances; avoid two answers
        if name is None and self.requires_name:
            return
        self.start_burst(name)

    def on_trigger(self, request, response):
        b = self.start_burst(None)
        if b["done"].wait(self.trigger_timeout) and b["result"] is not None:
            response.success = True
            response.message = b["result"]["sentence"]
        else:
            response.success = False
            response.message = f"no camera frames within {self.trigger_timeout:.1f} s on {self.image_topic}"
        return response

    # ------------------------------------------------------------ processing (single thread)
    def work(self) -> None:
        last_seq = 0
        while self.running and rclpy.ok():
            with self.cv:
                self.cv.wait_for(lambda: not self.running or (self.latest and self.latest[3] != last_seq), 0.5)
                if not self.latest or self.latest[3] == last_seq:
                    if self.running and self.camera_stalled():
                        self.last_frame_t = time.monotonic()  # next retry after another stall_s
                        self.resubscribe()
                    continue
                bgr, depth, header, last_seq = self.latest
                burst = self.burst
            try:
                if burst is not None:
                    burst["frames"].append(bgr)
                    burst["depths"].append(depth)
                    if len(burst["frames"]) >= self.burst_n:
                        depths = burst["depths"] if all(d is not None for d in burst["depths"]) else None
                        r = self.sc.analyze_burst(burst["frames"], depths, name=burst["name"])
                        self.publish(r, bgr, header, trigger=True)
                        burst["result"] = r
                        burst["done"].set()
                        with self.cv:
                            if self.burst is burst:
                                self.burst = None
                elif self.mode == "continuous" and last_seq % self.every_k == 0:
                    r = self.sc(bgr, depth, track=True)
                    self.publish(r, bgr, header, trigger=False)
            except Exception as e:  # keep the node alive, report the error
                import traceback
                self.get_logger().error(f"processing failed: {e!r}\n{traceback.format_exc()}")

    def publish(self, r: dict, bgr, header, trigger: bool) -> None:
        self.n_processed += 1
        now = time.time()
        if not trigger:
            if self.last_t is not None:
                inst = 1.0 / max(now - self.last_t, 1e-3)
                self.fps = inst if not self.fps else 0.9 * self.fps + 0.1 * inst
            self.last_t = now
        out = compact(r)
        stamp_s = header.stamp.sec + header.stamp.nanosec * 1e-9
        out.update(trigger=trigger, mode=self.mode,
                   stamp={"sec": header.stamp.sec, "nanosec": header.stamp.nanosec}, frame_id=header.frame_id)
        out["perception"] = build_perception(r, self.source, self.cfg, timestamp=now, frame_stamp=round(stamp_s, 3),
                                             frame_id=header.frame_id, fps=self.fps)
        self.pub_result.publish(String(data=json.dumps(out)))
        if self.plog:
            self.plog.write(json.dumps(dict(out["perception"], trigger=trigger,
                                            sentence=r.get("sentence") if trigger else None)) + "\n")
            self.plog.flush()
        t = r["timings_ms"]
        if self.mwriter:
            tp = next((q for q in r["persons"] if q["person"] == r["target"]), None)
            self.mwriter.writerow([round(now, 3), self.n_processed, int(trigger), len(r["persons"]),
                                   sum(q["status"] == "ok" for q in r["persons"]),
                                   tp.get("upper_color") if tp else "", t.get("yolo"), t.get("torso"),
                                   t.get("color"), t.get("total"), round(self.fps, 2)])
            self.mcsv.flush()
        if (self.raw_dir and self.raw_every and self.n_processed % self.raw_every == 0
                and self.n_saved < self.max_saved):
            cv2.imwrite(str(Path(self.raw_dir) / f"{time.strftime('%Y%m%d_%H%M%S')}_{self.n_processed:05d}.png"), bgr)
            self.n_saved += 1
        if trigger:
            self.pub_sentence.publish(String(data=r["sentence"]))
            t = r["timings_ms"]
            self.get_logger().info(f"ROBOT: {r['sentence']}  votes={r.get('burst', {}).get('votes')}  "
                                   f"({t['total']:.0f} ms)")
        need_img = self.publish_annotated or self.save_dir
        if not need_img:
            return
        t = r["timings_ms"]
        line = (f"{self.fps:.1f} FPS  yolo {t['yolo']:.0f} ms  color {t['color']:.1f}  total {t['total']:.0f} ms"
                f"  people {len(r['persons'])}")
        view = draw(bgr, r if trigger else dict(r, sentence=""), self.cfg["detection"]["kpt_conf"], [line],
                    self.cfg.get("annotate"))
        if self.publish_annotated:
            msg = Image(**bgr_to_fields(view))
            msg.header = header
            self.pub_annot.publish(msg)
        if self.save_dir and self.n_saved < self.max_saved and (
                trigger or (self.save_every and self.n_processed % self.save_every == 0)):
            self.n_saved += 1
            stamp = time.strftime("%Y%m%d_%H%M%S") + f"_{self.n_processed:05d}"
            tag = "trigger" if trigger else "frame"
            cv2.imwrite(str(Path(self.save_dir) / f"{stamp}_{tag}.jpg"), view)
            if trigger:
                (Path(self.save_dir) / f"{stamp}_{tag}.json").write_text(json.dumps(out, indent=2))

    def destroy_node(self) -> None:
        self.running = False
        for fh in (self.plog, self.mcsv):
            if fh:
                fh.close()
        with self.cv:
            self.cv.notify_all()
        super().destroy_node()


def main() -> None:
    rclpy.init()
    node = ShirtColorNode()
    ex = MultiThreadedExecutor(num_threads=4)
    ex.add_node(node)
    try:
        ex.spin()
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
