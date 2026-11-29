#!/usr/bin/env python3
"""ROS 2 Jazzy node for G2 Shirt Color.

Subscribes:  <image_topic> (sensor_msgs/Image), optional <depth_topic> (sensor_msgs/Image),
             /shirt_color/utterance (std_msgs/String, e.g. "Hi Genie, my name is Anna")
Publishes:   /shirt_color/result (std_msgs/String, JSON), /shirt_color/sentence (std_msgs/String),
             /shirt_color/annotated (sensor_msgs/Image, bgr8)
Service:     /shirt_color/trigger (std_srvs/Trigger) -> burst analysis, sentence in the response

Modes: continuous (every k-th frame, tracking + smoothing) or on_demand (only utterance / service).
Triggers always answer from a burst of `burst_frames` new frames.

Run:  python3 ros2_node.py --ros-args -p image_topic:=/genie_sim/head_front_camera_rgb -p mode:=continuous
"""
from __future__ import annotations

import json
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
        if self.mode not in ("continuous", "on_demand"):
            raise ValueError("mode must be 'continuous' or 'on_demand'")

        over = {"model": {}, "depth": {"scale": 1.0}}  # depth is converted to meters here
        if imgsz:
            over["model"]["imgsz"] = imgsz
        if model:
            over["model"]["path"] = model
        self.cfg = load_config(config or None, over)
        self.burst_n = burst or self.cfg["smoothing"]["burst_frames"]
        self.sc = ShirtColorYOLO(self.cfg)
        self.sc(np.zeros((400, 640, 3), np.uint8))  # warm-up so the first trigger is not slow
        if self.save_dir:
            Path(self.save_dir).mkdir(parents=True, exist_ok=True)

        self.cv = threading.Condition()
        self.latest = None        # (bgr, depth, stamp, seq)
        self.latest_depth = None
        self.seq = 0
        self.burst = None         # dict(name, frames, depths, done Event, result)
        self.n_processed = 0

        sensor_cb = MutuallyExclusiveCallbackGroup()
        self.create_subscription(Image, self.image_topic, self.on_image, qos_profile_sensor_data,
                                 callback_group=sensor_cb)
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
            self.latest = (bgr, self.latest_depth, msg.header, self.seq)
            self.cv.notify_all()

    def on_depth(self, msg: Image) -> None:
        try:
            self.latest_depth = depth_to_meters(msg)
        except ValueError as e:
            self.get_logger().error(str(e), throttle_duration_sec=5.0)

    def start_burst(self, name: str | None) -> dict:
        b = {"name": name, "frames": [], "depths": [], "done": threading.Event(), "result": None}
        with self.cv:
            self.burst = b
            self.cv.notify_all()
        return b

    def on_utterance(self, msg: String) -> None:
        name = parse_name(msg.data)
        self.get_logger().info(f"utterance {msg.data!r} -> name {name}")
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
                self.get_logger().error(f"processing failed: {e!r}")

    def publish(self, r: dict, bgr, header, trigger: bool) -> None:
        self.n_processed += 1
        out = compact(r)
        out.update(trigger=trigger, mode=self.mode,
                   stamp={"sec": header.stamp.sec, "nanosec": header.stamp.nanosec}, frame_id=header.frame_id)
        self.pub_result.publish(String(data=json.dumps(out)))
        if trigger:
            self.pub_sentence.publish(String(data=r["sentence"]))
            t = r["timings_ms"]
            self.get_logger().info(f"ROBOT: {r['sentence']}  votes={r.get('burst', {}).get('votes')}  "
                                   f"({t['total']:.0f} ms)")
        need_img = self.publish_annotated or self.save_dir
        if not need_img:
            return
        t = r["timings_ms"]
        line = f"yolo {t['yolo']:.0f} ms  torso {t['torso']:.1f}  color {t['color']:.1f}  total {t['total']:.0f} ms"
        view = draw(bgr, r if trigger else dict(r, sentence=""), self.cfg["detection"]["kpt_conf"], [line])
        if self.publish_annotated:
            msg = Image(**bgr_to_fields(view))
            msg.header = header
            self.pub_annot.publish(msg)
        if self.save_dir and (trigger or (self.save_every and self.n_processed % self.save_every == 0)):
            stamp = time.strftime("%Y%m%d_%H%M%S") + f"_{self.n_processed:05d}"
            tag = "trigger" if trigger else "frame"
            cv2.imwrite(str(Path(self.save_dir) / f"{stamp}_{tag}.jpg"), view)
            if trigger:
                (Path(self.save_dir) / f"{stamp}_{tag}.json").write_text(json.dumps(out, indent=2))

    def destroy_node(self) -> None:
        self.running = False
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
