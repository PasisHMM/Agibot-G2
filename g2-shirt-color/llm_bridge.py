#!/usr/bin/env python3
"""Local Llama bridge: structured YOLO perception + user text -> grounded natural-language answer.

ROS 2 mode (default):
  subscribes  /shirt_color/result     (std_msgs/String JSON, key "perception" = schema 1.0)
              /shirt_color/utterance  (std_msgs/String, what the user says / types)
              /llm/query              (std_msgs/String, same as utterance; for scripts)
  publishes   /llm/response           (std_msgs/String JSON: request_id, user, text, ok, error, latency_ms, ...)
              /llm/status             (std_msgs/String JSON every 2 s: backend health, last latency)
  Independent of Isaac Sim: the same node works with the physical-robot perception later.
  The answer is text only. Nothing here moves the real robot.
  Optional (simulation): --gesture udp sends "play arm_wave" to the g2-gestures Isaac Sim app after every GREETING
  answer (the fixed "Nice to meet you <name>, ..." rule, never after free Llama text); --gesture dry-run only logs.

Without ROS (testing Llama separately, replay on a laptop):
  python3 llm_bridge.py --check                               # is Ollama up, is the model pulled?
  python3 llm_bridge.py --ask "What can you see?" --perception outputs/full_demo_X/perception.jsonl
  python3 llm_bridge.py --chat --perception perception.jsonl  # interactive, last record = "current"
Options: --config configs/llm.yaml --model llama3.1:8b --host http://127.0.0.1:11434 --backend mock
         --log conversations.jsonl --stdin (ROS mode: also read questions from this terminal)
"""
from __future__ import annotations

import argparse
import itertools
import json
import sys
import threading
import time
from pathlib import Path

from g2_shirt_color.gesture import GateConfig, GestureTrigger, is_greeting_answer
from g2_shirt_color.gesture import make_backend as make_gesture_backend
from g2_shirt_color.llm import AsyncAsker, LlmAgent, load_llm_config, make_backend


def load_perception_file(path: str, fresh: bool = True) -> dict | None:
    """Last perception record of a JSONL / JSON file. fresh=True re-stamps it as 'now' (replay)."""
    text = Path(path).read_text(encoding="utf-8").strip()
    if not text:
        return None
    rec = json.loads(text.splitlines()[-1]) if path.endswith(".jsonl") else json.loads(text)
    rec = rec.get("perception", rec)
    if fresh:
        rec = dict(rec, timestamp=time.time(), source=f"replay:{rec.get('source')}")
    return rec


def make_agent(args) -> LlmAgent:
    over: dict = {}
    if args.backend:
        over["backend"] = args.backend
    if args.model or args.host:
        over["ollama"] = {}
        if args.model:
            over["ollama"]["model"] = args.model
        if args.host:
            over["ollama"]["host"] = args.host
    if args.cpu:
        over.setdefault("ollama", {})["options"] = {"num_gpu": 0}
    cfg = load_llm_config(args.config, over)
    return LlmAgent(make_backend(cfg), cfg, log_path=args.log)


def answer_tag(a: dict) -> str:
    if not a["ok"]:
        return "FALLBACK" if a.get("fallback") else "ERROR"
    rule = (a.get("meta") or {}).get("rule")
    return {"greeting": "GREETING", "small_talk": "PRESET"}.get(rule, "LLM")


def print_answer(a: dict) -> None:
    tag = answer_tag(a)
    print(f"ROBOT ({tag}, {a['latency_ms']:.0f} ms): {a['text']}", flush=True)
    if not a["ok"]:
        print(f"   [llm error] {a.get('error')}", flush=True)


# ------------------------------------------------------------------------------------------ no ROS
def run_offline(args) -> int:
    agent = make_agent(args)
    if args.check:
        h = agent.backend.health()
        print(json.dumps(h, indent=1))
        if h.get("ok"):
            a = agent.ask("Say 'ready' in one word.")
            print_answer(a)
            print(json.dumps({"loaded_models": agent.backend.loaded()}, indent=1))
            return 0 if a["ok"] else 2
        return 1
    if args.perception:
        p = load_perception_file(args.perception)
        if p:
            agent.update_perception(p)
    if args.ask:
        print_answer(agent.ask(args.ask))
        return 0
    print("Type a question (empty line or Ctrl+D quits).")
    for line in sys.stdin:
        if not line.strip():
            break
        print_answer(agent.ask(line.strip()))
    return 0


