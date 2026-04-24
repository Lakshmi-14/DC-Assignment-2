"""
File server node: one shared file, two HTTP operations (read full / append one line).
No authentication. Multiple concurrent GETs allowed (threading).
"""
from __future__ import annotations

import argparse
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import ClassVar, Optional
from urllib.parse import urlparse


class ChatFileHandler(BaseHTTPRequestHandler):
    file_path: ClassVar[str] = "chatroom.txt"
    _file_lock: ClassVar[threading.Lock] = threading.Lock()

    def log_message(self, format: str, *args) -> None:
        return  # quiet; server node can override if needed

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path not in ("/", "/chat"):
            self.send_error(404, "Not Found")
            return
        with self._file_lock:
            if os.path.exists(self.file_path):
                with open(self.file_path, "r", encoding="utf-8") as f:
                    body = f.read()
            else:
                body = ""
        data = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if path != "/chat":
            self.send_error(404, "Not Found")
            return
        length = int(self.headers.get("Content-Length", "0"))
        if length > 256 * 1024:
            self.send_error(413, "Payload too large")
            return
        raw = self.rfile.read(length) if length else b""
        line = raw.decode("utf-8", errors="replace")
        if not line.endswith("\n"):
            line = line + "\n"
        with self._file_lock:
            ab = os.path.abspath(self.file_path)
            parent = os.path.dirname(ab)
            if parent:
                os.makedirs(parent, exist_ok=True)
            with open(self.file_path, "a", encoding="utf-8", newline="") as f:
                f.write(line)
        self.send_response(204)
        self.end_headers()


def serve(host: str, port: int, file_path: str) -> None:
    ChatFileHandler.file_path = file_path
    # ThreadingHTTPServer (Py 3.7+): multiple concurrent view requests
    with ThreadingHTTPServer((host, port), ChatFileHandler) as httpd:
        print(f"[file_server] shared file: {os.path.abspath(file_path)}", flush=True)
        print(f"[file_server] serving GET/POST /chat on http://{host}:{port}/", flush=True)
        httpd.serve_forever()


def main() -> None:
    p = argparse.ArgumentParser(description="Chat room file server (one shared file).")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=9000)
    p.add_argument(
        "--file",
        default=os.path.join("data", "chatroom.txt"),
        help="Path to the single shared chat file",
    )
    args = p.parse_args()
    serve(args.host, args.port, args.file)


if __name__ == "__main__":
    main()
