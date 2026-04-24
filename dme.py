"""
DME — Ricart–Agrawala. Two user nodes (N=2) over one TCP link.

The condition lock is never held during socket send/recv I/O.
"""
from __future__ import annotations

import json
import logging
import socket
import threading
import time
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Optional

_LOG = logging.getLogger("dme")


def _info(e: str, **kw: object) -> None:
    _LOG.info("%s %s", e, json.dumps(kw, default=str, sort_keys=True))


def _ord(ts_a: int, id_a: str, ts_b: int, id_b: str) -> int:
    """<0: (a) before (b) in total order; 0: equal; >0: (a) after (b)."""
    if ts_a != ts_b:
        return (ts_a > ts_b) - (ts_a < ts_b)
    if id_a < id_b:
        return -1
    if id_a > id_b:
        return 1
    return 0


class DmeState(Enum):
    OUTSIDE = auto()
    WANTED = auto()
    IN_CS = auto()


@dataclass
class RicartAgrawala:
    node_id: str
    role: str
    peer_host: str
    peer_port: int
    clock: int = 0
    _state: DmeState = DmeState.OUTSIDE
    _my_ts: int = 0
    _replies: int = 0
    _deferred_reply: bool = False
    _lock: threading.RLock = field(default_factory=threading.RLock, repr=False)
    _cv: threading.Condition = field(init=False, repr=False)
    _sock: Optional[socket.socket] = field(default=None, repr=False)
    _send_lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _done: threading.Event = field(default_factory=threading.Event, repr=False)

    def __post_init__(self) -> None:
        if self.role not in ("listen", "connect"):
            raise ValueError("role")
        object.__setattr__(self, "_cv", threading.Condition(self._lock))

    def _send(self, o: dict) -> bool:
        p = (json.dumps(o, separators=(",", ":"), sort_keys=True) + "\n").encode("utf-8")
        with self._send_lock:
            if not self._sock or self._done.is_set():
                return False
            try:
                self._sock.sendall(p)
                return True
            except OSError:
                return False

    def _on_line(self, line: str) -> None:
        line = line.strip()
        if not line:
            return
        try:
            m = json.loads(line)
        except json.JSONDecodeError:
            return
        t = m.get("type")
        if t == "REQUEST":
            self._handle_request(int(m.get("ts", 0)), str(m.get("node", "")))
        elif t == "REPLY":
            self._handle_reply()

    def _handle_request(self, ts_j: int, j: str) -> None:
        do_reply: bool
        with self._cv:
            self.clock = max(self.clock, ts_j) + 1
            if self._state is DmeState.OUTSIDE:
                do_reply = True
                _info("DME_MSG_RECV", action="REPLY", from_node=j, ts=ts_j, our_state="OUTSIDE")
            elif self._state is DmeState.WANTED:
                c = _ord(ts_j, j, self._my_ts, self.node_id)
                if c < 0:  # their request is earlier: send REPLY now
                    do_reply = True
                    _info("DME_MSG_RECV", action="REPLY", from_node=j, ts=ts_j, our_ts=self._my_ts, reason="peer_wins")
                else:  # we are earlier: defer
                    self._deferred_reply = True
                    do_reply = False
                    _info("DME_MSG_RECV", action="DEFER", from_node=j, ts=ts_j, our_ts=self._my_ts, reason="we_win")
            else:  # IN_CS
                self._deferred_reply = True
                do_reply = False
                _info("DME_MSG_RECV", action="DEFER", from_node=j, ts=ts_j, reason="in_cs")
        if do_reply:
            _info("DME_MSG_SEND", kind="REPLY", from_id=self.node_id)
            self._send({"type": "REPLY", "from": self.node_id})
        with self._cv:
            self._cv.notify_all()

    def _handle_reply(self) -> None:
        with self._cv:
            _info("DME_MSG_RECV", kind="REPLY")
            if self._state is DmeState.WANTED:
                self._replies += 1
                if self._replies >= 1:
                    _info("DME_REPLIES_OK", node=self.node_id, my_ts=self._my_ts)
            self._cv.notify_all()

    def run_network(self) -> None:
        s = self._open_stack()
        with self._lock:
            self._sock = s
        s.settimeout(0.2)
        buf = b""
        while not self._done.is_set():
            try:
                chunk = s.recv(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            if not chunk:
                _info("DME_NET", event="closed", node=self.node_id)
                break
            buf += chunk
            while b"\n" in buf:
                i = buf.find(b"\n")
                line, buf = buf[:i], buf[i + 1 :]
                self._on_line(line.decode("utf-8", errors="replace"))
        with self._send_lock:
            if self._sock:
                try:
                    self._sock.close()
                except OSError:
                    pass
            self._sock = None
        self._done.set()
        with self._cv:
            self._cv.notify_all()

    def _open_stack(self) -> socket.socket:
        if self.role == "listen":
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            srv.bind((self.peer_host, self.peer_port))
            srv.listen(1)
            _info("DME_NET", event="listen", port=self.peer_port, node=self.node_id)
            conn, addr = srv.accept()
            srv.close()
            _info("DME_NET", event="connected", from_addr=str(addr), node=self.node_id)
            return conn
        for _ in range(400):
            if self._done.is_set():
                break
            try:
                c = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                c.settimeout(1.0)
                c.connect((self.peer_host, self.peer_port))
                c.settimeout(None)
                _info("DME_NET", event="connected", to=f"{self.peer_host}:{self.peer_port}", node=self.node_id)
                return c
            except OSError:
                time.sleep(0.1)
        raise OSError("DME: could not connect")

    def start_background(self) -> None:
        t = threading.Thread(
            target=self.run_network, name=f"dme-{self.node_id}", daemon=True
        )
        t.start()
        t0 = time.time()
        timeout = 120.0 if self.role == "listen" else 30.0
        while time.time() - t0 < timeout:
            with self._lock:
                if self._sock is not None:
                    return
                if self._done.is_set() and self._sock is None:
                    break
            time.sleep(0.02)
        raise OSError("DME: no TCP link")

    def is_connected(self) -> bool:
        with self._lock:
            return self._sock is not None

    def acquire_write(self, wait_timeout: float = 60.0) -> None:
        t_deadline = time.time() + wait_timeout
        with self._cv:
            if self._state is not DmeState.OUTSIDE:
                raise RuntimeError("DME: re-entrant acquire")
            self._replies = 0
            self._deferred_reply = False
            self.clock += 1
            self._my_ts = self.clock
            self._state = DmeState.WANTED
            _info("DME_REQUEST", node=self.node_id, ts=self._my_ts, state="WANTED")
        ok = self._send({"type": "REQUEST", "ts": self._my_ts, "node": self.node_id})
        if not ok:
            with self._cv:
                self._state = DmeState.OUTSIDE
            raise OSError("DME: not connected")
        _info("DME_MSG_SEND", kind="REQUEST", node=self.node_id, ts=self._my_ts)
        with self._cv:
            while self._replies < 1 and time.time() < t_deadline:
                with self._lock:
                    if self._done.is_set() and self._sock is None:
                        break
                self._cv.wait(0.25)
            if self._replies < 1:
                self._state = DmeState.OUTSIDE
                self._replies = 0
                raise OSError("DME: no reply in time; peer may be down")
            self._state = DmeState.IN_CS
            _info("WRITE_CS_ENTER", node=self.node_id, ts=self._my_ts)

    def release_write(self) -> None:
        to_send: bool
        with self._cv:
            if self._state is not DmeState.IN_CS:
                _info("DME_WARN", event="bad_release", st=self._state.name)
                return
            to_send = self._deferred_reply
            self._deferred_reply = False
            self._state = DmeState.OUTSIDE
            _info(
                "WRITE_CS_EXIT",
                node=self.node_id,
                send_reply=to_send,
            )
        if to_send:
            self._send({"type": "REPLY", "from": self.node_id})
            _info("DME_MSG_SEND", kind="REPLY", from_id=self.node_id, after="cs_exit")
        with self._cv:
            self._replies = 0
            self._cv.notify_all()

    def close(self) -> None:
        self._done.set()
        with self._send_lock:
            if self._sock:
                try:
                    self._sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                try:
                    self._sock.close()
                except OSError:
                    pass
                self._sock = None
        with self._cv:
            self._cv.notify_all()
