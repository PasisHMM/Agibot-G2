"""Tiny UDP command channel between gesture_app.py (server) and gesture_cli.py (client). Standard library only.
Localhost only. Port 47120 (the shirt-color camera control uses 47110, so both demos never collide)."""
from __future__ import annotations

import json
import socket

DEFAULT_PORT = 47120


class UdpServer:
    def __init__(self, port: int = DEFAULT_PORT, host: str = "127.0.0.1"):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((host, port))
        self.sock.setblocking(False)
        self.port = self.sock.getsockname()[1]

    def poll(self, max_n: int = 20) -> list:
        out = []
        for _ in range(max_n):
            try:
                data, addr = self.sock.recvfrom(8192)
            except (BlockingIOError, OSError):
                break
            out.append((data.decode("utf-8", "replace").strip(), addr))
        return out

    def reply(self, addr, obj) -> None:
        try:
            self.sock.sendto(json.dumps(obj, default=str).encode()[:60000], addr)
        except OSError:
            pass

    def close(self) -> None:
        self.sock.close()


def send(cmd: str, port: int = DEFAULT_PORT, timeout: float = 3.0, host: str = "127.0.0.1") -> dict:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout)
    try:
        s.sendto(cmd.encode(), (host, port))
        data, _ = s.recvfrom(65536)
        return json.loads(data.decode())
    except (socket.timeout, OSError) as e:
        return {"ok": False, "error": f"no answer from gesture_app.py on udp {host}:{port} ({e})"}
    finally:
        s.close()
