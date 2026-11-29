"""Tiny browser view (standard library only): MJPEG stream + last result + trigger box.

Open http://<host>:5001 from any device on the same network.
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

_PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>G2 Shirt Color</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body{font-family:system-ui,sans-serif;margin:16px;background:#111;color:#eee}
img{max-width:100%;border:1px solid #444}
#s{font-size:1.6em;margin:12px 0;color:#7f7}
pre{background:#222;padding:8px;overflow:auto;max-height:40vh;font-size:12px}
input{width:60%;padding:6px;font-size:1em}button{padding:6px 12px;font-size:1em}
.sw{display:inline-block;width:1em;height:1em;border:1px solid #fff;vertical-align:middle}
</style></head><body>
<h2>G2 Shirt Color</h2>
<img src="/stream">
<div id="s">-</div>
<form id="f"><input id="t" placeholder="Say something, e.g. 'my name is Anna'">
<button>Send</button> <button type="button" id="b">Trigger</button></form>
<pre id="j"></pre>
<script>
async function poll(){try{const r=await fetch('/result');const d=await r.json();
document.getElementById('s').textContent=d.sentence||'-';
document.getElementById('j').textContent=JSON.stringify(d.result||{},null,1);}catch(e){}
setTimeout(poll,1000)}poll();
async function send(text){await fetch('/trigger',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({text:text})})}
document.getElementById('f').onsubmit=e=>{e.preventDefault();send(document.getElementById('t').value)};
document.getElementById('b').onclick=()=>send('');
</script></body></html>"""


class WebView:
    def __init__(self, port: int = 5001, host: str = "0.0.0.0", on_trigger=None):
        self.port, self.host, self.on_trigger = port, host, on_trigger
        self._jpeg = None
        self._seq = 0
        self._state = {"sentence": "", "result": {}}
        self._cv = threading.Condition()
        self._server = None

    def update(self, jpeg: bytes | None = None, result: dict | None = None, sentence: str | None = None):
        with self._cv:
            if jpeg is not None:
                self._jpeg = jpeg
                self._seq += 1
            if result is not None:
                self._state["result"] = result
            if sentence is not None:
                self._state["sentence"] = sentence
            self._cv.notify_all()

    def start(self) -> "WebView":
        view = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):  # quiet
                pass

            def _send(self, code, body: bytes, ctype: str):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if self.path == "/":
                    self._send(200, _PAGE.encode(), "text/html; charset=utf-8")
                elif self.path == "/result":
                    with view._cv:
                        body = json.dumps(view._state).encode()
                    self._send(200, body, "application/json")
                elif self.path == "/stream":
                    self.send_response(200)
                    self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    last = -1
                    try:
                        while True:
                            with view._cv:
                                view._cv.wait_for(lambda: view._seq != last, timeout=2.0)
                                jpeg, last = view._jpeg, view._seq
                            if jpeg is None:
                                continue
                            self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                             + str(len(jpeg)).encode() + b"\r\n\r\n" + jpeg + b"\r\n")
                    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                        return
                else:
                    self._send(404, b"not found", "text/plain")

            def do_POST(self):
                if self.path != "/trigger":
                    self._send(404, b"not found", "text/plain")
                    return
                n = int(self.headers.get("Content-Length", 0) or 0)
                try:
                    text = json.loads(self.rfile.read(n) or b"{}").get("text", "")
                except json.JSONDecodeError:
                    text = ""
                if view.on_trigger:
                    view.on_trigger(str(text)[:500])
                self._send(200, b'{"ok": true}', "application/json")

        self._server = ThreadingHTTPServer((self.host, self.port), Handler)
        self._server.daemon_threads = True
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        return self

    def stop(self):
        if self._server:
            self._server.shutdown()
