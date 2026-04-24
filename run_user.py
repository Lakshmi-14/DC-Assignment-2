from __future__ import annotations

import argparse
import sys

from collaboration_app import run_repl
from dme import RicartAgrawala


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--node-id", required=True)
    p.add_argument("--file-server", default="http://127.0.0.1:9000")
    p.add_argument(
        "--dme-role", choices=["listen", "connect"], required=True
    )
    p.add_argument("--dme-host", default="127.0.0.1")
    p.add_argument("--dme-port", type=int, default=9100)
    args = p.parse_args()
    dme = RicartAgrawala(
        node_id=args.node_id,
        role=args.dme_role,
        peer_host=args.dme_host,
        peer_port=args.dme_port,
    )
    try:
        dme.start_background()
    except OSError as e:
        print(f"DME failed: {e}", file=sys.stderr)
        raise SystemExit(1) from e
    run_repl(args.node_id, args.file_server, dme)
    dme.close()


if __name__ == "__main__":
    main()
