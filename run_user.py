"""
User node entry: collaboration app + DME (separate module `dme` + `collaboration_app`).
"""
from __future__ import annotations

import argparse
import logging
import os
import sys

from collaboration_app import run_repl
from dme import RicartAgrawala


def setup_logging(node_id: str) -> None:
    os.makedirs("logs", exist_ok=True)
    log = logging.getLogger()
    log.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s [%(name)s] %(message)s")
    h1 = logging.StreamHandler(sys.stdout)
    h1.setFormatter(fmt)
    h2 = logging.FileHandler(
        os.path.join("logs", f"node_{node_id}.log"), encoding="utf-8", mode="a"
    )
    h2.setFormatter(fmt)
    log.addHandler(h1)
    log.addHandler(h2)
    logging.getLogger("dme").setLevel(logging.INFO)
    logging.getLogger("app").setLevel(logging.INFO)


def main() -> None:
    p = argparse.ArgumentParser(description="User node: view/post + DME for writes.")
    p.add_argument("--node-id", required=True, help="User / node name (shown in file lines)")
    p.add_argument(
        "--file-server",
        default="http://127.0.0.1:9000",
        help="File server base URL, e.g. http://127.0.0.1:9000",
    )
    p.add_argument(
        "--dme-role",
        choices=["listen", "connect"],
        required=True,
        help="listen: accept DME connection on --dme-host --dme-port. connect: connect to peer.",
    )
    p.add_argument("--dme-host", default="127.0.0.1", help="Host to bind (listen) or to dial (connect)")
    p.add_argument(
        "--dme-port", type=int, default=9100, help="TCP port for DME (same on both, listener binds)"
    )
    args = p.parse_args()
    setup_logging(args.node_id)
    dme = RicartAgrawala(
        node_id=args.node_id,
        role=args.dme_role,
        peer_host=args.dme_host,
        peer_port=args.dme_port,
    )
    try:
        dme.start_background()
    except OSError as e:
        logging.getLogger("app").error("DME startup failed: %s", e)
        raise SystemExit(1) from e
    run_repl(args.node_id, args.file_server, dme, stdin=sys.stdin, stdout=sys.stdout)
    dme.close()


if __name__ == "__main__":
    main()
