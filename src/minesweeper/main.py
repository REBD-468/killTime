"""Application entry point."""

import sys
from collections.abc import Sequence

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication

from minesweeper.ui.main_window import MainWindow


def create_application(arguments: Sequence[str] | None = None) -> QApplication:
    """Create or reuse the Qt application instance."""
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    application = QApplication(list(arguments) if arguments is not None else sys.argv)
    application.setOrganizationName("ClassicMinesweeper")
    application.setApplicationName("Classic Minesweeper")
    return application


def run() -> int:
    """Start the desktop application."""
    application = create_application()
    window = MainWindow()
    window.show()
    return application.exec()
