#!/usr/bin/env python3
"""Publish an image folder, a video file or a camera as sensor_msgs/Image (stands in for the robot camera).

Usage:
  python3 replay_publisher.py --source outputs/samples --rate 10
  python3 replay_publisher.py --source clip.mp4 --topic /genie_sim/head_front_camera_rgb --size 640x400
  python3 replay_publisher.py --source 0              # camera index (Linux /dev/video0)
Options: --encoding rgb8|bgr8 (Isaac Sim publishes rgb8), --depth-topic T --depth-m 2.0 (constant fake depth),
         --once (stop after the folder/video ends instead of looping)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import cv2
import numpy as np
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image

EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def frames(source: str, loop: bool):
    if source.isdigit() or Path(source).is_file():
        while True:
            cap = cv2.VideoCapture(int(source) if source.isdigit() else source)
            if not cap.isOpened():
                sys.exit(f"cannot open {source}")
            while True:
                ok, f = cap.read()
                if not ok:
                    break
                yield f
            cap.release()
            if not loop or source.isdigit():
                return
    files = sorted(p for p in Path(source).iterdir() if p.suffix.lower() in EXTS)
    if not files:
        sys.exit(f"no images in {source}")
    while True:
        for p in files:
            img = cv2.imread(str(p))
            if img is not None:
                yield img
        if not loop:
            return


def fit(img: np.ndarray, size: tuple[int, int] | None) -> np.ndarray:
    """Letterbox to WxH (keeps aspect ratio), like a fixed-resolution robot camera."""
    if not size:
        return img
    w, h = size
    s = min(w / img.shape[1], h / img.shape[0])
    r = cv2.resize(img, (int(img.shape[1] * s), int(img.shape[0] * s)), interpolation=cv2.INTER_AREA)
    out = np.zeros((h, w, 3), np.uint8)
    y, x = (h - r.shape[0]) // 2, (w - r.shape[1]) // 2
    out[y:y + r.shape[0], x:x + r.shape[1]] = r
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--topic", default="/genie_sim/head_front_camera_rgb")
    ap.add_argument("--rate", type=float, default=10.0)
    ap.add_argument("--encoding", default="rgb8", choices=["rgb8", "bgr8"])
    ap.add_argument("--size", help="WxH, e.g. 640x400 (G2 head camera)")
    ap.add_argument("--frame-id", default="head_front_camera")
    ap.add_argument("--depth-topic", default="")
    ap.add_argument("--depth-m", type=float, default=2.0)
    ap.add_argument("--once", action="store_true")
    args, ros_args = ap.parse_known_args()
    size = tuple(int(v) for v in args.size.lower().split("x")) if args.size else None

    rclpy.init(args=ros_args)
    node = Node("replay_publisher")
    pub = node.create_publisher(Image, args.topic, 10)
    dpub = node.create_publisher(Image, args.depth_topic, 10) if args.depth_topic else None
    gen = frames(args.source, loop=not args.once)
    count = [0]

    def tick() -> None:
        try:
            f = fit(next(gen), size)
        except StopIteration:
            node.get_logger().info(f"source finished after {count[0]} frames")
            raise SystemExit
        if args.encoding == "rgb8":
            f = cv2.cvtColor(f, cv2.COLOR_BGR2RGB)
        h, w = f.shape[:2]
        msg = Image(height=h, width=w, encoding=args.encoding, is_bigendian=0, step=w * 3,
                    data=np.ascontiguousarray(f).tobytes())
        msg.header.stamp = node.get_clock().now().to_msg()
        msg.header.frame_id = args.frame_id
        pub.publish(msg)
        if dpub:
            d = np.full((h, w), int(args.depth_m * 1000), np.uint16)
            dm = Image(height=h, width=w, encoding="16UC1", is_bigendian=0, step=w * 2, data=d.tobytes())
            dm.header = msg.header
            dpub.publish(dm)
        count[0] += 1

    node.create_timer(1.0 / args.rate, tick)
    node.get_logger().info(f"publishing {args.source} on {args.topic} at {args.rate} Hz ({args.encoding})")
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, SystemExit):
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