# ------------------------------------------------------------------------------------------ ROS 2
def run_ros(args, ros_args) -> int:
    import rclpy
    from rclpy.node import Node
    from std_msgs.msg import String

    from g2_shirt_color.perception import build_perception

    rclpy.init(args=ros_args)
    node = Node("llm_bridge")
    agent = make_agent(args)
    pub = node.create_publisher(String, "/llm/response", 10)
    pub_status = node.create_publisher(String, "/llm/status", 10)
    ids = itertools.count(1)
    gesture = None
    if args.gesture != "off":  # simulation only: off / dry-run / udp (no robot-moving backends here)
        gesture = GestureTrigger(make_gesture_backend(args.gesture, udp_port=args.gesture_udp_port),
                                 GateConfig(require_distance=False, cooldown_s=args.gesture_cooldown),
                                 log=lambda m: node.get_logger().info(m))

    def on_answer(a: dict) -> None:
        msg = {k: a.get(k) for k in ("request_id", "time", "user", "text", "ok", "error", "fallback",
                                     "latency_ms", "backend", "model", "intent", "visitor_name")}
        msg["observation_status"] = a["context"]["observation_status"]
        pub.publish(String(data=json.dumps(msg, ensure_ascii=False)))
        node.get_logger().info(f"ROBOT ({answer_tag(a)} {a['latency_ms']:.0f} ms): {a['text']}"
                               + ("" if a["ok"] else f"  [error: {a.get('error')}]"))
        if gesture and is_greeting_answer(a):
            gesture.on_greeting(None, a.get("user"))

    asker = AsyncAsker(agent, on_answer, int(agent.cfg["queue_size"]))

    def ask(text: str, src: str) -> None:
        text = (text or "").strip()
        if not text:
            return
        rid = f"{src}-{next(ids)}"
        node.get_logger().info(f"[{src}] {text!r}")
        if not asker.submit(text, rid):
            pub.publish(String(data=json.dumps({"request_id": rid, "user": text, "ok": False, "busy": True,
                                                "text": "I'm still answering earlier questions, please wait.",
                                                "time": time.time()})))

    def on_result(msg: String) -> None:
        try:
            d = json.loads(msg.data)
            agent.update_perception(d.get("perception") or build_perception(d, "unknown"))
        except Exception as e:
            node.get_logger().error(f"bad /shirt_color/result: {e!r}", throttle_duration_sec=5.0)

    node.create_subscription(String, "/shirt_color/result", on_result, 10)
    node.create_subscription(String, "/shirt_color/utterance", lambda m: ask(m.data, "utterance"), 10)
    node.create_subscription(String, "/llm/query", lambda m: ask(m.data, "query"), 10)

    health = {"h": agent.backend.health(), "t": time.time()}

    def status() -> None:
        if time.time() - health["t"] > 15:  # re-check the backend now and then
            health["h"], health["t"] = agent.backend.health(), time.time()
        p = agent.perception
        pub_status.publish(String(data=json.dumps({
            "time": time.time(), "backend": health["h"], "last": agent.last_status,
            "perception_age_s": None if p is None else round(time.time() - p["timestamp"], 1),
            "queue": asker.q.qsize()})))

    node.create_timer(2.0, status)
    h = health["h"]
    node.get_logger().info(f"llm bridge ready: backend={h.get('backend')} host={h.get('host')} model={h.get('model')} "
                           f"ok={h.get('ok')}" + ("" if h.get("ok") else f"  ({h.get('error')})"))
    if not h.get("ok"):
        node.get_logger().warn("LLM not available: answers use the template fallback; perception is not affected")

    if args.stdin:
        def stdin_loop():
            for line in sys.stdin:
                ask(line, "terminal")
        threading.Thread(target=stdin_loop, daemon=True).start()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        asker.stop()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config")
    ap.add_argument("--backend", choices=["ollama", "openai_compat", "mock"])
    ap.add_argument("--model")
    ap.add_argument("--host")
    ap.add_argument("--cpu", action="store_true", help="Ollama: run the model on the CPU (options.num_gpu=0)")
    ap.add_argument("--log", help="append every question/answer as JSONL")
    ap.add_argument("--check", action="store_true", help="health check + one tiny question, no ROS")
    ap.add_argument("--ask", help="one question, no ROS")
    ap.add_argument("--chat", action="store_true", help="interactive questions in this terminal, no ROS")
    ap.add_argument("--perception", help="perception JSON/JSONL file for --ask / --chat (replay)")
    ap.add_argument("--stdin", action="store_true", help="ROS mode: also read questions from this terminal")
    ap.add_argument("--gesture", default="off", choices=["off", "dry-run", "udp"],
                    help="ROS mode, simulation: wave after GREETING answers (udp = g2-gestures app)")
    ap.add_argument("--gesture-udp-port", type=int, default=47121)
    ap.add_argument("--gesture-cooldown", type=float, default=10.0)
    args, ros_args = ap.parse_known_args()
    if args.check or args.ask or args.chat:
        return run_offline(args)
    return run_ros(args, ros_args)


if __name__ == "__main__":
    sys.exit(main())
