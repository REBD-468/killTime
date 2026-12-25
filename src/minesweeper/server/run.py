"""Command-line launcher for the multiplayer arena server."""

from __future__ import annotations

import argparse

from minesweeper.server.app import create_app


def build_parser() -> argparse.ArgumentParser:
    """Build the server command-line argument parser."""
    parser = argparse.ArgumentParser(description="Classic Minesweeper arena server")
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="绑定地址 局域网演示可用 0.0.0.0 默认为 127.0.0.1",
    )
    parser.add_argument("--port", type=int, default=8765, help="监听端口 默认为 8765")
    return parser


def main(argv: list[str] | None = None) -> None:
    """Parse arguments and run the ASGI server with uvicorn."""
    import uvicorn

    args = build_parser().parse_args(argv)
    uvicorn.run(create_app(), host=args.host, port=args.port)


if __name__ == "__main__":
    main()
