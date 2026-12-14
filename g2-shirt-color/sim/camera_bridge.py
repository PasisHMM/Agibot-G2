#!/usr/bin/env python3
"""ROS 2 interface for the SIMULATED camera control (runs with the container's python3 + ROS 2 Jazzy).

  /g2sc/camera/cmd    std_msgs/String  in   e.g. "left 10", "up", "reset", "mode sweep", "look 2",
                                              '{"cmd": "set", "yaw": 90, "pitch": 10}'
  /g2sc/camera/state  std_msgs/String  out  JSON camera state (mode, yaw_deg, pitch_down_deg, ...), 2 Hz

Forwards to the Isaac Sim script over UDP 127.0.0.1:47110 (sim/camctl.py). Example:
  ros2 topic pub --once /g2sc/camera/cmd std_msgs/msg/String "{data: 'left 30'}"
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import rclpy  # noqa: E402
from rclpy.node import Node  # noqa: E402
from std_msgs.msg import String  # noqa: E402

from camctl import DEFAULT_PORT, send_command  # noqa: E402


def main() -> None:
    rclpy.init()
    node = Node("g2sc_camera_bridge")
    port = int(os.environ.get("G2SC_CAMERA_PORT", DEFAULT_PORT))
    pub = node.create_publisher(String, "/g2sc/camera/state", 10)

    def on_cmd(msg: String) -> None:
        st = send_command(msg.data, port)
        node.get_logger().info(f"{msg.data!r} -> {st.get('error') or (st.get('mode'), st.get('yaw_deg'), st.get('pitch_down_deg'))}")
        pub.publish(String(data=json.dumps(st)))

    node.create_subscription(String, "/g2sc/camera/cmd", on_cmd, 10)
    node.create_timer(0.5, lambda: pub.publish(String(data=json.dumps(send_command("state", port, timeout=0.3)))))
    node.get_logger().info(f"camera bridge ready: /g2sc/camera/cmd -> udp 127.0.0.1:{port}")
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
