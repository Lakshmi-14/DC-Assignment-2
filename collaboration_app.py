"""
Collaboration application: text UI with `view` and `post` (user application module).
Calls DME only for `post` (write to shared file), not for `view` (requirement 4).
"""
from __future__ import annotations

import logging
import shlex
import sys
from datetime import datetime
from typing import TextIO
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen

from dme import RicartAgrawala

_log = logging.getLogger("app")


def format_chat_line(node_id: str, text: str) -> str:
    """User-node timestamp when post is called (req 7), node id, text. Sample: 12 Oct 9:01AM Lucy: ..."""
    t = datetime.now()
    h = int(t.strftime("%I"))
    mm = t.strftime("%M%p")
    return f"{t.day} {t.strftime('%b')} {h}:{mm} {node_id}: {text}\n"


def _read_chat(file_server_base: str) -> str:
    base = file_server_base.rstrip("/") + "/"
    u = urljoin(base, "chat")
    with urlopen(u, timeout=30) as r:
        return r.read().decode("utf-8", errors="replace")


def _append_line(file_server_base: str, line: str) -> None:
    base = file_server_base.rstrip("/") + "/"
    u = urljoin(base, "chat")
    data = line.encode("utf-8")
    if len(data) > 256 * 1024:
        raise ValueError("line too long")
    req = Request(
        u,
        data=data,
        method="POST",
        headers={"Content-Type": "text/plain; charset=utf-8"},
    )
    with urlopen(req, timeout=30) as r:
        r.read()  # drain


def run_repl(
    node_id: str,
    file_server_base: str,
    dme: RicartAgrawala,
    *,
    stdin: TextIO = sys.stdin,
    stdout: TextIO = sys.stdout,
) -> None:
    _log.info("COLLAB_START node=%s file_server=%s", node_id, file_server_base)
    print(f"Chat (node={node_id}). Type `view`, `post <text>`, or `quit`.", file=stdout)
    while True:
        try:
            line = stdin.readline()
        except KeyboardInterrupt:
            break
        if not line:
            break
        line = line.strip()
        if not line:
            continue
        parts = shlex.split(line)
        if not parts:
            continue
        cmd = parts[0].lower()
        if cmd in ("quit", "exit", "q"):
            break
        if cmd == "view":
            _log.info("CMD_VIEW node=%s", node_id)
            try:
                body = _read_chat(file_server_base)
            except (URLError, HTTPError, OSError) as e:
                print(f"view failed: {e}", file=stdout)
                _log.error("CMD_VIEW_ERR", exc_info=True)
                continue
            if body:
                print(body.rstrip("\n"), file=stdout)
            continue
        if cmd == "post":
            text = " ".join(parts[1:]) if len(parts) > 1 else ""
            if not text:
                print("usage: post <text>", file=stdout)
                continue
            # Timestamp at invoke on user node (req 7)
            chat_line = format_chat_line(node_id, text)
            _log.info("CMD_POST node=%s preview=%s", node_id, chat_line[:200])
            try:
                dme.acquire_write()
            except OSError as e:
                print(f"post: DME acquire failed: {e}", file=stdout)
                _log.error("DME_ACQUIRE_ERR", exc_info=True)
                continue
            try:
                _append_line(file_server_base, chat_line)
            except (URLError, HTTPError, OSError, ValueError) as e:
                print(f"post: server error: {e}", file=stdout)
                _log.error("POST_APPEND_ERR", exc_info=True)
            finally:
                dme.release_write()
            print("ok", file=stdout)
            continue
        print("Unknown command. Use `view` or `post <text>`.", file=stdout)

