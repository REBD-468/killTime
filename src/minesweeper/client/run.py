"""Launcher for the PySide6 online arena client."""

from __future__ import annotations

import argparse

from minesweeper.client.arena_client import ArenaClient
from minesweeper.main import create_application


def main(argv: list[str] | None = None) -> int:
    """Start the online client window."""
    parser = argparse.ArgumentParser(description="扫雷竞技在线客户端")
    parser.add_argument(
        "--server",
        default="http://127.0.0.1:8765",
        help="服务器地址 默认为 http://127.0.0.1:8765",
    )
    args = parser.parse_args(argv)

    from minesweeper.client.online_window import OnlineWindow

    application = create_application()
    window = OnlineWindow(ArenaClient(args.server))
    window.show()
    window.search()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
