#!/usr/bin/env python3
"""Live dashboard for the Isaac Sim + YOLO + Llama demo (standard library HTTP server + ROS 2).

    python3 dashboard.py [--port 8080] [--host 127.0.0.1]      -> open http://127.0.0.1:8080

Shows the annotated robot camera (/shirt_color/annotated), people / colors / confidences / target
(/shirt_color/result), FPS and latency, camera controls (UDP to the sim, sim/camctl.py), Llama status
(/llm/status), a question box (-> /shirt_color/utterance) and the conversation (/llm/response and the
template answers on /shirt_color/sentence). Localhost only by default. The demo does not depend on it:
rqt_image_view /shirt_color/annotated and the terminal keep working without it.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "sim"))
from camctl import DEFAULT_PORT, send_command  # noqa: E402

PAGE = r"""<!doctype html><html><head><meta charset="utf-8"><title>G2 Isaac Sim + YOLO + Llama</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body{font-family:system-ui,sans-serif;margin:0;background:#111;color:#eee}
header{padding:8px 14px;background:#1c1c1c;display:flex;gap:14px;align-items:center;flex-wrap:wrap}
.dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:4px;background:#666}
.ok{background:#3c3}.warn{background:#fb3}.bad{background:#e33}
main{display:grid;grid-template-columns:minmax(320px,660px) 1fr;gap:14px;padding:14px}
img{width:100%;border:1px solid #444;background:#000;aspect-ratio:640/400}
table{border-collapse:collapse;width:100%;font-size:14px}td,th{border-bottom:1px solid #333;padding:3px 6px;text-align:left}
.sw{display:inline-block;width:12px;height:12px;border:1px solid #fff;vertical-align:middle}
button{padding:6px 10px;margin:2px;background:#333;color:#eee;border:1px solid #555;border-radius:4px;cursor:pointer}
button:hover{background:#444}input[type=text]{width:70%;padding:6px;font-size:15px}
#conv{height:260px;overflow:auto;background:#1a1a1a;padding:8px;font-size:14px}
.u{color:#9cf}.r{color:#7f7}.f{color:#fb3}.e{color:#e77}small{color:#999}
@media(max-width:900px){main{grid-template-columns:1fr}}
</style></head><body>
<header><b>G2 Isaac Sim · YOLO · Llama</b>
<span><span class="dot" id="d_cam"></span>camera</span><span><span class="dot" id="d_yolo"></span>YOLO</span>
<span><span class="dot" id="d_sim"></span>sim control</span><span><span class="dot" id="d_llm"></span>Llama</span>
<span id="perf"></span></header>
<main><section>
<img src="/stream" alt="annotated robot camera (waiting for /shirt_color/annotated)">
<div><b>Camera</b> <span id="camst"></span><br>
<button onclick="cam('left')">◀ left</button><button onclick="cam('right')">right ▶</button>
<button onclick="cam('up')">▲ up</button><button onclick="cam('down')">▼ down</button>
<button onclick="cam('reset')">reset</button><button onclick="cam('toggle')">pause/resume</button>
<button onclick="cam('rotate 20')">rotate</button><button onclick="cam('stop')">stop</button><br>
mode: <button onclick="cam('mode manual')">manual</button><button onclick="cam('mode sweep')">sweep</button>
<button onclick="cam('mode spin')">360° spin</button><button onclick="cam('mode static')">static</button>
look at: <span id="look"></span><br>
step <input type="range" min="1" max="30" value="5" oninput="cam('step '+this.value)">
speed <input type="range" min="5" max="90" value="30" oninput="cam('speed '+this.value)">
<small>moves only the simulated camera / robot model</small></div>
</section><section>
<b>People in view</b> <small id="age"></small>
<table><thead><tr><th>track</th><th>shirt</th><th>color conf</th><th>det conf</th><th>position</th><th>distance</th><th>arms</th><th></th></tr></thead>
<tbody id="people"></tbody></table>
<p><b>Ask the robot</b> <small id="llmst"></small></p>
<form id="f"><input type="text" id="q" placeholder="What can you see in front of you?" autocomplete="off">
<button>Ask</button></form>
<div id="conv"></div>
</section></main>
<script>
const $=id=>document.getElementById(id);
function dot(id,s){$(id).className='dot '+(s===true?'ok':s===false?'bad':'warn')}
async function cam(c){const r=await fetch('/api/camera',{method:'POST',body:JSON.stringify({cmd:c})});show_cam(await r.json())}
function show_cam(s){if(!s||s.error){$('camst').textContent=s?s.error:'';return}
$('camst').textContent=`${s.camera_kind||''} mode=${s.mode} yaw=${s.yaw_deg}° pitch=${s.pitch_down_deg}°${s.paused?' PAUSED':''}`;
$('look').innerHTML=(s.targets||[]).map(t=>`<button onclick="cam('look ${t.person}')">${t.person}</button>`).join('')}
function esc(t){return String(t??'').replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]))}
async function poll(){try{const d=await(await fetch('/api/state')).json();
dot('d_cam',d.status.camera);dot('d_yolo',d.status.yolo);dot('d_sim',d.status.sim);dot('d_llm',d.status.llm);
const p=d.perception;$('perf').textContent=p?`${(p.fps||0).toFixed(1)} FPS · yolo ${p.timings_ms?.yolo??'-'} ms · total ${p.timings_ms?.total??'-'} ms`:'';
$('age').textContent=p?`(${d.perception_age_s}s ago${d.status.yolo?'':' – STALE'})`:'(no perception yet)';
$('people').innerHTML=(p?p.visible_people:[]).map(x=>`<tr><td>${x.track_id??'-'}</td><td>${esc(x.shirt_color)}</td>
<td>${x.color_confidence??'-'}</td><td>${x.detection_confidence}</td><td>${x.relative_position} ${x.bearing_deg??''}°</td>
<td>${x.distance_m??'n/a'}</td><td>${x.arm_pose||''}</td><td>${x.selected_target?'TARGET':''}</td></tr>`).join('');
$('llmst').textContent=d.llm_status_text||'';
$('conv').innerHTML=d.conversation.map(m=>`<div class="${m.cls}"><small>${new Date(m.time*1000).toLocaleTimeString()}</small> ${esc(m.who)}: ${esc(m.text)}</div>`).join('');
$('conv').scrollTop=1e9; if(d.camera)show_cam(d.camera);}catch(e){}
setTimeout(poll,700)}poll();
$('f').onsubmit=async e=>{e.preventDefault();const t=$('q').value.trim();if(!t)return;$('q').value='';
await fetch('/api/ask',{method:'POST',body:JSON.stringify({text:t})})};
</script></body></html>"""


class DashboardState:
    """Thread-safe store of everything the page shows (no ROS here, unit-testable)."""

    def __init__(self, stale_s: float = 3.0, max_conv: int = 100):
        self.cv = threading.Condition()
        self.jpeg, self.seq, self.jpeg_t = None, 0, 0.0
        self.perception, self.perception_t = None, 0.0
        self.llm_status, self.llm_status_t = None, 0.0
        self.camera, self.camera_t = None, 0.0
        self.conv: deque = deque(maxlen=max_conv)
        self.stale_s = stale_s

    def set_frame(self, jpeg: bytes) -> None:
        with self.cv:
            self.jpeg, self.jpeg_t = jpeg, time.time()
            self.seq += 1
            self.cv.notify_all()

    def set_perception(self, p: dict) -> None:
        with self.cv:
            self.perception, self.perception_t = p, time.time()

    def set_llm_status(self, s: dict) -> None:
        with self.cv:
            self.llm_status, self.llm_status_t = s, time.time()

    def set_camera(self, s: dict) -> None:
        with self.cv:
            self.camera, self.camera_t = s, time.time()

    def add(self, who: str, text: str, cls: str) -> None:
        with self.cv:
            self.conv.append({"time": time.time(), "who": who, "text": text, "cls": cls})

    def add_llm_response(self, r: dict) -> None:
        if r.get("busy"):
            self.add("robot", r.get("text", ""), "f")
        elif r.get("ok"):
            self.add(f"robot (Llama, {r.get('latency_ms', 0):.0f} ms)", r.get("text", ""), "r")
        else:
            self.add("robot (fallback, LLM unavailable)", r.get("text", ""), "f")
            if r.get("error"):
                self.add("error", r["error"], "e")

    def snapshot(self, now: float | None = None) -> dict:
        now = time.time() if now is None else now
        with self.cv:
            ls = self.llm_status
            llm_ok = None
            text = "Llama bridge not running (template answers only)"
            if ls and now - self.llm_status_t < 6:
                b = ls.get("backend", {})
                llm_ok = bool(b.get("ok"))
                text = (f"{b.get('backend')} {b.get('model')} @ {b.get('host')}: "
                        + ("ready" if llm_ok else f"NOT available ({b.get('error')})"))
                if ls.get("last", {}).get("latency_ms"):
                    text += f" · last answer {ls['last']['latency_ms']:.0f} ms"
            return {
                "status": {
                    "camera": bool(self.jpeg_t and now - self.jpeg_t < self.stale_s),
                    "yolo": bool(self.perception_t and now - self.perception_t < self.stale_s),
                    "sim": bool(self.camera and "error" not in self.camera and now - self.camera_t < 5),
                    "llm": llm_ok,
                },
                "perception": self.perception,
                "perception_age_s": round(now - self.perception_t, 1) if self.perception_t else None,
                "camera": self.camera,
                "llm_status_text": text,
                "conversation": list(self.conv),
            }


def make_server(state: DashboardState, host: str, port: int, on_ask, on_camera) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code=200):
            self._send(code, json.dumps(obj).encode(), "application/json")

        def do_GET(self):
            if self.path == "/":
                self._send(200, PAGE.encode(), "text/html; charset=utf-8")
            elif self.path == "/api/state":
                self._json(state.snapshot())
            elif self.path == "/stream":
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                last = -1
                try:
                    while True:
                        with state.cv:
                            state.cv.wait_for(lambda: state.seq != last, timeout=2.0)
                            jpeg, last = state.jpeg, state.seq
                        if jpeg is None:
                            continue
                        self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                         + str(len(jpeg)).encode() + b"\r\n\r\n" + jpeg + b"\r\n")
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    return
            else:
                self._send(404, b"not found", "text/plain")

        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0) or 0)
            try:
                body = json.loads(self.rfile.read(min(n, 10000)) or b"{}")
            except json.JSONDecodeError:
                return self._json({"ok": False, "error": "bad JSON"}, 400)
            if self.path == "/api/ask":
                text = str(body.get("text", "")).strip()[:500]
                if text:
                    state.add("you", text, "u")
                    on_ask(text)
                return self._json({"ok": bool(text)})
            if self.path == "/api/camera":
                st = on_camera(str(body.get("cmd", "state"))[:100])
                if "error" not in st:
                    state.set_camera(st)
                return self._json(st)
            self._send(404, b"not found", "text/plain")

    srv = ThreadingHTTPServer((host, port), Handler)
    srv.daemon_threads = True
    return srv


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1", help="bind address (0.0.0.0 = whole network; default localhost)")
    ap.add_argument("--port", type=int, default=int(os.environ.get("G2SC_DASHBOARD_PORT", 8080)))
    ap.add_argument("--camera-port", type=int, default=int(os.environ.get("G2SC_CAMERA_PORT", DEFAULT_PORT)))
    args, ros_args = ap.parse_known_args()

    import cv2
    import rclpy
    from rclpy.node import Node
    from rclpy.qos import qos_profile_sensor_data
    from sensor_msgs.msg import Image
    from std_msgs.msg import String

    from ros_image import image_to_bgr

    state = DashboardState()
    rclpy.init(args=ros_args)
    node = Node("g2sc_dashboard")
    pub_utt = node.create_publisher(String, "/shirt_color/utterance", 10)

    def on_annot(msg: Image) -> None:
        try:
            ok, jpg = cv2.imencode(".jpg", image_to_bgr(msg), [cv2.IMWRITE_JPEG_QUALITY, 80])
            if ok:
                state.set_frame(jpg.tobytes())
        except Exception as e:
            node.get_logger().error(f"annotated frame: {e!r}", throttle_duration_sec=5.0)

    def on_result(msg: String) -> None:
        try:
            d = json.loads(msg.data)
            if d.get("perception"):
                state.set_perception(d["perception"])
        except json.JSONDecodeError:
            pass

    node.create_subscription(Image, "/shirt_color/annotated", on_annot, qos_profile_sensor_data)
    node.create_subscription(String, "/shirt_color/result", on_result, 10)
    node.create_subscription(String, "/llm/response", lambda m: state.add_llm_response(json.loads(m.data)), 10)
    node.create_subscription(String, "/llm/status", lambda m: state.set_llm_status(json.loads(m.data)), 10)
    node.create_subscription(String, "/shirt_color/sentence", lambda m: state.add("robot (template)", m.data, "r"), 10)

    def poll_camera():
        while True:
            state.set_camera(send_command("state", args.camera_port, timeout=0.5))
            time.sleep(1.0)
    threading.Thread(target=poll_camera, daemon=True).start()

    srv = make_server(state, args.host, args.port, lambda t: pub_utt.publish(String(data=t)),
                      lambda c: send_command(c, args.camera_port))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    node.get_logger().info(f"dashboard: http://{'127.0.0.1' if args.host in ('127.0.0.1', '0.0.0.0') else args.host}:{args.port}")
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        srv.shutdown()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
