"""Command-line launcher for the multiplayer arena server."""

from __future__ import annotations

import argparse
import ipaddress

from minesweeper.server.app import create_app
from minesweeper.server.network import DEFAULT_PORT, DiscoveryResponder, lan_addresses


def build_parser() -> argparse.ArgumentParser:
    """Build the server command-line argument parser."""
    parser = argparse.ArgumentParser(description="Classic Minesweeper arena server")
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="绑定地址 局域网对战用 0.0.0.0 默认为 127.0.0.1",
    )
    parser.add_argument(
        "--port", type=int, default=DEFAULT_PORT, help=f"监听端口 默认为 {DEFAULT_PORT}"
    )
    return parser


def main(argv: list[str] | None = None) -> None:
    """Parse arguments and run the ASGI server with uvicorn."""
    import uvicorn

    args = build_parser().parse_args(argv)
    urls: list[str] = []
    discovery = None
    if args.host == "0.0.0.0":
        urls = [f"http://{address}:{args.port}" for address in lan_addresses()]
        discovery = DiscoveryResponder(args.port)
        discovery.start()
    elif args.host != "localhost" and not ipaddress.ip_address(args.host).is_loopback:
        urls = [f"http://{args.host}:{args.port}"]
    print("网页对战地址:", *(urls or [f"http://127.0.0.1:{args.port}"]), sep="\n  ", flush=True)
    try:
        uvicorn.run(create_app(public_urls=urls), host=args.host, port=args.port)
    finally:
        if discovery is not None:
            discovery.stop()


if __name__ == "__main__":
    main()
